"""T5a: 采购计划视图。"""

from __future__ import annotations

from datetime import datetime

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
            {
                "plans": [],
                "page_obj": None,
                "statuses": ProcurementPlanStatus.choices,
            },
        )

    plans = ProcurementPlan.objects.filter(project=project).select_related("created_by").order_by("-create_date")

    is_keeper = request.user.groups.filter(name=KEEPER).exists()
    if is_keeper:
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

    date_from = request.GET.get("date_from", "").strip()
    if date_from:
        try:
            date_from_obj = datetime.strptime(date_from, "%Y-%m-%d").date()
            plans = plans.filter(create_date__gte=date_from_obj)
        except ValueError:
            pass

    date_to = request.GET.get("date_to", "").strip()
    if date_to:
        try:
            date_to_obj = datetime.strptime(date_to, "%Y-%m-%d").date()
            plans = plans.filter(create_date__lte=date_to_obj)
        except ValueError:
            pass

    paginator = Paginator(plans, 50)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    creators = User.objects.filter(created_procurement_plans__project=project).distinct().order_by("username")

    context = {
        "plans": page_obj,
        "page_obj": page_obj,
        "statuses": ProcurementPlanStatus.choices,
        "status_filter": status_filter,
        "plan_no_filter": plan_no,
        "group_system_no_filter": group_system_no,
        "created_by_filter": created_by_filter,
        "date_from_filter": date_from,
        "date_to_filter": date_to,
        "creators": creators,
        "can_edit": _user_can_edit(request.user),
        "is_keeper": is_keeper,
    }

    return render(request, "procurement/plan_list.html", context)


@login_required
def procurement_plan_detail(request: HttpRequest, pk: int) -> HttpResponse:
    """采购计划详情页（只读）。"""
    if not _user_can_view(request.user):
        return HttpResponseForbidden("无权查看采购计划")

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    is_keeper = request.user.groups.filter(name=KEEPER).exists()
    if is_keeper and plan.status == ProcurementPlanStatus.DRAFT:
        raise Http404("草稿状态的采购计划不可查看")

    plan_items = plan.items.select_related("material", "material__standard_reference").order_by("line_no")

    items_with_allocations = []
    for item in plan_items:
        allocations = ProcurementPlanItemDemandLink.objects.filter(procurement_plan_item=item).select_related(
            "demand_plan_item",
            "demand_plan_item__demand_plan",
            "demand_plan_item__demand_plan__team",
            "demand_plan_item__demand_plan__drawing",
        )
        items_with_allocations.append(
            {
                "item": item,
                "allocations": allocations,
            }
        )

    context = {
        "plan": plan,
        "items_with_allocations": items_with_allocations,
        "can_edit": _user_can_edit(request.user),
        "is_keeper": is_keeper,
    }

    return render(request, "procurement/plan_detail.html", context)


@login_required
def procurement_plan_new(request: HttpRequest) -> HttpResponse:
    """新建采购计划（选择需求页）。"""

    from apps.core.models import Team, TeamDiscipline
    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        create_procurement_plan_from_demands,
        get_pending_demand_items,
    )

    if not _user_can_edit(request.user):
        return HttpResponseForbidden("无权访问采购计划")

    project = get_current_project(request)
    if not project:
        return render(
            request,
            "procurement/plan_select_demands.html",
            {
                "pending_items": [],
                "is_add_mode": False,
                "plan": None,
            },
        )

    pending_items = get_pending_demand_items(project)

    # 筛选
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

    date_from = request.GET.get("date_from", "").strip()
    if date_from:
        try:
            date_from_obj = datetime.strptime(date_from, "%Y-%m-%d").date()
            pending_items = [item for item in pending_items if item["demand_item"].need_date >= date_from_obj]
        except ValueError:
            pass

    date_to = request.GET.get("date_to", "").strip()
    if date_to:
        try:
            date_to_obj = datetime.strptime(date_to, "%Y-%m-%d").date()
            pending_items = [item for item in pending_items if item["demand_item"].need_date <= date_to_obj]
        except ValueError:
            pass

    # 处理 POST 请求：创建采购计划
    if request.method == "POST":
        selected_ids = request.POST.getlist("selected_items") or request.POST.getlist("demand_item_ids")
        if not selected_ids:
            return render(
                request,
                "procurement/plan_select_demands.html",
                {
                    "pending_items": pending_items,
                    "is_add_mode": False,
                    "plan": None,
                    "error": "请至少选择一条需求明细",
                },
            )

        try:
            demand_item_ids = [int(id) for id in selected_ids]
            remark = request.POST.get("remark", "")
            plan = create_procurement_plan_from_demands(
                project=project,
                user=request.user,
                demand_item_ids=demand_item_ids,
                remark=remark,
            )
            return redirect("procurement:plan_edit", pk=plan.id)
        except ProcurementPlanError as e:
            return render(
                request,
                "procurement/plan_select_demands.html",
                {
                    "pending_items": pending_items,
                    "is_add_mode": False,
                    "plan": None,
                    "error": str(e),
                },
            )

    # 获取筛选选项
    teams = Team.objects.filter(project=project, is_active=True).order_by("team_name")
    disciplines = TeamDiscipline.choices

    return render(
        request,
        "procurement/plan_select_demands.html",
        {
            "pending_items": pending_items,
            "is_add_mode": False,
            "plan": None,
            "teams": teams,
            "disciplines": disciplines,
            "team_filter": team_filter,
            "discipline_filter": discipline_filter,
            "drawing_filter": drawing_filter,
            "material_filter": material_filter,
            "date_from_filter": date_from,
            "date_to_filter": date_to,
        },
    )


