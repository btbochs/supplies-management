"""T3b: 需求计划页面视图。

包含：
- project_select: 选择当前项目
- demand_plan_list: 列表页
- demand_plan_new: 新建需求计划
- demand_plan_edit: 编辑草稿
- demand_plan_detail: 查看已提交/已作废
"""

from __future__ import annotations

import contextlib
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse, HttpResponseForbidden, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.core.models import (
    DictPressurePipeGrade,
    DrawingInfo,
    MaterialMaster,
    MaterialStatus,
    Project,
    ProjectStatus,
    Team,
)
from apps.core.services.access import (
    can_create,
    can_edit,
    can_view,
    delegation_choices,
    has_role,
    is_department_manager,
    planner_choices,
    resolve_responsible_planner,
    user_roles,
    visible_queryset,
)
from apps.core.services.roles import INFO_ADMIN, KEEPER, PLANNER
from apps.core.services.staff import record_operation
from apps.core.utils.project import get_current_project, set_current_project
from apps.planning.models import ApprovalStatus, DemandPlan, DemandPlanItem, DemandPlanStatus
from apps.planning.services.demand_plan import (
    DemandPlanError,
    submit_plan,
    validate_group_system_demand_no,
)


def _user_is_keeper(user) -> bool:
    return has_role(user, KEEPER)


def _user_is_manager(user) -> bool:
    return is_department_manager(user)


def _sees_all_projects(user) -> bool:
    """部门主管和超级用户不受当前项目限制。"""
    return user.is_superuser or is_department_manager(user)


def _responsible_choices(user) -> dict:
    """新建页"责任计划员"下拉数据。

    计划员：可不选（默认自己），有生效代办授权时可另选被代办人；
    信息管理员：必须选择一名计划员。
    """
    if user.is_superuser:
        return {"required": True, "planners": planner_choices(), "delegations": []}
    roles = user_roles(user)
    if PLANNER in roles:
        return {"required": False, "planners": [], "delegations": delegation_choices(user)}
    if INFO_ADMIN in roles:
        return {"required": True, "planners": planner_choices(), "delegations": []}
    return {"required": False, "planners": [], "delegations": []}


@require_http_methods(["GET", "POST"])
@login_required
def project_select(request):
    projects = Project.objects.filter(status=ProjectStatus.ACTIVE)

    if request.method == "POST":
        project_id = request.POST.get("project_id")
        try:
            project = projects.get(pk=project_id)
            set_current_project(request, project)
            next_url = request.GET.get("next", reverse("admin:index"))
            return HttpResponseRedirect(next_url)
        except Project.DoesNotExist:
            pass

    return render(request, "planning/project_select.html", {"projects": projects})


@login_required
def demand_plan_list(request):
    from django.contrib.auth.models import User

    is_manager = _user_is_manager(request.user)
    project = get_current_project(request)
    plans = visible_queryset(request.user, DemandPlan).select_related(
        "team", "drawing", "entered_by", "responsible_planner"
    )
    plans = (
        plans.select_related("project") if _sees_all_projects(request.user) else plans.filter(project=project)
    ).order_by("-created_at")

    # 多条件筛选（多选）
    status_filters = [v for v in request.GET.getlist("status") if v]
    if status_filters:
        plans = plans.filter(status__in=status_filters)

    team_id_filters = [v for v in request.GET.getlist("team_id") if v]
    if team_id_filters:
        plans = plans.filter(team_id__in=team_id_filters)

    drawing_id_filters = [v for v in request.GET.getlist("drawing_id") if v]
    if drawing_id_filters:
        plans = plans.filter(drawing_id__in=drawing_id_filters)

    submitted_by_filters = [v for v in request.GET.getlist("submitted_by") if v]
    if submitted_by_filters:
        plans = plans.filter(submitted_by__in=submitted_by_filters)

    entered_by_filters = [v for v in request.GET.getlist("entered_by") if v]
    if entered_by_filters:
        plans = plans.filter(entered_by_id__in=entered_by_filters)

    responsible_filters = [v for v in request.GET.getlist("responsible_id") if v]
    if responsible_filters:
        plans = plans.filter(responsible_planner_id__in=responsible_filters)

    group_no_filters = [v for v in request.GET.getlist("group_no") if v]
    if group_no_filters:
        plans = plans.filter(group_system_demand_no__in=group_no_filters)

    plan_no_filters = [v for v in request.GET.getlist("plan_no") if v]
    if plan_no_filters:
        plans = plans.filter(plan_no__in=plan_no_filters)

    # 物资筛选（从明细中查找，多选）
    material_id_filters = [v for v in request.GET.getlist("material_id") if v]
    if material_id_filters:
        plans = plans.filter(items__material_id__in=material_id_filters).distinct()

    # 提交日期筛选
    # 提交时间筛选
    submit_date_filter = request.GET.get("submit_date")
    submit_month_filter = request.GET.get("submit_month")
    if submit_date_filter:
        try:
            from datetime import datetime as dt

            submit_date_obj = dt.strptime(submit_date_filter, "%Y-%m-%d").date()
            plans = plans.filter(submit_date__date=submit_date_obj)
        except ValueError:
            pass  # 忽略无效的日期格式
    elif submit_month_filter:
        try:
            # 格式：YYYY-MM
            year, month = submit_month_filter.split("-")
            plans = plans.filter(submit_date__year=int(year), submit_date__month=int(month))
        except (ValueError, AttributeError):
            pass  # 忽略无效的年月格式

    paginator = Paginator(plans, 50)
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    can_create_flag = can_create(request.user, DemandPlan)
    is_manager = _user_is_manager(request.user)

    # 获取筛选选项（取值范围与可见范围一致）
    if _sees_all_projects(request.user):
        all_plans = visible_queryset(request.user, DemandPlan)
        teams = Team.objects.all().order_by("team_name")
        drawings = DrawingInfo.objects.all().order_by("drawing_no")
    else:
        all_plans = visible_queryset(request.user, DemandPlan).filter(project=project)
        teams = Team.objects.filter(project=project).order_by("team_name")
        drawings = DrawingInfo.objects.filter(project=project).order_by("drawing_no")

    # 获取所有申报人、录入人、责任计划员（去重，取自可见范围）
    submitted_by_list = all_plans.values_list("submitted_by", flat=True).distinct().order_by("submitted_by")
    entered_by_list = User.objects.filter(pk__in=all_plans.values_list("entered_by_id", flat=True).distinct()).order_by(
        "username"
    )
    responsible_planner_list = User.objects.filter(
        pk__in=all_plans.values_list("responsible_planner_id", flat=True).distinct()
    ).order_by("username")

    # 获取所有物资（从明细中）
    materials_in_project = (
        MaterialMaster.objects.filter(demand_plan_items__demand_plan__project=project)
        .select_related("standard_reference")
        .distinct()
        .order_by("material_code")
    )

    # 获取计划编号、集团系统编号、提交日期列表
    plan_no_list = all_plans.values_list("plan_no", flat=True).distinct().order_by("plan_no")
    group_no_list = (
        all_plans.exclude(group_system_demand_no="")
        .values_list("group_system_demand_no", flat=True)
        .distinct()
        .order_by("group_system_demand_no")
    )
    submit_date_list = all_plans.filter(submit_date__isnull=False).dates("submit_date", "day", order="DESC")
    submit_month_list = all_plans.filter(submit_date__isnull=False).dates("submit_date", "month", order="DESC")

    return render(
        request,
        "planning/demand_plan_list.html",
        {
            "plans": page_obj,
            "statuses": DemandPlanStatus.choices,
            "teams": teams,
            "drawings": drawings,
            "submitted_by_list": submitted_by_list,
            "entered_by_list": entered_by_list,
            "materials": materials_in_project,
            "plan_no_list": plan_no_list,
            "group_no_list": group_no_list,
            "submit_date_list": submit_date_list,
            "submit_month_list": submit_month_list,
            "is_manager": is_manager,
            # 当前筛选条件（多选）
            "status_filters": status_filters,
            "team_id_filters": team_id_filters,
            "drawing_id_filters": drawing_id_filters,
            "submitted_by_filters": submitted_by_filters,
            "entered_by_filters": entered_by_filters,
            "responsible_filters": responsible_filters,
            "responsible_planner_list": responsible_planner_list,
            "group_no_filters": group_no_filters,
            "plan_no_filters": plan_no_filters,
            "material_id_filters": material_id_filters,
            "submit_date_filter": submit_date_filter,
            "submit_month_filter": submit_month_filter,
            "can_create": can_create_flag,
        },
    )


