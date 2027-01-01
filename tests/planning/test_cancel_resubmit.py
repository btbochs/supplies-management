"""T3b第四步：作废和重报功能页面测试。"""

from __future__ import annotations

from datetime import date

import pytest
from django.test import Client
from django.urls import reverse

from apps.core.models import PlannerKeeperLink
from apps.planning.models import CancellationReasonType, DemandPlan, DemandPlanItem, DemandPlanStatus
from apps.planning.services.demand_plan import submit_plan

pytestmark = pytest.mark.django_db


class TestCancelButtonVisibility:
    """测试作废按钮的可见性。"""

    def test_planner_sees_cancel_button_for_submitted_plan(self, planner_user, project, team, drawing, material):
        """计划员在已提交计划详情页看到作废按钮。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, planner_user)

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_detail", args=[plan.pk]))
        assert response.status_code == 200
        assert "作废" in response.content.decode()

    def test_info_admin_sees_cancel_button_for_submitted_plan(self, info_admin_user, project, team, drawing, material):
        """信息管理员在已提交计划详情页看到作废按钮。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=info_admin_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, info_admin_user)

        client = Client()
        client.force_login(info_admin_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_detail", args=[plan.pk]))
        assert response.status_code == 200
        assert "作废" in response.content.decode()

    def test_keeper_does_not_see_cancel_button(self, keeper_user, planner_user, project, team, drawing, material):
        """仓库管理员看不到作废按钮。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, planner_user)
        PlannerKeeperLink.objects.create(planner=planner_user, keeper=keeper_user)

        client = Client()
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_detail", args=[plan.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert 'name="cancel"' not in content

    def test_cancel_button_not_shown_for_draft(self, planner_user, project, team, drawing, material):
        """草稿计划不显示作废按钮。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_edit", args=[plan.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert 'name="cancel"' not in content

    def test_cancel_button_not_shown_for_cancelled_plan(self, planner_user, project, team, drawing, material):
        """已作废计划不显示作废按钮。"""
        from apps.planning.services.demand_plan import cancel_plan

        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, planner_user)
        cancel_plan(plan, planner_user, CancellationReasonType.PLAN_ERROR, "测试作废")

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_detail", args=[plan.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert 'name="cancel"' not in content


