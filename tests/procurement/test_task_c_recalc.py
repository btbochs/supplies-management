"""T5a 任务 C：编辑页 DOM 结构验证（服务端渲染测试）。"""

from datetime import date
from decimal import Decimal

import pytest
from django.test import Client
from django.urls import reverse

from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan
from apps.procurement.models import ProcurementPlan, ProcurementPlanItem, ProcurementPlanItemDemandLink


@pytest.fixture()
def c_plan(db, project, planner_user, team_civil, drawing, material):
    demand_plan = DemandPlan.objects.create(
        project=project,
        team=team_civil,
        drawing=drawing,
        submitted_by="张三",
        entered_by=planner_user,
    )
    item = DemandPlanItem.objects.create(
        demand_plan=demand_plan,
        line_no=1,
        material=material,
        qty=Decimal("80"),
        unit="米",
        need_date=date(2027, 6, 1),
    )
    submit_plan(demand_plan, planner_user)

    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=planner_user,
    )
    proc_item = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        line_no=1,
        material=material,
        discipline="civil",
        unit="kg",
        qty_needed_total=Decimal("80"),
        qty_to_purchase=Decimal("80"),
    )
    ProcurementPlanItemDemandLink.objects.create(
        procurement_plan_item=proc_item,
        demand_plan_item=item,
        allocated_qty=Decimal("80"),
    )
    return plan


@pytest.mark.django_db()
class TestEditPageRecalcElements:
    def test_item_row_has_required_classes_and_data(self, c_plan, project, planner_user):
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_edit", args=[c_plan.pk]))
        html = response.content.decode("utf-8")

        assert 'class="item-row"' in html
        assert "data-item-id=" in html
        assert "qty-needed-total" in html
        assert "qty-to-purchase" in html
        assert "alloc-qty-input" in html
        assert "alloc-remove-checkbox" in html
        assert "validation-error" in html
        assert "all-removed-hint" in html
        assert "保存后将删除此明细" in html
        assert "procurement_recalc.js" in html

    def test_alloc_input_has_data_max(self, c_plan, project, planner_user):
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_edit", args=[c_plan.pk]))
        html = response.content.decode("utf-8")

        assert "data-max=" in html
        assert 'inputmode="decimal"' in html
