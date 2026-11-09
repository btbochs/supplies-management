# Generated manually for T3b cleanup

from django.db import migrations, models
from django.utils import timezone


def fill_null_need_dates(apps, schema_editor):
    """Fill null need_date values with the plan's created_at date."""
    DemandPlanItem = apps.get_model('planning', 'DemandPlanItem')
    
    # Find all items with null need_date
    items_with_null = DemandPlanItem.objects.filter(need_date__isnull=True).select_related('demand_plan')
    count = items_with_null.count()
    
    if count > 0:
        print(f"\nFilling {count} items with null need_date...")
        for item in items_with_null:
            # Use the plan's created_at date
            item.need_date = item.demand_plan.created_at.date()
            item.save(update_fields=['need_date'])
        print(f"Filled {count} items with their plan's created_at date.")


def reverse_fill_need_dates(apps, schema_editor):
    """Reverse operation - not needed as we're making the field required."""
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('planning', '0005_add_line_no'),
    ]

    operations = [
        # First, fill null values
        migrations.RunPython(
            fill_null_need_dates,
            reverse_fill_need_dates,
        ),
        # Then, make the field required
        migrations.AlterField(
            model_name='demandplanitem',
            name='need_date',
            field=models.DateField(verbose_name='需用日期'),
        ),
    ]
