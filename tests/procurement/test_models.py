"""T5a: 采购计划模型测试。"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from apps.core.models import TeamDiscipline
from apps.procurement.models import (
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanItemDemandLink,
    ProcurementPlanStatus,
)


@pytest.mark.django_db
class TestProcurementPlanModel:
    def test_plan_no_format(self, project, planner_user):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        assert plan.plan_no.startswith("CG")
        assert len(plan.plan_no) == 8
        assert plan.plan_no[2:].isdigit()

    def test_plan_no_sequence_increment(self, project, planner_user):
        plan1 = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        plan2 = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        num1 = int(plan1.plan_no[2:])
        num2 = int(plan2.plan_no[2:])
        assert num2 == num1 + 1

    def test_plan_no_unique(self, project, planner_user):
        plan1 = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        plan2 = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        assert plan1.plan_no != plan2.plan_no

    def test_default_status_is_draft(self, project, planner_user):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        assert plan.status == ProcurementPlanStatus.DRAFT
        assert plan.is_draft is True

    def test_status_choices(self):
        choices = dict(ProcurementPlanStatus.choices)
        assert "draft" in choices
        assert "reported" in choices
        assert "completed" in choices
        assert "voided" in choices
        assert choices["draft"] == "草稿"
        assert choices["reported"] == "已上报集团"
        assert choices["completed"] == "已完成采购"
        assert choices["voided"] == "已作废"

    def test_str_representation(self, project, planner_user):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        assert plan.plan_no in str(plan)
        assert "草稿" in str(plan)

    def test_is_draft_property(self, project, planner_user):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        assert plan.is_draft is True
        assert plan.is_reported is False
        assert plan.is_completed is False
        assert plan.is_voided is False

    def test_is_reported_property(self, project, planner_user):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        assert plan.is_reported is True
        assert plan.is_draft is False

    def test_is_completed_property(self, project, planner_user):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.COMPLETED
        )
        assert plan.is_completed is True

    def test_is_voided_property(self, project, planner_user):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.VOIDED
        )
        assert plan.is_voided is True

    def test_reported_plan_locks_business_fields(self, project, planner_user):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        plan.remark = "修改备注"
        with pytest.raises(ValidationError, match="已上报的采购计划不允许修改业务字段"):
            plan.save()

    def test_completed_plan_locks_business_fields(self, project, planner_user):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.COMPLETED
        )
        plan.remark = "修改备注"
        with pytest.raises(ValidationError, match="已上报的采购计划不允许修改业务字段"):
            plan.save()

    def test_reported_plan_allows_group_system_no_change(self, project, planner_user):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        plan.group_system_no = "JT-2026-001"
        plan.save()
        plan.refresh_from_db()
        assert plan.group_system_no == "JT-2026-001"

    def test_voided_fields_blank_by_default(self, project, planner_user):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        assert plan.void_reason == ""
        assert plan.voided_by is None
        assert plan.voided_at is None

    def test_group_system_no_tracking_fields(self, project, planner_user):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        assert plan.group_system_no_updated_by is None
        assert plan.group_system_no_updated_at is None


@pytest.mark.django_db
class TestProcurementPlanItemModel:
    def test_item_creation(self, project, planner_user, material):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        assert item.pk is not None
        assert item.line_no == 1

    def test_unique_material_discipline_per_plan(self, project, planner_user, material):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        with pytest.raises(IntegrityError):
            ProcurementPlanItem.objects.create(
                procurement_plan=plan,
                line_no=2,
                material=material,
                discipline=TeamDiscipline.CIVIL,
                qty_needed_total=Decimal("50"),
                qty_from_stock=Decimal("0"),
                qty_to_purchase=Decimal("50"),
                unit="米",
            )

    def test_same_material_different_discipline_allowed(self, project, planner_user, material):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        item2 = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=2,
            material=material,
            discipline=TeamDiscipline.INSTALLATION,
            qty_needed_total=Decimal("50"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("50"),
            unit="米",
        )
        assert item2.pk is not None

    def test_ordering_by_line_no(self, project, planner_user, material, material2):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=3,
            material=material2,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("10"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("10"),
            unit="kg",
        )
        ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        items = list(plan.items.all())
        assert items[0].line_no == 1
        assert items[1].line_no == 3

    def test_item_str_representation(self, project, planner_user, material):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        s = str(item)
        assert plan.plan_no in s
        assert material.material_code in s
        assert "土建" in s

    def test_reported_plan_item_locks_business_fields(self, project, planner_user, material):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        item.qty_needed_total = Decimal("200")
        with pytest.raises(ValidationError, match="已上报的采购计划不允许修改业务字段"):
            item.save()


@pytest.mark.django_db
class TestProcurementPlanItemDemandLink:
    def test_link_creation(self, project, planner_user, material, submitted_demand_plan):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        plan_item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        demand_item = submitted_demand_plan.items.first()
        link = ProcurementPlanItemDemandLink.objects.create(
            procurement_plan_item=plan_item,
            demand_plan_item=demand_item,
            allocated_qty=Decimal("100"),
        )
        assert link.pk is not None
        assert link.allocated_qty == Decimal("100")

    def test_link_str_representation(self, project, planner_user, material, submitted_demand_plan):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        plan_item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("50"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("50"),
            unit="米",
        )
        demand_item = submitted_demand_plan.items.first()
        link = ProcurementPlanItemDemandLink.objects.create(
            procurement_plan_item=plan_item,
            demand_plan_item=demand_item,
            allocated_qty=Decimal("50"),
        )
        s = str(link)
        assert "50" in s
