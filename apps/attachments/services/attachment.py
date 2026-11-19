"""T10: 附件服务函数。

上传、软删除、查询、重复检测。
"""

from __future__ import annotations

from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.attachments.models import Attachment, AttachmentType
from apps.attachments.registry import get_config
from apps.attachments.services.storage import (
    compute_sha256,
    delete_file,
    generate_stored_path,
    save_file,
)
from apps.attachments.services.validation import (
    detect_mime_type,
    validate_file,
)


def upload_attachment(
    obj,
    user,
    file_content: bytes,
    filename: str,
    attachment_type: str,
    remark: str = "",
    project=None,
    group_id=None,
    confirm_duplicate: bool = False,
) -> Attachment:
    """
    上传附件。

    - obj: 关联的业务对象
    - file_content: 文件内容
    - filename: 原始文件名
    - attachment_type: 附件类型枚举值
    - confirm_duplicate: 是否确认覆盖重复文件
    """
    config = get_config(obj)
    if config is None:
        raise ValidationError("该对象未注册附件功能")

    if attachment_type not in config["allowed_types"]:
        raise ValidationError(f"不允许的附件类型：{attachment_type}")

    if attachment_type not in AttachmentType.values:
        raise ValidationError(f"无效的附件类型：{attachment_type}")

    sanitized_name, ext = validate_file(filename, file_content)
    sha256 = compute_sha256(file_content)
    mime_type = detect_mime_type(sanitized_name, file_content)

    content_type = ContentType.objects.get_for_model(obj)

    if not confirm_duplicate:
        exists = Attachment.objects.filter(
            content_type=content_type,
            object_id=obj.pk,
            sha256=sha256,
            is_deleted=False,
        ).exists()
        if exists:
            raise ValidationError("DUPLICATE_FILE")

    stored_path = generate_stored_path(ext)
    save_file(stored_path, file_content)

    try:
        attachment = Attachment.objects.create(
            content_type=content_type,
            object_id=obj.pk,
            project=project,
            attachment_type=attachment_type,
            original_name=sanitized_name,
            stored_path=stored_path,
            size=len(file_content),
            sha256=sha256,
            mime_type=mime_type,
            uploaded_by=user,
            remark=remark,
            group_id=group_id,
        )
    except Exception:
        delete_file(stored_path)
        raise

    return attachment


def soft_delete_attachment(attachment: Attachment, user, reason: str) -> None:
    """软删除附件。"""
    if not reason or not reason.strip():
        raise ValidationError("删除原因不能为空")

    attachment.is_deleted = True
    attachment.deleted_by = user
    attachment.deleted_at = timezone.now()
    attachment.delete_reason = reason.strip()
    attachment.save(update_fields=["is_deleted", "deleted_by", "deleted_at", "delete_reason"])


def get_attachments_for_object(obj, include_deleted: bool = False) -> list[Attachment]:
    """获取对象的所有附件（默认排除已删除）。"""
    content_type = ContentType.objects.get_for_model(obj)
    qs = Attachment.objects.filter(content_type=content_type, object_id=obj.pk)
    if not include_deleted:
        qs = qs.filter(is_deleted=False)
    return list(qs.order_by("uploaded_at"))


def get_attachments_by_group(group_id) -> list[Attachment]:
    """按分组编号获取附件。"""
    if group_id is None:
        return []
    return list(Attachment.objects.filter(group_id=group_id, is_deleted=False).order_by("uploaded_at"))


def is_attachment_protected(attachment: Attachment, protected_group_ids: set | None = None) -> bool:
    """判断附件是否为受保护类型，任何网页角色都不能删除。

    受保护类型：
    1. 导入原始文件（import_source）
    2. 作废依据（change_evidence + group_id + 关联作废记录）

    当批量判断多个附件时，可传入 protected_group_ids（已查出的受保护分组编号集合），
    避免对每个附件单独查数据库（解决 N+1 问题）。
    """
    if attachment.attachment_type == AttachmentType.IMPORT_SOURCE:
        return True
    if attachment.group_id is None:
        return False
    if attachment.attachment_type != AttachmentType.CHANGE_EVIDENCE:
        return False
    if protected_group_ids is not None:
        return attachment.group_id in protected_group_ids
    from apps.planning.models import DemandPlanCancellation

    return DemandPlanCancellation.objects.filter(group_id=attachment.group_id).exists()


def get_protected_group_ids(attachments: list[Attachment]) -> set:
    """批量查询受保护的分组编号，避免 N+1 查询。"""
    group_ids = {
        att.group_id for att in attachments if att.group_id and att.attachment_type == AttachmentType.CHANGE_EVIDENCE
    }
    if not group_ids:
        return set()
    from apps.planning.models import DemandPlanCancellation

    return set(DemandPlanCancellation.objects.filter(group_id__in=group_ids).values_list("group_id", flat=True))


def check_can_delete_evidence(attachment: Attachment) -> None:
    """检查是否可以删除该依据附件。

    受保护的附件（作废依据、导入原始文件）任何网页角色都不能删除。
    只有超级用户在后台可以删除（不通过此函数检查）。
    """
    if is_attachment_protected(attachment):
        raise ValidationError("该附件为受保护类型，不可删除")


def count_valid_evidence_for_cancellation(demand_plan, group_id) -> int:
    """统计某次作废的有效依据数量（未删除的、类型为变更依据的附件）。"""
    from apps.attachments.models import AttachmentType

    if group_id is None:
        return 0
    content_type = ContentType.objects.get_for_model(demand_plan)
    return Attachment.objects.filter(
        content_type=content_type,
        object_id=demand_plan.pk,
        group_id=group_id,
        attachment_type=AttachmentType.CHANGE_EVIDENCE,
        is_deleted=False,
    ).count()


def upload_multiple_attachments(
    obj,
    user,
    files: list[dict],
    project=None,
    group_id=None,
    all_or_nothing: bool = False,
) -> tuple[list[Attachment], list[dict]]:
    """
    批量上传附件。

    files: [{"content": bytes, "filename": str, "attachment_type": str, "remark": str}, ...]
    all_or_nothing: 为 True 时任何一个失败整体拒绝（作废流程用）

    返回 (saved_attachments, errors)
    """
    saved = []
    errors = []
    stored_paths = []

    try:
        for i, file_info in enumerate(files):
            try:
                att = upload_attachment(
                    obj=obj,
                    user=user,
                    file_content=file_info["content"],
                    filename=file_info["filename"],
                    attachment_type=file_info["attachment_type"],
                    remark=file_info.get("remark", ""),
                    project=project,
                    group_id=group_id,
                )
                saved.append(att)
                stored_paths.append(att.stored_path)
            except ValidationError as e:
                errors.append({"index": i, "filename": file_info["filename"], "error": str(e)})
                if all_or_nothing:
                    break

        if errors and all_or_nothing:
            for path in stored_paths:
                delete_file(path)
            for att in saved:
                att.delete()
            return [], errors

        return saved, errors
    except Exception:
        for path in stored_paths:
            delete_file(path)
        raise
