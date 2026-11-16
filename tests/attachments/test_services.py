"""T10: 附件服务函数测试。"""

from __future__ import annotations

import uuid

import pytest
from django.core.exceptions import ValidationError

from apps.attachments.models import Attachment, AttachmentType
from apps.attachments.registry import _ATTACHMENT_REGISTRY, register
from apps.attachments.services.attachment import (
    count_valid_evidence_for_cancellation,
    get_attachments_by_group,
    get_attachments_for_object,
    soft_delete_attachment,
    upload_attachment,
    upload_multiple_attachments,
)
from apps.core.models import Project


@pytest.fixture
def registered_project(t10_project):
    register(
        Project,
        allowed_types=[AttachmentType.CHANGE_EVIDENCE, AttachmentType.OTHER],
        upload_groups=["计划员", "信息管理员"],
        delete_groups=["计划员", "信息管理员"],
        view_groups=["计划员", "信息管理员", "仓库管理员"],
    )
    yield t10_project
    key = f"{t10_project._meta.app_label}.{t10_project.__class__.__name__}"
    _ATTACHMENT_REGISTRY.pop(key, None)


@pytest.mark.django_db
class TestUploadAttachment:
    def test_upload_pdf_success(self, registered_project, t10_planner, pdf_content, attachment_root):
        att = upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.CHANGE_EVIDENCE,
            project=registered_project,
        )
        assert att.pk is not None
        assert att.original_name == "test.pdf"
        assert att.attachment_type == AttachmentType.CHANGE_EVIDENCE
        assert att.uploaded_by == t10_planner
        assert att.size == len(pdf_content)
        assert len(att.sha256) == 64
        assert (attachment_root / att.stored_path).exists()

    def test_upload_image_success(self, registered_project, t10_planner, jpg_content, attachment_root):
        att = upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=jpg_content,
            filename="photo.jpg",
            attachment_type=AttachmentType.OTHER,
        )
        assert att.mime_type == "image/jpeg"

    def test_upload_rejects_exe(self, registered_project, t10_planner, exe_content, attachment_root):
        with pytest.raises(ValidationError, match="不允许的文件类型"):
            upload_attachment(
                obj=registered_project,
                user=t10_planner,
                file_content=exe_content,
                filename="virus.exe",
                attachment_type=AttachmentType.OTHER,
            )

    def test_upload_rejects_txt_as_pdf(self, registered_project, t10_planner, txt_content, attachment_root):
        with pytest.raises(ValidationError, match="文件内容与扩展名 .* 不符"):
            upload_attachment(
                obj=registered_project,
                user=t10_planner,
                file_content=txt_content,
                filename="fake.pdf",
                attachment_type=AttachmentType.OTHER,
            )

    def test_upload_rejects_oversize(self, registered_project, t10_planner, attachment_root, settings):
        settings.ATTACHMENT_MAX_SIZE = 10
        with pytest.raises(ValidationError, match="文件大小超过限制"):
            upload_attachment(
                obj=registered_project,
                user=t10_planner,
                file_content=b"%PDF-1.4 this is too large",
                filename="big.pdf",
                attachment_type=AttachmentType.OTHER,
            )

    def test_upload_path_traversal_safe(self, registered_project, t10_planner, pdf_content, attachment_root):
        att = upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="../../etc/passwd.pdf",
            attachment_type=AttachmentType.OTHER,
        )
        assert att.original_name == "passwd.pdf"
        assert "../" not in att.stored_path

    def test_upload_random_stored_name(self, registered_project, t10_planner, pdf_content, attachment_root):
        att = upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="original_name.pdf",
            attachment_type=AttachmentType.OTHER,
        )
        assert "original_name" not in att.stored_path
        assert att.stored_path.endswith(".pdf")

    def test_upload_unregistered_object(self, t10_project, t10_planner, pdf_content, attachment_root):
        with pytest.raises(ValidationError, match="该对象未注册附件功能"):
            upload_attachment(
                obj=t10_project,
                user=t10_planner,
                file_content=pdf_content,
                filename="test.pdf",
                attachment_type=AttachmentType.OTHER,
            )

    def test_upload_disallowed_type(self, registered_project, t10_planner, pdf_content, attachment_root):
        with pytest.raises(ValidationError, match="不允许的附件类型"):
            upload_attachment(
                obj=registered_project,
                user=t10_planner,
                file_content=pdf_content,
                filename="contract.pdf",
                attachment_type=AttachmentType.CONTRACT,
            )

    def test_duplicate_file_detected(self, registered_project, t10_planner, pdf_content, attachment_root):
        upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="test1.pdf",
            attachment_type=AttachmentType.OTHER,
        )
        with pytest.raises(ValidationError, match="DUPLICATE_FILE"):
            upload_attachment(
                obj=registered_project,
                user=t10_planner,
                file_content=pdf_content,
                filename="test2.pdf",
                attachment_type=AttachmentType.OTHER,
            )

    def test_duplicate_file_confirmed(self, registered_project, t10_planner, pdf_content, attachment_root):
        upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="test1.pdf",
            attachment_type=AttachmentType.OTHER,
        )
        att = upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="test2.pdf",
            attachment_type=AttachmentType.OTHER,
            confirm_duplicate=True,
        )
        assert att.pk is not None

    def test_upload_with_group_id(self, registered_project, t10_planner, pdf_content, attachment_root):
        gid = uuid.uuid4()
        att = upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
            group_id=gid,
        )
        assert att.group_id == gid


