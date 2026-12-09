"""T5a: 采购计划视图。"""

from __future__ import annotations

from datetime import datetime

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, render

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
