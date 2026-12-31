"""金额、数量、单价的统一舍入函数。

全项目只允许在这里做 Decimal 的 quantize 操作，其他位置不得自行 round()。
舍入模式统一为 ROUND_HALF_UP（银行家舍入外的常用商业规则）。
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

TWO_PLACES = Decimal("0.01")
SIX_PLACES = Decimal("0.000001")


def quantize_2(value: Decimal | int | str) -> Decimal:
    """保留 2 位小数：含税单价、各类金额、税额。"""
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def quantize_6(value: Decimal | int | str) -> Decimal:
    """保留 6 位小数：不含税单价。"""
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    return value.quantize(SIX_PLACES, rounding=ROUND_HALF_UP)


round2 = quantize_2
round6 = quantize_6


def format_price(value: Decimal | int | str | None) -> str:
    if value is None:
        return ""
    if not isinstance(value, Decimal):
        value = Decimal(str(value))
    q = value.quantize(SIX_PLACES, rounding=ROUND_HALF_UP)
    s = f"{q:f}"
    dot = s.find(".")
    if dot == -1:
        return s + ".00"
    int_part = s[:dot]
    frac = s[dot + 1 :]
    frac_stripped = frac.rstrip("0")
    if len(frac_stripped) < 2:
        frac_stripped = frac[:2]
    return int_part + "." + frac_stripped