def _parse_items_from_post(request) -> tuple[list[dict], list[dict], list[str]]:
    """从 POST 数据解析明细行。

    返回 (items_data, posted_items, errors)。
    - items_data: 通过校验的行数据，用于保存到数据库
    - posted_items: 所有行的数据（包括有错误的），用于模板回显
    - errors: 错误信息列表
    """
    items_data = []
    posted_items = []
    errors = []

    material_ids = request.POST.getlist("material_id")
    qtys = request.POST.getlist("item_qty")
    units = request.POST.getlist("item_unit")
    need_dates = request.POST.getlist("item_need_date")
    is_pressure_pipes = request.POST.getlist("item_is_pressure_pipe")
    grade_ids = request.POST.getlist("item_pressure_pipe_grade_id")
    approval_statuses = request.POST.getlist("item_approval_status")
    submission_nos = request.POST.getlist("item_current_submission_no")
    brand_reqs = request.POST.getlist("item_brand_or_special_requirement")
    remarks = request.POST.getlist("item_remark")
    required_docs = request.POST.getlist("item_required_documents_note")

    for i in range(len(material_ids)):
        mid = material_ids[i].strip() if i < len(material_ids) else ""
        qty_str = qtys[i].strip() if i < len(qtys) else ""
        unit = units[i].strip() if i < len(units) else ""
        need_date = need_dates[i].strip() if i < len(need_dates) else ""
        is_pp = is_pressure_pipes[i].strip() if i < len(is_pressure_pipes) else "false"
        grade_id = grade_ids[i].strip() if i < len(grade_ids) else ""
        approval = approval_statuses[i].strip() if i < len(approval_statuses) else ApprovalStatus.PENDING
        sub_no = submission_nos[i].strip() if i < len(submission_nos) else ""
        brand = brand_reqs[i].strip() if i < len(brand_reqs) else ""
        rmk = remarks[i].strip() if i < len(remarks) else ""
        req_docs = required_docs[i].strip() if i < len(required_docs) else ""

        line_no = i + 1
        row_label = f"第 {line_no} 行"
        is_pp_bool = is_pp.lower() in ("true", "1", "yes", "on")

        material_obj = None
        if mid:
            with contextlib.suppress(MaterialMaster.DoesNotExist, ValueError):
                material_obj = MaterialMaster.objects.select_related("standard_reference").get(pk=mid)

        need_date_obj = None
        if need_date:
            with contextlib.suppress(ValueError):
                need_date_obj = datetime.strptime(need_date, "%Y-%m-%d").date()

        posted_item = {
            "pk": None,
            "line_no": line_no,
            "material_id": mid,
            "material": material_obj,
            "qty": qty_str,
            "unit": unit,
            "need_date": need_date_obj,
            "is_pressure_pipe": is_pp_bool,
            "pressure_pipe_grade_id": int(grade_id) if grade_id else None,
            "approval_status": approval,
            "current_submission_no": sub_no,
            "brand_or_special_requirement": brand,
            "remark": rmk,
            "required_documents_note": req_docs,
        }

        row_has_error = False

        if not mid:
            errors.append(f"{row_label}：必须选择物资")
            row_has_error = True
        else:
            try:
                qty = Decimal(qty_str) if qty_str else Decimal("0")
            except InvalidOperation:
                errors.append(f"{row_label}：数量格式无效")
                row_has_error = True
                posted_items.append(posted_item)
                continue

            if qty <= 0:
                errors.append(f"{row_label}：数量必须大于 0")
                row_has_error = True

            if not need_date:
                errors.append(f"{row_label}：需用日期不能为空")
                row_has_error = True
            elif not need_date_obj:
                errors.append(f"{row_label}：需用日期格式无效")
                row_has_error = True

            if material_obj is None:
                errors.append(f"{row_label}：物资不存在")
                row_has_error = True
            elif not unit:
                unit = material_obj.variety.base_unit
            elif unit != material_obj.variety.base_unit:
                errors.append(f"{row_label}：单位必须为物资登记单位「{material_obj.variety.base_unit}」")
                row_has_error = True

            if is_pp_bool and not grade_id:
                errors.append(f"{row_label}：压力管道为「是」时必须选择等级")
                row_has_error = True

            if not row_has_error:
                items_data.append(
                    {
                        "material_id": mid,
                        "qty": qty,
                        "unit": unit,
                        "need_date": need_date_obj,
                        "is_pressure_pipe": is_pp_bool,
                        "pressure_pipe_grade_id": int(grade_id) if grade_id else None,
                        "approval_status": approval,
                        "current_submission_no": sub_no,
                        "brand_or_special_requirement": brand,
                        "remark": rmk,
                        "required_documents_note": req_docs,
                        "line_no": line_no,
                    }
                )

        posted_items.append(posted_item)

    return items_data, posted_items, errors


