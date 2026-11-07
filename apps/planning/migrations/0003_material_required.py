# T3a 修复：物资编码改为必填

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0002_setup_roles"),
        ("planning", "0002_setup_planning_roles"),
    ]

    operations = [
        migrations.RunSQL(
            "DELETE FROM planning_demandplanitem WHERE material_id IS NULL",
            migrations.RunSQL.noop,
        ),
        migrations.AlterField(
            model_name="demandplanitem",
            name="material",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="demand_plan_items",
                to="core.materialmaster",
                verbose_name="物资",
            ),
        ),
    ]
