"""T10: 附件模型。"""

from __future__ import annotations

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models


class AttachmentType(models.TextChoices):
    CONTRACT = "contract", "合同"
    MANUFACTURER_QUALIFICATION = "manufacturer_qualification", "厂家资质"
    QUALITY_CERTIFICATE = "quality_certificate", "质保书"
    INSPECTION_REPORT = "inspection_report", "监检报告"
    CHANGE_EVIDENCE = "change_evidence", "变更依据"
    REQUISITION_SCAN = "requisition_scan", "领料单扫描件"
    INVOICE = "invoice", "发票"
    WECHAT_RECORD = "wechat_record", "微信聊天记录"
    DELIVERY_ORDER_SCAN = "delivery_order_scan", "送货单扫描件"
    ARRIVAL_PHOTO = "arrival_photo", "到货照片"
    RETURN_RECEIPT_SCAN = "return_receipt_scan", "退料单扫描件"
    TRANSFER_RECEIPT_SCAN = "transfer_receipt_scan", "调拨单扫描件"
    INVENTORY_COUNT_SCAN = "inventory_count_scan", "盘点表扫描件"
    IMPORT_SOURCE = "import_source", "导入原始文件"
    OTHER = "other", "其他"


class Attachment(models.Model):
    """
    通用附件，通过 GenericForeignKey 挂到任意业务记录。

    软删除：删除只做标记，文件和记录都保留。
    """

    content_type = models.ForeignKey(
        ContentType,
        on_delete=models.PROTECT,
        verbose_name="关联类型",
    )
    object_id = models.PositiveBigIntegerField("关联对象ID")
    content_object = GenericForeignKey("content_type", "object_id")

    project = models.ForeignKey(
        "core.Project",
        on_delete=models.SET_NULL,
        verbose_name="所属项目",
        null=True,
        blank=True,
        related_name="attachments",
    )
    attachment_type = models.CharField("附件类型", max_length=30, choices=AttachmentType.choices)
    original_name = models.CharField("原始文件名", max_length=500)
    stored_path = models.CharField("存储路径", max_length=500)
    size = models.PositiveIntegerField("文件大小（字节）")
    sha256 = models.CharField("SHA256", max_length=64)
    mime_type = models.CharField("MIME类型", max_length=100)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        verbose_name="上传人",
        related_name="uploaded_attachments",
    )
    uploaded_at = models.DateTimeField("上传时间", auto_now_add=True)
    remark = models.TextField("备注", blank=True, default="")
    group_id = models.UUIDField("分组编号", null=True, blank=True)

    is_deleted = models.BooleanField("已删除", default=False)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        verbose_name="删除人",
        null=True,
        blank=True,
        related_name="deleted_attachments",
    )
    deleted_at = models.DateTimeField("删除时间", null=True, blank=True)
    delete_reason = models.TextField("删除原因", blank=True, default="")

    class Meta:
        verbose_name = "附件"
        verbose_name_plural = "附件"
        indexes = [
            models.Index(fields=["content_type", "object_id"]),
            models.Index(fields=["is_deleted"]),
            models.Index(fields=["group_id"]),
        ]

    def __str__(self) -> str:
        return self.original_name
