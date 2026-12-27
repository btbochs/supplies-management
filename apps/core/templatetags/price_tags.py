from decimal import Decimal

from django import template

from apps.core.money import format_price

register = template.Library()


@register.filter(name="price6")
def price6_filter(value):
    if value is None or value == "" or value == Decimal("0"):
        return "—"
    return format_price(value)
