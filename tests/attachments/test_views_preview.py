"""T10: 预览视图页面级测试。"""

from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

from apps.attachments.models import AttachmentType
from apps.attachments.services.attachment import soft_delete_attachment, upload_attachment
from apps.attachments.services.storage import delete_file


def _preview_url(pk):
    return reverse("attachments:preview", args=[pk])


def _login_and_set_project(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()


@pytest.mark.django_db
class TestPreviewAuth:
    def test_unauthenticated_redirects(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
            project=t10_demand_plan.project,
        )
        client = Client()
        response = client.get(_preview_url(att.pk))
        assert response.status_code == 302


@pytest.mark.django_db
class TestPreviewTypes:
    def test_preview_pdf_inline(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
            project=t10_demand_plan.project,
        )
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.get(_preview_url(att.pk))
        assert response.status_code == 200
        assert "inline" in response["Content-Disposition"]
        assert response["X-Content-Type-Options"] == "nosniff"

    def test_preview_image_inline(self, t10_planner, t10_demand_plan, attachment_root, jpg_content):
        att = upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=jpg_content,
            filename="photo.jpg",
            attachment_type=AttachmentType.OTHER,
            project=t10_demand_plan.project,
        )
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.get(_preview_url(att.pk))
        assert response.status_code == 200
        assert "inline" in response["Content-Disposition"]

    def test_preview_png_inline(self, t10_planner, t10_demand_plan, attachment_root, png_content):
        att = upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=png_content,
            filename="image.png",
            attachment_type=AttachmentType.OTHER,
            project=t10_demand_plan.project,
        )
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.get(_preview_url(att.pk))
        assert response.status_code == 200
        assert "inline" in response["Content-Disposition"]


@pytest.mark.django_db
class TestPreviewRejected:
    def test_preview_doc_rejected(self, t10_planner, t10_demand_plan, attachment_root):
        doc_content = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1fake doc content"
        att = upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=doc_content,
            filename="document.doc",
            attachment_type=AttachmentType.OTHER,
            project=t10_demand_plan.project,
        )
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.get(_preview_url(att.pk))
        assert response.status_code == 400

    def test_deleted_attachment_404(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
            project=t10_demand_plan.project,
        )
        soft_delete_attachment(att, t10_planner, "测试删除")
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.get(_preview_url(att.pk))
        assert response.status_code == 404

    def test_disk_file_missing(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
            project=t10_demand_plan.project,
        )
        delete_file(att.stored_path)
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.get(_preview_url(att.pk))
        assert response.status_code == 404
        content = response.content.decode("utf-8")
        assert "找不到" in content or "不存在" in content

    def test_project_mismatch_404(self, t10_planner, t10_project2, t10_demand_plan, attachment_root, pdf_content):
        att = upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
            project=t10_demand_plan.project,
        )
        client = Client()
        _login_and_set_project(client, t10_planner, t10_project2)
        response = client.get(_preview_url(att.pk))
        assert response.status_code == 404
