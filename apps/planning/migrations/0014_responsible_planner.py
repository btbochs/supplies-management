"""T5e: 需求计划增加责任计划员；录入人改名实际操作人。

三步：加可空字段 → 回填（责任计划员 = 实际操作人）→ 收紧为非空。
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def backfill_responsible_planner(apps, schema_editor):
    DemandPlan = apps.get_model("planning", "DemandPlan")
    for plan in DemandPlan.objects.filter(responsible_planner__isnull=True):
        plan.responsible_planner_id = plan.entered_by_id
        plan.save(update_fields=["responsible_planner"])


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("planning", "0013_drawing_nullable_usage_location"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="demandplan",
            name="responsible_planner",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="responsible_demand_plans",
                to=settings.AUTH_USER_MODEL,
                verbose_name="责任计划员",
            ),
        ),
        migrations.RunPython(backfill_responsible_planner, reverse_noop),
        migrations.AlterField(
            model_name="demandplan",
            name="responsible_planner",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="responsible_demand_plans",
                to=settings.AUTH_USER_MODEL,
                verbose_name="责任计划员",
            ),
        ),
        migrations.AlterField(
            model_name="demandplan",
            name="entered_by",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="entered_demand_plans",
                to=settings.AUTH_USER_MODEL,
                verbose_name="实际操作人",
            ),
        ),
    ]
