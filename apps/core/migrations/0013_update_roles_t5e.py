"""T5e：按新权限表刷新用户组权限（信息管理员对采购计划只读）。"""

from django.contrib.auth.management import create_permissions
from django.db import migrations


def ensure_permissions(apps):
    """确保所有权限已创建（迁移过程中 post_migrate 还没跑）。"""
    for app_config in apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, verbosity=0)
        app_config.models_module = None


def update_roles(apps, schema_editor):
    ensure_permissions(apps)

    from apps.core.services.roles import ensure_roles

    ensure_roles()


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0012_t5e_staff_relations"),
        ("planning", "0014_responsible_planner"),
        ("procurement", "0006_responsible_planner"),
    ]

    operations = [
        migrations.RunPython(update_roles, reverse_noop),
    ]
