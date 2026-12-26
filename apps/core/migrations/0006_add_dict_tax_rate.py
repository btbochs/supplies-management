from decimal import Decimal

from django.db import migrations, models


def _insert_initial_tax_rates(apps, schema_editor):
    DictTaxRate = apps.get_model("core", "DictTaxRate")
    data = [
        {"rate": Decimal("13"), "is_active": True, "is_default": True},
        {"rate": Decimal("10"), "is_active": True, "is_default": False},
        {"rate": Decimal("9"), "is_active": True, "is_default": False},
        {"rate": Decimal("3"), "is_active": True, "is_default": False},
    ]
    for row in data:
        DictTaxRate.objects.get_or_create(rate=row["rate"], defaults=row)


def _remove_initial_tax_rates(apps, schema_editor):
    DictTaxRate = apps.get_model("core", "DictTaxRate")
    DictTaxRate.objects.filter(rate__in=[Decimal("13"), Decimal("10"), Decimal("9"), Decimal("3")]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0005_update_roles_t10b"),
    ]

    operations = [
        migrations.CreateModel(
            name="DictTaxRate",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "rate",
                    models.DecimalField(
                        decimal_places=2, max_digits=5, unique=True, verbose_name="税率"
                    ),
                ),
                ("is_active", models.BooleanField(default=True, verbose_name="启用")),
                ("is_default", models.BooleanField(default=False, verbose_name="默认")),
            ],
            options={
                "verbose_name": "税率",
                "verbose_name_plural": "税率",
                "ordering": ["-rate"],
            },
        ),
        migrations.RunPython(_insert_initial_tax_rates, _remove_initial_tax_rates),
    ]
