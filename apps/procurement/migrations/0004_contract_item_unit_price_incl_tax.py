from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("procurement", "0003_contract"),
    ]

    operations = [
        migrations.AddField(
            model_name="procurementcontractitem",
            name="unit_price_incl_tax",
            field=models.DecimalField(
                blank=True,
                decimal_places=6,
                max_digits=18,
                null=True,
                verbose_name="含税单价",
            ),
        ),
    ]
