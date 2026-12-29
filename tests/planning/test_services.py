"""T3a: 需求计划服务函数测试。"""

from __future__ import annotations

from datetime import date

import pytest
from django.core.exceptions import ValidationError

from apps.planning.models import (
    ApprovalStatus,
    CancellationReasonType,
    DemandPlan,
    DemandPlanCancellation,
    DemandPlanItem,
    DemandPlanStatus,
)
from apps.planning.services.demand_plan import (
    cancel_plan,
    get_valid_items,
    resubmit_plan,
    submit_plan,
    update_approval_status,
    update_current_submission_no,
    update_group_system_demand_no,
)

pytestmark = pytest.mark.django_db


class TestSubmitPlan:
    def test_submit_success(self, draft_plan_with_material, planner_user):
        submit_plan(draft_plan_with_material, planner_user)
        draft_plan_with_material.refresh_from_db()
        assert draft_plan_with_material.status == DemandPlanStatus.SUBMITTED
        assert draft_plan_with_material.submit_date is not None

    def test_submit_generates_spec_snapshot(self, draft_plan_with_material, planner_user):
        submit_plan(draft_plan_with_material, planner_user)
        item = draft_plan_with_material.items.first()
        assert "无缝钢管" in item.spec_text_snapshot
        assert "Φ159×6" in item.spec_text_snapshot
        assert "20" in item.spec_text_snapshot
        assert "GB/T 8163-2018" in item.spec_text_snapshot

    def test_submit_already_submitted(self, submitted_plan, planner_user):
        with pytest.raises(ValidationError, match="只有草稿"):
            submit_plan(submitted_plan, planner_user)

    def test_submit_no_items(self, project, team, drawing, planner_user):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="X", entered_by=planner_user
        )
        with pytest.raises(ValidationError, match="至少需要一条明细"):
            submit_plan(plan, planner_user)

    def test_submit_zero_qty(self, project, team, drawing, planner_user, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="X", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, material=material, qty=0, unit="米", line_no=1, need_date=date(2026, 12, 1)
        )
        with pytest.raises(ValidationError, match="数量必须大于 0"):
            submit_plan(plan, planner_user)

    def test_submit_negative_qty(self, project, team, drawing, planner_user, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="X", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, material=material, qty=-5, unit="米", line_no=1, need_date=date(2026, 12, 1)
        )
        with pytest.raises(ValidationError, match="数量必须大于 0"):
            submit_plan(plan, planner_user)

    def test_submit_no_material_rejected_by_model(self, project, team, drawing, planner_user):
        """物资字段在模型层已改为必填（NOT NULL），无法创建无物资的明细。"""
        from django.db import IntegrityError, transaction

        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="X", entered_by=planner_user
        )
        with pytest.raises(IntegrityError), transaction.atomic():
            DemandPlanItem.objects.create(
                demand_plan=plan, material=None, qty=10, unit="米", line_no=1, need_date=date(2026, 12, 1)
            )

    def test_submit_team_wrong_project(self, project, drawing, planner_user, material, team2):
        plan = DemandPlan.objects.create(
            project=project, team=team2, drawing=drawing, submitted_by="X", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, material=material, qty=10, unit="米", line_no=1, need_date=date(2026, 12, 1)
        )
        with pytest.raises(ValidationError, match="班组必须属于当前项目"):
            submit_plan(plan, planner_user)

    def test_submit_drawing_wrong_project(self, project, team, planner_user, material, drawing2):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing2, submitted_by="X", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, material=material, qty=10, unit="米", line_no=1, need_date=date(2026, 12, 1)
        )
        with pytest.raises(ValidationError, match="图号必须属于当前项目"):
            submit_plan(plan, planner_user)

    def test_submit_past_need_date_allowed(self, project, team, drawing, planner_user, material):
        from datetime import date

        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="X", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, material=material, qty=10, unit="米", need_date=date(2020, 1, 1), line_no=1
        )
        submit_plan(plan, planner_user)
        plan.refresh_from_db()
        assert plan.status == DemandPlanStatus.SUBMITTED


