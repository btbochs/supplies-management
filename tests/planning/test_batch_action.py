"""T3a 补充：批量提交 action 测试。"""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth.models import User
from django.test import Client

from apps.planning.models import DemandPlan, DemandPlanStatus

pytestmark = pytest.mark.django_db

CHANGELIST_URL = "/admin/planning/demandplan/"


def _login_and_set_project(client: Client, user: User, plan: DemandPlan) -> None:
    client.force_login(user)
    session = client.session
    session["current_project_id"] = plan.project_id
    session.save()


class TestBatchSubmitAction:
    def test_action_submit_single_draft(self, draft_plan_with_material, superuser):
        client = Client()
        _login_and_set_project(client, superuser, draft_plan_with_material)

        response = client.post(
            CHANGELIST_URL,
            {
                "action": "action_submit",
                "_selected_action": [str(draft_plan_with_material.pk)],
            },
            follow=True,
        )
        assert response.status_code == 200
        draft_plan_with_material.refresh_from_db()
        assert draft_plan_with_material.status == DemandPlanStatus.SUBMITTED

    def test_action_submit_multiple_drafts(self, project, team, drawing, superuser, material):
        plan1 = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=superuser
        )
        from apps.planning.models import DemandPlanItem

        DemandPlanItem.objects.create(
            demand_plan=plan1, material=material, qty=10, unit="米", line_no=1, need_date=date(2026, 12, 1)
        )

        plan2 = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=superuser
        )
        DemandPlanItem.objects.create(
            demand_plan=plan2, material=material, qty=20, unit="米", line_no=1, need_date=date(2026, 12, 1)
        )

        client = Client()
        _login_and_set_project(client, superuser, plan1)

        response = client.post(
            CHANGELIST_URL,
            {
                "action": "action_submit",
                "_selected_action": [str(plan1.pk), str(plan2.pk)],
            },
            follow=True,
        )
        assert response.status_code == 200
        plan1.refresh_from_db()
        plan2.refresh_from_db()
        assert plan1.status == DemandPlanStatus.SUBMITTED
        assert plan2.status == DemandPlanStatus.SUBMITTED

    def test_action_submit_already_submitted_skipped(self, submitted_plan, superuser):
        client = Client()
        _login_and_set_project(client, superuser, submitted_plan)

        response = client.post(
            CHANGELIST_URL,
            {
                "action": "action_submit",
                "_selected_action": [str(submitted_plan.pk)],
            },
            follow=True,
        )
        assert response.status_code == 200
        submitted_plan.refresh_from_db()
        assert submitted_plan.status == DemandPlanStatus.SUBMITTED

    def test_action_submit_keeper_denied(self, draft_plan_with_material, keeper_user):
        """仓库管理员无法访问后台，因此无法执行提交 action"""
        client = Client()
        _login_and_set_project(client, keeper_user, draft_plan_with_material)

        response = client.post(
            CHANGELIST_URL,
            {
                "action": "action_submit",
                "_selected_action": [str(draft_plan_with_material.pk)],
            },
        )
        # 仓库管理员无法访问后台，返回 403
        assert response.status_code == 403
        draft_plan_with_material.refresh_from_db()
        assert draft_plan_with_material.status == DemandPlanStatus.DRAFT

    def test_action_appears_in_changelist(self, draft_plan_with_material, superuser):
        client = Client()
        _login_and_set_project(client, superuser, draft_plan_with_material)

        response = client.get(CHANGELIST_URL)
        assert response.status_code == 200
        content = response.content.decode()
        assert "提交选中的草稿" in content

    def test_action_submit_shows_success_message(self, draft_plan_with_material, superuser):
        client = Client()
        _login_and_set_project(client, superuser, draft_plan_with_material)

        response = client.post(
            CHANGELIST_URL,
            {
                "action": "action_submit",
                "_selected_action": [str(draft_plan_with_material.pk)],
            },
            follow=True,
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "成功提交" in content
        assert "已提交" in content

    def test_action_no_draft_selected_shows_warning(self, submitted_plan, superuser):
        client = Client()
        _login_and_set_project(client, superuser, submitted_plan)

        response = client.post(
            CHANGELIST_URL,
            {
                "action": "action_submit",
                "_selected_action": [str(submitted_plan.pk)],
            },
            follow=True,
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "未选中任何草稿" in content or "不是草稿状态" in content

    def test_action_submit_status_visible_in_changelist(self, draft_plan_with_material, superuser):
        client = Client()
        _login_and_set_project(client, superuser, draft_plan_with_material)

        response_before = client.get(CHANGELIST_URL)
        assert response_before.status_code == 200
        assert "草稿" in response_before.content.decode()

        client.post(
            CHANGELIST_URL,
            {
                "action": "action_submit",
                "_selected_action": [str(draft_plan_with_material.pk)],
            },
            follow=True,
        )

        response_after = client.get(CHANGELIST_URL)
        assert response_after.status_code == 200
        content = response_after.content.decode()
        assert "已提交" in content
