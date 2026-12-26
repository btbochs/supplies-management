from decimal import Decimal

import django
import pytest
from django.conf import settings


def pytest_configure(config):
    """确保 pytest 运行时 Django 已初始化。"""
    settings.DJANGO_SETTINGS_MODULE = "config.settings"
    django.setup()


@pytest.fixture(autouse=True)
def _ensure_tax_rates(db):
    from apps.core.models import DictTaxRate

    for rate, is_default in [
        (Decimal("13"), True),
        (Decimal("10"), False),
        (Decimal("9"), False),
        (Decimal("3"), False),
    ]:
        DictTaxRate.objects.get_or_create(rate=rate, defaults={"is_active": True, "is_default": is_default})
