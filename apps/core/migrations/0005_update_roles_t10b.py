"""T10b: 数据迁移——更新用户组权限，增加删除权限。"""

from django.contrib.auth.management import create_permissions
from django.db import migrations


def ensure_permissions(apps):
    """确保所有权限已创建。"""
    for app_config in apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, verbosity=0)
        app_config.models_module = None


def update_roles(apps, schema_editor):
    """更新三个用户组的权限，增加删除权限。"""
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

    def get_models(names, app_label="core"):
        return [apps.get_model(app_label, name) for name in names]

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
    planning_models = get_models(["DemandPlan", "DemandPlanItem", "DemandPlanCancellation"], "planning")

    basic_add_change_view = get_perms(basic_models, ["add", "change", "view"])
    material_add_change_view = get_perms(material_models, ["add", "change", "view"])
    basic_view_only = get_perms(basic_models, ["view"])
    material_view_only = get_perms(material_models, ["view"])
    planning_add_change_view = get_perms(planning_models, ["add", "change", "view"])
    planning_view_only = get_perms(planning_models, ["view"])

    basic_delete = get_perms(basic_models, ["delete"])
    material_delete = get_perms(material_models, ["delete"])
    demand_plan = apps.get_model("planning", "DemandPlan")
    demand_plan_delete = get_perms([demand_plan], ["delete"])

    planner, _ = Group.objects.get_or_create(name="计划员")
    planner.permissions.set(
        basic_add_change_view
        + material_add_change_view
        + planning_add_change_view
        + basic_delete
        + material_delete
        + demand_plan_delete
    )

    info_admin, _ = Group.objects.get_or_create(name="信息管理员")
    info_admin.permissions.set(
        basic_add_change_view + material_view_only + planning_add_change_view + demand_plan_delete
    )

    keeper, _ = Group.objects.get_or_create(name="仓库管理员")
    keeper.permissions.set(basic_view_only + material_view_only + planning_view_only)


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0004_t10b_delete_rules"),
        ("planning", "0010_t10_attachments"),
    ]

    operations = [
        migrations.RunPython(update_roles, noop),
    ]