class TestCancelPlan:
    def test_cancel_entire_plan(self, submitted_plan, planner_user):
        cancel_plan(
            submitted_plan,
            planner_user,
            CancellationReasonType.DESIGN_CHANGE,
            "设计变更，全部作废",
        )
        submitted_plan.refresh_from_db()
        assert submitted_plan.status == DemandPlanStatus.CANCELLED
        assert DemandPlanCancellation.objects.filter(demand_plan=submitted_plan).count() == 1

    def test_cancel_partial_items(self, submitted_plan, planner_user, material2):
        item2 = DemandPlanItem.objects.create(
            demand_plan=submitted_plan, material=material2, qty=50, unit="kg", line_no=2, need_date=date(2026, 12, 1)
        )
        cancel_plan(
            submitted_plan,
            planner_user,
            CancellationReasonType.PLAN_ERROR,
            "计划错误，作废第二条",
            [item2.pk],
        )
        submitted_plan.refresh_from_db()
        assert submitted_plan.status == DemandPlanStatus.SUBMITTED
        assert DemandPlanCancellation.objects.filter(demand_plan=submitted_plan).count() == 1

    def test_cancel_all_items_auto_cancels_plan(self, submitted_plan, planner_user, material2):
        item2 = DemandPlanItem.objects.create(
            demand_plan=submitted_plan, material=material2, qty=50, unit="kg", line_no=2, need_date=date(2026, 12, 1)
        )
        first_item = submitted_plan.items.first()
        cancel_plan(
            submitted_plan,
            planner_user,
            CancellationReasonType.PLAN_ERROR,
            "作废第一条",
            [first_item.pk],
        )
        submitted_plan.refresh_from_db()
        assert submitted_plan.status == DemandPlanStatus.SUBMITTED

        cancel_plan(
            submitted_plan,
            planner_user,
            CancellationReasonType.PLAN_ERROR,
            "作废第二条",
            [item2.pk],
        )
        submitted_plan.refresh_from_db()
        assert submitted_plan.status == DemandPlanStatus.CANCELLED

    def test_cancel_empty_reason_rejected(self, submitted_plan, planner_user):
        with pytest.raises(ValidationError, match="原因说明不能为空"):
            cancel_plan(submitted_plan, planner_user, CancellationReasonType.OTHER, "")

    def test_cancel_duplicate_item_rejected(self, submitted_plan, planner_user, material2):
        DemandPlanItem.objects.create(
            demand_plan=submitted_plan, material=material2, qty=50, unit="kg", line_no=2, need_date=date(2026, 12, 1)
        )
        first_item = submitted_plan.items.first()
        cancel_plan(
            submitted_plan,
            planner_user,
            CancellationReasonType.PLAN_ERROR,
            "第一次作废",
            [first_item.pk],
        )
        with pytest.raises(ValidationError, match="已被作废"):
            cancel_plan(
                submitted_plan,
                planner_user,
                CancellationReasonType.PLAN_ERROR,
                "重复作废",
                [first_item.pk],
            )

    def test_cancel_already_cancelled_plan_rejected(self, submitted_plan, planner_user):
        cancel_plan(submitted_plan, planner_user, CancellationReasonType.OTHER, "全部作废")
        with pytest.raises(ValidationError, match="只有已提交或草稿"):
            cancel_plan(submitted_plan, planner_user, CancellationReasonType.OTHER, "再次作废")


