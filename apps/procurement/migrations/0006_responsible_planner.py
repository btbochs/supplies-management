"""T5e: 采购计划、采购合同增加责任计划员；创建人/录入人改名实际操作人。

三步：加可空字段 → 回填（责任计划员 = 实际操作人）→ 收紧为非空。
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def backfill_responsible_planner(apps, schema_editor):
    ProcurementPlan = apps.get_model("procurement", "ProcurementPlan")
    for plan in ProcurementPlan.objects.filter(responsible_planner__isnull=True):
        plan.responsible_planner_id = plan.created_by_id
        plan.save(update_fields=["responsible_planner"])
    ProcurementContract = apps.get_model("procurement", "ProcurementContract")
    for contract in ProcurementContract.objects.filter(responsible_planner__isnull=True):
        contract.responsible_planner_id = contract.created_by_id
        contract.save(update_fields=["responsible_planner"])


def reverse_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("procurement", "0005_add_contract_updated_at"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="procurementplan",
            name="responsible_planner",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="responsible_procurement_plans",
                to=settings.AUTH_USER_MODEL,
                verbose_name="责任计划员",
            ),
        ),
        migrations.AddField(
            model_name="procurementcontract",
            name="responsible_planner",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="responsible_contracts",
                to=settings.AUTH_USER_MODEL,
                verbose_name="责任计划员",
            ),
        ),
        migrations.RunPython(backfill_responsible_planner, reverse_noop),
        migrations.AlterField(
            model_name="procurementplan",
            name="responsible_planner",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="responsible_procurement_plans",
                to=settings.AUTH_USER_MODEL,
                verbose_name="责任计划员",
            ),
        ),
        migrations.AlterField(
            model_name="procurementcontract",
            name="responsible_planner",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="responsible_contracts",
                to=settings.AUTH_USER_MODEL,
                verbose_name="责任计划员",
            ),
        ),
        migrations.AlterField(
            model_name="procurementplan",
            name="created_by",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="created_procurement_plans",
                to=settings.AUTH_USER_MODEL,
                verbose_name="实际操作人",
            ),
        ),
        migrations.AlterField(
            model_name="procurementcontract",
            name="created_by",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="created_procurement_contracts",
                to=settings.AUTH_USER_MODEL,
                verbose_name="实际操作人",
            ),
        ),
    ]