@pytest.mark.django_db
class TestSoftDelete:
    def test_soft_delete_success(self, registered_project, t10_planner, pdf_content, attachment_root):
        att = upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
        )
        soft_delete_attachment(att, t10_planner, "测试删除")
        att.refresh_from_db()
        assert att.is_deleted is True
        assert att.deleted_by == t10_planner
        assert att.delete_reason == "测试删除"
        assert (attachment_root / att.stored_path).exists()

    def test_soft_delete_empty_reason(self, registered_project, t10_planner, pdf_content, attachment_root):
        att = upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
        )
        with pytest.raises(ValidationError, match="删除原因不能为空"):
            soft_delete_attachment(att, t10_planner, "")

    def test_soft_delete_whitespace_reason(self, registered_project, t10_planner, pdf_content, attachment_root):
        att = upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
        )
        with pytest.raises(ValidationError, match="删除原因不能为空"):
            soft_delete_attachment(att, t10_planner, "   ")


@pytest.mark.django_db
class TestQueryAttachments:
    def test_get_attachments_excludes_deleted(self, registered_project, t10_planner, pdf_content, attachment_root):
        att1 = upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="test1.pdf",
            attachment_type=AttachmentType.OTHER,
        )
        upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=b"%PDF-1.4 different content",
            filename="test2.pdf",
            attachment_type=AttachmentType.OTHER,
        )
        soft_delete_attachment(att1, t10_planner, "删除")
        active = get_attachments_for_object(registered_project)
        assert len(active) == 1

    def test_get_attachments_include_deleted(self, registered_project, t10_planner, pdf_content, attachment_root):
        att1 = upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="test1.pdf",
            attachment_type=AttachmentType.OTHER,
        )
        soft_delete_attachment(att1, t10_planner, "删除")
        all_atts = get_attachments_for_object(registered_project, include_deleted=True)
        assert len(all_atts) == 1
        assert all_atts[0].is_deleted is True

    def test_get_attachments_by_group(self, registered_project, t10_planner, pdf_content, attachment_root):
        gid = uuid.uuid4()
        upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="test1.pdf",
            attachment_type=AttachmentType.CHANGE_EVIDENCE,
            group_id=gid,
        )
        upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=b"%PDF-1.4 different content",
            filename="test2.pdf",
            attachment_type=AttachmentType.OTHER,
        )
        group_atts = get_attachments_by_group(gid)
        assert len(group_atts) == 1
        assert group_atts[0].group_id == gid

    def test_get_attachments_by_group_none(self):
        assert get_attachments_by_group(None) == []


