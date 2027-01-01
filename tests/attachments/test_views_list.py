"""T10: 附件列表视图页面级测试。"""

from __future__ import annotations

import pytest
from django.contrib.contenttypes.models import ContentType
from django.test import Client
from django.urls import reverse

from apps.attachments.models import AttachmentType
from apps.attachments.services.attachment import soft_delete_attachment, upload_attachment


def _list_url():
    return reverse("attachments:list")


def _login_and_set_project(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()


@pytest.mark.django_db
class TestListAuth:
    def test_unauthenticated_redirects(self, t10_planner, t10_demand_plan):
        client = Client()
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        response = client.get(_list_url(), {"content_type_id": ct.pk, "object_id": t10_demand_plan.pk})
        assert response.status_code == 302


@pytest.mark.django_db
class TestListPermission:
    def test_planner_can_list(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
            project=t10_demand_plan.project,
        )
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        response = client.get(_list_url(), {"content_type_id": ct.pk, "object_id": t10_demand_plan.pk})
        assert response.status_code == 200
        body = response.json()
        assert len(body["attachments"]) == 1

    def test_keeper_can_list(self, t10_planner, t10_keeper, t10_demand_plan, attachment_root, pdf_content):
        from apps.core.models import PlannerKeeperLink
        from apps.planning.services.demand_plan import submit_plan

        PlannerKeeperLink.objects.get_or_create(planner=t10_planner, keeper=t10_keeper)
        submit_plan(t10_demand_plan, t10_planner)  # T5e：仓库管理员看不到草稿的附件
        upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
            project=t10_demand_plan.project,
        )
        client = Client()
        _login_and_set_project(client, t10_keeper, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        response = client.get(_list_url(), {"content_type_id": ct.pk, "object_id": t10_demand_plan.pk})
        assert response.status_code == 200

    def test_list_excludes_deleted(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
            project=t10_demand_plan.project,
        )
        soft_delete_attachment(att, t10_planner, "删除")
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        response = client.get(_list_url(), {"content_type_id": ct.pk, "object_id": t10_demand_plan.pk})
        assert response.status_code == 200
        body = response.json()
        assert len(body["attachments"]) == 0

    def test_list_empty(self, t10_planner, t10_demand_plan, attachment_root):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        response = client.get(_list_url(), {"content_type_id": ct.pk, "object_id": t10_demand_plan.pk})
        assert response.status_code == 200
        body = response.json()
        assert len(body["attachments"]) == 0
        assert body["can_upload"] is True

    def test_list_project_mismatch_404(self, t10_planner, t10_project2, t10_demand_plan, attachment_root):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_project2)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        response = client.get(_list_url(), {"content_type_id": ct.pk, "object_id": t10_demand_plan.pk})
        assert response.status_code == 404
