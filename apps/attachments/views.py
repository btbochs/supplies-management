"""T10: 附件视图。

上传、下载、预览、删除、列表。
"""

from __future__ import annotations

from urllib.parse import quote

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_GET, require_POST

from apps.attachments.models import Attachment
from apps.attachments.registry import get_config
from apps.attachments.services.attachment import (
    check_can_delete_evidence,
    get_attachments_for_object,
    get_protected_group_ids,
    is_attachment_protected,
    soft_delete_attachment,
    upload_attachment,
)
from apps.attachments.services.storage import read_file

PREVIEWABLE_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/gif"}


def _get_current_project_id(request):
    return request.session.get("current_project_id")


def _user_groups(user):
    return set(user.groups.values_list("name", flat=True))


def _parent_visible(user, obj) -> bool:
    """T5e：附件的可见性跟随父单据的可见范围（共用函数在 apps/core/services/access.py）。"""
    from apps.core.services.access import can_view, is_registered

    if user.is_superuser:
        return True
    if obj is None:
        return False
    if is_registered(type(obj)):
        return can_view(user, obj)
    # 导入批次：跟随其生成的需求计划
    plan = getattr(obj, "demand_plan", None)
    if plan is not None:
        return can_view(user, plan)
    if getattr(obj, "imported_by_id", None) == user.pk:
        return True
    # 其他注册对象（全局基础数据、将来的收料单等）：按注册表声明的角色组回退
    config = get_config(obj)
    if config is not None:
        return bool(_user_groups(user) & set(config.get("view_groups", [])))
    return False


def _parent_uploadable(user, obj) -> bool:
    """T5e：附件上传跟随父单据的可改权限；非单据对象按注册表 upload_groups 回退。"""
    from apps.core.services.access import can_edit, is_registered

    if user.is_superuser:
        return True
    if obj is None:
        return False
    if is_registered(type(obj)):
        return can_edit(user, obj)
    if getattr(obj, "demand_plan", None) is not None or hasattr(obj, "imported_by_id"):
        # 导入批次只有系统写入，不允许网页手工上传/删除
        return False
    config = get_config(obj)
    if config is not None:
        return bool(_user_groups(user) & set(config.get("upload_groups", [])))
    return False


def _parent_deletable(user, obj) -> bool:
    """T5e：附件删除（非本人上传时）跟随父单据可改权限；非单据对象按 delete_groups 回退。"""
    from apps.core.services.access import can_edit, is_registered

    if user.is_superuser:
        return True
    if obj is None:
        return False
    if is_registered(type(obj)):
        return can_edit(user, obj)
    if getattr(obj, "demand_plan", None) is not None or hasattr(obj, "imported_by_id"):
        return False
    config = get_config(obj)
    if config is not None:
        return bool(_user_groups(user) & set(config.get("delete_groups", [])))
    return False


def _check_delete_perm(user, attachment):
    if user.is_superuser:
        return True
    if attachment.uploaded_by_id == user.pk:
        return True
    return _parent_deletable(user, attachment.content_object)


def _check_project_match(obj, current_project_id):
    project_id = getattr(obj, "project_id", None)
    if project_id is None:
        return True
    return project_id == current_project_id


def _resolve_object(content_type_id, object_id):
    try:
        ct = ContentType.objects.get(pk=content_type_id)
    except ContentType.DoesNotExist:
        return None, None
    model_class = ct.model_class()
    if model_class is None:
        return None, None
    try:
        obj = model_class.objects.get(pk=object_id)
    except model_class.DoesNotExist:
        return None, None
    return ct, obj


def _format_size(size):
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def _attachment_to_dict(att):
    return {
        "id": att.pk,
        "original_name": att.original_name,
        "attachment_type": att.attachment_type,
        "attachment_type_display": att.get_attachment_type_display(),
        "size": att.size,
        "size_display": _format_size(att.size),
        "uploaded_by": att.uploaded_by.get_username(),
        "uploaded_at": att.uploaded_at.isoformat(),
        "remark": att.remark,
        "group_id": str(att.group_id) if att.group_id else None,
    }


