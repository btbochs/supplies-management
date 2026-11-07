"""T3a: 数据迁移——为三个用户组追加需求计划相关权限。"""

from django.contrib.auth.management import create_permissions
from django.db import migrations


def ensure_permissions(apps):
    for app_config in apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, verbosity=0)
        app_config.models_module = None


def update_roles(apps, schema_editor):
    ensure_permissions(apps)

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")

    planning_model_names = ["DemandPlan", "DemandPlanItem", "DemandPlanCancellation"]

    planning_models = [apps.get_model("planning", name) for name in planning_model_names]

    def get_perms(models, actions):
        perms = []
        for model in models:
            ct = ContentType.objects.get_for_model(model)
            for action in actions:
                codename = f"{action}_{model._meta.model_name}"
                perm = Permission.objects.get(content_type=ct, codename=codename)
                perms.append(perm)
        return perms

    planning_full = get_perms(planning_models, ["add", "change", "view", "delete"])
    planning_view = get_perms(planning_models, ["view"])

    planner, _ = Group.objects.get_or_create(name="计划员")
    planner.permissions.add(*planning_full)

    info_admin, _ = Group.objects.get_or_create(name="信息管理员")
    info_admin.permissions.add(*planning_full)

    keeper, _ = Group.objects.get_or_create(name="仓库管理员")
    keeper.permissions.add(*planning_view)


def remove_planning_perms(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")

    planning_model_names = ["DemandPlan", "DemandPlanItem", "DemandPlanCancellation"]
    planning_models = [apps.get_model("planning", name) for name in planning_model_names]

    all_planning_perms = Permission.objects.none()
    for model in planning_models:
        ct = ContentType.objects.get_for_model(model)
        all_planning_perms = all_planning_perms | Permission.objects.filter(content_type=ct)

    for name in ["计划员", "信息管理员", "仓库管理员"]:
        try:
            group = Group.objects.get(name=name)
            group.permissions.remove(*all_planning_perms)
        except Group.DoesNotExist:
            pass


class Migration(migrations.Migration):
    dependencies = [
        ("planning", "0001_initial"),
        ("core", "0002_setup_roles"),
    ]

    operations = [
        migrations.RunPython(update_roles, remove_planning_perms),
    ]