def _save_plan_items(plan: DemandPlan, items_data: list[dict]) -> None:
    """在事务中保存明细：先删除旧明细，再创建新明细。"""
    with transaction.atomic():
        plan.items.all().delete()
        for data in items_data:
            DemandPlanItem.objects.create(demand_plan=plan, **data)


@require_http_methods(["GET", "POST"])
@login_required
def demand_plan_new(request):
    if not can_create(request.user, DemandPlan):
        return HttpResponseForbidden("权限不足：只有计划员和信息管理员可以新建需求计划")

    project = get_current_project(request)
    teams = Team.objects.filter(project=project)
    drawings = DrawingInfo.objects.filter(project=project)
    grades = DictPressurePipeGrade.objects.all()
    materials = MaterialMaster.objects.filter(status=MaterialStatus.ACTIVE).select_related("standard_reference")

    if request.method == "POST":
        action = request.POST.get("action", "save_draft")

        team_id = request.POST.get("team_id")
        drawing_id = request.POST.get("drawing_id")
        usage_location = request.POST.get("usage_location", "").strip()
        submitted_by = request.POST.get("submitted_by", "").strip()
        group_no = request.POST.get("group_system_demand_no", "").strip()
        remark = request.POST.get("remark", "").strip()

        form_errors = []
        if not team_id:
            form_errors.append("请选择申报班组")
        if not drawing_id and not usage_location:
            form_errors.append("请选择图号或填写使用部位（无图号时必须填写使用部位）")
        if not submitted_by:
            form_errors.append("请填写申报人")

        items_data, posted_items, item_errors = _parse_items_from_post(request)
        form_errors.extend(item_errors)

        if not items_data and not item_errors:
            form_errors.append("至少需要一条明细")

        responsible = None
        try:
            responsible = resolve_responsible_planner(request.user, request.POST.get("responsible_planner_id"))
        except DjangoValidationError as e:
            form_errors.append(e.messages[0] if hasattr(e, "messages") else str(e))

        if form_errors:
            return render(
                request,
                "planning/demand_plan_edit.html",
                {
                    "plan": None,
                    "items": posted_items,
                    "teams": teams,
                    "drawings": drawings,
                    "grades": grades,
                    "materials": materials,
                    "is_new": True,
                    "is_readonly": False,
                    "form_errors": form_errors,
                    "post_data": request.POST,
                    "can_edit": True,
                    "responsible_choices": _responsible_choices(request.user),
                },
            )

        try:
            group_no = validate_group_system_demand_no(
                group_no,
                DemandPlan(project=project),
            )
        except DemandPlanError as e:
            form_errors.append(str(e))
            return render(
                request,
                "planning/demand_plan_edit.html",
                {
                    "plan": None,
                    "items": posted_items,
                    "teams": teams,
                    "drawings": drawings,
                    "grades": grades,
                    "materials": materials,
                    "is_new": True,
                    "is_readonly": False,
                    "form_errors": form_errors,
                    "post_data": request.POST,
                    "can_edit": True,
                    "responsible_choices": _responsible_choices(request.user),
                },
            )

        plan = None
        try:
            with transaction.atomic():
                plan = DemandPlan.objects.create(
                    project=project,
                    team_id=team_id,
                    drawing_id=drawing_id or None,
                    usage_location=usage_location,
                    submitted_by=submitted_by,
                    entered_by=request.user,
                    responsible_planner=responsible,
                    group_system_demand_no=group_no,
                    remark=remark,
                )
                _save_plan_items(plan, items_data)
                record_operation(plan, request.user, "create")
        except IntegrityError:
            form_errors.append(f"集团系统需求编号 {group_no} 已被其他需求计划使用，请更换")
            return render(
                request,
                "planning/demand_plan_edit.html",
                {
                    "plan": None,
                    "items": posted_items,
                    "teams": teams,
                    "drawings": drawings,
                    "grades": grades,
                    "materials": materials,
                    "is_new": True,
                    "is_readonly": False,
                    "form_errors": form_errors,
                    "post_data": request.POST,
                    "can_edit": True,
                    "responsible_choices": _responsible_choices(request.user),
                },
            )

        if action == "submit":
            try:
                submit_plan(plan, request.user)
                messages.success(request, f"需求计划 {plan.plan_no} 已提交")
                return redirect("planning:demand_plan_detail", pk=plan.pk)
            except DjangoValidationError as e:
                for msg in e.messages if hasattr(e, "messages") else [str(e)]:
                    messages.error(request, msg)
                return redirect("planning:demand_plan_edit", pk=plan.pk)

        messages.success(request, f"需求计划 {plan.plan_no} 已保存为草稿")
        return redirect("planning:demand_plan_edit", pk=plan.pk)

    return render(
        request,
        "planning/demand_plan_edit.html",
        {
            "plan": None,
            "teams": teams,
            "drawings": drawings,
            "grades": grades,
            "materials": materials,
            "is_new": True,
            "is_readonly": False,
            "can_edit": True,
            "responsible_choices": _responsible_choices(request.user),
        },
    )