class TestCancelFlow:
    """测试作废流程。"""

    def test_cancel_form_shows_items(self, planner_user, project, team, drawing, material, material2):
        """作废表单显示所有明细。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=2, material=material2, qty=20, unit="kg", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, planner_user)

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_cancel", args=[plan.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert material.variety.name in content
        assert material2.variety.name in content

    def test_cancel_entire_plan(self, planner_user, project, team, drawing, material):
        """整份作废：状态变为已作废，创建一条作废记录。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, planner_user)

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 禁用证据要求
        from apps.core.services.system_settings import set_setting

        set_setting("require_evidence_for_cancellation", "false")

        response = client.post(
            reverse("planning:demand_plan_cancel", args=[plan.pk]),
            {
                "reason_type": CancellationReasonType.PLAN_ERROR,
                "reason_desc": "计划有误",
                "cancel_type": "entire",
            },
        )
        assert response.status_code == 302

        plan.refresh_from_db()
        assert plan.status == DemandPlanStatus.CANCELLED
        assert plan.cancellations.count() == 1

    def test_cancel_partial_items(self, planner_user, project, team, drawing, material, material2):
        """部分作废。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        item1 = DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=2, material=material2, qty=20, unit="kg", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, planner_user)

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 禁用证据要求
        from apps.core.services.system_settings import set_setting

        set_setting("require_evidence_for_cancellation", "false")

        response = client.post(
            reverse("planning:demand_plan_cancel", args=[plan.pk]),
            {
                "reason_type": CancellationReasonType.PLAN_ERROR,
                "reason_desc": "部分明细有误",
                "cancel_type": "partial",
                "item_ids": [str(item1.pk)],
            },
        )
        assert response.status_code == 302

        plan.refresh_from_db()
        assert plan.status == DemandPlanStatus.SUBMITTED
        assert plan.cancellations.count() == 1
        assert plan.cancellations.first().demand_plan_item == item1

    def test_cancel_without_reason_rejected(self, planner_user, project, team, drawing, material):
        """没有原因说明时拒绝作废。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, planner_user)

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_cancel", args=[plan.pk]),
            {
                "reason_type": CancellationReasonType.PLAN_ERROR,
                "reason_desc": "",
                "cancel_type": "entire",
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "原因说明" in content

    def test_keeper_cannot_cancel(self, keeper_user, planner_user, project, team, drawing, material):
        """仓库管理员不能作废。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, planner_user)

        client = Client()
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_cancel", args=[plan.pk]),
            {
                "reason_type": CancellationReasonType.PLAN_ERROR,
                "reason_desc": "计划有误",
                "cancel_type": "entire",
            },
        )
        assert response.status_code == 403


class TestResubmitButtonVisibility:
    """测试重报按钮的可见性。"""

    def test_planner_sees_resubmit_button_for_submitted_plan(self, planner_user, project, team, drawing, material):
        """计划员在已提交计划详情页看到重报按钮。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, planner_user)

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_detail", args=[plan.pk]))
        assert response.status_code == 200
        assert "重报" in response.content.decode()

    def test_info_admin_sees_resubmit_button_for_submitted_plan(
        self, info_admin_user, project, team, drawing, material
    ):
        """信息管理员在已提交计划详情页看到重报按钮。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=info_admin_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, info_admin_user)

        client = Client()
        client.force_login(info_admin_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_detail", args=[plan.pk]))
        assert response.status_code == 200
        assert "重报" in response.content.decode()

    def test_keeper_does_not_see_resubmit_button(self, keeper_user, planner_user, project, team, drawing, material):
        """仓库管理员看不到重报按钮。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, planner_user)
        PlannerKeeperLink.objects.create(planner=planner_user, keeper=keeper_user)

        client = Client()
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_detail", args=[plan.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert 'name="resubmit"' not in content


class TestResubmitFlow:
    """测试重报流程。"""

    def test_resubmit_creates_draft(self, planner_user, project, team, drawing, material):
        """重报创建新草稿。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=10,
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, planner_user)

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_resubmit", args=[plan.pk]))
        assert response.status_code == 302

        new_plan = DemandPlan.objects.filter(origin_plan=plan).first()
        assert new_plan is not None
        assert new_plan.status == DemandPlanStatus.DRAFT
        assert new_plan.items.count() == 1

    def test_resubmit_draft_can_be_submitted(self, planner_user, project, team, drawing, material):
        """重报草稿可以提交。"""
        from apps.planning.services.demand_plan import create_resubmission_draft

        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=10,
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, planner_user)

        new_plan = create_resubmission_draft(plan, planner_user)

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_edit", args=[new_plan.pk]),
            {
                "action": "submit",
                "team_id": new_plan.team.pk,
                "drawing_id": new_plan.drawing.pk,
                "submitted_by": new_plan.submitted_by,
                "group_system_demand_no": "",
                "remark": "",
                "material_id": [str(material.pk)],
                "item_qty": ["10"],
                "item_unit": ["米"],
                "item_need_date": ["2026-12-01"],
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_required_documents_note": [""],
                "item_remark": [""],
            },
        )
        assert response.status_code == 302

        new_plan.refresh_from_db()
        assert new_plan.status == DemandPlanStatus.SUBMITTED

        plan.refresh_from_db()
        assert plan.status == DemandPlanStatus.CANCELLED

    def test_keeper_cannot_resubmit(self, keeper_user, planner_user, project, team, drawing, material):
        """仓库管理员不能重报。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, planner_user)

        client = Client()
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_resubmit", args=[plan.pk]))
        assert response.status_code == 403
