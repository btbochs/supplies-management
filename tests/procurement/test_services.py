"""T5a: 采购计划服务层测试。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from apps.core.models import TeamDiscipline
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import cancel_plan, submit_plan
from apps.procurement.models import ProcurementPlan, ProcurementPlanStatus
from apps.procurement.services.procurement_plan import (
    ProcurementPlanError,
    create_procurement_plan_from_demands,
    get_allocated_qty_for_demand_item,
    get_cancelled_source_warnings,
    get_demand_item_procurement_summary,
    get_pending_demand_items,
    mark_completed,
    mark_reported,
    save_plan_allocations,
    update_group_system_no,
    void_plan,
)


@pytest.mark.django_db
class TestGetPendingDemandItems:
    def test_returns_submitted_plan_items(self, project, submitted_demand_plan, planner_user):
        items = get_pending_demand_items(project)
        assert len(items) == 1
        assert items[0]["demand_item"].demand_plan == submitted_demand_plan
        assert items[0]["qty_pending"] == Decimal("100")

    def test_excludes_draft_plan_items(self, project, draft_demand_plan, planner_user):
        items = get_pending_demand_items(project)
        assert len(items) == 0

    def test_excludes_fully_cancelled_plan_items(self, project, team_civil, drawing, planner_user, material):
        plan = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, planner_user)
        cancel_plan(
            plan,
            planner_user,
            reason_type="plan_error",
            reason_desc="测试作废",
            item_ids=None,
        )
        items = get_pending_demand_items(project)
        assert len(items) == 0

    def test_excludes_partially_cancelled_item(self, project, team_civil, drawing, planner_user, material):
        plan = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        item1 = DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        item2 = DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=2,
            material=material,
            qty=Decimal("50"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, planner_user)
        cancel_plan(
            plan,
            planner_user,
            reason_type="plan_error",
            reason_desc="测试部分作废",
            item_ids=[item1.pk],
        )
        items = get_pending_demand_items(project)
        assert len(items) == 1
        assert items[0]["demand_item"].pk == item2.pk

    def test_subtracts_allocated_qty(self, project, submitted_demand_plan, planner_user):
        demand_item = submitted_demand_plan.items.first()
        create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])
        items = get_pending_demand_items(project)
        assert len(items) == 0

    def test_partial_allocation_reduces_pending(self, project, team_civil, drawing, planner_user, material):
        plan = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        item = DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, planner_user)
        procurement_plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        procurement_plan.items.all().update(qty_needed_total=Decimal("60"), qty_to_purchase=Decimal("60"))
        from apps.procurement.models import ProcurementPlanItemDemandLink

        ProcurementPlanItemDemandLink.objects.filter(procurement_plan_item__procurement_plan=procurement_plan).update(
            allocated_qty=Decimal("60")
        )

        items = get_pending_demand_items(project)
        assert len(items) == 1
        assert items[0]["qty_pending"] == Decimal("40")

    def test_project_isolation(self, project, project2, submitted_demand_plan, planner_user):
        items_p1 = get_pending_demand_items(project)
        items_p2 = get_pending_demand_items(project2)
        assert len(items_p1) == 1
        assert len(items_p2) == 0


@pytest.mark.django_db
class TestGetAllocatedQty:
    def test_zero_when_no_allocation(self, submitted_demand_plan):
        item = submitted_demand_plan.items.first()
        assert get_allocated_qty_for_demand_item(item) == Decimal("0")

    def test_returns_allocated_sum(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        create_procurement_plan_from_demands(project, planner_user, [item.pk])
        assert get_allocated_qty_for_demand_item(item) == Decimal("100")

    def test_excludes_voided_plan(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        void_plan(plan, "测试作废", planner_user)
        assert get_allocated_qty_for_demand_item(item) == Decimal("0")

    def test_exclude_plan_parameter(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        assert get_allocated_qty_for_demand_item(item, exclude_plan=plan) == Decimal("0")
        assert get_allocated_qty_for_demand_item(item) == Decimal("100")


@pytest.mark.django_db
class TestCreateProcurementPlanFromDemands:
    def test_creates_draft_plan(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        assert plan.status == ProcurementPlanStatus.DRAFT
        assert plan.plan_no.startswith("CG")
        assert plan.project == project
        assert plan.created_by == planner_user

    def test_creates_item_with_correct_qty(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        assert plan.items.count() == 1
        plan_item = plan.items.first()
        assert plan_item.qty_needed_total == Decimal("100")
        assert plan_item.qty_to_purchase == Decimal("100")
        assert plan_item.qty_from_stock == Decimal("0")
        assert plan_item.unit == "米"

    def test_groups_by_material_and_discipline(
        self,
        project,
        submitted_demand_plan,
        submitted_demand_plan_installation,
        planner_user,
    ):
        item1 = submitted_demand_plan.items.first()
        item2 = submitted_demand_plan_installation.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item1.pk, item2.pk])
        assert plan.items.count() == 2
        civil_item = plan.items.filter(discipline=TeamDiscipline.CIVIL).first()
        install_item = plan.items.filter(discipline=TeamDiscipline.INSTALLATION).first()
        assert civil_item.qty_needed_total == Decimal("100")
        assert install_item.qty_needed_total == Decimal("50")

    def test_merges_same_material_same_discipline(self, project, team_civil, drawing, planner_user, material):
        plan1 = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        item1 = DemandPlanItem.objects.create(
            demand_plan=plan1,
            line_no=1,
            material=material,
            qty=Decimal("60"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan1, planner_user)

        plan2 = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        item2 = DemandPlanItem.objects.create(
            demand_plan=plan2,
            line_no=1,
            material=material,
            qty=Decimal("40"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan2, planner_user)

        proc_plan = create_procurement_plan_from_demands(project, planner_user, [item1.pk, item2.pk])
        assert proc_plan.items.count() == 1
        plan_item = proc_plan.items.first()
        assert plan_item.qty_needed_total == Decimal("100")
        assert plan_item.demand_links.count() == 2

    def test_rejects_team_without_discipline(self, project, team_no_discipline, drawing, planner_user, material):
        plan = DemandPlan.objects.create(
            project=project,
            team=team_no_discipline,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        item = DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, planner_user)
        with pytest.raises(ProcurementPlanError, match="未设置专业"):
            create_procurement_plan_from_demands(project, planner_user, [item.pk])

    def test_error_message_includes_team_name_and_plan_no(
        self, project, team_no_discipline, drawing, planner_user, material
    ):
        plan = DemandPlan.objects.create(
            project=project,
            team=team_no_discipline,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        item = DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, planner_user)
        try:
            create_procurement_plan_from_demands(project, planner_user, [item.pk])
            pytest.fail("应该抛出异常")
        except ProcurementPlanError as e:
            msg = str(e)
            assert "无专业班组" in msg
            assert plan.plan_no in msg

    def test_rejects_empty_demand_item_ids(self, project, planner_user):
        with pytest.raises(ProcurementPlanError, match="请至少选择"):
            create_procurement_plan_from_demands(project, planner_user, [])

    def test_rejects_draft_plan_items(self, project, draft_demand_plan, planner_user):
        item = draft_demand_plan.items.first()
        with pytest.raises(ProcurementPlanError, match="不是有效明细"):
            create_procurement_plan_from_demands(project, planner_user, [item.pk])

    def test_rejects_fully_allocated_items(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        create_procurement_plan_from_demands(project, planner_user, [item.pk])
        with pytest.raises(ProcurementPlanError, match="均无可汇总数量"):
            create_procurement_plan_from_demands(project, planner_user, [item.pk])

    def test_creates_demand_links(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        plan_item = plan.items.first()
        links = plan_item.demand_links.all()
        assert links.count() == 1
        assert links[0].demand_plan_item == item
        assert links[0].allocated_qty == Decimal("100")

    def test_unit_is_material_base_unit(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        plan_item = plan.items.first()
        assert plan_item.unit == "米"

    def test_line_no_starts_from_1(
        self,
        project,
        submitted_demand_plan,
        submitted_demand_plan_installation,
        planner_user,
    ):
        item1 = submitted_demand_plan.items.first()
        item2 = submitted_demand_plan_installation.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item1.pk, item2.pk])
        line_nos = list(plan.items.order_by("line_no").values_list("line_no", flat=True))
        assert line_nos == [1, 2]


@pytest.mark.django_db
class TestSavePlanAllocations:
    def test_save_and_renumber(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])

        items_data = [
            {
                "material_id": item.material_id,
                "discipline": TeamDiscipline.CIVIL,
                "unit": "米",
                "remark": "测试备注",
                "allocations": [
                    {"demand_plan_item_id": item.pk, "allocated_qty": Decimal("80")},
                ],
            }
        ]
        save_plan_allocations(plan, items_data, planner_user)
        plan.refresh_from_db()
        plan_item = plan.items.first()
        assert plan_item.line_no == 1
        assert plan_item.qty_needed_total == Decimal("80")
        assert plan_item.qty_to_purchase == Decimal("80")
        assert plan_item.remark == "测试备注"

    def test_rejects_zero_allocation(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        items_data = [
            {
                "material_id": item.material_id,
                "discipline": TeamDiscipline.CIVIL,
                "unit": "米",
                "allocations": [
                    {"demand_plan_item_id": item.pk, "allocated_qty": Decimal("0")},
                ],
            }
        ]
        with pytest.raises(ProcurementPlanError, match="纳入数量必须大于 0"):
            save_plan_allocations(plan, items_data, planner_user)

    def test_rejects_over_allocation(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        items_data = [
            {
                "material_id": item.material_id,
                "discipline": TeamDiscipline.CIVIL,
                "unit": "米",
                "allocations": [
                    {"demand_plan_item_id": item.pk, "allocated_qty": Decimal("150")},
                ],
            }
        ]
        with pytest.raises(ProcurementPlanError, match="超过可用数量"):
            save_plan_allocations(plan, items_data, planner_user)

    def test_rejects_non_draft_plan(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        items_data = [
            {
                "material_id": item.material_id,
                "discipline": TeamDiscipline.CIVIL,
                "unit": "米",
                "allocations": [
                    {"demand_plan_item_id": item.pk, "allocated_qty": Decimal("50")},
                ],
            }
        ]
        with pytest.raises(ProcurementPlanError, match="只有草稿状态"):
            save_plan_allocations(plan, items_data, planner_user)

    def test_rejects_empty_items(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        with pytest.raises(ProcurementPlanError, match="至少需要一条明细"):
            save_plan_allocations(plan, [], planner_user)

    def test_considers_own_plan_allocation(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        items_data = [
            {
                "material_id": item.material_id,
                "discipline": TeamDiscipline.CIVIL,
                "unit": "米",
                "allocations": [
                    {"demand_plan_item_id": item.pk, "allocated_qty": Decimal("100")},
                ],
            }
        ]
        save_plan_allocations(plan, items_data, planner_user)
        plan_item = plan.items.first()
        assert plan_item.qty_needed_total == Decimal("100")


@pytest.mark.django_db
class TestMarkReported:
    def test_draft_to_reported(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, group_system_no="JT-2026-001", user=planner_user)
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.REPORTED
        assert plan.group_system_no == "JT-2026-001"
        assert plan.group_system_no_updated_by == planner_user
        assert plan.group_system_no_updated_at is not None

    def test_rejects_non_draft(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        with pytest.raises(ProcurementPlanError, match="只有草稿状态"):
            mark_reported(plan, user=planner_user)

    def test_rejects_empty_plan(self, project, planner_user):
        plan = ProcurementPlan.objects.create(project=project, created_by=planner_user)
        with pytest.raises(ProcurementPlanError, match="至少需要一条明细"):
            mark_reported(plan, user=planner_user)

    def test_group_system_no_optional(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.REPORTED
        assert plan.group_system_no == ""


@pytest.mark.django_db
class TestMarkCompleted:
    def test_reported_to_completed(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        mark_completed(plan)
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.COMPLETED

    def test_rejects_non_reported(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        with pytest.raises(ProcurementPlanError, match="只有已上报状态"):
            mark_completed(plan)


@pytest.mark.django_db
class TestVoidPlan:
    def test_void_releases_allocation(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        assert get_allocated_qty_for_demand_item(item) == Decimal("100")
        void_plan(plan, "项目取消", planner_user)
        assert get_allocated_qty_for_demand_item(item) == Decimal("0")

    def test_void_sets_fields(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        void_plan(plan, "项目取消", planner_user)
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.VOIDED
        assert plan.void_reason == "项目取消"
        assert plan.voided_by == planner_user
        assert plan.voided_at is not None

    def test_rejects_already_voided(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        void_plan(plan, "项目取消", planner_user)
        with pytest.raises(ProcurementPlanError, match="已作废"):
            void_plan(plan, "再次作废", planner_user)

    def test_rejects_draft(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        with pytest.raises(ProcurementPlanError, match="草稿状态的采购计划请删除"):
            void_plan(plan, "测试", planner_user)

    def test_rejects_empty_reason(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        with pytest.raises(ProcurementPlanError, match="作废原因不能为空"):
            void_plan(plan, "", planner_user)

    def test_rejects_whitespace_only_reason(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        with pytest.raises(ProcurementPlanError, match="作废原因不能为空"):
            void_plan(plan, "   ", planner_user)

    def test_void_allows_new_procurement_plan_for_same_demands(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        void_plan(plan, "项目取消", planner_user)
        plan2 = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        assert plan2.items.count() == 1
        assert plan2.items.first().qty_needed_total == Decimal("100")


@pytest.mark.django_db
class TestUpdateGroupSystemNo:
    def test_update_on_reported_plan(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        update_group_system_no(plan, "JT-2026-999", planner_user)
        plan.refresh_from_db()
        assert plan.group_system_no == "JT-2026-999"
        assert plan.group_system_no_updated_by == planner_user
        assert plan.group_system_no_updated_at is not None

    def test_update_on_draft_plan(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        update_group_system_no(plan, "JT-DRAFT", planner_user)
        plan.refresh_from_db()
        assert plan.group_system_no == "JT-DRAFT"

    def test_rejects_voided_plan(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        void_plan(plan, "测试", planner_user)
        with pytest.raises(ProcurementPlanError, match="已作废"):
            update_group_system_no(plan, "JT-NOPE", planner_user)


@pytest.mark.django_db
class TestCancelledSourceWarnings:
    def test_no_warnings_when_source_valid(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        warnings = get_cancelled_source_warnings(plan)
        assert len(warnings) == 0

    def test_warning_when_demand_plan_cancelled(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        cancel_plan(
            submitted_demand_plan,
            planner_user,
            reason_type="design_change",
            reason_desc="设计变更",
            item_ids=None,
        )
        warnings = get_cancelled_source_warnings(plan)
        assert len(warnings) == 1
        assert warnings[0]["plan_no"] == submitted_demand_plan.plan_no

    def test_warning_when_demand_item_partially_cancelled(self, project, team_civil, drawing, planner_user, material):
        dp = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        item1 = DemandPlanItem.objects.create(
            demand_plan=dp,
            line_no=1,
            material=material,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        item2 = DemandPlanItem.objects.create(
            demand_plan=dp,
            line_no=2,
            material=material,
            qty=Decimal("50"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(dp, planner_user)
        proc_plan = create_procurement_plan_from_demands(project, planner_user, [item1.pk, item2.pk])
        mark_reported(proc_plan, user=planner_user)
        cancel_plan(
            dp,
            planner_user,
            reason_type="plan_error",
            reason_desc="部分作废",
            item_ids=[item1.pk],
        )
        warnings = get_cancelled_source_warnings(proc_plan)
        assert len(warnings) == 1
        assert warnings[0]["demand_item"].pk == item1.pk

    def test_no_warnings_for_draft_plan(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        warnings = get_cancelled_source_warnings(plan)
        assert len(warnings) == 0


@pytest.mark.django_db
class TestGetDemandItemProcurementSummary:
    def test_no_procurement(self, submitted_demand_plan):
        item = submitted_demand_plan.items.first()
        summary = get_demand_item_procurement_summary(item)
        assert summary["total_allocated"] == Decimal("0")
        assert summary["qty"] == Decimal("100")
        assert summary["plan_numbers"] == []

    def test_with_procurement(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        summary = get_demand_item_procurement_summary(item)
        assert summary["total_allocated"] == Decimal("100")
        assert summary["qty"] == Decimal("100")
        assert plan.plan_no in summary["plan_numbers"]

    def test_excludes_voided_plan(self, project, submitted_demand_plan, planner_user):
        item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item.pk])
        mark_reported(plan, user=planner_user)
        void_plan(plan, "测试", planner_user)
        summary = get_demand_item_procurement_summary(item)
        assert summary["total_allocated"] == Decimal("0")