class TestResubmitPlan:
    def test_resubmit_success(self, submitted_plan, planner_user, material):
        new_plan = DemandPlan.objects.create(
            project=submitted_plan.project,
            team=submitted_plan.team,
            drawing=submitted_plan.drawing,
            submitted_by="王五",
            entered_by=planner_user,
            origin_plan=submitted_plan,
        )
        DemandPlanItem.objects.create(
            demand_plan=new_plan, material=material, qty=200, unit="米", line_no=1, need_date=date(2026, 12, 1)
        )
        resubmit_plan(
            new_plan,
            submitted_plan,
            planner_user,
            CancellationReasonType.DESIGN_CHANGE,
            "设计变更，数量增加",
        )
        submitted_plan.refresh_from_db()
        new_plan.refresh_from_db()
        assert submitted_plan.status == DemandPlanStatus.CANCELLED
        assert new_plan.status == DemandPlanStatus.SUBMITTED

    def test_resubmit_without_cancel_rejected(self, submitted_plan, planner_user, material):
        new_plan = DemandPlan.objects.create(
            project=submitted_plan.project,
            team=submitted_plan.team,
            drawing=submitted_plan.drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=new_plan, material=material, qty=200, unit="米", line_no=1, need_date=date(2026, 12, 1)
        )
        with pytest.raises(ValidationError, match="origin_plan"):
            resubmit_plan(
                new_plan,
                submitted_plan,
                planner_user,
                CancellationReasonType.DESIGN_CHANGE,
                "设计变更",
            )


class TestUpdateTrackingFields:
    def test_update_group_system_demand_no(self, submitted_plan, planner_user):
        update_group_system_demand_no(submitted_plan, "JT-2026-001", planner_user)
        submitted_plan.refresh_from_db()
        assert submitted_plan.group_system_demand_no == "JT-2026-001"

    def test_update_group_system_demand_no_draft_rejected(self, draft_plan_with_material, planner_user):
        with pytest.raises(ValidationError, match="只有已提交"):
            update_group_system_demand_no(draft_plan_with_material, "JT-2026-001", planner_user)

    def test_update_approval_status(self, submitted_plan, planner_user):
        item = submitted_plan.items.first()
        update_approval_status(item, ApprovalStatus.COMPLETED, planner_user)
        item.refresh_from_db()
        assert item.approval_status == ApprovalStatus.COMPLETED
        assert item.approval_status_updated_by == planner_user
        assert item.approval_status_updated_at is not None

    def test_update_approval_status_invalid_value(self, submitted_plan, planner_user):
        item = submitted_plan.items.first()
        with pytest.raises(ValidationError, match="无效的报审状态"):
            update_approval_status(item, "invalid_status", planner_user)

    def test_update_approval_status_draft_rejected(self, draft_plan_with_material, planner_user):
        item = draft_plan_with_material.items.first()
        with pytest.raises(ValidationError, match="只有已提交"):
            update_approval_status(item, ApprovalStatus.COMPLETED, planner_user)

    def test_update_current_submission_no(self, submitted_plan, planner_user):
        item = submitted_plan.items.first()
        update_current_submission_no(item, "BS-2026-001", planner_user)
        item.refresh_from_db()
        assert item.current_submission_no == "BS-2026-001"
        assert item.current_submission_no_updated_by == planner_user
        assert item.current_submission_no_updated_at is not None

    def test_update_current_submission_no_draft_rejected(self, draft_plan_with_material, planner_user):
        item = draft_plan_with_material.items.first()
        with pytest.raises(ValidationError, match="只有已提交"):
            update_current_submission_no(item, "BS-2026-001", planner_user)


class TestValidItems:
    def test_valid_items_excludes_cancelled_plan(self, submitted_plan, planner_user):
        cancel_plan(submitted_plan, planner_user, CancellationReasonType.OTHER, "全部作废")
        assert get_valid_items().count() == 0

    def test_valid_items_excludes_cancelled_items(self, submitted_plan, planner_user, material2):
        item2 = DemandPlanItem.objects.create(
            demand_plan=submitted_plan, material=material2, qty=50, unit="kg", line_no=2, need_date=date(2026, 12, 1)
        )
        cancel_plan(
            submitted_plan,
            planner_user,
            CancellationReasonType.PLAN_ERROR,
            "作废第二条",
            [item2.pk],
        )
        valid = get_valid_items()
        assert valid.count() == 1
        assert valid.first().material.variety.name == "无缝钢管"

    def test_valid_items_filters_by_project(self, submitted_plan, project2):
        assert get_valid_items(project=project2).count() == 0
        assert get_valid_items(project=submitted_plan.project).count() == 1

    def test_valid_items_excludes_draft(self, draft_plan_with_material):
        assert get_valid_items().count() == 0