@pytest.mark.django_db
class TestUploadMultiple:
    def test_batch_upload_success(self, registered_project, t10_planner, pdf_content, attachment_root):
        files = [
            {"content": pdf_content, "filename": "test1.pdf", "attachment_type": AttachmentType.OTHER},
            {
                "content": b"%PDF-1.4 other content",
                "filename": "test2.pdf",
                "attachment_type": AttachmentType.OTHER,
            },
        ]
        saved, errors = upload_multiple_attachments(registered_project, t10_planner, files)
        assert len(saved) == 2
        assert len(errors) == 0

    def test_batch_upload_partial_error(self, registered_project, t10_planner, pdf_content, attachment_root):
        files = [
            {"content": pdf_content, "filename": "test1.pdf", "attachment_type": AttachmentType.OTHER},
            {"content": b"not a pdf", "filename": "bad.pdf", "attachment_type": AttachmentType.OTHER},
        ]
        saved, errors = upload_multiple_attachments(registered_project, t10_planner, files)
        assert len(saved) == 1
        assert len(errors) == 1

    def test_batch_upload_all_or_nothing(self, registered_project, t10_planner, pdf_content, attachment_root):
        files = [
            {"content": pdf_content, "filename": "test1.pdf", "attachment_type": AttachmentType.OTHER},
            {"content": b"not a pdf", "filename": "bad.pdf", "attachment_type": AttachmentType.OTHER},
        ]
        saved, errors = upload_multiple_attachments(registered_project, t10_planner, files, all_or_nothing=True)
        assert len(saved) == 0
        assert len(errors) == 1
        assert Attachment.objects.filter(object_id=registered_project.pk, is_deleted=False).count() == 0


@pytest.mark.django_db
class TestCountEvidence:
    def test_count_valid_evidence(self, registered_project, t10_planner, pdf_content, attachment_root):
        gid = uuid.uuid4()
        upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="evidence1.pdf",
            attachment_type=AttachmentType.CHANGE_EVIDENCE,
            group_id=gid,
        )
        upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=b"%PDF-1.4 other",
            filename="evidence2.pdf",
            attachment_type=AttachmentType.CHANGE_EVIDENCE,
            group_id=gid,
        )
        assert count_valid_evidence_for_cancellation(registered_project, gid) == 2

    def test_count_excludes_deleted_evidence(self, registered_project, t10_planner, pdf_content, attachment_root):
        gid = uuid.uuid4()
        att = upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="evidence1.pdf",
            attachment_type=AttachmentType.CHANGE_EVIDENCE,
            group_id=gid,
        )
        soft_delete_attachment(att, t10_planner, "删除")
        assert count_valid_evidence_for_cancellation(registered_project, gid) == 0

    def test_count_none_group_id(self, registered_project):
        assert count_valid_evidence_for_cancellation(registered_project, None) == 0


