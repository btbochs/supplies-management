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