@require_http_methods(["GET", "POST"])
@login_required
def demand_plan_edit(request, pk):
    plan = get_object_or_404(DemandPlan, pk=pk)
    if not can_edit(request.user, plan):
        return HttpResponseForbidden("权限不足：只能编辑自己负责或自己录入的需求计划")

    if plan.status != DemandPlanStatus.DRAFT:
        return redirect("planning:demand_plan_detail", pk=pk)

    project = get_current_project(request)
    teams = Team.objects.filter(project=project)
    drawings = DrawingInfo.objects.filter(project=project)
    grades = DictPressurePipeGrade.objects.all()
    materials = MaterialMaster.objects.filter(status=MaterialStatus.ACTIVE).select_related("standard_reference")

    if request.method == "POST":
        action = request.POST.get("action", "save_draft")

        team_id = request.POST.get("team_id")
        drawing_id = request.POST.get("drawing_id")
        usage_location = request.POST.get("usage_location", "").strip()
        submitted_by = request.POST.get("submitted_by", "").strip()
        group_no = request.POST.get("group_system_demand_no", "").strip()
        remark = request.POST.get("remark", "").strip()

        form_errors = []
        if not team_id:
            form_errors.append("请选择申报班组")
        if not drawing_id and not usage_location:
            form_errors.append("请选择图号或填写使用部位（无图号时必须填写使用部位）")
        if not submitted_by:
            form_errors.append("请填写申报人")

        items_data, posted_items, item_errors = _parse_items_from_post(request)
        form_errors.extend(item_errors)

        if not items_data and not item_errors:
            form_errors.append("至少需要一条明细")

        try:
            group_no = validate_group_system_demand_no(group_no, plan)
        except DemandPlanError as e:
            form_errors.append(str(e))

        if form_errors:
            return render(
                request,
                "planning/demand_plan_edit.html",
                {
                    "plan": plan,
                    "items": posted_items,
                    "teams": teams,
                    "drawings": drawings,
                    "grades": grades,
                    "materials": materials,
                    "is_new": False,
                    "is_readonly": False,
                    "form_errors": form_errors,
                    "post_data": request.POST,
                    "can_edit": True,
                    "can_delete_draft": True,
                },
            )

        try:
            with transaction.atomic():
                plan.team_id = team_id
                plan.drawing_id = drawing_id or None
                plan.usage_location = usage_location
                plan.submitted_by = submitted_by
                plan.group_system_demand_no = group_no
                plan.remark = remark
                plan.save()
                _save_plan_items(plan, items_data)
                record_operation(plan, request.user, "edit")
        except IntegrityError:
            form_errors.append(f"集团系统需求编号 {group_no} 已被其他需求计划使用，请更换")
            return render(
                request,
                "planning/demand_plan_edit.html",
                {
                    "plan": plan,
                    "items": posted_items,
                    "teams": teams,
                    "drawings": drawings,
                    "grades": grades,
                    "materials": materials,
                    "is_new": False,
                    "is_readonly": False,
                    "form_errors": form_errors,
                    "post_data": request.POST,
                    "can_edit": True,
                    "can_delete_draft": True,
                },
            )

        if action == "submit":
            try:
                submit_plan(plan, request.user)
                messages.success(request, f"需求计划 {plan.plan_no} 已提交")
                return redirect("planning:demand_plan_detail", pk=plan.pk)
            except DjangoValidationError as e:
                for msg in e.messages if hasattr(e, "messages") else [str(e)]:
                    messages.error(request, msg)
                return redirect("planning:demand_plan_edit", pk=plan.pk)

        messages.success(request, f"需求计划 {plan.plan_no} 已保存")
        return redirect("planning:demand_plan_edit", pk=plan.pk)

    items = plan.items.select_related("material", "pressure_pipe_grade").order_by("line_no")

    return render(
        request,
        "planning/demand_plan_edit.html",
        {
            "plan": plan,
            "items": items,
            "teams": teams,
            "drawings": drawings,
            "grades": grades,
            "materials": materials,
            "is_new": False,
            "is_readonly": False,
            "can_edit": True,
            "can_delete_draft": True,
        },
    )


@login_required
def demand_plan_detail(request, pk):
    from apps.planning.models import DemandPlanCancellation

    plan = get_object_or_404(DemandPlan, pk=pk)
    if not can_view(request.user, plan):
        raise Http404("无权查看该需求计划")
    items = plan.items.select_related("material", "pressure_pipe_grade").order_by("line_no")

    cancelled_item_ids = set(
        DemandPlanCancellation.objects.filter(demand_plan=plan, demand_plan_item__isnull=False).values_list(
            "demand_plan_item_id", flat=True
        )
    )

    can_edit_flag = can_edit(request.user, plan)
    is_keeper = _user_is_keeper(request.user)
    is_manager = _user_is_manager(request.user)

    return render(
        request,
        "planning/demand_plan_detail.html",
        {
            "plan": plan,
            "items": items,
            "cancelled_item_ids": cancelled_item_ids,
            "can_edit": can_edit_flag,
            "is_keeper": is_keeper,
            "is_manager": is_manager,
        },
    )


@require_http_methods(["POST"])
@login_required
def demand_plan_update_group_no(request, pk):
    """修改已提交需求计划的集团系统需求编号。"""
    plan = get_object_or_404(DemandPlan, pk=pk)
    if not can_edit(request.user, plan):
        return HttpResponseForbidden("权限不足：只能修改自己负责或自己录入的需求计划")

    if plan.status != DemandPlanStatus.SUBMITTED:
        messages.error(request, "只有已提交的需求计划才能修改集团系统需求编号")
        return redirect("planning:demand_plan_detail", pk=pk)

    group_no = request.POST.get("group_system_demand_no", "").strip()

    try:
        from apps.planning.services.demand_plan import update_group_system_demand_no

        update_group_system_demand_no(plan, group_no, request.user)
        messages.success(request, "集团系统需求编号已更新")
    except DjangoValidationError as e:
        messages.error(request, str(e))
    except DemandPlanError as e:
        messages.error(request, str(e))
    except IntegrityError:
        messages.error(request, f"集团系统需求编号 {group_no} 已被其他需求计划使用，请更换")

    return redirect("planning:demand_plan_detail", pk=pk)


@login_required
def material_search_api(request):
    """物资搜索 API（需求计划录入页、导入预览共用）。

    GET /planning/api/material-search/?q=关键词

    搜索逻辑统一在 apps.core.services.material_search.search_materials：
    匹配编码、名称、别名、规格、材质、压力等级、标准号，
    多关键词（空格分隔）AND，支持全角/半角、Φ/φ/Ø、×/x/* 和 "PN16"/"PN 16" 等价。
    只返回启用状态的物资，最多 50 条；匹配到别名时带 alias_hint。
    """
    from apps.core.services.material_search import material_search_result_dict, search_materials

    matches = search_materials(request.GET.get("q", ""))
    return JsonResponse([material_search_result_dict(match) for match in matches], safe=False)


