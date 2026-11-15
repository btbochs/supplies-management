"""T10: check_attachments 管理命令测试。"""

from __future__ import annotations

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command

from apps.attachments.models import Attachment, AttachmentType
from apps.attachments.services.storage import compute_sha256, save_file


@pytest.mark.django_db
class TestCheckAttachments:
    def test_all_ok(self, t10_project, t10_planner, attachment_root, capsys):
        ct = ContentType.objects.get_for_model(t10_project)
        content = b"test file content"
        stored_path = "2026/11/test.txt"
        save_file(stored_path, content)
        Attachment.objects.create(
            content_type=ct,
            object_id=t10_project.pk,
            attachment_type=AttachmentType.OTHER,
            original_name="test.txt",
            stored_path=stored_path,
            size=len(content),
            sha256=compute_sha256(content),
            mime_type="text/plain",
            uploaded_by=t10_planner,
        )
        call_command("check_attachments")
        captured = capsys.readouterr()
        assert "对账通过" in captured.out

    def test_missing_file(self, t10_project, t10_planner, attachment_root, capsys):
        ct = ContentType.objects.get_for_model(t10_project)
        Attachment.objects.create(
            content_type=ct,
            object_id=t10_project.pk,
            attachment_type=AttachmentType.OTHER,
            original_name="missing.txt",
            stored_path="2026/11/missing.txt",
            size=100,
            sha256="a" * 64,
            mime_type="text/plain",
            uploaded_by=t10_planner,
        )
        with pytest.raises(SystemExit) as exc_info:
            call_command("check_attachments")
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "缺失文件" in captured.err
        assert "缺失数：1" in captured.out

    def test_hash_mismatch(self, t10_project, t10_planner, attachment_root, capsys):
        ct = ContentType.objects.get_for_model(t10_project)
        content = b"original content"
        stored_path = "2026/11/hash_test.txt"
        save_file(stored_path, content)
        Attachment.objects.create(
            content_type=ct,
            object_id=t10_project.pk,
            attachment_type=AttachmentType.OTHER,
            original_name="hash_test.txt",
            stored_path=stored_path,
            size=len(content),
            sha256="wrong_hash_" + "a" * 53,
            mime_type="text/plain",
            uploaded_by=t10_planner,
        )
        with pytest.raises(SystemExit) as exc_info:
            call_command("check_attachments")
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "哈希不符" in captured.err
        assert "哈希不符数：1" in captured.out

    def test_orphan_file(self, t10_project, t10_planner, attachment_root, capsys):
        save_file("2026/11/orphan.txt", b"orphan content")
        with pytest.raises(SystemExit) as exc_info:
            call_command("check_attachments")
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "孤儿文件" in captured.err
        assert "孤儿数：1" in captured.out

    def test_empty_database_and_disk(self, attachment_root, capsys):
        call_command("check_attachments")
        captured = capsys.readouterr()
        assert "对账通过" in captured.out
        assert "总数：0" in captured.out
