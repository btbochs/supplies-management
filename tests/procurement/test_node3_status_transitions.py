"""T5a 节点3：状态流转、删除草稿、导出 Excel 视图测试。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.core.models import DeletionLog
from apps.procurement.models import (
    ProcurementPlan,
    ProcurementPlanStatus,
)
from apps.procurement.services.procurement_plan import (
    create_procurement_plan_from_demands,
    get_allocated_qty_for_demand_item,
    mark_completed,
    mark_reported,
    void_plan,
)


def _set_project(client, project):
    session = client.session
    session["current_project_id"] = project.id
    session.save()


def _create_plan_with_item(project, user, material, demand_plan, qty=Decimal("100")):
    item = demand_plan.items.first()
    plan = create_procurement_plan_from_demands(project, user, [item.pk])
    return plan


@pytest.mark.django_db
class TestMarkReported:
    """标记已上报测试。"""

    def test_planner_can_mark_reported(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)

        response = client.post(reverse("procurement:plan_report", args=[plan.pk]), {"group_system_no": "JT-001"})
        assert response.status_code == 302
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.REPORTED
        assert plan.group_system_no == "JT-001"

    def test_info_admin_cannot_mark_reported(
        self, client, info_admin_user, project, planner_user, submitted_demand_plan, material
    ):
        """T5e：信息管理员对采购计划完全只读。"""
        _set_project(client, project)
        client.force_login(info_admin_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)

        response = client.post(reverse("procurement:plan_report", args=[plan.pk]), {})
        assert response.status_code == 403
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.DRAFT

    def test_keeper_cannot_mark_reported(
        self, client, keeper_user, project, planner_user, submitted_demand_plan, material
    ):
        _set_project(client, project)
        client.force_login(keeper_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)

        response = client.post(reverse("procurement:plan_report", args=[plan.pk]), {})
        assert response.status_code == 403

    def test_mark_reported_rejects_non_draft(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.post(reverse("procurement:plan_report", args=[plan.pk]), {})
        assert response.status_code == 200
        assert "只有草稿状态" in response.content.decode()

    def test_mark_reported_validation_no_items(self, client, planner_user, project, user):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.DRAFT
        )

        response = client.post(reverse("procurement:plan_report", args=[plan.pk]), {})
        assert response.status_code == 200
        assert "至少需要一条明细" in response.content.decode()
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.DRAFT

    def test_mark_reported_group_no_preserved(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)

        response = client.post(reverse("procurement:plan_report", args=[plan.pk]), {"group_system_no": ""})
        assert response.status_code == 302
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.REPORTED

    def test_mark_reported_project_isolation(self, client, planner_user, project, project2, user):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = ProcurementPlan.objects.create(project=project2, created_by=user, status=ProcurementPlanStatus.DRAFT)

        response = client.post(reverse("procurement:plan_report", args=[plan.pk]), {})
        assert response.status_code == 404


@pytest.mark.django_db
class TestMarkCompleted:
    """标记已完成测试。"""

    def test_planner_can_mark_completed(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.post(reverse("procurement:plan_complete", args=[plan.pk]), {})
        assert response.status_code == 302
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.COMPLETED

    def test_info_admin_cannot_mark_completed(
        self, client, info_admin_user, project, planner_user, submitted_demand_plan, material
    ):
        """T5e：信息管理员对采购计划完全只读。"""
        _set_project(client, project)
        client.force_login(info_admin_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.post(reverse("procurement:plan_complete", args=[plan.pk]), {})
        assert response.status_code == 403
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.REPORTED

    def test_keeper_cannot_mark_completed(
        self, client, keeper_user, project, planner_user, submitted_demand_plan, material
    ):
        _set_project(client, project)
        client.force_login(keeper_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.post(reverse("procurement:plan_complete", args=[plan.pk]), {})
        assert response.status_code == 403

    def test_mark_completed_rejects_draft(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)

        response = client.post(reverse("procurement:plan_complete", args=[plan.pk]), {})
        assert response.status_code == 200
        assert "已上报状态" in response.content.decode()
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.DRAFT

    def test_mark_completed_rejects_completed(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)
        mark_completed(plan)

        response = client.post(reverse("procurement:plan_complete", args=[plan.pk]), {})
        assert response.status_code == 200
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.COMPLETED

    def test_mark_completed_project_isolation(self, client, planner_user, project, project2, user):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = ProcurementPlan.objects.create(project=project2, created_by=user, status=ProcurementPlanStatus.REPORTED)

        response = client.post(reverse("procurement:plan_complete", args=[plan.pk]), {})
        assert response.status_code == 404


@pytest.mark.django_db
class TestVoidPlan:
    """作废测试。"""

    def test_planner_can_void_reported(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)
        demand_item = submitted_demand_plan.items.first()
        assert get_allocated_qty_for_demand_item(demand_item) == Decimal("100")

        response = client.post(reverse("procurement:plan_void", args=[plan.pk]), {"reason": "采购取消"})
        assert response.status_code == 302
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.VOIDED
        assert plan.void_reason == "采购取消"
        assert get_allocated_qty_for_demand_item(demand_item) == Decimal("0")

    def test_info_admin_cannot_void(
        self, client, info_admin_user, project, planner_user, submitted_demand_plan, material
    ):
        """T5e：信息管理员对采购计划完全只读。"""
        _set_project(client, project)
        client.force_login(info_admin_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.post(reverse("procurement:plan_void", args=[plan.pk]), {"reason": "采购取消"})
        assert response.status_code == 403
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.REPORTED

    def test_keeper_cannot_void(self, client, keeper_user, project, planner_user, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(keeper_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.post(reverse("procurement:plan_void", args=[plan.pk]), {"reason": "采购取消"})
        assert response.status_code == 403

    def test_void_rejects_empty_reason(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.post(reverse("procurement:plan_void", args=[plan.pk]), {"reason": ""})
        assert response.status_code == 200
        assert "作废原因不能为空" in response.content.decode()
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.REPORTED

    def test_void_rejects_whitespace_reason(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.post(reverse("procurement:plan_void", args=[plan.pk]), {"reason": "   "})
        assert response.status_code == 200
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.REPORTED

    def test_void_rejects_draft(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)

        response = client.post(reverse("procurement:plan_void", args=[plan.pk]), {"reason": "测试"})
        assert response.status_code == 200
        assert "草稿" in response.content.decode()
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.DRAFT

    def test_void_rejects_already_voided(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)
        void_plan(plan, "第一次作废", planner_user)

        response = client.post(reverse("procurement:plan_void", args=[plan.pk]), {"reason": "再废一次"})
        assert response.status_code == 200
        assert "已作废" in response.content.decode()

    def test_void_completed_plan(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)
        mark_completed(plan)

        response = client.post(reverse("procurement:plan_void", args=[plan.pk]), {"reason": "项目取消"})
        assert response.status_code == 302
        plan.refresh_from_db()
        assert plan.status == ProcurementPlanStatus.VOIDED

    def test_void_releases_demand_allocations(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)
        demand_item = submitted_demand_plan.items.first()
        assert get_allocated_qty_for_demand_item(demand_item) > 0

        response = client.post(reverse("procurement:plan_void", args=[plan.pk]), {"reason": "释放测试"})
        assert response.status_code == 302
        assert get_allocated_qty_for_demand_item(demand_item) == Decimal("0")

    def test_void_project_isolation(self, client, planner_user, project, project2, user):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = ProcurementPlan.objects.create(project=project2, created_by=user, status=ProcurementPlanStatus.REPORTED)

        response = client.post(reverse("procurement:plan_void", args=[plan.pk]), {"reason": "隔离测试"})
        assert response.status_code == 404


@pytest.mark.django_db
class TestDeleteDraft:
    """删除草稿测试。"""

    def test_planner_can_delete_draft(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        demand_item = submitted_demand_plan.items.first()
        assert get_allocated_qty_for_demand_item(demand_item) == Decimal("100")

        response = client.post(reverse("procurement:plan_delete", args=[plan.pk]), {"reason": "测试删除"})
        assert response.status_code == 302
        assert not ProcurementPlan.objects.filter(pk=plan.pk).exists()
        assert DeletionLog.objects.filter(object_type="ProcurementPlan").exists()
        assert get_allocated_qty_for_demand_item(demand_item) == Decimal("0")

    def test_info_admin_cannot_delete_draft(
        self, client, info_admin_user, project, planner_user, submitted_demand_plan, material
    ):
        """T5e：信息管理员对采购计划完全只读，不能删除。"""
        _set_project(client, project)
        client.force_login(info_admin_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)

        response = client.post(reverse("procurement:plan_delete", args=[plan.pk]), {"reason": "信息管理员删除"})
        assert response.status_code == 403
        assert ProcurementPlan.objects.filter(pk=plan.pk).exists()

    def test_keeper_cannot_delete_draft(
        self, client, keeper_user, project, planner_user, submitted_demand_plan, material
    ):
        _set_project(client, project)
        client.force_login(keeper_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)

        response = client.post(reverse("procurement:plan_delete", args=[plan.pk]), {"reason": "仓库删除"})
        assert response.status_code == 403
        assert ProcurementPlan.objects.filter(pk=plan.pk).exists()

    def test_delete_rejects_empty_reason(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)

        response = client.post(reverse("procurement:plan_delete", args=[plan.pk]), {"reason": ""})
        assert response.status_code == 200
        assert ProcurementPlan.objects.filter(pk=plan.pk).exists()

    def test_delete_rejects_whitespace_reason(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)

        response = client.post(reverse("procurement:plan_delete", args=[plan.pk]), {"reason": "   "})
        assert response.status_code == 200
        assert ProcurementPlan.objects.filter(pk=plan.pk).exists()

    def test_delete_rejects_reported_plan(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.post(reverse("procurement:plan_delete", args=[plan.pk]), {"reason": "删已上报"})
        assert response.status_code == 403
        assert ProcurementPlan.objects.filter(pk=plan.pk).exists()

    def test_delete_rejects_completed_plan(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)
        mark_completed(plan)

        response = client.post(reverse("procurement:plan_delete", args=[plan.pk]), {"reason": "删已完成"})
        assert response.status_code == 403
        assert ProcurementPlan.objects.filter(pk=plan.pk).exists()

    def test_delete_writes_deletion_log(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        plan_no = plan.plan_no

        response = client.post(reverse("procurement:plan_delete", args=[plan.pk]), {"reason": "日志测试"})
        assert response.status_code == 302
        log = DeletionLog.objects.get(object_type="ProcurementPlan")
        assert plan_no in log.object_name
        assert log.reason == "日志测试"
        assert log.deleted_by == planner_user

    def test_delete_project_isolation(self, client, planner_user, project, project2, user):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = ProcurementPlan.objects.create(project=project2, created_by=user, status=ProcurementPlanStatus.DRAFT)

        response = client.post(reverse("procurement:plan_delete", args=[plan.pk]), {"reason": "隔离"})
        assert response.status_code == 404
        assert ProcurementPlan.objects.filter(pk=plan.pk).exists()


@pytest.mark.django_db
class TestExportExcel:
    """导出 Excel 测试。"""

    def test_planner_can_export(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.get(reverse("procurement:plan_export", args=[plan.pk]))
        assert response.status_code == 200
        assert response["Content-Type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        assert ".xlsx" in response["Content-Disposition"]

    def test_info_admin_can_export(
        self, client, info_admin_user, project, planner_user, submitted_demand_plan, material
    ):
        _set_project(client, project)
        client.force_login(info_admin_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.get(reverse("procurement:plan_export", args=[plan.pk]))
        assert response.status_code == 200

    def test_keeper_can_export_reported(
        self, client, keeper_user, project, planner_user, submitted_demand_plan, material
    ):
        from apps.core.models import PlannerKeeperLink

        PlannerKeeperLink.objects.create(planner=planner_user, keeper=keeper_user)
        _set_project(client, project)
        client.force_login(keeper_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.get(reverse("procurement:plan_export", args=[plan.pk]))
        assert response.status_code == 200

    def test_keeper_cannot_export_draft(
        self, client, keeper_user, project, planner_user, submitted_demand_plan, material
    ):
        from apps.core.models import PlannerKeeperLink

        PlannerKeeperLink.objects.create(planner=planner_user, keeper=keeper_user)
        _set_project(client, project)
        client.force_login(keeper_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)

        response = client.get(reverse("procurement:plan_export", args=[plan.pk]))
        assert response.status_code == 404

    def test_export_filename_format(self, client, planner_user, project, submitted_demand_plan, material):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.get(reverse("procurement:plan_export", args=[plan.pk]))
        disposition = response["Content-Disposition"]
        assert plan.plan_no in disposition
        assert ".xlsx" in disposition

    def test_export_content(self, client, planner_user, project, submitted_demand_plan, material):
        import io

        import openpyxl

        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.get(reverse("procurement:plan_export", args=[plan.pk]))
        wb = openpyxl.load_workbook(io.BytesIO(response.content))
        ws = wb.active

        headers = [ws.cell(1, c).value for c in range(1, 11)]
        assert headers == ["序号", "物资名称", "规格型号", "材质", "标准号", "单位", "数量", "专业", "需用日期", "备注"]

        assert ws.cell(2, 1).value == 1
        assert ws.cell(2, 2).value == material.variety.name
        assert ws.cell(2, 7).value == Decimal("100")

    def test_export_earliest_need_date(self, client, planner_user, project, team_civil, drawing, material):
        import io

        import openpyxl

        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan

        _set_project(client, project)
        client.force_login(planner_user)

        plan1 = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan1,
            line_no=1,
            material=material,
            qty=Decimal("50"),
            unit="米",
            need_date=date(2026, 12, 15),
        )
        submit_plan(plan1, planner_user)

        plan2 = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan2,
            line_no=1,
            material=material,
            qty=Decimal("50"),
            unit="米",
            need_date=date(2026, 11, 1),
        )
        submit_plan(plan2, planner_user)

        item1 = plan1.items.first()
        item2 = plan2.items.first()
        proc_plan = create_procurement_plan_from_demands(project, planner_user, [item1.pk, item2.pk])
        mark_reported(proc_plan, user=planner_user)

        response = client.get(reverse("procurement:plan_export", args=[proc_plan.pk]))
        wb = openpyxl.load_workbook(io.BytesIO(response.content))
        ws = wb.active
        need_date_val = ws.cell(2, 9).value
        assert "2026-11-01" in str(need_date_val)

    def test_export_formula_injection_protection(self, client, planner_user, project, team_civil, drawing, material):
        import io

        import openpyxl

        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan

        _set_project(client, project)
        client.force_login(planner_user)

        dp = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=dp,
            line_no=1,
            material=material,
            qty=Decimal("10"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(dp, planner_user)

        proc_plan = create_procurement_plan_from_demands(project, planner_user, [dp.items.first().pk])
        item = proc_plan.items.first()
        item.remark = "=SUM(1+1)"
        item.save()
        mark_reported(proc_plan, user=planner_user)

        response = client.get(reverse("procurement:plan_export", args=[proc_plan.pk]))
        wb = openpyxl.load_workbook(io.BytesIO(response.content))
        ws = wb.active
        remark_cell = ws.cell(2, 10)
        assert remark_cell.data_type == "s"
        assert remark_cell.value == "=SUM(1+1)"

    def test_export_formula_plus_prefix(self, client, planner_user, project, team_civil, drawing, material):
        import io

        import openpyxl

        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan

        _set_project(client, project)
        client.force_login(planner_user)

        dp = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=dp,
            line_no=1,
            material=material,
            qty=Decimal("10"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(dp, planner_user)

        proc_plan = create_procurement_plan_from_demands(project, planner_user, [dp.items.first().pk])
        item = proc_plan.items.first()
        item.remark = "+1"
        item.save()
        mark_reported(proc_plan, user=planner_user)

        response = client.get(reverse("procurement:plan_export", args=[proc_plan.pk]))
        wb = openpyxl.load_workbook(io.BytesIO(response.content))
        ws = wb.active
        remark_cell = ws.cell(2, 10)
        assert remark_cell.data_type == "s"
        assert remark_cell.value == "+1"

    def test_export_formula_minus_prefix(self, client, planner_user, project, team_civil, drawing, material):
        import io

        import openpyxl

        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan

        _set_project(client, project)
        client.force_login(planner_user)

        dp = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=dp,
            line_no=1,
            material=material,
            qty=Decimal("10"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(dp, planner_user)

        proc_plan = create_procurement_plan_from_demands(project, planner_user, [dp.items.first().pk])
        item = proc_plan.items.first()
        item.remark = "-1"
        item.save()
        mark_reported(proc_plan, user=planner_user)

        response = client.get(reverse("procurement:plan_export", args=[proc_plan.pk]))
        wb = openpyxl.load_workbook(io.BytesIO(response.content))
        ws = wb.active
        remark_cell = ws.cell(2, 10)
        assert remark_cell.data_type == "s"
        assert remark_cell.value == "-1"

    def test_export_formula_at_prefix(self, client, planner_user, project, team_civil, drawing, material):
        import io

        import openpyxl

        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan

        _set_project(client, project)
        client.force_login(planner_user)

        dp = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=dp,
            line_no=1,
            material=material,
            qty=Decimal("10"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(dp, planner_user)

        proc_plan = create_procurement_plan_from_demands(project, planner_user, [dp.items.first().pk])
        item = proc_plan.items.first()
        item.remark = "@A1"
        item.save()
        mark_reported(proc_plan, user=planner_user)

        response = client.get(reverse("procurement:plan_export", args=[proc_plan.pk]))
        wb = openpyxl.load_workbook(io.BytesIO(response.content))
        ws = wb.active
        remark_cell = ws.cell(2, 10)
        assert remark_cell.data_type == "s"
        assert remark_cell.value == "@A1"

    def test_export_project_isolation(self, client, planner_user, project, project2, user):
        _set_project(client, project)
        client.force_login(planner_user)
        plan = ProcurementPlan.objects.create(project=project2, created_by=user, status=ProcurementPlanStatus.REPORTED)

        response = client.get(reverse("procurement:plan_export", args=[plan.pk]))
        assert response.status_code == 404

    def test_export_same_material_different_discipline(
        self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation, material
    ):
        import io

        import openpyxl

        _set_project(client, project)
        client.force_login(planner_user)

        item1 = submitted_demand_plan.items.first()
        item2 = submitted_demand_plan_installation.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [item1.pk, item2.pk])
        mark_reported(plan, user=planner_user)

        response = client.get(reverse("procurement:plan_export", args=[plan.pk]))
        wb = openpyxl.load_workbook(io.BytesIO(response.content))
        ws = wb.active

        assert ws.max_row >= 3
        disciplines = {ws.cell(2, 8).value, ws.cell(3, 8).value}
        assert "土建" in disciplines
        assert "安装" in disciplines

    def test_export_header_bold_and_frozen(self, client, planner_user, project, submitted_demand_plan, material):
        import io

        import openpyxl

        _set_project(client, project)
        client.force_login(planner_user)
        plan = _create_plan_with_item(project, planner_user, material, submitted_demand_plan)
        mark_reported(plan, user=planner_user)

        response = client.get(reverse("procurement:plan_export", args=[plan.pk]))
        wb = openpyxl.load_workbook(io.BytesIO(response.content))
        ws = wb.active

        assert ws.cell(1, 1).font.bold is True
        assert ws.freeze_panes == "A2"
