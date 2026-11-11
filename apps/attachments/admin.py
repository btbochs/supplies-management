"""T10: 附件后台管理。"""

from __future__ import annotations

from django.contrib import admin

from apps.attachments.models import Attachment


@admin.register(Attachment)
class AttachmentAdmin(admin.ModelAdmin):
    list_display = (
        "original_name",
        "attachment_type",
        "content_type",
        "object_id",
        "size",
        "uploaded_by",
        "uploaded_at",
        "is_deleted",
        "delete_reason",
    )
    list_filter = ("attachment_type", "is_deleted", "content_type")
    search_fields = ("original_name", "remark")
    readonly_fields = (
        "content_type",
        "object_id",
        "project",
        "attachment_type",
        "original_name",
        "stored_path",
        "size",
        "sha256",
        "mime_type",
        "uploaded_by",
        "uploaded_at",
        "group_id",
        "is_deleted",
        "deleted_by",
        "deleted_at",
        "delete_reason",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
