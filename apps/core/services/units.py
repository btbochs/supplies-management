"""计量单位共用模块。

提供：物资登记单位、单位规范化、折算提示计算、导入行单位判断。
录入页、导入、服务端校验都调用此模块，不要各写一份。
"""

from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from apps.core.models import MaterialMaster


UNIT_ALIASES: dict[str, str] = {
    "m": "米",
    "kg": "千克",
    "公斤": "千克",
    "g": "克",
    "㎡": "平方米",
    "m²": "平方米",
    "m2": "平方米",
    "吨": "吨",
    "t": "吨",
}

_TON_TO_KG = Decimal("1000")
_TON_UNITS = frozenset({"吨"})


def normalize_unit(unit: str | None) -> str:
    if not unit:
        return ""
    unit = unit.strip()
    if not unit:
        return ""
    lowered = unit.lower()
    return UNIT_ALIASES.get(lowered, lowered)


def get_registered_unit(material: "MaterialMaster") -> str:
    return (material.variety.base_unit or "").strip()


_WEIGHT_BASE_UNITS = frozenset({"千克"})


def compute_conversion_hint(
    qty: Decimal,
    excel_unit: str,
    material: "MaterialMaster",
) -> dict[str, Any] | None:
    if not excel_unit or not qty:
        return None
    registered = get_registered_unit(material)
    norm_registered = normalize_unit(registered)
    norm_excel = normalize_unit(excel_unit)
    if norm_excel in _TON_UNITS and norm_registered in _WEIGHT_BASE_UNITS:
        suggested = (qty * _TON_TO_KG).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
        hint = f"{qty} {excel_unit} × 1000 ≈ {suggested} {registered}"
        return {"suggested_qty": suggested, "hint": hint}
    from apps.core.services.material import get_theoretical_weight

    tw = get_theoretical_weight(material)
    if tw is None:
        return None
    if norm_registered not in _WEIGHT_BASE_UNITS:
        return None
    site_unit = (material.variety.site_unit or "").strip()
    conv = None
    if not site_unit:
        conv = material.variety.unit_conversions.filter(is_active=True).first()
        if conv:
            site_unit = conv.site_unit
            tw = conv.theoretical_weight_per_site_unit
    if not site_unit or normalize_unit(excel_unit) != normalize_unit(site_unit):
        return None
    weight_kg = qty * tw
    suggested = weight_kg.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    hint = f"{qty} {excel_unit} × {tw} 千克/{site_unit}"
    hint += f" ≈ {suggested} {registered}"
    return {"suggested_qty": suggested, "hint": hint}


def judge_import_row_unit(
    qty: Decimal,
    excel_unit: str,
    material: "MaterialMaster",
) -> dict[str, Any]:
    registered = get_registered_unit(material)
    norm_excel = normalize_unit(excel_unit)
    norm_registered = normalize_unit(registered)
    if not norm_excel or norm_excel == norm_registered:
        return {"needs_qty_confirm": False, "suggested_qty": None, "hint": ""}
    conversion = compute_conversion_hint(qty, excel_unit, material)
    if conversion:
        return {
            "needs_qty_confirm": True,
            "suggested_qty": conversion["suggested_qty"],
            "hint": f"表格：{qty} {excel_unit} → 登记单位：{registered}；按理论重量折算约 {conversion['suggested_qty']} {registered}",
        }
    return {
        "needs_qty_confirm": True,
        "suggested_qty": None,
        "hint": f"表格单位 {excel_unit} 与登记单位 {registered} 不一致，没有换算数据，请自行填写{registered}数",
    }