@require_http_methods(["GET", "POST"])
@login_required
def demand_plan_cancel(request, pk):
    """作废需求计划。"""

    from django.conf import settings

    from apps.attachments.models import AttachmentType
    from apps.attachments.services.attachment import upload_attachment
    from apps.core.services.system_settings import get_setting
    from apps.planning.models import CancellationReasonType
    from apps.planning.services.demand_plan import cancel_plan

    plan = get_object_or_404(DemandPlan, pk=pk)
    if not can_edit(request.user, plan):
        return HttpResponseForbidden("权限不足：只能作废自己负责或自己录入的需求计划")

    if plan.status != DemandPlanStatus.SUBMITTED:
        messages.error(request, "只有已提交的需求计划才能作废")
        return redirect("planning:demand_plan_detail", pk=pk)

    require_evidence = get_setting("require_evidence_for_cancellation")
    max_file_size = getattr(settings, "ATTACHMENT_MAX_SIZE", 20 * 1024 * 1024)

    if request.method == "POST":
        reason_type = request.POST.get("reason_type", "")
        reason_desc = request.POST.get("reason_desc", "").strip()
        cancel_type = request.POST.get("cancel_type", "entire")
        item_ids = request.POST.getlist("item_ids")
        evidence_files = request.FILES.getlist("evidence_files")

        # 校验依据附件
        if require_evidence and not evidence_files:
            messages.error(request, "请上传作废依据附件")
        elif evidence_files:
            # 验证所有文件
            errors = []
            for f in evidence_files:
                if f.size > max_file_size:
                    errors.append(f"{f.name}: 文件大小超过限制")

            if errors:
                for err in errors:
                    messages.error(request, err)
            else:
                try:
                    # 生成 group_id
                    group_id = uuid.uuid4()

                    # 先上传所有附件（事务内）
                    with transaction.atomic():
                        # 上传附件
                        for f in evidence_files:
                            upload_attachment(
                                obj=plan,
                                user=request.user,
                                file_content=f.read(),
                                filename=f.name,
                                attachment_type=AttachmentType.CHANGE_EVIDENCE,
                                remark="作废依据",
                                project=plan.project,
                                group_id=group_id,
                            )

                        # 创建作废记录
                        if cancel_type == "partial" and item_ids:
                            item_ids = [int(id) for id in item_ids]
                            cancel_plan(plan, request.user, reason_type, reason_desc, item_ids, group_id)
                            messages.success(request, "已作废选中的明细")
                        else:
                            cancel_plan(plan, request.user, reason_type, reason_desc, group_id=group_id)
                            messages.success(request, "已作废整个需求计划")

                        return redirect("planning:demand_plan_detail", pk=pk)
                except DjangoValidationError as e:
                    for msg in e.messages if hasattr(e, "messages") else [str(e)]:
                        messages.error(request, msg)
                except Exception as e:
                    messages.error(request, f"作废失败：{str(e)}")
        else:
            # 没有附件且不要求附件
            try:
                if cancel_type == "partial" and item_ids:
                    item_ids = [int(id) for id in item_ids]
                    cancel_plan(plan, request.user, reason_type, reason_desc, item_ids)
                    messages.success(request, "已作废选中的明细")
                else:
                    cancel_plan(plan, request.user, reason_type, reason_desc)
                    messages.success(request, "已作废整个需求计划")
                return redirect("planning:demand_plan_detail", pk=pk)
            except DjangoValidationError as e:
                for msg in e.messages if hasattr(e, "messages") else [str(e)]:
                    messages.error(request, msg)

    items = plan.items.select_related("material").order_by("line_no")

    return render(
        request,
        "planning/demand_plan_cancel.html",
        {
            "plan": plan,
            "items": items,
            "reason_types": [
                (CancellationReasonType.PLAN_ERROR, "计划错误"),
                (CancellationReasonType.DESIGN_CHANGE, "设计变更"),
                (CancellationReasonType.OTHER, "其他"),
            ],
            "require_evidence": require_evidence,
            "max_file_size": max_file_size,
        },
    )


@login_required
def demand_plan_resubmit(request, pk):
    """重报需求计划：创建新草稿。"""
    plan = get_object_or_404(DemandPlan, pk=pk)
    if not can_edit(request.user, plan):
        return HttpResponseForbidden("权限不足：只能重报自己负责或自己录入的需求计划")

    if plan.status != DemandPlanStatus.SUBMITTED:
        messages.error(request, "只有已提交的需求计划才能重报")
        return redirect("planning:demand_plan_detail", pk=pk)

    from apps.planning.services.demand_plan import create_resubmission_draft

    new_plan = create_resubmission_draft(plan, request.user)
    record_operation(plan, request.user, "resubmit")
    record_operation(new_plan, request.user, "create")
    messages.success(request, f"已创建重报草稿 {new_plan.plan_no}，请编辑后提交")
    return redirect("planning:demand_plan_edit", pk=new_plan.pk)


@require_http_methods(["GET", "POST"])
@login_required
def demand_plan_delete(request, pk):
    """删除需求计划草稿（带原因确认页）。"""
    plan = get_object_or_404(DemandPlan, pk=pk)
    if not can_edit(request.user, plan):
        return HttpResponseForbidden("权限不足：只能删除自己负责或自己录入的草稿")

    if plan.status != DemandPlanStatus.DRAFT:
        messages.error(request, "只有草稿状态的需求计划才能删除")
        return redirect("planning:demand_plan_detail", pk=pk)

    if request.method == "POST":
        reason = request.POST.get("reason", "").strip()
        from apps.core.services.deletion import delete_with_reason

        try:
            delete_with_reason(plan, request.user, reason)
        except (ValueError, PermissionError) as e:
            messages.error(request, str(e))
            return render(
                request,
                "planning/demand_plan_delete.html",
                {"plan": plan, "error": str(e)},
            )

        messages.success(request, f"需求计划 {plan.plan_no} 已删除")
        return redirect("planning:demand_plan_list")

    return render(request, "planning/demand_plan_delete.html", {"plan": plan})


