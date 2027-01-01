"""T3a: 需求计划后台测试。"""

from __future__ import annotations

import pytest
from django.test import RequestFactory

from apps.planning.admin import DemandPlanAdmin, DemandPlanForm
from apps.planning.models import (
    CancellationReasonType,
    DemandPlan,
    DemandPlanCancellation,
    DemandPlanStatus,
)
from apps.planning.services.demand_plan import submit_plan

pytestmark = pytest.mark.django_db


class TestDemandPlanForm:
    def test_draft_can_change_team(self, draft_plan, team2):
        form = DemandPlanForm(
            instance=draft_plan,
            data={
                "project": draft_plan.project.pk,
                "team": team2.pk,
                "drawing": draft_plan.drawing.pk,
                "submitted_by": draft_plan.submitted_by,
                "entered_by": draft_plan.entered_by.pk,
                "responsible_planner": draft_plan.responsible_planner.pk,
                "status": draft_plan.status,
                "group_system_demand_no": "",
                "remark": "",
            },
        )
        assert form.is_valid(), form.errors

    def test_submitted_cannot_change_team(self, submitted_plan, team2):
        form = DemandPlanForm(
            instance=submitted_plan,
            data={
                "project": submitted_plan.project.pk,
                "team": team2.pk,
                "drawing": submitted_plan.drawing.pk,
                "submitted_by": submitted_plan.submitted_by,
                "entered_by": submitted_plan.entered_by.pk,
                "responsible_planner": submitted_plan.responsible_planner.pk,
                "status": submitted_plan.status,
                "group_system_demand_no": "",
                "remark": "",
            },
        )
        assert not form.is_valid()
        assert "不允许修改" in str(form.errors)

    def test_submitted_cannot_change_drawing(self, submitted_plan, drawing2):
        form = DemandPlanForm(
            instance=submitted_plan,
            data={
                "project": submitted_plan.project.pk,
                "team": submitted_plan.team.pk,
                "drawing": drawing2.pk,
                "submitted_by": submitted_plan.submitted_by,
                "entered_by": submitted_plan.entered_by.pk,
                "responsible_planner": submitted_plan.responsible_planner.pk,
                "status": submitted_plan.status,
                "group_system_demand_no": "",
                "remark": "",
            },
        )
        assert not form.is_valid()

    def test_submitted_can_change_group_system_demand_no(self, submitted_plan):
        form = DemandPlanForm(
            instance=submitted_plan,
            data={
                "project": submitted_plan.project.pk,
                "team": submitted_plan.team.pk,
                "drawing": submitted_plan.drawing.pk,
                "submitted_by": submitted_plan.submitted_by,
                "entered_by": submitted_plan.entered_by.pk,
                "responsible_planner": submitted_plan.responsible_planner.pk,
                "status": submitted_plan.status,
                "group_system_demand_no": "JT-2026-001",
                "remark": submitted_plan.remark,
            },
        )
        assert form.is_valid(), form.errors


class TestAdminStatusReadonly:
    def test_status_is_readonly(self):
        admin = DemandPlanAdmin(DemandPlan, None)
        assert "status" in admin.readonly_fields

    def test_plan_no_is_readonly(self):
        admin = DemandPlanAdmin(DemandPlan, None)
        assert "plan_no" in admin.readonly_fields


class TestAdminSubmitCancel:
    def test_submit_via_service(self, draft_plan_with_material, planner_user):
        submit_plan(draft_plan_with_material, planner_user)
        draft_plan_with_material.refresh_from_db()
        assert draft_plan_with_material.status == DemandPlanStatus.SUBMITTED

    def test_cancel_creates_immutable_record(self, submitted_plan, planner_user):
        from apps.planning.services.demand_plan import cancel_plan

        cancel_plan(submitted_plan, planner_user, CancellationReasonType.OTHER, "测试作废")
        record = DemandPlanCancellation.objects.get(demand_plan=submitted_plan)
        assert record.reason_desc == "测试作废"
        assert record.recorded_by == planner_user

    def test_cancellation_admin_no_add(self):
        from apps.planning.admin import DemandPlanCancellationAdmin

        admin = DemandPlanCancellationAdmin(DemandPlanCancellation, None)
        factory = RequestFactory()
        request = factory.get("/admin/")
        assert admin.has_add_permission(request) is False

    def test_cancellation_admin_no_change(self):
        from apps.planning.admin import DemandPlanCancellationAdmin

        admin = DemandPlanCancellationAdmin(DemandPlanCancellation, None)
        factory = RequestFactory()
        request = factory.get("/admin/")
        assert admin.has_change_permission(request) is False

    def test_cancellation_admin_no_delete(self):
        from apps.planning.admin import DemandPlanCancellationAdmin

        admin = DemandPlanCancellationAdmin(DemandPlanCancellation, None)
        factory = RequestFactory()
        request = factory.get("/admin/")
        assert admin.has_delete_permission(request) is False


class TestDeletePermission:
    def test_superuser_can_delete_draft(self, draft_plan):
        """超级用户可以删除草稿"""
        from django.contrib.auth.models import User

        superuser = User.objects.create_superuser(username="superuser", password="test")
        admin = DemandPlanAdmin(DemandPlan, None)
        factory = RequestFactory()
        request = factory.get("/admin/")
        request.user = superuser
        assert admin.has_delete_permission(request, draft_plan) is True

    def test_superuser_cannot_delete_submitted(self, submitted_plan):
        """超级用户不能删除已提交的计划"""
        from django.contrib.auth.models import User

        superuser = User.objects.create_superuser(username="superuser", password="test")
        admin = DemandPlanAdmin(DemandPlan, None)
        factory = RequestFactory()
        request = factory.get("/admin/")
        request.user = superuser
        assert admin.has_delete_permission(request, submitted_plan) is False

    def test_planner_cannot_delete_in_admin(self, draft_plan, planner_user):
        """计划员在后台没有删除权限"""
        admin = DemandPlanAdmin(DemandPlan, None)
        factory = RequestFactory()
        request = factory.get("/admin/")
        request.user = planner_user
        assert admin.has_delete_permission(request, draft_plan) is False

    def test_keeper_cannot_delete_in_admin(self, draft_plan, keeper_user):
        """仓库管理员在后台没有删除权限"""
        admin = DemandPlanAdmin(DemandPlan, None)
        factory = RequestFactory()
        request = factory.get("/admin/")
        request.user = keeper_user
        assert admin.has_delete_permission(request, draft_plan) is False
