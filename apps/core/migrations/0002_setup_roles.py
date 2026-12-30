"""T1: 数据迁移——创建三个用户组并分配权限。"""

from django.contrib.auth.management import create_permissions
from django.db import migrations


def ensure_permissions(apps):
    """确保所有权限已创建（Django 通常在 post_migrate 信号中创建权限）。"""
    for app_config in apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, verbosity=0)
        app_config.models_module = None


def ensure_roles(apps, schema_editor):
    """创建计划员、信息管理员、仓库管理员三个用户组并分配权限。"""
    ensure_permissions(apps)

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")

    basic_model_names = [
        "Project",
        "Team",
        "DictWarehouse",
        "DictCategory",
        "StandardReference",
        "Supplier",
        "DrawingInfo",
        "DictPressurePipeGrade",
    ]
    material_model_names = [
        "MaterialMaster",
        "MaterialAlias",
        "MaterialUnitConversion",
    ]

    def get_models(names):
        return [apps.get_model("core", name) for name in names]

    def get_perms(models, actions):
        # 模型在后续迁移中被删除时（如 MaterialUnitConversion 于 0010 删除），
        # 权限行不会由 create_permissions 生成，这里跳过缺失的权限。
        perms = []
        for model in models:
            ct = ContentType.objects.get_for_model(model)
            for action in actions:
                codename = f"{action}_{model._meta.model_name}"
                perm = Permission.objects.filter(content_type=ct, codename=codename).first()
                if perm is not None:
                    perms.append(perm)
        return perms

    basic_models = get_models(basic_model_names)
    material_models = get_models(material_model_names)

    basic_add_change_view = get_perms(basic_models, ["add", "change", "view"])
    material_add_change_view = get_perms(material_models, ["add", "change", "view"])
    basic_view_only = get_perms(basic_models, ["view"])
    material_view_only = get_perms(material_models, ["view"])

    planner, _ = Group.objects.get_or_create(name="计划员")
    planner.permissions.set(basic_add_change_view + material_add_change_view)

    info_admin, _ = Group.objects.get_or_create(name="信息管理员")
    info_admin.permissions.set(basic_add_change_view + material_view_only)

    keeper, _ = Group.objects.get_or_create(name="仓库管理员")
    keeper.permissions.set(basic_view_only + material_view_only)


def remove_roles(apps, schema_editor):
    """回滚：删除三个用户组。"""
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name__in=["计划员", "信息管理员", "仓库管理员"]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(ensure_roles, remove_roles),
    ]
