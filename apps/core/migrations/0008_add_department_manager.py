from django.db import migrations


def add_department_manager_role(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.get_or_create(name="部门主管")


def remove_department_manager_role(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name="部门主管").delete()


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0007_sequence_increment_11"),
    ]

    operations = [
        migrations.RunPython(add_department_manager_role, remove_department_manager_role),
    ]