# ===== T4: 需求计划 Excel 导入 =====


def _check_import_perm(user) -> bool:
    """检查用户是否有导入权限（能新建需求计划的人：计划员、信息管理员、超管）。"""
    return can_create(user, DemandPlan)


@login_required
@require_http_methods(["GET", "POST"])
def import_upload(request):
    """上传导入文件。"""
    if not _check_import_perm(request.user):
        return HttpResponseForbidden("无导入权限")

    from apps.core.utils.project import get_current_project

    project = get_current_project(request)
    if not project:
        messages.error(request, "请先选择项目")
        return redirect("planning:demand_plan_list")

    if request.method == "POST":
        team_id = request.POST.get("team_id")
        applicant = request.POST.get("applicant", "").strip()
        file = request.FILES.get("file")

        if not team_id:
            messages.error(request, "请选择班组")
            return _render_upload(request, project)
        if not applicant:
            messages.error(request, "请填写申报人")
            return _render_upload(request, project)
        if not file:
            messages.error(request, "请选择文件")
            return _render_upload(request, project)

        from apps.core.models import Team

        team = Team.objects.filter(pk=team_id, project=project).first()
        if not team:
            messages.error(request, "班组不存在或不属于当前项目")
            return _render_upload(request, project)

        try:
            responsible = resolve_responsible_planner(request.user, request.POST.get("responsible_planner_id"))
        except DjangoValidationError as e:
            messages.error(request, e.messages[0] if hasattr(e, "messages") else str(e))
            return _render_upload(request, project)

        try:
            file_content = file.read()
            from apps.planning.services.import_demand_plan import (
                parse_import_excel,
                save_staging,
            )

            parse_result = parse_import_excel(file_content, file.name, project)

            if not parse_result["drawing_check"]["ok"]:
                return render(
                    request,
                    "planning/demand_plan_import_rejected.html",
                    {
                        "drawing_check": parse_result["drawing_check"],
                        "filename": file.name,
                    },
                )

            staging_id = save_staging(
                parse_result,
                file_content,
                request.user,
                project,
                team.pk,
                applicant,
                responsible_planner_id=responsible.pk,
            )
            return redirect("planning:import_preview", staging_id=staging_id)

        except DjangoValidationError as e:
            messages.error(request, str(e))
            return _render_upload(request, project)

    return _render_upload(request, project)


def _render_upload(request, project):
    from apps.core.models import Team

    return render(
        request,
        "planning/demand_plan_import_upload.html",
        {
            "teams": Team.objects.filter(project=project, is_active=True),
            "responsible_choices": _responsible_choices(request.user),
        },
    )


@login_required
@require_http_methods(["GET"])
def import_download_template(request):
    """下载导入模板。"""
    from apps.planning.services.import_demand_plan import generate_import_template

    content = generate_import_template()
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = "attachment; filename=demand_plan_import_template.xlsx"
    return response


@login_required
@require_http_methods(["GET"])
def import_preview(request, staging_id):
    """预览导入数据。"""
    if not _check_import_perm(request.user):
        return HttpResponseForbidden("无导入权限")

    from apps.core.utils.project import get_current_project

    project = get_current_project(request)
    if not project:
        messages.error(request, "请先选择项目")
        return redirect("planning:demand_plan_list")

    from apps.planning.services.import_demand_plan import check_duplicate_file, load_staging

    data = load_staging(staging_id, request.user, project)
    if data is None:
        messages.error(request, "导入数据已过期或不存在，请重新上传")
        return redirect("planning:import_upload")

    parse_result = data["parse_result"]
    dup = check_duplicate_file(data["file_sha256"], project)

    saved_selections = {int(k): v for k, v in data.get("user_selections", {}).items()}
    saved_exclusions = set(data.get("user_exclusions", []))

    # For unmatched rows with saved selections, look up the material details
    saved_materials = {}
    unmatched_pks = []
    for row in parse_result["rows"]:
        if row.get("match_status") == "needs_selection":
            pass  # candidates already in row
        if row.get("match_status") in ("unmatched", "needs_selection"):
            sel_pk = saved_selections.get(row["excel_row"])
            if sel_pk:
                unmatched_pks.append(sel_pk)
    if unmatched_pks:
        for m in MaterialMaster.objects.filter(pk__in=unmatched_pks).select_related(
            "variety", "material_texture", "standard_reference", "pressure_grade"
        ):
            saved_materials[m.pk] = {
                "pk": m.pk,
                "material_code": m.material_code,
                "name": m.variety.name,
                "spec_model": m.variety.spec_model,
                "material_texture": m.material_texture.texture_name if m.material_texture else "",
                "pressure": str(m.pressure_grade) if m.pressure_grade else "",
                "standard_no": m.standard_reference.standard_no if m.standard_reference else "",
            }

    candidates_map = {}
    for row in parse_result["rows"]:
        if row.get("match_status") == "needs_selection":
            candidates_map[row["excel_row"]] = row.get("candidates", [])
        sel_pk = saved_selections.get(row["excel_row"])
        row["saved_selection"] = sel_pk
        row["saved_excluded"] = row["excel_row"] in saved_exclusions
        if sel_pk and sel_pk in saved_materials:
            row["saved_material_detail"] = saved_materials[sel_pk]

    from apps.core.models import DictPressurePipeGrade

    grades = list(DictPressurePipeGrade.objects.filter(is_active=True).order_by("grade_code"))

    return render(
        request,
        "planning/demand_plan_import_preview.html",
        {
            "staging_id": staging_id,
            "filename": data.get("parse_result", {}).get("filename", ""),
            "team_id": data.get("team_id"),
            "applicant": data.get("applicant"),
            "rows": parse_result["rows"],
            "drawing_check": parse_result["drawing_check"],
            "total_rows": parse_result["total_rows"],
            "duplicate": dup,
            "candidates_map": candidates_map,
            "grades": grades,
        },
    )