@login_required
def procurement_plan_edit(request: HttpRequest, pk: int) -> HttpResponse:
    """编辑采购计划。"""
    from decimal import Decimal

    from apps.procurement.models import ProcurementPlanItem
    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        get_allocated_qty_for_demand_item,
        save_plan_allocations,
    )

    if not _user_can_edit(request.user):
        return HttpResponseForbidden("无权访问采购计划")

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    if not plan.is_draft:
        return redirect("procurement:plan_detail", pk=pk)

    # 处理 POST 请求：保存分配
    if request.method == "POST":
        try:
            # 支持 JSON 格式（测试）和表单格式（实际页面）
            import json

            items_data_json = request.POST.get("items_data")
            if items_data_json:
                # JSON 格式
                items_data = json.loads(items_data_json)
                remark = request.POST.get("remark", "")
                if remark:
                    plan.remark = remark
                    plan.save(update_fields=["remark"])
            else:
                # 表单格式
                items_data = []
                item_ids = request.POST.getlist("item_id")

                for item_id in item_ids:
                    if not item_id:
                        continue

                    plan_item = ProcurementPlanItem.objects.get(id=item_id, procurement_plan=plan)
                    allocations = []

                    # 获取该明细的所有来源
                    alloc_demand_item_ids = request.POST.getlist(f"alloc_demand_item_{item_id}")
                    alloc_quantities = request.POST.getlist(f"alloc_qty_{item_id}")
                    alloc_removes = request.POST.getlist(f"alloc_remove_{item_id}")

                    for idx, demand_item_id in enumerate(alloc_demand_item_ids):
                        if idx < len(alloc_quantities):
                            qty_str = alloc_quantities[idx]
                            remove = str(idx) in alloc_removes

                            if not remove and qty_str:
                                try:
                                    qty = Decimal(qty_str)
                                    if qty > 0:
                                        allocations.append(
                                            {
                                                "demand_plan_item_id": int(demand_item_id),
                                                "allocated_qty": qty,
                                            }
                                        )
                                except (ValueError, TypeError):
                                    pass

                    items_data.append(
                        {
                            "material_id": plan_item.material_id,
                            "discipline": plan_item.discipline,
                            "unit": plan_item.unit,
                            "remark": request.POST.get(f"item_remark_{item_id}", ""),
                            "allocations": allocations,
                        }
                    )

            plan = save_plan_allocations(plan, items_data, request.user)
            return redirect("procurement:plan_edit", pk=plan.id)
        except ProcurementPlanError as e:
            # 重新加载数据，保留用户输入
            plan_items = plan.items.select_related("material", "material__standard_reference").order_by("line_no")
            items_with_allocations = []
            for item in plan_items:
                allocations = ProcurementPlanItemDemandLink.objects.filter(procurement_plan_item=item).select_related(
                    "demand_plan_item",
                    "demand_plan_item__demand_plan",
                    "demand_plan_item__demand_plan__team",
                    "demand_plan_item__demand_plan__drawing",
                )

                # 计算每个来源的最大可纳入数量
                alloc_max_list = []
                for link in allocations:
                    demand_item = link.demand_plan_item
                    allocated = get_allocated_qty_for_demand_item(demand_item, exclude_plan=plan)
                    max_qty = demand_item.qty - allocated
                    alloc_max_list.append(max_qty)

                items_with_allocations.append(
                    {
                        "item": item,
                        "allocations": allocations,
                        "alloc_max_list": alloc_max_list,
                    }
                )

            return render(
                request,
                "procurement/plan_edit.html",
                {
                    "plan": plan,
                    "items_with_allocations": items_with_allocations,
                    "error": str(e),
                },
            )

    # GET 请求：显示编辑页面
    plan_items = plan.items.select_related("material", "material__standard_reference").order_by("line_no")

    items_with_allocations = []
    for item in plan_items:
        allocations = ProcurementPlanItemDemandLink.objects.filter(procurement_plan_item=item).select_related(
            "demand_plan_item",
            "demand_plan_item__demand_plan",
            "demand_plan_item__demand_plan__team",
            "demand_plan_item__demand_plan__drawing",
        )

        # 计算每个来源的最大可纳入数量
        alloc_max_list = []
        for link in allocations:
            demand_item = link.demand_plan_item
            allocated = get_allocated_qty_for_demand_item(demand_item, exclude_plan=plan)
            max_qty = demand_item.qty - allocated
            alloc_max_list.append(max_qty)

        items_with_allocations.append(
            {
                "item": item,
                "allocations": allocations,
                "alloc_max_list": alloc_max_list,
            }
        )

    return render(
        request,
        "procurement/plan_edit.html",
        {
            "plan": plan,
            "items_with_allocations": items_with_allocations,
        },
    )


