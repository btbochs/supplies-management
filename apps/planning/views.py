"""T3b: 需求计划页面视图。

包含：
- project_select: 选择当前项目
- demand_plan_list: 列表页
- demand_plan_new: 新建需求计划
- demand_plan_edit: 编辑草稿
- demand_plan_detail: 查看已提交/已作废
"""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpResponseForbidden, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.core.models import DrawingInfo, Project, ProjectStatus, Team
from apps.core.services.roles import INFO_ADMIN, KEEPER, PLANNER
from apps.core.utils.project import get_current_project, set_current_project
from apps.planning.models import DemandPlan, DemandPlanStatus


def _user_is_planner(user) -> bool:
    return user.groups.filter(name=PLANNER).exists() or user.is_superuser


def _user_is_info_admin(user) -> bool:
    return user.groups.filter(name=INFO_ADMIN).exists() or user.is_superuser


def _user_is_keeper(user) -> bool:
    return user.groups.filter(name=KEEPER).exists()


def _user_can_edit(user) -> bool:
    return _user_is_planner(user) or _user_is_info_admin(user)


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
    project = get_current_project(request)
    plans = (
        DemandPlan.objects.filter(project=project)
        .select_related("team", "drawing", "entered_by")
        .order_by("-created_at")
    )

    status_filter = request.GET.get("status")
    if status_filter and status_filter in dict(DemandPlanStatus.choices):
        plans = plans.filter(status=status_filter)

    paginator = Paginator(plans, 50)
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    can_create = _user_can_edit(request.user)

    return render(
        request,
        "planning/demand_plan_list.html",
        {
            "plans": page_obj,
            "status_filter": status_filter,
            "can_create": can_create,
            "statuses": DemandPlanStatus.choices,
        },
    )


@login_required
def demand_plan_new(request):
    if not _user_can_edit(request.user):
        return HttpResponseForbidden("权限不足：只有计划员和信息管理员可以新建需求计划")

    project = get_current_project(request)
    teams = Team.objects.filter(project=project)
    drawings = DrawingInfo.objects.filter(project=project)

    return render(
        request,
        "planning/demand_plan_edit.html",
        {
            "plan": None,
            "teams": teams,
            "drawings": drawings,
            "is_new": True,
            "is_readonly": False,
        },
    )


@login_required
def demand_plan_edit(request, pk):
    if not _user_can_edit(request.user):
        return HttpResponseForbidden("权限不足：只有计划员和信息管理员可以编辑需求计划")

    plan = get_object_or_404(DemandPlan, pk=pk)

    if plan.status != DemandPlanStatus.DRAFT:
        return redirect("planning:demand_plan_detail", pk=pk)

    project = get_current_project(request)
    teams = Team.objects.filter(project=project)
    drawings = DrawingInfo.objects.filter(project=project)
    items = plan.items.select_related("material", "pressure_pipe_grade").order_by("line_no")

    return render(
        request,
        "planning/demand_plan_edit.html",
        {
            "plan": plan,
            "items": items,
            "teams": teams,
            "drawings": drawings,
            "is_new": False,
            "is_readonly": False,
        },
    )


@login_required
def demand_plan_detail(request, pk):
    plan = get_object_or_404(DemandPlan, pk=pk)
    items = plan.items.select_related("material", "pressure_pipe_grade").order_by("line_no")

    can_edit = _user_can_edit(request.user)
    is_keeper = _user_is_keeper(request.user)

    return render(
        request,
        "planning/demand_plan_detail.html",
        {
            "plan": plan,
            "items": items,
            "can_edit": can_edit,
            "is_keeper": is_keeper,
        },
    )
