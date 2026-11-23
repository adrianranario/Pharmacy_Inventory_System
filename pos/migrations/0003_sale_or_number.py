from django.db import migrations, models
from django.utils import timezone


def assign_or_numbers(apps, schema_editor):
    Sale = apps.get_model('pos', 'Sale')
    prefix = f'OR-{timezone.localdate().year}-'
    used = set(Sale.objects.values_list('or_number', flat=True))
    sequence = 1

    for sale in Sale.objects.order_by('sale_date', 'pk'):
        if sale.or_number:
            continue
        candidate = f'{prefix}{sequence:04d}'
        while candidate in used:
            sequence += 1
            candidate = f'{prefix}{sequence:04d}'
        sale.or_number = candidate
        sale.save(update_fields=['or_number'])
        used.add(candidate)
        sequence += 1


class Migration(migrations.Migration):

    dependencies = [
        ('pos', '0002_sale_customer_name_sale_vat_exempt'),
    ]

    operations = [
        migrations.AddField(
            model_name='sale',
            name='or_number',
            field=models.CharField(blank=True, default='', max_length=40),
        ),
        migrations.RunPython(assign_or_numbers, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='sale',
            name='or_number',
            field=models.CharField(max_length=40, unique=True),
        ),
    ]
