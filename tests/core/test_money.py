"""apps/core/money.py 的舍入测试。

覆盖用例（来自 T0 任务清单）：
- round2(2.345) = 2.35
- round2(2.344) = 2.34
- 负数、整数边界
- round6 对不含税单价的保留 6 位
"""

from decimal import Decimal

import pytest

from apps.core.money import quantize_2, quantize_6, round2, round6


@pytest.mark.parametrize(
    "value, expected",
    [
        (Decimal("2.345"), Decimal("2.35")),
        (Decimal("2.344"), Decimal("2.34")),
        (Decimal("-2.345"), Decimal("-2.35")),
        (Decimal("-2.344"), Decimal("-2.34")),
        (Decimal("5"), Decimal("5.00")),
        (Decimal("-7"), Decimal("-7.00")),
        (Decimal("0"), Decimal("0.00")),
        (Decimal("0.005"), Decimal("0.01")),
        (Decimal("0.004"), Decimal("0.00")),
        (Decimal("1.235"), Decimal("1.24")),
        (Decimal("1.225"), Decimal("1.23")),
        ("2.345", Decimal("2.35")),
        (2, Decimal("2.00")),
    ],
)
def test_round2(value, expected):
    assert round2(value) == expected
    assert quantize_2(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        (Decimal("1.2345678"), Decimal("1.234568")),
        (Decimal("1.2345674"), Decimal("1.234567")),
        (Decimal("-1.2345675"), Decimal("-1.234568")),
        (Decimal("123"), Decimal("123.000000")),
        (Decimal("0"), Decimal("0.000000")),
        ("1.2345675", Decimal("1.234568")),
    ],
)
def test_round6(value, expected):
    assert round6(value) == expected
    assert quantize_6(value) == expected


def test_round2_preserves_half_up_tie_break():
    """0.005 -> 0.01（ROUND_HALF_UP 而不是银行家舍入的 0.00）。"""
    assert round2(Decimal("0.005")) == Decimal("0.01")
    assert round2(Decimal("0.015")) == Decimal("0.02")
    assert round2(Decimal("0.025")) == Decimal("0.03")


def test_round6_no_unnecessary_rounding():
    """已有 6 位以内的值原样返回（精度不变）。"""
    assert round6(Decimal("1.5")) == Decimal("1.500000")
    assert round2(Decimal("1.5")) == Decimal("1.50")