@login_required
def procurement_plan_add(request: HttpRequest, pk: int) -> HttpResponse:
    """追加来源（向已有采购计划添加需求明细）。"""
    from decimal import Decimal

    from apps.core.models import Team, TeamDiscipline
    from apps.planning.models import DemandPlanItem
    from apps.procurement.models import ProcurementPlanItem
    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        get_allocated_qty_for_demand_item,
        get_pending_demand_items,
    )

    if not _user_can_edit(request.user):
        return HttpResponseForbidden("无权访问采购计划")

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    if not plan.is_draft:
        return redirect("procurement:plan_detail", pk=pk)

    pending_items = get_pending_demand_items(project)

    # 筛选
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

    date_from = request.GET.get("date_from", "").strip()
    if date_from:
        try:
            date_from_obj = datetime.strptime(date_from, "%Y-%m-%d").date()
            pending_items = [item for item in pending_items if item["demand_item"].need_date >= date_from_obj]
        except ValueError:
            pass

    date_to = request.GET.get("date_to", "").strip()
    if date_to:
        try:
            date_to_obj = datetime.strptime(date_to, "%Y-%m-%d").date()
            pending_items = [item for item in pending_items if item["demand_item"].need_date <= date_to_obj]
        except ValueError:
            pass

    # 处理 POST 请求：追加来源
    if request.method == "POST":
        selected_ids = request.POST.getlist("selected_items") or request.POST.getlist("demand_item_ids")
        if not selected_ids:
            return render(
                request,
                "procurement/plan_select_demands.html",
                {
                    "pending_items": pending_items,
                    "is_add_mode": True,
                    "plan": plan,
                    "error": "请至少选择一条需求明细",
                },
            )

        try:
            # 将选中的需求明细追加到现有计划
            from django.db import transaction

            with transaction.atomic():
                for demand_item_id in selected_ids:
                    demand_item_id = int(demand_item_id)
                    demand_item = DemandPlanItem.objects.get(id=demand_item_id)
                    material = demand_item.material
                    discipline = demand_item.demand_plan.team.discipline
                    unit = demand_item.unit

                    # 查找是否已有相同物资+专业的明细
                    existing_item = ProcurementPlanItem.objects.filter(
                        procurement_plan=plan,
                        material=material,
                        discipline=discipline,
                    ).first()

                    if existing_item:
                        # 追加到已有明细
                        allocated = get_allocated_qty_for_demand_item(demand_item, exclude_plan=plan)
                        pending = demand_item.qty - allocated
                        if pending > 0:
                            ProcurementPlanItemDemandLink.objects.create(
                                procurement_plan_item=existing_item,
                                demand_plan_item=demand_item,
                                allocated_qty=pending,
                            )
                            existing_item.qty_needed_total += pending
                            existing_item.qty_to_purchase += pending
                            existing_item.save()
                    else:
                        # 创建新明细
                        allocated = get_allocated_qty_for_demand_item(demand_item, exclude_plan=plan)
                        pending = demand_item.qty - allocated
                        if pending > 0:
                            # 获取下一个 line_no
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

            return redirect("procurement:plan_edit", pk=plan.id)
        except ProcurementPlanError as e:
            return render(
                request,
                "procurement/plan_select_demands.html",
                {
                    "pending_items": pending_items,
                    "is_add_mode": True,
                    "plan": plan,
                    "error": str(e),
                },
            )

    # 获取筛选选项
    teams = Team.objects.filter(project=project, is_active=True).order_by("team_name")
    disciplines = TeamDiscipline.choices

    return render(
        request,
        "procurement/plan_select_demands.html",
        {
            "pending_items": pending_items,
            "is_add_mode": True,
            "plan": plan,
            "teams": teams,
            "disciplines": disciplines,
            "team_filter": team_filter,
            "discipline_filter": discipline_filter,
            "drawing_filter": drawing_filter,
            "material_filter": material_filter,
            "date_from_filter": date_from,
            "date_to_filter": date_to,
        },
    )
