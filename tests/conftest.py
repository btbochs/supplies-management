import django
from django.conf import settings


def pytest_configure(config):
    """确保 pytest 运行时 Django 已初始化。"""
    settings.DJANGO_SETTINGS_MODULE = "config.settings"
    django.setup()