@pytest.mark.django_db
class TestCheckCanDeleteEvidence:
    def test_can_delete_when_no_group(self, registered_project, t10_planner, pdf_content, attachment_root):
        att = upload_attachment(
            obj=registered_project,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
        )
        from apps.attachments.services.attachment import check_can_delete_evidence

        check_can_delete_evidence(att)

    def test_cannot_delete_last_evidence_for_cancellation(
        self, registered_project, t10_planner, pdf_content, attachment_root
    ):
        from apps.attachments.registry import register
        from apps.attachments.services.attachment import check_can_delete_evidence
        from apps.core.models import DrawingInfo, Team
        from apps.planning.models import DemandPlan, DemandPlanCancellation

        register(
            DemandPlan,
            allowed_types=[AttachmentType.CHANGE_EVIDENCE, AttachmentType.OTHER],
            upload_groups=["计划员", "信息管理员"],
            delete_groups=["计划员", "信息管理员"],
            view_groups=["计划员", "信息管理员", "仓库管理员"],
        )

        team = Team.objects.create(project=registered_project, team_name="测试班组", leader="张三")
        drawing = DrawingInfo.objects.create(project=registered_project, drawing_no="DWG-001", purpose="测试")
        plan = DemandPlan.objects.create(
            project=registered_project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=t10_planner,
        )

        gid = uuid.uuid4()
        att = upload_attachment(
            obj=plan,
            user=t10_planner,
            file_content=pdf_content,
            filename="evidence.pdf",
            attachment_type=AttachmentType.CHANGE_EVIDENCE,
            group_id=gid,
        )
        DemandPlanCancellation.objects.create(
            demand_plan=plan,
            group_id=gid,
            reason_type="plan_error",
            reason_desc="测试",
            recorded_by=t10_planner,
        )
        with pytest.raises(ValidationError, match="作废依据附件不可删除"):
            check_can_delete_evidence(att)

    def test_cannot_delete_any_evidence_even_when_multiple_exist(
        self, registered_project, t10_planner, pdf_content, attachment_root
    ):
        """T10b: 即使有多份依据，任何一份作废依据都不能删除。"""
        from apps.attachments.registry import register
        from apps.attachments.services.attachment import check_can_delete_evidence
        from apps.core.models import DrawingInfo, Team
        from apps.planning.models import DemandPlan, DemandPlanCancellation

        register(
            DemandPlan,
            allowed_types=[AttachmentType.CHANGE_EVIDENCE, AttachmentType.OTHER],
            upload_groups=["计划员", "信息管理员"],
            delete_groups=["计划员", "信息管理员"],
            view_groups=["计划员", "信息管理员", "仓库管理员"],
        )

        team = Team.objects.create(project=registered_project, team_name="测试班组", leader="张三")
        drawing = DrawingInfo.objects.create(project=registered_project, drawing_no="DWG-001", purpose="测试")
        plan = DemandPlan.objects.create(
            project=registered_project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=t10_planner,
        )

        gid = uuid.uuid4()
        att1 = upload_attachment(
            obj=plan,
            user=t10_planner,
            file_content=pdf_content,
            filename="evidence1.pdf",
            attachment_type=AttachmentType.CHANGE_EVIDENCE,
            group_id=gid,
        )
        upload_attachment(
            obj=plan,
            user=t10_planner,
            file_content=b"%PDF-1.4 other",
            filename="evidence2.pdf",
            attachment_type=AttachmentType.CHANGE_EVIDENCE,
            group_id=gid,
        )
        DemandPlanCancellation.objects.create(
            demand_plan=plan,
            group_id=gid,
            reason_type="plan_error",
            reason_desc="测试",
            recorded_by=t10_planner,
        )
        with pytest.raises(ValidationError, match="作废依据附件不可删除"):
            check_can_delete_evidence(att1)


@pytest.mark.django_db
class TestDiskCleanupOnFailure:
    def test_disk_file_cleaned_when_db_create_fails(
        self, registered_project, t10_planner, pdf_content, attachment_root
    ):
        from unittest.mock import patch

        from apps.attachments.models import Attachment
        from apps.attachments.services.attachment import upload_attachment

        initial_file_count = len([f for f in attachment_root.rglob("*") if f.is_file()])

        with (
            patch.object(Attachment.objects, "create", side_effect=Exception("DB error")),
            pytest.raises(Exception, match="DB error"),
        ):
            upload_attachment(
                obj=registered_project,
                user=t10_planner,
                file_content=pdf_content,
                filename="test.pdf",
                attachment_type=AttachmentType.OTHER,
            )

        final_file_count = len([f for f in attachment_root.rglob("*") if f.is_file()])
        assert final_file_count == initial_file_count

    def test_batch_upload_disk_cleanup_on_unexpected_exception(
        self, registered_project, t10_planner, pdf_content, attachment_root
    ):
        from unittest.mock import patch

        from apps.attachments.models import Attachment
        from apps.attachments.services.attachment import upload_multiple_attachments

        initial_file_count = len([f for f in attachment_root.rglob("*") if f.is_file()])

        with (
            patch.object(Attachment.objects, "create", side_effect=Exception("unexpected")),
            pytest.raises(Exception, match="unexpected"),
        ):
            upload_multiple_attachments(
                registered_project,
                t10_planner,
                [{"content": pdf_content, "filename": "test.pdf", "attachment_type": AttachmentType.OTHER}],
            )

        final_file_count = len([f for f in attachment_root.rglob("*") if f.is_file()])
        assert final_file_count == initial_file_count
