"""T10: 附件模型测试。"""

from __future__ import annotations

import pytest
from django.contrib.contenttypes.models import ContentType

from apps.attachments.models import Attachment, AttachmentType


@pytest.mark.django_db
class TestAttachmentModel:
    def test_attachment_type_choices(self):
        assert AttachmentType.CONTRACT.value == "contract"
        assert AttachmentType.CHANGE_EVIDENCE.value == "change_evidence"
        assert AttachmentType.IMPORT_SOURCE.value == "import_source"
        assert AttachmentType.OTHER.value == "other"
        assert len(AttachmentType.choices) == 15

    def test_create_attachment(self, t10_project, t10_planner, attachment_root):
        ct = ContentType.objects.get_for_model(t10_project)
        att = Attachment.objects.create(
            content_type=ct,
            object_id=t10_project.pk,
            project=t10_project,
            attachment_type=AttachmentType.OTHER,
            original_name="test.pdf",
            stored_path="2026/11/abc.pdf",
            size=1024,
            sha256="a" * 64,
            mime_type="application/pdf",
            uploaded_by=t10_planner,
        )
        assert att.pk is not None
        assert att.is_deleted is False
        assert att.deleted_by is None
        assert str(att) == "test.pdf"

    def test_soft_delete_fields(self, t10_project, t10_planner, attachment_root):
        ct = ContentType.objects.get_for_model(t10_project)
        att = Attachment.objects.create(
            content_type=ct,
            object_id=t10_project.pk,
            attachment_type=AttachmentType.OTHER,
            original_name="test.pdf",
            stored_path="2026/11/abc.pdf",
            size=1024,
            sha256="b" * 64,
            mime_type="application/pdf",
            uploaded_by=t10_planner,
        )
        att.is_deleted = True
        att.deleted_by = t10_planner
        att.delete_reason = "测试删除"
        att.save()
        att.refresh_from_db()
        assert att.is_deleted is True
        assert att.deleted_by == t10_planner
        assert att.delete_reason == "测试删除"

    def test_group_id_nullable(self, t10_project, t10_planner, attachment_root):
        ct = ContentType.objects.get_for_model(t10_project)
        att = Attachment.objects.create(
            content_type=ct,
            object_id=t10_project.pk,
            attachment_type=AttachmentType.OTHER,
            original_name="test.pdf",
            stored_path="2026/11/abc.pdf",
            size=1024,
            sha256="c" * 64,
            mime_type="application/pdf",
            uploaded_by=t10_planner,
        )
        assert att.group_id is None
