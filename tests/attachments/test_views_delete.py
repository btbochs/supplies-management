"""T10: 删除视图页面级测试。"""

from __future__ import annotations

import uuid

import pytest
from django.test import Client
from django.urls import reverse

from apps.attachments.models import Attachment, AttachmentType
from apps.attachments.services.attachment import upload_attachment
from apps.planning.models import DemandPlanCancellation


def _delete_url(pk):
    return reverse("attachments:delete", args=[pk])


def _login_and_set_project(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()


def _create_attachment(obj, user, content, filename="test.pdf", att_type=AttachmentType.OTHER, group_id=None):
    return upload_attachment(
        obj=obj,
        user=user,
        file_content=content,
        filename=filename,
        attachment_type=att_type,
        project=getattr(obj, "project", None),
        group_id=group_id,
    )


@pytest.mark.django_db
class TestDeleteAuth:
    def test_unauthenticated_redirects(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        response = client.post(_delete_url(att.pk), {"reason": "测试"})
        assert response.status_code == 302

    def test_get_returns_405(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.get(_delete_url(att.pk))
        assert response.status_code == 405


@pytest.mark.django_db
class TestDeletePermission:
    def test_planner_delete_own(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.post(_delete_url(att.pk), {"reason": "测试删除"})
        assert response.status_code == 200
        att.refresh_from_db()
        assert att.is_deleted is True

    def test_planner_delete_others(self, t10_planner, t10_info_admin, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_info_admin, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.post(_delete_url(att.pk), {"reason": "测试删除"})
        assert response.status_code == 200
        att.refresh_from_db()
        assert att.is_deleted is True

    def test_info_admin_cannot_delete_others(
        self, t10_planner, t10_info_admin, t10_demand_plan, attachment_root, pdf_content
    ):
        """T5e：原"信息管理员可删除他人附件"取消，只能删自己上传的。"""
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_info_admin, t10_demand_plan.project)
        response = client.post(_delete_url(att.pk), {"reason": "测试删除"})
        assert response.status_code == 403
        att.refresh_from_db()
        assert att.is_deleted is False

    def test_keeper_delete_own_on_test_object(self, t10_keeper, registered_test_model, attachment_root, pdf_content):
        att = _create_attachment(registered_test_model, t10_keeper, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_keeper, registered_test_model)
        response = client.post(_delete_url(att.pk), {"reason": "测试删除"})
        assert response.status_code == 200
        att.refresh_from_db()
        assert att.is_deleted is True

    def test_keeper_delete_others_rejected(
        self, t10_planner, t10_keeper, registered_test_model, attachment_root, pdf_content
    ):
        att = _create_attachment(registered_test_model, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_keeper, registered_test_model)
        response = client.post(_delete_url(att.pk), {"reason": "测试删除"})
        assert response.status_code == 403

    def test_keeper_delete_on_demand_plan_rejected(
        self, t10_planner, t10_keeper, t10_demand_plan, attachment_root, pdf_content
    ):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_keeper, t10_demand_plan.project)
        response = client.post(_delete_url(att.pk), {"reason": "测试删除"})
        assert response.status_code == 403

    def test_superuser_delete(self, t10_planner, t10_superuser, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_superuser, t10_demand_plan.project)
        response = client.post(_delete_url(att.pk), {"reason": "超级用户删除"})
        assert response.status_code == 200


@pytest.mark.django_db
class TestDeleteReason:
    def test_delete_without_reason_rejected(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.post(_delete_url(att.pk), {"reason": ""})
        assert response.status_code == 400
        body = response.json()
        assert "原因" in body["error"]

    def test_delete_whitespace_reason_rejected(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.post(_delete_url(att.pk), {"reason": "   "})
        assert response.status_code == 400

    def test_superuser_must_provide_reason(
        self, t10_planner, t10_superuser, t10_demand_plan, attachment_root, pdf_content
    ):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_superuser, t10_demand_plan.project)
        response = client.post(_delete_url(att.pk), {"reason": ""})
        assert response.status_code == 400


@pytest.mark.django_db
class TestDeleteEdgeCases:
    def test_delete_already_deleted_404(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        client.post(_delete_url(att.pk), {"reason": "第一次删除"})
        response = client.post(_delete_url(att.pk), {"reason": "第二次删除"})
        assert response.status_code == 404

    def test_delete_project_mismatch_404(
        self, t10_planner, t10_project2, t10_demand_plan, attachment_root, pdf_content
    ):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_planner, t10_project2)
        response = client.post(_delete_url(att.pk), {"reason": "测试"})
        assert response.status_code == 404

    def test_delete_any_evidence_rejected(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        """T10b: 任何作废依据都不能删除。"""
        gid = uuid.uuid4()
        att = _create_attachment(
            t10_demand_plan, t10_planner, pdf_content, att_type=AttachmentType.CHANGE_EVIDENCE, group_id=gid
        )
        DemandPlanCancellation.objects.create(
            demand_plan=t10_demand_plan,
            group_id=gid,
            reason_type="plan_error",
            reason_desc="测试",
            recorded_by=t10_planner,
        )
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.post(_delete_url(att.pk), {"reason": "删除依据"})
        assert response.status_code == 403
        body = response.json()
        assert "不可删除" in body["error"] or "受保护" in body["error"]

    def test_nonexistent_attachment_404(self, t10_planner, t10_project, attachment_root):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_project)
        response = client.post(_delete_url(99999), {"reason": "测试"})
        assert response.status_code == 404

    def test_delete_file_still_on_disk(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        stored_path = att.stored_path
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        client.post(_delete_url(att.pk), {"reason": "测试"})
        from apps.attachments.services.storage import file_exists

        assert file_exists(stored_path)
        assert Attachment.objects.filter(pk=att.pk).exists()
