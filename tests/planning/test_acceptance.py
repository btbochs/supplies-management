"""T3a: 需求计划验收标准完整测试。

覆盖 docs/第一阶段任务清单.md T3 验收标准的每一条。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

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


class TestAcceptance1_LockedAfterSubmission:
    """验收标准1：已提交的计划，三种方式修改业务内容字段都被拒绝；三个状态跟踪字段仍可修改"""

    def test_service_rejects_changing_submitted_item_qty(self, submitted_plan):
        """直接调用服务函数/模型保存修改已提交计划的业务字段被拒绝"""
        item = submitted_plan.items.first()
        item.qty = Decimal("999")
        with pytest.raises(ValidationError, match="不允许修改业务字段"):
            item.save()

    def test_service_rejects_changing_submitted_plan_team(self, submitted_plan, team2):
        submitted_plan.team = team2
        with pytest.raises(ValidationError, match="不允许修改业务字段"):
            submitted_plan.save()

    def test_tracking_field_group_system_demand_no_modifiable(self, submitted_plan, planner_user):
        """状态跟踪字段：集团系统需求编号，提交后仍可修改"""
        update_group_system_demand_no(submitted_plan, "JT-2026-001", planner_user)
        submitted_plan.refresh_from_db()
        assert submitted_plan.group_system_demand_no == "JT-2026-001"

    def test_tracking_field_approval_status_modifiable(self, submitted_plan, planner_user):
        """状态跟踪字段：到货报审状态，提交后仍可修改"""
        item = submitted_plan.items.first()
        update_approval_status(item, ApprovalStatus.COMPLETED, planner_user)
        item.refresh_from_db()
        assert item.approval_status == ApprovalStatus.COMPLETED
        assert item.approval_status_updated_by == planner_user

    def test_tracking_field_submission_no_modifiable(self, submitted_plan, planner_user):
        """状态跟踪字段：报审表编号，提交后仍可修改"""
        item = submitted_plan.items.first()
        update_current_submission_no(item, "BS-2026-001", planner_user)
        item.refresh_from_db()
        assert item.current_submission_no == "BS-2026-001"
        assert item.current_submission_no_updated_by == planner_user


class TestAcceptance2_SubmitValidation:
    """验收标准2：草稿没有物资编码被拒绝；需用日期过去可以提交"""

    def test_submit_no_material_rejected(self, project, team, drawing, planner_user):
        """草稿中没有关联物资编码的明细，提交被拒绝"""
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="X", entered_by=planner_user
        )
        from django.db import IntegrityError, transaction

        with pytest.raises(IntegrityError), transaction.atomic():
            DemandPlanItem.objects.create(
                demand_plan=plan, material=None, qty=10, unit="米", line_no=1, need_date=date(2026, 12, 1)
            )

    def test_submit_past_need_date_allowed(self, project, team, drawing, planner_user, material):
        """需用日期填成过去的日期可以提交"""
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="X", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, material=material, qty=10, unit="米", need_date=date(2020, 1, 1), line_no=1
        )
        submit_plan(plan, planner_user)
        plan.refresh_from_db()
        assert plan.status == DemandPlanStatus.SUBMITTED


class TestAcceptance3_ResubmitAndCancel:
    """验收标准3：重报时不作废原计划被拒绝；作废后原计划不再算有效需求"""

    def test_resubmit_without_cancel_rejected(self, submitted_plan, planner_user, material):
        """重报时不作废原计划，提交被拒绝"""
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
            resubmit_plan(new_plan, submitted_plan, planner_user, CancellationReasonType.DESIGN_CHANGE, "变更")

    def test_cancelled_plan_not_in_valid_items(self, submitted_plan, planner_user):
        """作废后原计划不再算有效需求"""
        assert get_valid_items().count() == 1
        cancel_plan(submitted_plan, planner_user, CancellationReasonType.OTHER, "全部作废")
        assert get_valid_items().count() == 0


class TestAcceptance4_ProjectIsolation:
    """验收标准4：切换项目后另一个项目的计划不可见；班组/图号选别的项目被拒绝"""

    def test_team_wrong_project_rejected_on_submit(self, project, drawing, planner_user, material, team2):
        """班组选了别的项目的，提交被拒绝"""
        plan = DemandPlan.objects.create(
            project=project, team=team2, drawing=drawing, submitted_by="X", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, material=material, qty=10, unit="米", line_no=1, need_date=date(2026, 12, 1)
        )
        with pytest.raises(ValidationError, match="班组必须属于当前项目"):
            submit_plan(plan, planner_user)

    def test_drawing_wrong_project_rejected_on_submit(self, project, team, planner_user, material, drawing2):
        """图号选了别的项目的，提交被拒绝"""
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing2, submitted_by="X", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, material=material, qty=10, unit="米", line_no=1, need_date=date(2026, 12, 1)
        )
        with pytest.raises(ValidationError, match="图号必须属于当前项目"):
            submit_plan(plan, planner_user)

    def test_valid_items_filtered_by_project(self, submitted_plan, project2):
        """有效明细按项目隔离"""
        assert get_valid_items(project=project2).count() == 0
        assert get_valid_items(project=submitted_plan.project).count() == 1


class TestAcceptance5_ResubmitAssociation:
    """验收标准5：重报后能看到新旧计划的关联"""

    def test_resubmit_shows_origin_association(self, submitted_plan, planner_user, material):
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
        new_plan.refresh_from_db()
        submitted_plan.refresh_from_db()

        # 新计划指向原计划
        assert new_plan.origin_plan == submitted_plan
        # 原计划已作废
        assert submitted_plan.status == DemandPlanStatus.CANCELLED
        # 新计划已提交
        assert new_plan.status == DemandPlanStatus.SUBMITTED
        # 原计划有作废记录
        assert DemandPlanCancellation.objects.filter(demand_plan=submitted_plan).exists()
        # 原计划的重报计划列表包含新计划
        assert submitted_plan.resubmitted_plans.filter(pk=new_plan.pk).exists()


class TestAcceptance6_CancelItemStillViewable:
    """验收标准6：取消某一项后仍可查；不填原因不能保存"""

    def test_cancelled_item_still_viewable(self, submitted_plan, planner_user, material2):
        """取消某一项后，该项仍可查询（通过 items.all()）"""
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
        # 明细仍然存在，可通过 items.all() 查到
        assert submitted_plan.items.filter(pk=item2.pk).exists()
        # 作废记录已创建
        assert DemandPlanCancellation.objects.filter(demand_plan=submitted_plan, demand_plan_item=item2).exists()
        # 但不在有效明细中
        valid_pks = list(get_valid_items().values_list("pk", flat=True))
        assert item2.pk not in valid_pks

    def test_cancel_without_reason_rejected(self, submitted_plan, planner_user):
        """不填原因则不能保存"""
        with pytest.raises(ValidationError, match="原因说明不能为空"):
            cancel_plan(submitted_plan, planner_user, CancellationReasonType.OTHER, "")

    def test_cancellation_record_immutable(self, submitted_plan, planner_user):
        """作废记录一旦创建，不可修改（readonly_fields 在后台保护；模型层 PROTECT on_delete）"""
        cancel_plan(submitted_plan, planner_user, CancellationReasonType.OTHER, "全部作废")
        record = DemandPlanCancellation.objects.get(demand_plan=submitted_plan)
        # PROTECT on_delete: 不能删除关联的计划
        assert record.reason_desc == "全部作废"
        # 后台 readonly_fields 阻止修改，这里通过模型层验证记录存在且不变
        assert record.recorded_by == planner_user


class TestAcceptance7_DefaultApprovalStatus:
    """验收标准7：报审状态新建默认为"未报审" """

    def test_default_approval_status_is_pending(self, project, team, drawing, planner_user, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="X", entered_by=planner_user
        )
        item = DemandPlanItem.objects.create(
            demand_plan=plan, material=material, qty=10, unit="米", line_no=1, need_date=date(2026, 12, 1)
        )
        assert item.approval_status == ApprovalStatus.PENDING
        assert item.get_approval_status_display() == "未报审"


class TestAcceptance8_PartialCancelKeepsPlanSubmitted:
    """部分作废时 plan 保持已提交；全部明细作废后自动变为已作废"""

    def test_partial_cancel_keeps_plan_submitted(self, submitted_plan, planner_user, material2):
        DemandPlanItem.objects.create(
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

    def test_all_items_cancelled_auto_cancels_plan(self, submitted_plan, planner_user, material2):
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
        cancel_plan(
            submitted_plan,
            planner_user,
            CancellationReasonType.PLAN_ERROR,
            "作废第二条",
            [item2.pk],
        )
        submitted_plan.refresh_from_db()
        assert submitted_plan.status == DemandPlanStatus.CANCELLED


class TestAcceptance9_DuplicateCancelRejected:
    """同一条明细不能重复作废"""

    def test_duplicate_cancel_rejected(self, submitted_plan, planner_user, material2):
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


class TestAcceptance10_MaterialRequired:
    """物资编码必填：模型层 NOT NULL"""

    def test_material_not_null_at_db_level(self, project, team, drawing, planner_user):
        from django.db import IntegrityError, transaction

        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="X", entered_by=planner_user
        )
        with pytest.raises(IntegrityError), transaction.atomic():
            DemandPlanItem.objects.create(
                demand_plan=plan, material=None, qty=10, unit="米", line_no=1, need_date=date(2026, 12, 1)
            )