@login_required
@require_http_methods(["POST"])
def import_confirm(request, staging_id):
    """确认导入。"""
    if not _check_import_perm(request.user):
        return HttpResponseForbidden("无导入权限")

    from apps.core.utils.project import get_current_project

    project = get_current_project(request)
    if not project:
        return JsonResponse({"error": "请先选择项目"}, status=400)

    from apps.planning.services.import_demand_plan import (
        check_duplicate_file,
        confirm_import,
        load_staging,
        save_user_choices,
    )

    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.headers.get(
        "Accept", ""
    ).startswith("application/json")

    staging_data = load_staging(staging_id, request.user, project)
    if staging_data is not None:
        file_sha256 = staging_data["file_sha256"]
        dup = check_duplicate_file(file_sha256, project)
        if dup and request.POST.get("confirm_duplicate") != "1":
            error_msg = "此文件已导入过，请勾选'确认重复导入'"
            if is_ajax:
                return JsonResponse({"ok": False, "error": error_msg}, status=400)
            messages.error(request, error_msg)
            return redirect("planning:import_preview", staging_id=staging_id)

    exclusions = []
    for key in request.POST:
        if key.startswith("exclude_"):
            with contextlib.suppress(ValueError, IndexError):
                exclusions.append(int(key.split("_")[1]))

    selections = {}
    for key in request.POST:
        if key.startswith("select_"):
            with contextlib.suppress(ValueError, IndexError):
                row_num = int(key.split("_")[1])
                with contextlib.suppress(ValueError):
                    mat_pk = int(request.POST[key])
                    selections[row_num] = mat_pk

    qty_confirmed = {}
    for key in request.POST:
        if key.startswith("qty_"):
            with contextlib.suppress(ValueError, IndexError):
                row_num = int(key.split("_")[1])
                qty_val = request.POST[key].strip()
                if qty_val:
                    qty_confirmed[row_num] = qty_val

    date_confirmed = {}
    for key in request.POST:
        if key.startswith("date_"):
            with contextlib.suppress(ValueError, IndexError):
                row_num = int(key.split("_", 1)[1])
                date_val = request.POST[key].strip()
                if date_val:
                    date_confirmed[row_num] = date_val

    pp_confirmed = {}
    for key in request.POST:
        if key.startswith("pp_"):
            with contextlib.suppress(ValueError, IndexError):
                row_num = int(key.split("_")[1])
                pp_val = request.POST[key].strip()
                if pp_val:
                    pp_confirmed[row_num] = pp_val

    grade_confirmed = {}
    for key in request.POST:
        if key.startswith("grade_"):
            with contextlib.suppress(ValueError, IndexError):
                row_num = int(key.split("_")[1])
                grade_val = request.POST[key].strip()
                if grade_val:
                    grade_confirmed[row_num] = grade_val

    generations = []
    for key in request.POST:
        if key.startswith("gen_"):
            with contextlib.suppress(ValueError, IndexError):
                row_num = int(key.rsplit("_", 1)[-1])
                generations.append(row_num)

    try:
        result = confirm_import(
            staging_id,
            request.user,
            project,
            exclusions,
            selections,
            qty_confirmed,
            date_confirmed,
            pp_confirmed,
            grade_confirmed,
            generations,
        )
        plan = result["plan"]
        if is_ajax:
            return JsonResponse({"ok": True, "redirect": reverse("planning:import_result", args=[plan.pk])})
        return redirect("planning:import_result", plan_id=plan.pk)
    except DjangoValidationError as e:
        save_user_choices(staging_id, request.user, selections, exclusions)
        if is_ajax:
            return JsonResponse({"ok": False, "error": str(e)}, status=400)
        messages.error(request, str(e))
        return redirect("planning:import_preview", staging_id=staging_id)
    except Exception:
        import logging
        import uuid as _uuid

        error_id = _uuid.uuid4().hex[:8]
        logging.getLogger(__name__).exception("导入确认异常 [%s]", error_id)
        if is_ajax:
            return JsonResponse(
                {"ok": False, "error": f"服务器内部错误，请联系管理员（错误编号 {error_id}）"},
                status=500,
            )
        messages.error(request, f"服务器内部错误，请联系管理员（错误编号 {error_id}）")
        return redirect("planning:import_preview", staging_id=staging_id)


@login_required
@require_http_methods(["GET"])
def import_result(request, plan_id):
    """显示导入结果。"""
    if not _check_import_perm(request.user):
        return HttpResponseForbidden("无导入权限")

    from apps.planning.models import DemandPlan

    plan = get_object_or_404(DemandPlan, pk=plan_id)
    if not can_view(request.user, plan):
        raise Http404("无权查看该需求计划")

    batch = getattr(plan, "import_batch", None)
    excluded_rows = []
    if batch:
        report = batch.report or {}
        excluded_rows = report.get("excluded", [])

    return render(
        request,
        "planning/demand_plan_import_result.html",
        {
            "plan": plan,
            "batch": batch,
            "excluded_rows": excluded_rows,
        },
    )


