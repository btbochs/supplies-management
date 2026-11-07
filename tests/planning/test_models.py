"""T3a: 需求计划模型测试。"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.planning.models import (
    ApprovalStatus,
    DemandPlan,
    DemandPlanStatus,
)

pytestmark = pytest.mark.django_db


class TestPlanNo:
    def test_auto_generated(self, draft_plan):
        assert draft_plan.plan_no.startswith("XQ")
        assert len(draft_plan.plan_no) == 8

    def test_unique(self, project, team, drawing, planner_user):
        p1 = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="A", entered_by=planner_user
        )
        p2 = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="B", entered_by=planner_user
        )
        assert p1.plan_no != p2.plan_no

    def test_format(self, draft_plan):
        num_part = draft_plan.plan_no[2:]
        assert num_part.isdigit()
        assert len(num_part) == 6


class TestDefaultValues:
    def test_status_default_draft(self, project, team, drawing, planner_user):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="X", entered_by=planner_user
        )
        assert plan.status == DemandPlanStatus.DRAFT

    def test_approval_status_default_pending(self, draft_plan):
        item = draft_plan.items.first()
        assert item.approval_status == ApprovalStatus.PENDING


class TestSaveLocking:
    def test_draft_can_modify_business_fields(self, draft_plan, team2):
        draft_plan.team = team2
        draft_plan.save()
        draft_plan.refresh_from_db()
        assert draft_plan.team == team2

    def test_submitted_cannot_modify_team(self, submitted_plan, team2):
        submitted_plan.team = team2
        with pytest.raises(ValidationError, match="不允许修改业务字段"):
            submitted_plan.save()

    def test_submitted_cannot_modify_drawing(self, submitted_plan, drawing2):
        submitted_plan.drawing = drawing2
        with pytest.raises(ValidationError, match="不允许修改业务字段"):
            submitted_plan.save()

    def test_submitted_cannot_modify_submitted_by(self, submitted_plan):
        submitted_plan.submitted_by = "新人"
        with pytest.raises(ValidationError, match="不允许修改业务字段"):
            submitted_plan.save()

    def test_submitted_cannot_modify_remark(self, submitted_plan):
        submitted_plan.remark = "新备注"
        with pytest.raises(ValidationError, match="不允许修改业务字段"):
            submitted_plan.save()

    def test_submitted_can_modify_group_system_demand_no(self, submitted_plan):
        submitted_plan.group_system_demand_no = "JT-2026-001"
        submitted_plan.save()
        submitted_plan.refresh_from_db()
        assert submitted_plan.group_system_demand_no == "JT-2026-001"


class TestItemSaveLocking:
    def test_draft_item_can_modify(self, draft_plan):
        item = draft_plan.items.first()
        item.qty = 200
        item.save()
        item.refresh_from_db()
        assert item.qty == 200

    def test_submitted_item_cannot_modify_qty(self, submitted_plan):
        item = submitted_plan.items.first()
        item.qty = 200
        with pytest.raises(ValidationError, match="不允许修改业务字段"):
            item.save()

    def test_submitted_item_cannot_modify_material(self, submitted_plan, material2):
        item = submitted_plan.items.first()
        item.material = material2
        with pytest.raises(ValidationError, match="不允许修改业务字段"):
            item.save()

    def test_submitted_item_cannot_modify_declared_text(self, submitted_plan):
        item = submitted_plan.items.first()
        item.declared_text = "新文本"
        with pytest.raises(ValidationError, match="不允许修改业务字段"):
            item.save()

    def test_submitted_item_cannot_modify_unit(self, submitted_plan):
        item = submitted_plan.items.first()
        item.unit = "吨"
        with pytest.raises(ValidationError, match="不允许修改业务字段"):
            item.save()

    def test_submitted_item_can_modify_approval_status(self, submitted_plan):
        item = submitted_plan.items.first()
        item.approval_status = ApprovalStatus.COMPLETED
        item.save()
        item.refresh_from_db()
        assert item.approval_status == ApprovalStatus.COMPLETED

    def test_submitted_item_can_modify_submission_no(self, submitted_plan):
        item = submitted_plan.items.first()
        item.current_submission_no = "BS-2026-001"
        item.save()
        item.refresh_from_db()
        assert item.current_submission_no == "BS-2026-001"
