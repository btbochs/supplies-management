"""T5a: 采购计划视图。"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render

from apps.core.services.roles import KEEPER
from apps.core.utils.project import get_current_project
from apps.procurement.models import (
    ProcurementPlan,
    ProcurementPlanItemDemandLink,
    ProcurementPlanStatus,
)


def _user_can_edit(user) -> bool:
    from apps.core.services.roles import INFO_ADMIN, PLANNER

    return user.groups.filter(name__in=[PLANNER, INFO_ADMIN]).exists() or user.is_superuser


def _user_can_view(user) -> bool:
    from apps.core.services.roles import INFO_ADMIN, KEEPER, PLANNER

    return user.groups.filter(name__in=[PLANNER, INFO_ADMIN, KEEPER]).exists() or user.is_superuser


def _is_keeper(user) -> bool:
    return user.groups.filter(name=KEEPER).exists()


def _parse_date(value: str):
    """解析日期字符串，返回 date 对象或 None。"""
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _filter_pending_items(pending_items: list[dict], request: HttpRequest) -> list[dict]:
    """按 GET 参数筛选待汇总需求列表。"""
    team_filter = request.GET.get("team", "").strip()
    if team_filter:
        pending_items = [item for item in pending_items if item["team"].team_name == team_filter]

    discipline_filter = request.GET.get("discipline", "").strip()
    if discipline_filter:
        pending_items = [item for item in pending_items if item["discipline"] == discipline_filter]

    drawing_filter = request.GET.get("drawing", "").strip()
    if drawing_filter:
        pending_items = [
            item
            for item in pending_items
            if item["drawing"] and item["drawing"].drawing_no and drawing_filter in item["drawing"].drawing_no
        ]

    material_filter = request.GET.get("material", "").strip()
    if material_filter:
        pending_items = [
            item
            for item in pending_items
            if material_filter in item["demand_item"].material.name
            or material_filter in item["demand_item"].material.spec_model
            or material_filter in item["demand_item"].material.material_code
        ]

    plan_no_filters = [v.strip() for v in request.GET.getlist("demand_plan_no") if v.strip()]
    if plan_no_filters:
        pending_items = [item for item in pending_items if item["plan"].plan_no in plan_no_filters]

    date_from = _parse_date(request.GET.get("date_from", "").strip())
    if date_from:
        pending_items = [item for item in pending_items if item["demand_item"].need_date >= date_from]

    date_to = _parse_date(request.GET.get("date_to", "").strip())
    if date_to:
        pending_items = [item for item in pending_items if item["demand_item"].need_date <= date_to]

    return pending_items


def _get_select_demands_context(
    pending_items: list[dict],
    is_add_mode: bool,
    plan,
    request: HttpRequest,
    project,
    error: str = "",
) -> dict:
    """构建选择需求页/追加来源页的上下文。"""
    from apps.core.models import Team, TeamDiscipline
    from apps.procurement.services.procurement_plan import get_pending_plan_nos

    teams = Team.objects.filter(project=project, is_active=True).order_by("team_name")
    disciplines = TeamDiscipline.choices
    plan_no_options = get_pending_plan_nos(project)
    plan_no_selected = [v.strip() for v in request.GET.getlist("demand_plan_no") if v.strip()]
    return {
        "pending_items": pending_items,
        "is_add_mode": is_add_mode,
        "plan": plan,
        "teams": teams,
        "disciplines": disciplines,
        "team_filter": request.GET.get("team", "").strip(),
        "discipline_filter": request.GET.get("discipline", "").strip(),
        "drawing_filter": request.GET.get("drawing", "").strip(),
        "material_filter": request.GET.get("material", "").strip(),
        "demand_plan_no_options": plan_no_options,
        "demand_plan_no_selected": plan_no_selected,
        "date_from_filter": request.GET.get("date_from", "").strip(),
        "date_to_filter": request.GET.get("date_to", "").strip(),
        "error": error,
    }


def _build_items_with_allocations(plan, include_max: bool = False) -> list[dict]:
    """构建编辑页/详情页的明细+来源数据结构。"""
    from apps.procurement.services.procurement_plan import get_allocated_qty_for_demand_item

    plan_items = plan.items.select_related("material", "material__standard_reference").order_by("line_no")
    result = []
    for item in plan_items:
        allocations = ProcurementPlanItemDemandLink.objects.filter(procurement_plan_item=item).select_related(
            "demand_plan_item",
            "demand_plan_item__demand_plan",
            "demand_plan_item__demand_plan__team",
            "demand_plan_item__demand_plan__drawing",
        )
        entry = {"item": item, "allocations": allocations}
        if include_max:
            alloc_max_list = []
            for link in allocations:
                demand_item = link.demand_plan_item
                allocated = get_allocated_qty_for_demand_item(demand_item, exclude_plan=plan)
                alloc_max_list.append(demand_item.qty - allocated)
            entry["alloc_max_list"] = alloc_max_list
            entry["allocations_with_max"] = list(zip(allocations, alloc_max_list, strict=True))
        result.append(entry)
    return result


def _parse_edit_items_json(plan, request: HttpRequest) -> tuple[list[dict], str]:
    """解析编辑页 JSON 格式的 POST 数据。"""
    items_data_json = request.POST.get("items_data")
    if not items_data_json:
        return [], ""
    items_data = json.loads(items_data_json)
    remark = request.POST.get("remark", "")
    if remark:
        plan.remark = remark
        plan.save(update_fields=["remark"])
    return items_data, remark


def _parse_edit_items_form(plan, request: HttpRequest) -> list[dict]:
    """解析编辑页表单格式的 POST 数据。"""
    from apps.procurement.models import ProcurementPlanItem

    items_data = []
    item_ids = request.POST.getlist("item_id")
    for item_id in item_ids:
        if not item_id:
            continue
        plan_item = ProcurementPlanItem.objects.get(id=item_id, procurement_plan=plan)
        allocations = _parse_form_allocations(plan_item, item_id, request)
        items_data.append(
            {
                "material_id": plan_item.material_id,
                "discipline": plan_item.discipline,
                "unit": plan_item.unit,
                "remark": request.POST.get(f"item_remark_{item_id}", ""),
                "allocations": allocations,
            }
        )
    return items_data


def _parse_form_allocations(plan_item, item_id: str, request: HttpRequest) -> list[dict]:
    """解析单条明细的表单来源数据。"""
    allocations = []
    alloc_demand_item_ids = request.POST.getlist(f"alloc_demand_item_{item_id}")
    alloc_quantities = request.POST.getlist(f"alloc_qty_{item_id}")
    alloc_removes = request.POST.getlist(f"alloc_remove_{item_id}")

    for idx, demand_item_id in enumerate(alloc_demand_item_ids):
        if idx >= len(alloc_quantities):
            break
        qty_str = alloc_quantities[idx]
        remove = str(idx) in alloc_removes
        if remove or not qty_str:
            continue
        try:
            qty = Decimal(qty_str)
            if qty > 0:
                allocations.append({"demand_plan_item_id": int(demand_item_id), "allocated_qty": qty})
        except (ValueError, TypeError, InvalidOperation):
            pass
    return allocations


@login_required
def procurement_plan_list(request: HttpRequest) -> HttpResponse:
    """采购计划列表页。"""
    from django.contrib.auth.models import User

    if not _user_can_view(request.user):
        return HttpResponseForbidden("无权访问采购计划")

    project = get_current_project(request)
    if not project:
        return render(
            request,
            "procurement/plan_list.html",
            {"plans": [], "page_obj": None, "statuses": ProcurementPlanStatus.choices},
        )

    plans = _filter_plan_list_qs(project, request)

    paginator = Paginator(plans, 50)
    page_obj = paginator.get_page(request.GET.get("page"))

    creators = User.objects.filter(created_procurement_plans__project=project).distinct().order_by("username")

    context = {
        "plans": page_obj,
        "page_obj": page_obj,
        "statuses": ProcurementPlanStatus.choices,
        "status_filter": request.GET.get("status", "").strip(),
        "plan_no_filter": request.GET.get("plan_no", "").strip(),
        "group_system_no_filter": request.GET.get("group_system_no", "").strip(),
        "created_by_filter": request.GET.get("created_by", "").strip(),
        "date_from_filter": request.GET.get("date_from", "").strip(),
        "date_to_filter": request.GET.get("date_to", "").strip(),
        "creators": creators,
        "can_edit": _user_can_edit(request.user),
        "is_keeper": _is_keeper(request.user),
    }
    return render(request, "procurement/plan_list.html", context)


def _filter_plan_list_qs(project, request: HttpRequest):
    """构建列表页查询集并按筛选条件过滤。"""
    plans = ProcurementPlan.objects.filter(project=project).select_related("created_by").order_by("-plan_no")

    if _is_keeper(request.user):
        plans = plans.exclude(status=ProcurementPlanStatus.DRAFT)

    plan_no = request.GET.get("plan_no", "").strip()
    if plan_no:
        plans = plans.filter(plan_no__icontains=plan_no)

    group_system_no = request.GET.get("group_system_no", "").strip()
    if group_system_no:
        plans = plans.filter(group_system_no__icontains=group_system_no)

    status_filter = request.GET.get("status", "").strip()
    if status_filter:
        plans = plans.filter(status=status_filter)

    created_by_filter = request.GET.get("created_by", "").strip()
    if created_by_filter:
        plans = plans.filter(created_by_id=created_by_filter)

    date_from = _parse_date(request.GET.get("date_from", "").strip())
    if date_from:
        plans = plans.filter(create_date__gte=date_from)

    date_to = _parse_date(request.GET.get("date_to", "").strip())
    if date_to:
        plans = plans.filter(create_date__lte=date_to)

    return plans


@login_required
def procurement_plan_detail(request: HttpRequest, pk: int) -> HttpResponse:
    """采购计划详情页（只读）。"""
    if not _user_can_view(request.user):
        return HttpResponseForbidden("无权查看采购计划")

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    keeper = _is_keeper(request.user)
    if keeper and plan.status == ProcurementPlanStatus.DRAFT:
        raise Http404("草稿状态的采购计划不可查看")

    items_with_allocations = _build_items_with_allocations(plan)

    context = {
        "plan": plan,
        "items_with_allocations": items_with_allocations,
        "can_edit": _user_can_edit(request.user),
        "is_keeper": keeper,
    }
    return render(request, "procurement/plan_detail.html", context)


@login_required
def procurement_plan_new(request: HttpRequest) -> HttpResponse:
    """新建采购计划（选择需求页）。"""
    from apps.procurement.services.procurement_plan import get_pending_demand_items

    if not _user_can_edit(request.user):
        return HttpResponseForbidden("无权访问采购计划")

    project = get_current_project(request)
    if not project:
        return render(
            request, "procurement/plan_select_demands.html", {"pending_items": [], "is_add_mode": False, "plan": None}
        )

    pending_items = get_pending_demand_items(project)
    pending_items = _filter_pending_items(pending_items, request)

    if request.method == "POST":
        return _handle_new_post(request, project, pending_items)

    return render(
        request,
        "procurement/plan_select_demands.html",
        _get_select_demands_context(pending_items, False, None, request, project),
    )


def _handle_new_post(request: HttpRequest, project, pending_items):
    """处理选择需求页的 POST 请求（保存临时数据，不创建计划）。"""
    from apps.procurement.services.procurement_plan import save_procurement_staging

    selected_ids = request.POST.getlist("selected_items") or request.POST.getlist("demand_item_ids")
    if not selected_ids:
        return render(
            request,
            "procurement/plan_select_demands.html",
            _get_select_demands_context(pending_items, False, None, request, project, error="请至少选择一条需求明细"),
        )

    try:
        demand_item_ids = [int(did) for did in selected_ids]
        staging_id = save_procurement_staging(
            user=request.user,
            project=project,
            demand_item_ids=demand_item_ids,
        )
        return redirect("procurement:plan_new_draft", staging_id=staging_id)
    except (ValueError, TypeError) as e:
        return render(
            request,
            "procurement/plan_select_demands.html",
            _get_select_demands_context(
                pending_items, False, None, request, project, error=f"选择的需求明细格式错误：{e}"
            ),
        )


@login_required
def procurement_plan_edit(request: HttpRequest, pk: int) -> HttpResponse:
    """编辑采购计划。"""

    if not _user_can_edit(request.user):
        return HttpResponseForbidden("无权访问采购计划")

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    if not plan.is_draft:
        return redirect("procurement:plan_detail", pk=pk)

    if request.method == "POST":
        return _handle_edit_post(request, plan)

    items_with_allocations = _build_items_with_allocations(plan, include_max=True)
    return render(
        request,
        "procurement/plan_edit.html",
        {"plan": plan, "items_with_allocations": items_with_allocations},
    )


def _handle_edit_post(request: HttpRequest, plan):
    """处理编辑页的 POST 请求。"""
    from django.db import IntegrityError

    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        save_plan_allocations,
        update_group_system_no,
    )

    group_system_no_raw = request.POST.get("group_system_no")

    try:
        items_data_json = request.POST.get("items_data")
        has_items_data = items_data_json is not None or request.POST.getlist("item_id")

        if has_items_data:
            if items_data_json:
                items_data, _remark = _parse_edit_items_json(plan, request)
            else:
                items_data = _parse_edit_items_form(plan, request)

            plan = save_plan_allocations(plan, items_data, request.user)

        if group_system_no_raw is not None:
            try:
                update_group_system_no(plan, group_system_no_raw, request.user)
            except ProcurementPlanError as e:
                items_with_allocations = _build_items_with_allocations(plan, include_max=True)
                return render(
                    request,
                    "procurement/plan_edit.html",
                    {"plan": plan, "items_with_allocations": items_with_allocations, "error": str(e)},
                )

        return redirect("procurement:plan_edit", pk=plan.id)
    except ProcurementPlanError as e:
        items_with_allocations = _build_items_with_allocations(plan, include_max=True)
        return render(
            request,
            "procurement/plan_edit.html",
            {"plan": plan, "items_with_allocations": items_with_allocations, "error": str(e)},
        )
    except IntegrityError:
        items_with_allocations = _build_items_with_allocations(plan, include_max=True)
        return render(
            request,
            "procurement/plan_edit.html",
            {
                "plan": plan,
                "items_with_allocations": items_with_allocations,
                "error": "集团系统采购计划编号已被其他计划使用，请更换",
            },
        )


@login_required
def procurement_plan_add(request: HttpRequest, pk: int) -> HttpResponse:
    """追加来源（向已有采购计划添加需求明细）。"""
    from apps.procurement.services.procurement_plan import (
        get_pending_demand_items,
    )

    if not _user_can_edit(request.user):
        return HttpResponseForbidden("无权访问采购计划")

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    if not plan.is_draft:
        return redirect("procurement:plan_detail", pk=pk)

    pending_items = get_pending_demand_items(project)
    pending_items = _filter_pending_items(pending_items, request)

    if request.method == "POST":
        return _handle_add_post(request, plan, pending_items, project)

    return render(
        request,
        "procurement/plan_select_demands.html",
        _get_select_demands_context(pending_items, True, plan, request, project),
    )


def _handle_add_post(request: HttpRequest, plan, pending_items, project):
    """处理追加来源页的 POST 请求。"""

    from django.db import transaction

    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
    )

    selected_ids = request.POST.getlist("selected_items") or request.POST.getlist("demand_item_ids")
    if not selected_ids:
        return render(
            request,
            "procurement/plan_select_demands.html",
            _get_select_demands_context(pending_items, True, plan, request, project, error="请至少选择一条需求明细"),
        )

    try:
        with transaction.atomic():
            for demand_item_id in selected_ids:
                _append_single_demand(plan, int(demand_item_id))
        return redirect("procurement:plan_edit", pk=plan.id)
    except ProcurementPlanError as e:
        return render(
            request,
            "procurement/plan_select_demands.html",
            _get_select_demands_context(pending_items, True, plan, request, project, error=str(e)),
        )


def _append_single_demand(plan, demand_item_id: int):
    """追加单条需求来源到采购计划。"""
    from decimal import Decimal

    from apps.planning.models import DemandPlanItem
    from apps.procurement.models import ProcurementPlanItem
    from apps.procurement.services.procurement_plan import get_allocated_qty_for_demand_item

    demand_item = DemandPlanItem.objects.get(id=demand_item_id)
    material = demand_item.material
    discipline = demand_item.demand_plan.team.discipline
    unit = demand_item.unit

    existing_item = ProcurementPlanItem.objects.filter(
        procurement_plan=plan, material=material, discipline=discipline
    ).first()

    # 计算待汇总数量（包括本计划自己已占用的部分）
    allocated = get_allocated_qty_for_demand_item(demand_item)
    pending = demand_item.qty - allocated
    if pending <= 0:
        return

    if existing_item:
        # 检查该需求明细是否已经在当前采购计划中有纳入记录
        existing_link = ProcurementPlanItemDemandLink.objects.filter(
            procurement_plan_item=existing_item, demand_plan_item=demand_item
        ).first()

        if existing_link:
            # 如果已存在，则更新纳入数量（累加待汇总数量）
            existing_link.allocated_qty += pending
            existing_link.save()

            # 更新采购明细的需求汇总数量和需采购数量
            existing_item.qty_needed_total += pending
            existing_item.qty_to_purchase += pending
            existing_item.save()
        else:
            # 如果不存在，则创建新的纳入记录
            ProcurementPlanItemDemandLink.objects.create(
                procurement_plan_item=existing_item,
                demand_plan_item=demand_item,
                allocated_qty=pending,
            )
            # 更新采购明细的需求汇总数量和需采购数量
            existing_item.qty_needed_total += pending
            existing_item.qty_to_purchase += pending
            existing_item.save()
    else:
        max_line_no = plan.items.order_by("-line_no").values_list("line_no", flat=True).first() or 0
        new_item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=max_line_no + 1,
            material=material,
            discipline=discipline,
            qty_needed_total=pending,
            qty_from_stock=Decimal("0"),
            qty_to_purchase=pending,
            unit=unit,
        )
        ProcurementPlanItemDemandLink.objects.create(
            procurement_plan_item=new_item,
            demand_plan_item=demand_item,
            allocated_qty=pending,
        )


@login_required
def procurement_plan_update_group_no(request: HttpRequest, pk: int) -> HttpResponse:
    """修改集团系统采购计划编号（POST）。"""
    if not _user_can_edit(request.user):
        return HttpResponseForbidden("无权访问采购计划")

    if request.method != "POST":
        return HttpResponseForbidden("仅支持 POST 请求")

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    from django.db import IntegrityError

    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        update_group_system_no,
    )

    group_no = request.POST.get("group_system_no", "").strip()
    try:
        update_group_system_no(plan, group_no, request.user)
    except ProcurementPlanError as e:
        return render(
            request,
            "procurement/plan_detail.html",
            {
                "plan": plan,
                "items_with_allocations": _build_items_with_allocations(plan),
                "can_edit": _user_can_edit(request.user),
                "is_keeper": _is_keeper(request.user),
                "error": str(e),
            },
        )
    except IntegrityError:
        return render(
            request,
            "procurement/plan_detail.html",
            {
                "plan": plan,
                "items_with_allocations": _build_items_with_allocations(plan),
                "can_edit": _user_can_edit(request.user),
                "is_keeper": _is_keeper(request.user),
                "error": "集团系统采购计划编号已被其他计划使用，请更换",
            },
        )

    if plan.is_draft:
        return redirect("procurement:plan_edit", pk=plan.id)
    return redirect("procurement:plan_detail", pk=plan.id)


@login_required
def procurement_plan_report(request: HttpRequest, pk: int) -> HttpResponse:
    """标记已上报（POST）。"""
    from django.db import IntegrityError

    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        mark_reported,
    )

    if not _user_can_edit(request.user):
        return HttpResponseForbidden("无权操作采购计划")

    if request.method != "POST":
        return HttpResponseForbidden("仅支持 POST 请求")

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    if plan.status != ProcurementPlanStatus.DRAFT:
        items_with_allocations = _build_items_with_allocations(plan, include_max=True)
        return render(
            request,
            "procurement/plan_edit.html",
            {
                "plan": plan,
                "items_with_allocations": items_with_allocations,
                "error": "只有草稿状态的采购计划可以标记为已上报",
            },
        )

    group_system_no = request.POST.get("group_system_no", "").strip()
    try:
        mark_reported(plan, group_system_no=group_system_no, user=request.user)
    except ProcurementPlanError as e:
        items_with_allocations = _build_items_with_allocations(plan, include_max=True)
        return render(
            request,
            "procurement/plan_edit.html",
            {"plan": plan, "items_with_allocations": items_with_allocations, "error": str(e)},
        )
    except IntegrityError:
        items_with_allocations = _build_items_with_allocations(plan, include_max=True)
        return render(
            request,
            "procurement/plan_edit.html",
            {
                "plan": plan,
                "items_with_allocations": items_with_allocations,
                "error": "集团系统采购计划编号已被其他计划使用，请更换",
            },
        )

    return redirect("procurement:plan_detail", pk=plan.id)


@login_required
def procurement_plan_complete(request: HttpRequest, pk: int) -> HttpResponse:
    """标记已完成（POST）。"""
    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        mark_completed,
    )

    if not _user_can_edit(request.user):
        return HttpResponseForbidden("无权操作采购计划")

    if request.method != "POST":
        return HttpResponseForbidden("仅支持 POST 请求")

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    try:
        mark_completed(plan)
    except ProcurementPlanError as e:
        items_with_allocations = _build_items_with_allocations(plan)
        return render(
            request,
            "procurement/plan_detail.html",
            {
                "plan": plan,
                "items_with_allocations": items_with_allocations,
                "can_edit": _user_can_edit(request.user),
                "is_keeper": _is_keeper(request.user),
                "error": str(e),
            },
        )

    return redirect("procurement:plan_detail", pk=plan.id)


@login_required
def procurement_plan_void(request: HttpRequest, pk: int) -> HttpResponse:
    """作废采购计划（POST）。"""
    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        void_plan,
    )

    if not _user_can_edit(request.user):
        return HttpResponseForbidden("无权操作采购计划")

    if request.method != "POST":
        return HttpResponseForbidden("仅支持 POST 请求")

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    reason = request.POST.get("reason", "").strip()
    try:
        void_plan(plan, reason, request.user)
    except ProcurementPlanError as e:
        items_with_allocations = _build_items_with_allocations(plan)
        return render(
            request,
            "procurement/plan_detail.html",
            {
                "plan": plan,
                "items_with_allocations": items_with_allocations,
                "can_edit": _user_can_edit(request.user),
                "is_keeper": _is_keeper(request.user),
                "error": str(e),
            },
        )

    return redirect("procurement:plan_detail", pk=plan.id)


@login_required
def procurement_plan_delete(request: HttpRequest, pk: int) -> HttpResponse:
    """删除草稿（POST，调用 T10b delete_with_reason）。"""
    from apps.core.services.deletion import delete_with_reason

    if not _user_can_edit(request.user):
        return HttpResponseForbidden("无权操作采购计划")

    if request.method != "POST":
        return HttpResponseForbidden("仅支持 POST 请求")

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    if plan.status != ProcurementPlanStatus.DRAFT:
        return HttpResponseForbidden("已上报、已完成或已作废的采购计划不可删除")

    reason = request.POST.get("reason", "").strip()
    try:
        delete_with_reason(plan, request.user, reason)
    except (ValueError, PermissionError) as e:
        items_with_allocations = _build_items_with_allocations(plan, include_max=True)
        return render(
            request,
            "procurement/plan_edit.html",
            {"plan": plan, "items_with_allocations": items_with_allocations, "error": str(e)},
        )

    return redirect("procurement:plan_list")


@login_required
def procurement_plan_export(request: HttpRequest, pk: int) -> HttpResponse:
    """导出采购计划 Excel。"""
    if not _user_can_view(request.user):
        return HttpResponseForbidden("无权查看采购计划")

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    if _is_keeper(request.user) and plan.status == ProcurementPlanStatus.DRAFT:
        raise Http404("草稿状态的采购计划不可导出")

    from apps.procurement.services.excel_export import export_procurement_plan

    wb = export_procurement_plan(plan)

    import io

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    from urllib.parse import quote

    filename = f"采购计划_{plan.plan_no}.xlsx"
    response = HttpResponse(
        buffer.read(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"
    return response


@login_required
def procurement_plan_new_draft(request: HttpRequest, staging_id: str) -> HttpResponse:
    """新建采购计划（未保存）编辑页。"""
    from apps.procurement.services.procurement_plan import (
        load_procurement_staging,
        prepare_unsaved_plan_context,
    )

    if not _user_can_edit(request.user):
        return HttpResponseForbidden("无权访问采购计划")

    project = get_current_project(request)
    if not project:
        return redirect("procurement:plan_new")

    staging_data = load_procurement_staging(staging_id, request.user, project)
    if staging_data is None:
        return redirect("procurement:plan_new")

    if request.method == "POST":
        return _handle_draft_save_post(request, staging_id, staging_data, project)

    context = prepare_unsaved_plan_context(staging_data, request.user, project)
    if context.get("error"):
        return render(
            request,
            "procurement/plan_select_demands.html",
            _get_select_demands_context([], False, None, request, project, error=context["error"]),
        )

    context.update(
        {
            "plan": None,
            "is_unsaved": True,
            "staging_id": staging_id,
            "can_edit": True,
            "is_keeper": _is_keeper(request.user),
        }
    )
    return render(request, "procurement/plan_edit.html", context)


def _handle_draft_save_post(request: HttpRequest, staging_id: str, staging_data: dict, project) -> HttpResponse:
    """保存未保存的采购计划草稿。"""
    from django.db import transaction

    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        cleanup_procurement_staging,
        create_procurement_plan_from_demands,
        save_plan_allocations,
    )

    demand_item_ids = staging_data["demand_item_ids"]
    remark = request.POST.get("plan_remark", "").strip()

    try:
        with transaction.atomic():
            plan = create_procurement_plan_from_demands(
                project=project,
                user=request.user,
                demand_item_ids=demand_item_ids,
                remark=remark,
            )

            items_data = _parse_draft_form_to_items_data(request, plan)
            if items_data:
                save_plan_allocations(plan, items_data, request.user)

        cleanup_procurement_staging(staging_id, request.user)
        return redirect("procurement:plan_edit", pk=plan.id)

    except ProcurementPlanError as e:
        context = _rebuild_draft_context_with_error(request, staging_id, staging_data, project, str(e))
        return render(request, "procurement/plan_edit.html", context)


def _parse_draft_form_to_items_data(request: HttpRequest, plan) -> list[dict]:
    """解析未保存编辑页的表单数据为 items_data 格式。"""
    item_ids = request.POST.getlist("item_id")
    items_data = []

    for temp_id in item_ids:
        alloc_demand_item_ids = request.POST.getlist(f"alloc_demand_item_{temp_id}")
        alloc_qtys = request.POST.getlist(f"alloc_qty_{temp_id}")
        alloc_removes = request.POST.getlist(f"alloc_remove_{temp_id}")

        allocations = []
        for i, demand_item_id in enumerate(alloc_demand_item_ids):
            if str(i) in alloc_removes:
                continue
            if i < len(alloc_qtys) and alloc_qtys[i]:
                try:
                    qty = Decimal(alloc_qtys[i])
                    if qty > 0:
                        allocations.append(
                            {
                                "demand_plan_item_id": int(demand_item_id),
                                "allocated_qty": qty,
                            }
                        )
                except (InvalidOperation, ValueError):
                    continue

        if not allocations:
            continue

        from apps.planning.models import DemandPlanItem

        first_demand = DemandPlanItem.objects.get(pk=allocations[0]["demand_plan_item_id"])
        material = first_demand.material
        discipline = first_demand.demand_plan.team.discipline
        unit = first_demand.unit
        remark = request.POST.get(f"item_remark_{temp_id}", "").strip()

        items_data.append(
            {
                "material_id": material.pk,
                "discipline": discipline,
                "unit": unit,
                "remark": remark,
                "allocations": allocations,
            }
        )

    return items_data


def _rebuild_draft_context_with_error(
    request: HttpRequest, staging_id: str, staging_data: dict, project, error: str
) -> dict:
    """保存失败时重建编辑页上下文（保留用户修改）。"""
    from apps.procurement.services.procurement_plan import prepare_unsaved_plan_context

    context = prepare_unsaved_plan_context(staging_data, request.user, project)
    context.update(
        {
            "plan": None,
            "is_unsaved": True,
            "staging_id": staging_id,
            "can_edit": True,
            "is_keeper": _is_keeper(request.user),
            "error": error,
        }
    )
    return context
