"""T10: 附件后台管理测试。"""

from __future__ import annotations

import pytest
from django.contrib.contenttypes.models import ContentType
from django.test import Client

from apps.attachments.models import Attachment, AttachmentType


@pytest.mark.django_db
class TestAttachmentAdmin:
    def test_admin_sees_deleted_attachments(self, superuser, t10_project, t10_planner, attachment_root):
        ct = ContentType.objects.get_for_model(t10_project)
        Attachment.objects.create(
            content_type=ct,
            object_id=t10_project.pk,
            attachment_type=AttachmentType.OTHER,
            original_name="deleted.pdf",
            stored_path="2026/11/del.pdf",
            size=100,
            sha256="a" * 64,
            mime_type="application/pdf",
            uploaded_by=t10_planner,
            is_deleted=True,
            deleted_by=t10_planner,
            delete_reason="测试删除原因",
        )
        client = Client()
        client.force_login(superuser)
        response = client.get("/admin/attachments/attachment/")
        assert response.status_code == 200
        assert b"deleted.pdf" in response.content
        assert b"\xe6\xb5\x8b\xe8\xaf\x95\xe5\x88\xa0\xe9\x99\xa4\xe5\x8e\x9f\xe5\x9b\xa0" in response.content

    def test_admin_no_add_permission(self, superuser, attachment_root):
        client = Client()
        client.force_login(superuser)
        response = client.get("/admin/attachments/attachment/add/")
        assert response.status_code == 403

    def test_admin_no_change_permission(self, superuser, t10_project, t10_planner, attachment_root):
        ct = ContentType.objects.get_for_model(t10_project)
        att = Attachment.objects.create(
            content_type=ct,
            object_id=t10_project.pk,
            attachment_type=AttachmentType.OTHER,
            original_name="test.pdf",
            stored_path="2026/11/test.pdf",
            size=100,
            sha256="b" * 64,
            mime_type="application/pdf",
            uploaded_by=t10_planner,
        )
        client = Client()
        client.force_login(superuser)
        response = client.get(f"/admin/attachments/attachment/{att.pk}/change/")
        assert response.status_code == 200
        assert b"Save" not in response.content


@pytest.fixture
def superuser(db):
    return __import__("django.contrib.auth.models", fromlist=["User"]).User.objects.create_superuser(
        username="test_super_t10", password="test123", email="super@test.com"
    )