def _file_missing_response():
    return HttpResponse("文件在磁盘上找不到", status=404, content_type="text/plain; charset=utf-8")


@login_required
@require_POST
def attachment_upload(request):
    files = request.FILES.getlist("files")
    if not files:
        return JsonResponse({"error": "请选择至少一个文件"}, status=400)

    content_type_id = request.POST.get("content_type_id")
    object_id = request.POST.get("object_id")
    attachment_type = request.POST.get("attachment_type", "")
    remark = request.POST.get("remark", "")
    confirm_duplicate = request.POST.get("confirm_duplicate", "") == "1"

    if not content_type_id or not object_id:
        return JsonResponse({"error": "缺少关联对象参数"}, status=400)

    ct, obj = _resolve_object(content_type_id, object_id)
    if obj is None:
        return JsonResponse({"error": "关联对象不存在"}, status=404)

    config = get_config(obj)
    if config is None:
        return JsonResponse({"error": "该对象未注册附件功能"}, status=404)

    if not _parent_uploadable(request.user, obj):
        return JsonResponse({"error": "无上传权限"}, status=403)

    current_project_id = _get_current_project_id(request)
    if not _check_project_match(obj, current_project_id):
        return JsonResponse({"error": "对象不属于当前项目"}, status=404)

    if attachment_type not in config["allowed_types"]:
        return JsonResponse({"error": f"不允许的附件类型：{attachment_type}"}, status=400)

    total_size = sum(f.size for f in files)
    max_total = getattr(settings, "ATTACHMENT_MAX_TOTAL_SIZE", 100 * 1024 * 1024)
    if total_size > max_total:
        return JsonResponse({"error": f"上传文件总大小超过限制（最大 {_format_size(max_total)}）"}, status=400)

    project = getattr(obj, "project", None)
    saved = []
    errors = []
    duplicates = []

    for f in files:
        content = f.read()
        try:
            att = upload_attachment(
                obj=obj,
                user=request.user,
                file_content=content,
                filename=f.name,
                attachment_type=attachment_type,
                remark=remark,
                project=project,
                confirm_duplicate=confirm_duplicate,
            )
            saved.append(_attachment_to_dict(att))
        except ValidationError as e:
            msg = e.message if hasattr(e, "message") else str(e)
            if "DUPLICATE_FILE" in str(e):
                duplicates.append({"filename": f.name, "message": "已存在相同文件，是否仍然保存？"})
            else:
                errors.append({"filename": f.name, "error": msg})

    return JsonResponse({"saved": saved, "errors": errors, "duplicates": duplicates})


def _serve_attachment(request, pk, inline=False):
    try:
        att = Attachment.objects.get(pk=pk)
    except Attachment.DoesNotExist:
        return HttpResponse("附件不存在", status=404, content_type="text/plain; charset=utf-8")

    if att.is_deleted:
        return HttpResponse("附件已删除", status=404, content_type="text/plain; charset=utf-8")

    current_project_id = _get_current_project_id(request)
    if not _check_project_match_for_attachment(att, current_project_id):
        return HttpResponse("附件不存在", status=404, content_type="text/plain; charset=utf-8")

    if not _parent_visible(request.user, att.content_object):
        return JsonResponse({"error": "无查看权限"}, status=403)

    content = read_file(att.stored_path)
    if content is None:
        return _file_missing_response()

    if inline and att.mime_type not in PREVIEWABLE_TYPES:
        return HttpResponse("该文件类型不支持预览", status=400, content_type="text/plain; charset=utf-8")

    response = HttpResponse(content, content_type=att.mime_type)
    response["X-Content-Type-Options"] = "nosniff"
    if inline:
        response["Content-Disposition"] = f'inline; filename="{att.original_name}"'
    else:
        encoded_name = quote(att.original_name)
        response["Content-Disposition"] = f"attachment; filename*=UTF-8''{encoded_name}"
    return response


