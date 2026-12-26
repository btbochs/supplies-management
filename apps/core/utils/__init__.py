"""T3a: 核心工具函数。"""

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
    """物资信息的统一显示格式。

    拼接：物资编码、名称、规格型号、材质、标准号（为空的项省略）。
    支持 MaterialMaster 实例和 dict 两种输入。
    """
    code = _get(material, "material_code")
    name = _get(material, "name")
    spec = _get(material, "spec_model")
    texture = _get(material, "material_texture")

    parts = [p for p in (code, name, spec, texture) if p]

    std_ref = getattr(material, "standard_reference", None)
    if std_ref is None and isinstance(material, dict):
        std_ref = material.get("standard_reference")
    if std_ref is not None:
        std_no = _get(std_ref, "standard_no")
        if std_no:
            parts.append(std_no)
    else:
        std_no = _get(material, "standard_no")
        if std_no:
            parts.append(std_no)

    return " ".join(parts)
