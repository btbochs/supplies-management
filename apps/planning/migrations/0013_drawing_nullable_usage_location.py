import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0005_update_roles_t10b"),
        ("planning", "0012_unique_group_system_demand_no_per_project"),
    ]

    operations = [
        migrations.AlterField(
            model_name="demandplan",
            name="drawing",
            field=models.ForeignKey(
                null=True,
                blank=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="demand_plans",
                to="core.drawinginfo",
                verbose_name="图号",
            ),
        ),
        migrations.AddField(
            model_name="demandplan",
            name="usage_location",
            field=models.CharField(
                blank=True,
                default="",
                max_length=200,
                verbose_name="使用部位",
            ),
        ),
    ]
