from decimal import Decimal

from apps.core.money import format_price


class TestFormatPrice:
    def test_none_returns_empty(self):
        assert format_price(None) == ""

    def test_trailing_zeros_stripped(self):
        assert format_price(Decimal("3.856500")) == "3.8565"

    def test_at_least_two_decimals(self):
        assert format_price(Decimal("3.000000")) == "3.00"

    def test_two_decimals_kept(self):
        assert format_price(Decimal("3.850000")) == "3.85"

    def test_six_decimals_full(self):
        assert format_price(Decimal("3.856543")) == "3.856543"

    def test_one_decimal_padded(self):
        assert format_price(Decimal("100.5")) == "100.50"

    def test_integer_padded(self):
        assert format_price(Decimal("100")) == "100.00"

    def test_string_input(self):
        assert format_price("3.856500") == "3.8565"

    def test_int_input(self):
        assert format_price(5) == "5.00"

    def test_small_value(self):
        assert format_price(Decimal("0.001000")) == "0.001"

    def test_rounding(self):
        assert format_price(Decimal("3.8565435")) == "3.856544"
