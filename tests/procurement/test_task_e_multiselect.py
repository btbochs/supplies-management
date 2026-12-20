"""T5a 任务 E → I：选择需求页筛选（已从需求计划编号下拉多选改为Excel式列筛选）。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan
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
class TestSelectPageClientSideFilter:
    """选择需求页：客户端列筛选（Excel式），服务端返回全部待汇总明细。"""

    def test_all_pending_items_returned(self, client, planner_user, project, team_civil, drawing, material):
        plan_a = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)
        plan_b = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 200)

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        items = response.context["pending_items"]
        plan_nos = {item["plan"].plan_no for item in items}
        assert plan_a.plan_no in plan_nos
        assert plan_b.plan_no in plan_nos

    def test_filter_icons_present(self, client, planner_user, project, team_civil, drawing, material):
        _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode()
        assert "filter-icon" in content
        assert "filter-panel" in content

    def test_data_attributes_on_rows(self, client, planner_user, project, team_civil, drawing, material):
        plan_a = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode()
        assert f'data-demand_plan_no="{plan_a.plan_no}"' in content


@pytest.mark.django_db
class TestSelectPageOnlyPendingItems:
    """待汇总列表只含有已提交且还有待汇总数量的明细。"""

    def test_submitted_plans_appear(
        self, client, planner_user, project, team_civil, drawing, material, draft_demand_plan
    ):
        plan_submitted = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        items = response.context["pending_items"]
        plan_nos = {item["plan"].plan_no for item in items}

        assert plan_submitted.plan_no in plan_nos
        assert draft_demand_plan.plan_no not in plan_nos

    def test_fully_allocated_plans_excluded(self, client, planner_user, project, team_civil, drawing, material):
        plan = _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)
        demand_item = plan.items.first()
        create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        items = response.context["pending_items"]
        plan_nos = {item["plan"].plan_no for item in items}
        assert plan.plan_no not in plan_nos

    def test_voided_plans_excluded(self, client, planner_user, project, team_civil, drawing, material):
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
        items = response.context["pending_items"]
        plan_nos = {item["plan"].plan_no for item in items}
        assert plan.plan_no not in plan_nos


@pytest.mark.django_db
class TestSelectPageSorting:
    """明细按需求计划编号从小到大排序，同一份计划内按明细序号排序。"""

    def test_items_sorted_by_plan_no_then_line_no(self, client, planner_user, project, team_civil, drawing, material):
        _create_submitted_plan(project, team_civil, drawing, planner_user, material, 200, line_count=2)
        _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100, line_count=2)

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        items = response.context["pending_items"]
        assert len(items) >= 4

        plan_nos = [item["plan"].plan_no for item in items]
        assert plan_nos == sorted(plan_nos)

        for i in range(len(items) - 1):
            if items[i]["plan"].plan_no == items[i + 1]["plan"].plan_no:
                assert items[i]["demand_item"].line_no < items[i + 1]["demand_item"].line_no


@pytest.mark.django_db
class TestSelectPageCheckboxAndSelection:
    """勾选框和全选功能。"""

    def test_checkboxes_present(self, client, planner_user, project, team_civil, drawing, material):
        _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode()
        assert 'class="item-checkbox"' in content

    def test_select_all_checkbox_present(self, client, planner_user, project, team_civil, drawing, material):
        _create_submitted_plan(project, team_civil, drawing, planner_user, material, 100)

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode()
        assert 'id="select-all"' in content

    def test_no_discipline_checkbox_disabled(self, client, planner_user, project, drawing, material):
        from apps.core.models import Team

        team_no_disc = Team.objects.create(project=project, team_name="无专业班组", leader="王五", discipline="")
        _create_submitted_plan(project, team_no_disc, drawing, planner_user, material, 100)

        _login_and_set_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode()
        assert "disabled" in content
