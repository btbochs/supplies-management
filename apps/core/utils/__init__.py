"""T5d: 核心工具函数。"""

from __future__ import annotations

from typing import Any


def _get(obj: Any, key: str, default: str = "") -> str:
    if obj is None:
        return default
    val = getattr(obj, key, None)
    if val is None and isinstance(obj, dict):
        val = obj.get(key)
    return str(val) if val else default


def format_material_display(material: Any) -> str:
    code = _get(material, "material_code")

    variety = getattr(material, "variety", None)
    if variety is None and isinstance(material, dict):
        variety = material.get("variety")

    if variety is not None:
        name = _get(variety, "name")
        spec = _get(variety, "spec_model")
    else:
        name = _get(material, "name")
        spec = _get(material, "spec_model")

    texture_ref = getattr(material, "material_texture", None)
    if texture_ref is not None and hasattr(texture_ref, "texture_name"):
        texture = texture_ref.texture_name
    elif isinstance(material, dict):
        texture = _get(material, "material_texture")
    else:
        texture = _get(material, "material_texture")

    pressure_ref = getattr(material, "pressure_grade", None)
    if pressure_ref is None and isinstance(material, dict):
        pressure_ref = material.get("pressure") or material.get("pressure_grade")
    pressure = str(pressure_ref) if pressure_ref else ""

    std_ref = getattr(material, "standard_reference", None)
    if std_ref is not None:
        std_no = _get(std_ref, "standard_no")
    elif isinstance(material, dict):
        std_no = _get(material, "standard_reference")
        if not std_no:
            std_no = _get(material, "standard_no")
    else:
        std_no = _get(material, "standard_no")

    parts = [p for p in (code, name, spec, texture, pressure, std_no) if p]
    return " ".join(parts)


# ---------------------------------------------------------------------------
# 图号统一显示（缺陷修复：所有显示图号的地方共用以下函数）
# 有图号：图号-用途（用途为空只显示图号）；无图号：无图号-使用部位。
# 图号列筛选值：真实图号用其 id；无图号的用哨兵值 "loc:使用部位"。
# ---------------------------------------------------------------------------

NO_DRAWING_FILTER_PREFIX = "loc:"


def format_drawing_display(drawing: Any, usage_location: str = "") -> str:
    if drawing is not None:
        drawing_no = _get(drawing, "drawing_no")
        purpose = _get(drawing, "purpose")
        parts = [p for p in (drawing_no, purpose) if p]
        return "-".join(parts) if parts else "无图号"
    loc = (usage_location or "").strip()
    return f"无图号-{loc}" if loc else "无图号"


def split_drawing_filter_values(values) -> tuple[list, list]:
    """把图号筛选值拆成（真实图号 id 列表, 无图号使用部位列表）。"""
    ids = [v for v in values if not str(v).startswith(NO_DRAWING_FILTER_PREFIX)]
    locs = [str(v)[len(NO_DRAWING_FILTER_PREFIX) :] for v in values if str(v).startswith(NO_DRAWING_FILTER_PREFIX)]
    return ids, locs


def drawing_filter_q(drawing_field: str, usage_field: str, values):
    """图号列筛选条件：真实图号按 id，无图号按使用部位（drawing 为空）。"""
    from django.db.models import Q

    ids, locs = split_drawing_filter_values(values)
    q = Q()
    if ids:
        q |= Q(**{f"{drawing_field}__in": ids})
    if locs:
        q |= Q(**{f"{drawing_field}__isnull": True, f"{usage_field}__in": locs})
    return q


def drawing_options_from_plans(plans_qs) -> list[dict]:
    """从需求计划 QuerySet 生成图号筛选选项 [{value,label}]。

    取值范围与传入的可见范围一致；无图号的计划按使用部位生成 loc: 选项。
    """
    from apps.core.models import DrawingInfo

    drawing_ids: set = set()
    locs: set = set()
    for d_id, loc in plans_qs.values_list("drawing_id", "usage_location").distinct():
        if d_id:
            drawing_ids.add(d_id)
        else:
            locs.add((loc or "").strip())

    options = [
        {"value": str(d.pk), "label": format_drawing_display(d)}
        for d in DrawingInfo.objects.filter(pk__in=drawing_ids).order_by("drawing_no")
    ]
    options += [
        {"value": NO_DRAWING_FILTER_PREFIX + loc, "label": format_drawing_display(None, loc)} for loc in sorted(locs)
    ]
    return sorted(options, key=lambda o: o["label"])