def _check_project_match_for_attachment(att, current_project_id):
    if att.project_id is None:
        return True
    return att.project_id == current_project_id


def get_config_by_content_type(ct):
    model_class = ct.model_class()
    if model_class is None:
        return None
    from apps.attachments.registry import get_config as _get_config

    return _get_config(model_class)


@login_required
@require_GET
def attachment_download(request, pk):
    return _serve_attachment(request, pk, inline=False)


@login_required
@require_GET
def attachment_preview(request, pk):
    return _serve_attachment(request, pk, inline=True)


@login_required
@require_POST
def attachment_delete(request, pk):
    try:
        att = Attachment.objects.get(pk=pk)
    except Attachment.DoesNotExist:
        return JsonResponse({"error": "附件不存在"}, status=404)

    if att.is_deleted:
        return JsonResponse({"error": "附件已删除"}, status=404)

    current_project_id = _get_current_project_id(request)
    if not _check_project_match_for_attachment(att, current_project_id):
        return JsonResponse({"error": "附件不存在"}, status=404)

    try:
        check_can_delete_evidence(att)
    except ValidationError as e:
        return JsonResponse({"error": e.message if hasattr(e, "message") else str(e)}, status=403)

    if not _check_delete_perm(request.user, att):
        return JsonResponse({"error": "无删除权限"}, status=403)

    reason = request.POST.get("reason", "").strip()
    if not reason:
        return JsonResponse({"error": "删除原因不能为空"}, status=400)

    soft_delete_attachment(att, request.user, reason)
    return JsonResponse({"ok": True})


@login_required
@require_GET
def attachment_list(request):
    content_type_id = request.GET.get("content_type_id") or request.GET.get("content_type")
    object_id = request.GET.get("object_id")

    if not content_type_id or not object_id:
        return JsonResponse({"error": "缺少参数"}, status=400)

    ct, obj = _resolve_object(content_type_id, object_id)
    if obj is None:
        return JsonResponse({"error": "对象不存在"}, status=404)

    config = get_config(obj)
    if config is None:
        return JsonResponse({"error": "该对象未注册附件功能"}, status=404)

    current_project_id = _get_current_project_id(request)
    if not _check_project_match(obj, current_project_id):
        return JsonResponse({"error": "对象不属于当前项目"}, status=404)

    if not _parent_visible(request.user, obj):
        return JsonResponse({"error": "无查看权限"}, status=403)

    attachments = get_attachments_for_object(obj, include_deleted=False)
    can_upload = _parent_uploadable(request.user, obj)
    can_delete = _parent_deletable(request.user, obj)

    # 批量查询受保护的分组编号（避免 N+1）
    protected_group_ids = get_protected_group_ids(attachments)

    # 预查询作废依据的日期信息（用于显示）
    group_ids = {att.group_id for att in attachments if att.group_id and att.attachment_type == "change_evidence"}
    cancellation_map = {}
    if group_ids:
        from apps.planning.models import DemandPlanCancellation

        cancellations = DemandPlanCancellation.objects.filter(group_id__in=group_ids).order_by("record_date")
        for c in cancellations:
            cancellation_map[c.group_id] = c.record_date.strftime("%Y-%m-%d %H:%M")

    items = []
    for att in attachments:
        d = _attachment_to_dict(att)
        protected = is_attachment_protected(att, protected_group_ids)
        d["is_protected"] = protected
        if protected:
            d["can_delete"] = False
            if att.group_id and att.attachment_type == "change_evidence":
                d["is_cancellation_evidence"] = True
                d["cancellation_date"] = cancellation_map.get(att.group_id, "")
            if att.attachment_type == "import_source":
                d["is_import_source"] = True
        else:
            d["can_delete"] = can_delete or att.uploaded_by_id == request.user.pk
        d["can_preview"] = att.mime_type in PREVIEWABLE_TYPES
        items.append(d)

    return JsonResponse({"attachments": items, "can_upload": can_upload})
