# Generated manually for T3b cleanup

from django.db import migrations, models
import django.core.validators


def fill_null_line_numbers(apps, schema_editor):
    """Fill null line_no values with sequential numbers."""
    DemandPlanItem = apps.get_model('planning', 'DemandPlanItem')
    DemandPlan = apps.get_model('planning', 'DemandPlan')
    
    # Process each plan separately
    plans = DemandPlan.objects.all()
    total_filled = 0
    
    for plan in plans:
        # Get items for this plan, ordered by id (as a stable order)
        items = DemandPlanItem.objects.filter(demand_plan=plan).order_by('id')
        
        # Fill null line_no values
        for idx, item in enumerate(items, start=1):
            if item.line_no is None or item.line_no == 0:
                item.line_no = idx
                item.save(update_fields=['line_no'])
                total_filled += 1
    
    if total_filled > 0:
        print(f"\nFilled {total_filled} items with null or zero line_no.")


def reverse_fill_line_numbers(apps, schema_editor):
    """Reverse operation - not needed as we're making the field required."""
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('planning', '0006_make_need_date_required'),
    ]

    operations = [
        # First, fill null values
        migrations.RunPython(
            fill_null_line_numbers,
            reverse_fill_line_numbers,
        ),
        # Then, make the field required with validator
        migrations.AlterField(
            model_name='demandplanitem',
            name='line_no',
            field=models.PositiveIntegerField(
                verbose_name='序号',
                validators=[django.core.validators.MinValueValidator(1)]
            ),
        ),
    ]
