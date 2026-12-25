from decimal import Decimal

from apps.core.models import DictTaxRate


def get_active_tax_rates():
    return list(DictTaxRate.objects.filter(is_active=True).order_by("-rate"))


def get_all_tax_rates():
    return list(DictTaxRate.objects.order_by("-rate"))


def get_default_tax_rate() -> Decimal:
    obj = DictTaxRate.objects.filter(is_default=True, is_active=True).first()
    if obj:
        return obj.rate
    obj = DictTaxRate.objects.filter(is_active=True).order_by("-rate").first()
    if obj:
        return obj.rate
    obj = DictTaxRate.objects.order_by("-rate").first()
    if obj:
        return obj.rate
    return Decimal("13")


def validate_tax_rate(rate: Decimal, *, allow_inactive: bool = False) -> None:
    qs = DictTaxRate.objects.filter(rate=rate)
    if not allow_inactive:
        qs = qs.filter(is_active=True)
    if not qs.exists():
        raise ValueError(f"税率 {rate}% 不在可用的税率字典中")
