"""计量单位服务模块。

共用函数：可用单位、默认单位、单位规范化、单位验证。
录入页、导入、服务端校验都调用此模块，不要各写一份。
"""

from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from apps.core.models import MaterialMaster

UNIT_ALIASES: dict[str, str] = {
    "m": "米",
    "t": "吨",
    "kg": "千克",
    "公斤": "千克",
    "g": "克",
    "㎡": "平方米",
    "m²": "平方米",
    "m2": "平方米",
}


def normalize_unit(unit: str) -> str:
    if not unit:
        return ""
    unit = unit.strip()
    if not unit:
        return ""
    lowered = unit.lower()
    return UNIT_ALIASES.get(lowered, lowered)


def get_material_available_units(material: "MaterialMaster") -> list[str]:
    units: list[str] = []
    site = (material.site_unit or "").strip()
    base = (material.base_unit or "").strip()
    if site:
        units.append(site)
    if base and (not site or normalize_unit(base) != normalize_unit(site)):
        units.append(base)
    return units


def get_default_unit(material: "MaterialMaster") -> str:
    site = (material.site_unit or "").strip()
    if site:
        return site
    return (material.base_unit or "").strip()


def is_valid_unit_for_material(unit: str, material: "MaterialMaster") -> bool:
    if not unit:
        return False
    norm = normalize_unit(unit)
    if not norm:
        return False
    return any(normalize_unit(u) == norm for u in get_material_available_units(material))


def compute_fold_reference(
    qty: Decimal,
    used_unit: str,
    material: "MaterialMaster",
) -> dict[str, str] | None:
    if not material.has_theoretical_weight:
        return None
    base_unit = (material.base_unit or "").strip()
    if not base_unit:
        return None
    if normalize_unit(used_unit) == normalize_unit(base_unit):
        return None
    conv = material.unit_conversions.filter(is_active=True).first()
    if not conv:
        return None
    try:
        weight = qty * conv.theoretical_weight_per_site_unit
    except Exception:
        return None
    weight = weight.quantize(Decimal("0.01"))
    return {
        "qty": str(qty),
        "from_unit": used_unit,
        "weight": str(weight),
        "to_unit": base_unit,
    }
