"""T5a 任务 E：需求计划编号下拉多选 + 排序测试。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan
from apps.procurement.models import ProcurementPlan, ProcurementPlanStatus
from apps.procurement.services.procurement_plan import create_procurement_plan_from_demands


def _login_and_set_project(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()


def _create_submitted_plan(project, team, drawing, user, material, qty, line_count=1, need_date=None):
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        submitted_by="测试",
        entered_by=user,
    )
    for i in range(line_count):
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=i + 1,
            material=material,
            qty=Decimal(str(qty)),
            unit="米",
            need_date=need_date or date(2027, 1, 1),
        )
    submit_plan(plan, user)
    return plan


@pytest.mark.django_db
class TestSelectPageGetlistFilter:
    """选择需求页：getlist 筛选单个、多个、不选。"""

    def test_filter_single_plan_no(self, client, planner_user, project, team_civil, drawing, material):
        plan_a = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)
        _create_submitted_plan(project, team_civil, drawing, planner_user, material, 200)

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"), {"demand_plan_no": plan_a.plan_no})
        content = response.content.decode()

        assert plan_a.plan_no in content
        items = response.context["pending_items"]
        for item in items:
            assert item["plan"].plan_no == plan_a.plan_no

    def test_filter_multiple_plan_nos(self, client, planner_user, project, team_civil, drawing, material):
        plan_a = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)
        plan_b = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 200)
        plan_c = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 300)

        _login_and_set_project(client, planner_user, project)
        response = client.get(
            reverse("procurement:plan_new"),
            {"demand_plan_no": [plan_a.plan_no, plan_c.plan_no]},
        )
        items = response.context["pending_items"]
        plan_nos = {item["plan"].plan_no for item in items}
        assert plan_a.plan_no in plan_nos
        assert plan_c.plan_no in plan_nos
        assert plan_b.plan_no not in plan_nos

    def test_filter_no_selection_shows_all(self, client, planner_user, project, team_civil, drawing, material):
        plan_a = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)
        plan_b = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 200)

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        items = response.context["pending_items"]
        plan_nos = {item["plan"].plan_no for item in items}
        assert plan_a.plan_no in plan_nos
        assert plan_b.plan_no in plan_nos


@pytest.mark.django_db
class TestSelectPageDropdownOptions:
    """下拉选项只含有待汇总明细的已提交需求计划。"""

    def test_options_contain_only_submitted_with_pending(
        self, client, planner_user, project, team_civil, drawing, material, draft_demand_plan
    ):
        plan_submitted = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        options = response.context.get("demand_plan_no_options", [])
        option_nos = [o for o in options]

        assert plan_submitted.plan_no in option_nos
        assert draft_demand_plan.plan_no not in option_nos

    def test_options_exclude_fully_allocated(self, client, planner_user, project, team_civil, drawing, material):
        plan = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)
        demand_item = plan.items.first()
        create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        options = response.context.get("demand_plan_no_options", [])
        assert plan.plan_no not in options

    def test_options_exclude_voided_plans(self, client, planner_user, project, team_civil, drawing, material):
        plan = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)
        from apps.planning.models import DemandPlanCancellation, DemandPlanStatus

        DemandPlanCancellation.objects.create(
            demand_plan=plan,
            reason_type="操作失误",
            reason_desc="测试作废",
            recorded_by=planner_user,
        )
        plan.status = DemandPlanStatus.CANCELLED
        plan.save(update_fields=["status"])

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        options = response.context.get("demand_plan_no_options", [])
        assert plan.plan_no not in options


@pytest.mark.django_db
class TestSelectPageSorting:
    """明细按需求计划编号从小到大排序，同一份计划内按明细序号排序。"""

    def test_items_sorted_by_plan_no_then_line_no(self, client, planner_user, project, team_civil, drawing, material):
        _create_submitted_plan(project, team_civil, drawing, planner_user, material, 300, line_count=2)
        _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100, line_count=2)
        _create_submitted_plan(project, team_civil, drawing, planner_user, material, 200, line_count=1)

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        items = response.context["pending_items"]

        plan_nos = [(item["plan"].plan_no, item["demand_item"].line_no) for item in items]
        assert plan_nos == sorted(plan_nos)

        assert items[0]["plan"].plan_no <= items[1]["plan"].plan_no
        if items[0]["plan"].plan_no == items[1]["plan"].plan_no:
            assert items[0]["demand_item"].line_no < items[1]["demand_item"].line_no


@pytest.mark.django_db
class TestSelectPageFilterPreserved:
    """提交失败返回页面时，筛选条件（包括多选的编号）保留。"""

    def test_filter_preserved_on_post_error(self, client, planner_user, project, team_civil, drawing, material):
        plan_a = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)
        plan_b = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 200)

        _login_and_set_project(client, planner_user, project)
        response = client.post(
            reverse("procurement:plan_new") + f"?demand_plan_no={plan_a.plan_no}&demand_plan_no={plan_b.plan_no}",
            data={},
        )
        content = response.content.decode()
        assert f'value="{plan_a.plan_no}"' in content or plan_a.plan_no in content
        selected = response.context.get("demand_plan_no_selected", [])
        assert plan_a.plan_no in selected
        assert plan_b.plan_no in selected


@pytest.mark.django_db
class TestAppendPageGetlistFilter:
    """追加来源页同样支持 getlist 筛选和排序。"""

    def test_append_filter_multiple_plan_nos(self, client, planner_user, project, team_civil, drawing, material):
        plan_a = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)
        plan_b = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 200)
        plan_c = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 300)

        proc_plan = ProcurementPlan.objects.create(
            project=project,
            created_by=planner_user,
            status=ProcurementPlanStatus.DRAFT,
        )

        _login_and_set_project(client, planner_user, project)
        response = client.get(
            reverse("procurement:plan_add", args=[proc_plan.pk]),
            {"demand_plan_no": [plan_a.plan_no, plan_c.plan_no]},
        )
        items = response.context["pending_items"]
        plan_nos = {item["plan"].plan_no for item in items}
        assert plan_a.plan_no in plan_nos
        assert plan_c.plan_no in plan_nos
        assert plan_b.plan_no not in plan_nos

    def test_append_items_sorted(self, client, planner_user, project, team_civil, drawing, material):
        _create_submitted_plan(project, team_civil, drawing, planner_user, material, 300)
        _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)
        _create_submitted_plan(project, team_civil, drawing, planner_user, material, 200)

        proc_plan = ProcurementPlan.objects.create(
            project=project,
            created_by=planner_user,
            status=ProcurementPlanStatus.DRAFT,
        )

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_add", args=[proc_plan.pk]))
        items = response.context["pending_items"]
        plan_nos = [item["plan"].plan_no for item in items]
        assert plan_nos == sorted(plan_nos)


@pytest.mark.django_db
class TestSelectPageMultiselectHTML:
    """页面包含下拉多选组件的 HTML 结构。"""

    def test_multiselect_component_present(self, client, planner_user, project, team_civil, drawing, material):
        _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode()
        assert 'class="ms-dropdown"' in content or 'class="multiselect-dropdown"' in content
        assert 'data-name="demand_plan_no"' in content or 'name="demand_plan_no"' in content
