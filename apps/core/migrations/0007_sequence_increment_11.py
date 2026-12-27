from django.db import migrations


def pad_material_codes_to_8(apps, schema_editor):
    MaterialMaster = apps.get_model("core", "MaterialMaster")
    for m in MaterialMaster.objects.all():
        code = m.material_code
        if code.startswith("M") and len(code) < 9:
            num = int(code[1:])
            m.material_code = f"M{num:08d}"
            MaterialMaster.objects.filter(pk=m.pk).update(material_code=m.material_code)


def unpad_material_codes_to_6(apps, schema_editor):
    MaterialMaster = apps.get_model("core", "MaterialMaster")
    for m in MaterialMaster.objects.all():
        code = m.material_code
        if code.startswith("M") and len(code) > 7:
            num = int(code[1:])
            m.material_code = f"M{num:06d}"
            MaterialMaster.objects.filter(pk=m.pk).update(material_code=m.material_code)


def set_sequence_from_max_code(apps, schema_editor):
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT COALESCE(MAX(CAST(SUBSTRING(material_code FROM 2) AS INTEGER)), 0) FROM core_materialmaster")
        max_num = cursor.fetchone()[0]
    next_val = max_num + 11 if max_num > 0 else 1
    with connection.cursor() as cursor:
        cursor.execute(f"ALTER SEQUENCE core_material_code_seq INCREMENT BY 11 RESTART WITH {next_val}")


def reset_sequence(apps, schema_editor):
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT COALESCE(MAX(CAST(SUBSTRING(material_code FROM 2) AS INTEGER)), 0) FROM core_materialmaster")
        max_num = cursor.fetchone()[0]
    next_val = max_num + 1 if max_num > 0 else 1
    with connection.cursor() as cursor:
        cursor.execute(f"ALTER SEQUENCE core_material_code_seq INCREMENT BY 1 RESTART WITH {next_val}")


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0006_add_dict_tax_rate"),
    ]

    operations = [
        migrations.RunPython(
            pad_material_codes_to_8,
            unpad_material_codes_to_6,
        ),
        migrations.RunPython(
            set_sequence_from_max_code,
            reset_sequence,
        ),
    ]