@login_required
@require_http_methods(["GET"])
def import_download_excluded(request, batch_id):
    """下载未导入的行。"""
    if not _check_import_perm(request.user):
        return HttpResponseForbidden("无导入权限")

    from apps.planning.models import DemandPlanImportBatch

    batch = get_object_or_404(DemandPlanImportBatch, pk=batch_id)
    report = batch.report or {}
    excluded = report.get("excluded", [])

    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "未导入的行"
    ws.append(["原始行号", "原因"])
    for row in excluded:
        ws.append([row.get("excel_row", ""), row.get("reason", "")])

    import io

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    response = HttpResponse(
        buf.read(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="excluded_rows_{batch.pk}.xlsx"'
    return response


@login_required
@require_http_methods(["GET"])
def import_unit_hint(request):
    if not _check_import_perm(request.user):
        return HttpResponseForbidden("无导入权限")

    material_id = request.GET.get("material_id")
    excel_unit = request.GET.get("excel_unit", "")
    excel_qty = request.GET.get("excel_qty", "")

    if not material_id:
        return JsonResponse({"error": "缺少 material_id"}, status=400)

    from apps.core.models import MaterialMaster, MaterialStatus

    material = MaterialMaster.objects.filter(pk=material_id, status=MaterialStatus.ACTIVE).first()
    if not material:
        return JsonResponse({"error": "物资不存在"}, status=404)

    from apps.core.services.units import judge_import_row_unit

    qty = None
    if excel_qty:
        try:
            qty = Decimal(excel_qty)
        except (InvalidOperation, ValueError):
            return JsonResponse({"error": "数量不是有效数字"}, status=400)

    if qty is None or qty <= 0:
        return JsonResponse(
            {
                "registered_unit": material.variety.base_unit,
                "needs_qty_confirm": False,
                "suggested_qty": None,
                "hint": "",
                "remark_trace": "",
            }
        )

    result = judge_import_row_unit(qty, excel_unit, material)

    from apps.core.services.units import normalize_unit as _norm_unit

    norm_excel = _norm_unit(excel_unit)
    norm_registered = _norm_unit(material.variety.base_unit)
    remark_trace = ""
    if norm_excel and norm_excel != norm_registered:
        qty_display = str(qty)
        remark_trace = f"表格原值：{qty_display} {excel_unit}"

    return JsonResponse(
        {
            "registered_unit": material.variety.base_unit,
            "needs_qty_confirm": result["needs_qty_confirm"],
            "suggested_qty": str(result["suggested_qty"]) if result["suggested_qty"] else None,
            "hint": result["hint"],
            "remark_trace": remark_trace,
        }
    )


@login_required
def demand_filter_options_api(request):
    """需求计划列表 - 列筛选联动值列表 API。

    GET /planning/api/demand-filter-options/?column=team_id&status=submitted&...
    返回指定列的去重值列表，排除该列自身的筛选条件。
    """

    column = request.GET.get("column")
    valid_columns = {
        "plan_no",
        "team_id",
        "drawing_id",
        "submitted_by",
        "entered_by",
        "responsible_id",
        "status",
        "group_no",
        "material_id",
    }
    if not column or column not in valid_columns:
        return JsonResponse({"error": "invalid column"}, status=400)

    project = get_current_project(request)
    if not project and not _sees_all_projects(request.user):
        return JsonResponse({"values": []})

    if _sees_all_projects(request.user):
        base_qs = visible_queryset(request.user, DemandPlan)
    else:
        base_qs = visible_queryset(request.user, DemandPlan).filter(project=project)

    status_filters = [v for v in request.GET.getlist("status") if v]
    team_id_filters = [v for v in request.GET.getlist("team_id") if v]
    drawing_id_filters = [v for v in request.GET.getlist("drawing_id") if v]
    submitted_by_filters = [v for v in request.GET.getlist("submitted_by") if v]
    entered_by_filters = [v for v in request.GET.getlist("entered_by") if v]
    responsible_filters = [v for v in request.GET.getlist("responsible_id") if v]
    group_no_filters = [v for v in request.GET.getlist("group_no") if v]
    plan_no_filters = [v for v in request.GET.getlist("plan_no") if v]
    material_id_filters = [v for v in request.GET.getlist("material_id") if v]

    qs = base_qs
    if status_filters and column != "status":
        qs = qs.filter(status__in=status_filters)
    if team_id_filters and column != "team_id":
        qs = qs.filter(team_id__in=team_id_filters)
    if drawing_id_filters and column != "drawing_id":
        qs = qs.filter(drawing_id__in=drawing_id_filters)
    if submitted_by_filters and column != "submitted_by":
        qs = qs.filter(submitted_by__in=submitted_by_filters)
    if entered_by_filters and column != "entered_by":
        qs = qs.filter(entered_by_id__in=entered_by_filters)
    if responsible_filters and column != "responsible_id":
        qs = qs.filter(responsible_planner_id__in=responsible_filters)
    if group_no_filters and column != "group_no":
        qs = qs.filter(group_system_demand_no__in=group_no_filters)
    if plan_no_filters and column != "plan_no":
        qs = qs.filter(plan_no__in=plan_no_filters)
    if material_id_filters and column != "material_id":
        qs = qs.filter(items__material_id__in=material_id_filters).distinct()

    values = _extract_demand_filter_values(qs, column, project)
    return JsonResponse({"values": values})


def _extract_demand_filter_values(qs, column, project):
    from django.contrib.auth.models import User

    if column == "plan_no":
        return [{"value": v, "label": v} for v in qs.values_list("plan_no", flat=True).distinct().order_by("plan_no")]

    if column == "team_id":
        from apps.core.models import Team

        team_ids = qs.values_list("team_id", flat=True).distinct()
        teams = Team.objects.filter(id__in=team_ids).order_by("team_name")
        return [{"value": str(t.id), "label": t.team_name} for t in teams]

    if column == "drawing_id":
        drawing_ids = qs.values_list("drawing_id", flat=True).distinct()
        drawings = DrawingInfo.objects.filter(id__in=drawing_ids).order_by("drawing_no")
        return [{"value": str(d.id), "label": f"{d.drawing_no} - {d.purpose}"} for d in drawings]

    if column == "submitted_by":
        names = qs.values_list("submitted_by", flat=True).distinct().order_by("submitted_by")
        return [{"value": n, "label": n} for n in names if n]

    if column == "entered_by":
        user_ids = qs.values_list("entered_by_id", flat=True).distinct()
        users = User.objects.filter(id__in=user_ids).order_by("username")
        return [{"value": str(u.id), "label": u.username} for u in users]

    if column == "responsible_id":
        user_ids = qs.values_list("responsible_planner_id", flat=True).distinct()
        users = User.objects.filter(id__in=user_ids).order_by("username")
        return [{"value": str(u.id), "label": u.username} for u in users]

    if column == "status":
        present_statuses = set(qs.values_list("status", flat=True).distinct())
        return [{"value": v, "label": label} for v, label in DemandPlanStatus.choices if v in present_statuses]

    if column == "group_no":
        nos = (
            qs.exclude(group_system_demand_no="")
            .values_list("group_system_demand_no", flat=True)
            .distinct()
            .order_by("group_system_demand_no")
        )
        return [{"value": n, "label": n} for n in nos]

    if column == "material_id":
        from apps.core.utils import format_material_display

        mat_ids = (
            MaterialMaster.objects.filter(demand_plan_items__demand_plan__in=qs).values_list("id", flat=True).distinct()
        )
        materials = (
            MaterialMaster.objects.filter(id__in=mat_ids)
            .select_related("standard_reference", "variety", "material_texture", "pressure_grade")
            .order_by("material_code")
        )
        result = []
        for m in materials:
            result.append({"value": str(m.id), "label": format_material_display(m)})
        return result

    return []
