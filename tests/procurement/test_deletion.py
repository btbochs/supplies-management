"""T5a: 采购计划删除集成测试。"""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.core.models import DeletionLog
from apps.core.services.deletion import delete_with_reason
from apps.procurement.models import ProcurementPlan
from apps.procurement.services.procurement_plan import (
    create_procurement_plan_from_demands,
    get_allocated_qty_for_demand_item,
    mark_reported,
)


@pytest.mark.django_db
class TestProcurementPlanDeletion:
    def test_delete_draft_plan(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        assert get_allocated_qty_for_demand_item(item) == Decimal("100")
        delete_with_reason(plan, planner_user, "测试删除草稿")
        assert not ProcurementPlan.objects.filter(pk=plan.pk).exists()
        assert get_allocated_qty_for_demand_item(item) == Decimal("0")
        assert DeletionLog.objects.filter(object_type="ProcurementPlan").exists()

    def test_delete_draft_releases_allocations(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        delete_with_reason(plan, planner_user, "释放分摊测试")
        assert get_allocated_qty_for_demand_item(item) == Decimal("0")

    def test_rejects_deleting_reported_plan(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        with pytest.raises(ValueError, match="已上报、已完成或已作废的采购计划不可删除"):
            delete_with_reason(plan, planner_user, "尝试删除已上报计划")

    def test_rejects_deleting_completed_plan(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        from apps.procurement.services.procurement_plan import mark_completed

        mark_completed(plan)
        with pytest.raises(ValueError, match="已上报、已完成或已作废的采购计划不可删除"):
            delete_with_reason(plan, planner_user, "尝试删除已完成计划")

    def test_keeper_cannot_delete(self, project, submitted_demand_plan, planner_user, keeper_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        with pytest.raises(PermissionError, match="无权删除"):
            delete_with_reason(plan, keeper_user, "仓库管理员尝试删除")

    def test_info_admin_cannot_delete(self, project, submitted_demand_plan, planner_user, info_admin_user):
        """T5e：信息管理员对采购计划完全只读，不能删除。"""
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        with pytest.raises(PermissionError):
            delete_with_reason(plan, info_admin_user, "信息管理员删除")

    def test_deletion_log_snapshot(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        delete_with_reason(plan, planner_user, "快照测试")
        log = DeletionLog.objects.get(object_type="ProcurementPlan")
        assert log.object_name.startswith("采购计划 CG")
        assert log.snapshot["plan_no"] == plan.plan_no
        assert log.snapshot["item_count"] == 1
