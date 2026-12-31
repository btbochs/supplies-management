"""T5d 第 6 条："从品种生成具体物资"弹窗共用的 JSON 接口。

三个接口都只允许计划员、信息管理员、超级用户使用（写操作明确列出允许角色，其余拒绝）：
- GET  /core/api/variety-search/              品种搜索
- GET  /core/api/generate-options/            材质/压力等级/标准号下拉选项（仅启用项）
- POST /core/api/materials/generate-from-variety/  生成（组合已存在则返回已有，不重复新建）
"""

from __future__ import annotations

import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from apps.core.models import (
    DictMaterialTexture,
    DictPressureGrade,
    MaterialStatus,
    StandardReference,
    StandardStatus,
)
from apps.core.services.material import get_or_create_concrete_material
from apps.core.services.material_search import search_varieties, variety_search_result_dict
from apps.core.services.roles import can_generate_material


def _user_can_generate(user) -> bool:
    """计划员、信息管理员、超级用户可以从品种生成具体物资。"""
    return can_generate_material(user)


def _forbidden() -> JsonResponse:
    return JsonResponse({"ok": False, "error": "无权从品种生成具体物资"}, status=403)


@login_required
@require_http_methods(["GET"])
def variety_search_api(request):
    if not _user_can_generate(request.user):
        return _forbidden()
    matches = search_varieties(request.GET.get("q", ""))
    return JsonResponse({"results": [variety_search_result_dict(v) for v in matches]})


@login_required
@require_http_methods(["GET"])
def generate_options_api(request):
    if not _user_can_generate(request.user):
        return _forbidden()
    textures = [
        {"id": t.pk, "name": t.texture_name}
        for t in DictMaterialTexture.objects.filter(is_active=True).order_by("texture_name")
    ]
    grades = [
        {"id": g.pk, "system": g.system, "grade": g.grade, "display": str(g)}
        for g in DictPressureGrade.objects.filter(is_active=True).order_by("system", "grade")
    ]
    standards = [
        {"id": s.pk, "standard_no": s.standard_no}
        for s in StandardReference.objects.filter(status=StandardStatus.ACTIVE).order_by("standard_no")
    ]
    return JsonResponse({"textures": textures, "grades": grades, "standards": standards})


def _pick(model, pk_value):
    """按 id 取启用中的字典项；pk_value 为空返回 None；无效返回 False。"""
    if pk_value in (None, "", "null"):
        return None
    try:
        pk_int = int(pk_value)
    except (TypeError, ValueError):
        return False
    obj = model.objects.filter(pk=pk_int).first()
    if obj is None:
        return False
    return obj


@login_required
@require_http_methods(["POST"])
def generate_from_variety_api(request):
    if not _user_can_generate(request.user):
        return _forbidden()

    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"ok": False, "error": "请求内容不是有效的 JSON"}, status=400)

    from apps.core.models import MaterialVariety

    variety_id = payload.get("variety_id")
    if variety_id in (None, "", "null"):
        return JsonResponse({"ok": False, "error": "请选择品种规格"}, status=400)
    try:
        variety = MaterialVariety.objects.filter(pk=int(variety_id), status=MaterialStatus.ACTIVE).first()
    except (TypeError, ValueError):
        variety = None
    if variety is None:
        return JsonResponse({"ok": False, "error": "品种规格不存在或已停用"}, status=400)

    texture = _pick(DictMaterialTexture, payload.get("material_texture_id"))
    grade = _pick(DictPressureGrade, payload.get("pressure_grade_id"))
    standard = _pick(StandardReference, payload.get("standard_reference_id"))
    if texture is False or grade is False or standard is False:
        return JsonResponse({"ok": False, "error": "材质、压力等级或标准号无效"}, status=400)

    if texture is not None and not texture.is_active:
        return JsonResponse({"ok": False, "error": "该材质已停用"}, status=400)
    if grade is not None and not grade.is_active:
        return JsonResponse({"ok": False, "error": "该压力等级已停用"}, status=400)
    if standard is not None and standard.status != StandardStatus.ACTIVE:
        return JsonResponse({"ok": False, "error": "该标准号已停用"}, status=400)

    from django.core.exceptions import ValidationError as DjangoValidationError

    from apps.core.utils import format_material_display

    try:
        material, created = get_or_create_concrete_material(
            variety, material_texture=texture, pressure_grade=grade, standard_reference=standard
        )
    except DjangoValidationError as e:
        return JsonResponse({"ok": False, "error": e.messages[0] if e.messages else str(e)}, status=400)

    return JsonResponse(
        {
            "ok": True,
            "created": created,
            "material": {
                "id": material.pk,
                "code": material.material_code,
                "name": variety.name,
                "spec": variety.spec_model,
                "texture": texture.texture_name if texture else "",
                "pressure": str(grade) if grade else "",
                "standard": standard.standard_no if standard else "",
                "unit": variety.base_unit,
                "display": format_material_display(material),
            },
        }
    )
