"""T10: 附件面板模板标签。"""

import json

from django import template
from django.contrib.contenttypes.models import ContentType

from apps.attachments.models import AttachmentType
from apps.attachments.registry import get_config

register = template.Library()


@register.inclusion_tag("attachments/_attachment_drawer.html", takes_context=True)
def attachment_panel(context, obj):
    """渲染附件面板抽屉。

    用法：{% attachment_panel object %}

    参数：
        obj: 业务对象实例（如需求计划、采购合同等）
    """
    request = context.get("request")
    user = request.user if request else None

    if obj is None or obj.pk is None:
        return {
            "object_pk": None,
            "content_type_id": None,
            "can_upload": False,
            "allowed_types": [],
            "allowed_types_json": "[]",
        }

    ct = ContentType.objects.get_for_model(obj)
    config = get_config(obj)

    if config is None:
        return {
            "object_pk": obj.pk,
            "content_type_id": ct.id,
            "can_upload": False,
            "allowed_types": [],
            "allowed_types_json": "[]",
        }

    # 检查上传权限
    can_upload = False
    if user and user.is_authenticated:
        if user.is_superuser:
            can_upload = True
        else:
            user_groups = set(user.groups.values_list("name", flat=True))
            can_upload = bool(user_groups & set(config.get("upload_groups", [])))

    # 获取允许的附件类型
    allowed_type_values = config.get("allowed_types", [])
    allowed_types = [(val, AttachmentType(val).label) for val in allowed_type_values]
    allowed_types_json = json.dumps([{"value": val, "label": AttachmentType(val).label} for val in allowed_type_values])

    return {
        "object_pk": obj.pk,
        "content_type_id": ct.id,
        "can_upload": can_upload,
        "allowed_types": allowed_types,
        "allowed_types_json": allowed_types_json,
    }


@register.simple_tag(takes_context=True)
def attachment_count(context, obj):
    """返回对象的有效附件数量。

    用法：{% attachment_count object as count %}
    """
    from apps.attachments.services.attachment import get_attachments_for_object

    if obj is None or obj.pk is None:
        return 0

    attachments = get_attachments_for_object(obj, include_deleted=False)
    return len(attachments)
