from decimal import Decimal

import django
import pytest
from django.conf import settings


def pytest_configure(config):
    """确保 pytest 运行时 Django 已初始化。"""
    settings.DJANGO_SETTINGS_MODULE = "config.settings"
    django.setup()


@pytest.fixture(autouse=True)
def _isolated_staging_root(tmp_path, settings):
    """每个测试用自己的暂存目录，不写仓库里的 var/import_staging。

    并行运行（pytest-xdist）时每个 worker 有独立的测试数据库，但共用同一个文件系统，
    而暂存目录按 user.pk 分目录、保存时会先删掉同一 pk 下的旧目录；
    不同 worker 里的用户主键会重复，共用目录就会互相删掉对方的暂存数据
    （表现为 e2e 拿不到草稿、等不到跳转而超时）。
    """
    settings.IMPORT_STAGING_ROOT = tmp_path / "import_staging"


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
