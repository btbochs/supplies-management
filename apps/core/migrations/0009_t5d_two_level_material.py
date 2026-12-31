import django.db.models.deletion
from django.db import migrations, models


def check_no_existing_data(apps, schema_editor):
    MaterialMaster = apps.get_model("core", "MaterialMaster")
    if MaterialMaster.objects.exists():
        raise RuntimeError("T5d: 存在旧物资数据，请先清空开发库后再执行迁移")


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0008_add_department_manager"),
    ]

    operations = [
        migrations.RunPython(check_no_existing_data, migrations.RunPython.noop),
        migrations.CreateModel(
            name="DictMaterialTexture",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("texture_name", models.CharField(max_length=100, unique=True, verbose_name="材质名称")),
                ("is_active", models.BooleanField(default=True, verbose_name="启用")),
                ("remark", models.TextField(blank=True, default="", verbose_name="备注")),
            ],
            options={"verbose_name": "材质字典", "verbose_name_plural": "材质字典", "ordering": ["texture_name"]},
        ),
        migrations.CreateModel(
            name="DictPressureGrade",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("system", models.CharField(choices=[("PN", "PN"), ("Class", "Class"), ("LB", "LB"), ("Sch", "Sch"), ("bar", "bar")], max_length=10, verbose_name="体系")),
                ("grade", models.CharField(max_length=50, verbose_name="压力等级")),
                ("is_active", models.BooleanField(default=True, verbose_name="启用")),
                ("remark", models.TextField(blank=True, default="", verbose_name="备注")),
            ],
            options={"verbose_name": "压力等级字典", "verbose_name_plural": "压力等级字典", "ordering": ["system", "grade"]},
        ),
        migrations.AddConstraint(
            model_name="dictpressuregrade",
            constraint=models.UniqueConstraint(fields=("system", "grade"), name="unique_pressure_grade"),
        ),
        migrations.CreateModel(
            name="MaterialVariety",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("variety_code", models.CharField(editable=False, max_length=20, unique=True, verbose_name="品种编码")),
                ("name", models.CharField(max_length=200, verbose_name="品名")),
                ("spec_model", models.CharField(max_length=200, verbose_name="规格型号")),
                ("base_unit", models.CharField(max_length=20, verbose_name="基本单位")),
                ("site_unit", models.CharField(blank=True, default="", max_length=20, verbose_name="现场单位")),
                ("default_theoretical_weight", models.DecimalField(blank=True, decimal_places=4, max_digits=12, null=True, verbose_name="默认理论重量(kg/现场单位)")),
                ("default_is_pressure_pipe", models.BooleanField(default=False, verbose_name="默认压力管道材料")),
                ("status", models.CharField(choices=[("active", "启用"), ("disabled", "停用")], default="active", max_length=20, verbose_name="状态")),
                ("remark", models.TextField(blank=True, default="", verbose_name="备注")),
                ("next_concrete_seq", models.PositiveIntegerField(default=1, editable=False, verbose_name="下一个具体物资序号")),
                ("category", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="varieties", to="core.dictcategory", verbose_name="分类")),
                ("source_project", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="sourced_varieties", to="core.project", verbose_name="来源项目")),
            ],
            options={"verbose_name": "品种规格", "verbose_name_plural": "品种规格"},
        ),
        migrations.AddConstraint(
            model_name="materialvariety",
            constraint=models.UniqueConstraint(fields=("name", "spec_model"), name="unique_variety_identity", nulls_distinct=False),
        ),
        migrations.CreateModel(
            name="MaterialVarietyAlias",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=200, verbose_name="品名")),
                ("alias_name", models.CharField(max_length=100, verbose_name="现场别名")),
                ("is_active", models.BooleanField(default=True, verbose_name="启用")),
                ("remark", models.TextField(blank=True, default="", verbose_name="备注")),
            ],
            options={"verbose_name": "品种现场别名", "verbose_name_plural": "品种现场别名"},
        ),
        migrations.AddConstraint(
            model_name="materialvarietyalias",
            constraint=models.UniqueConstraint(fields=("name", "alias_name"), name="unique_variety_alias"),
        ),
        migrations.RemoveConstraint(
            model_name="materialmaster",
            name="unique_material_identity",
        ),
        migrations.RemoveConstraint(
            model_name="materialalias",
            name="unique_material_alias",
        ),
        migrations.RemoveField(model_name="materialmaster", name="name"),
        migrations.RemoveField(model_name="materialmaster", name="spec_model"),
        migrations.RemoveField(model_name="materialmaster", name="category"),
        migrations.RemoveField(model_name="materialmaster", name="base_unit"),
        migrations.RemoveField(model_name="materialmaster", name="site_unit"),
        migrations.RemoveField(model_name="materialmaster", name="has_theoretical_weight"),
        migrations.RemoveField(model_name="materialmaster", name="default_is_pressure_pipe"),
        migrations.RemoveField(model_name="materialmaster", name="source_project"),
        migrations.RemoveField(model_name="materialmaster", name="material_texture"),
        migrations.AddField(
            model_name="materialmaster",
            name="variety",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="concrete_materials", to="core.materialvariety", verbose_name="品种规格"),
        ),
        migrations.AddField(
            model_name="materialmaster",
            name="material_texture",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="concrete_materials", to="core.dictmaterialtexture", verbose_name="材质"),
        ),
        migrations.AddField(
            model_name="materialmaster",
            name="pressure_grade",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="concrete_materials", to="core.dictpressuregrade", verbose_name="压力等级"),
        ),
        migrations.AddField(
            model_name="materialmaster",
            name="theoretical_weight_override",
            field=models.DecimalField(blank=True, decimal_places=4, max_digits=12, null=True, verbose_name="理论重量覆盖(kg/现场单位)"),
        ),
        migrations.AlterField(
            model_name="materialmaster",
            name="material_code",
            field=models.CharField(editable=False, max_length=30, unique=True, verbose_name="物资编码"),
        ),
        migrations.AlterModelOptions(
            name="materialmaster",
            options={"verbose_name": "具体物资", "verbose_name_plural": "具体物资"},
        ),
        migrations.AddConstraint(
            model_name="materialmaster",
            constraint=models.UniqueConstraint(fields=("variety", "material_texture", "pressure_grade", "standard_reference"), name="unique_concrete_material", nulls_distinct=False),
        ),
        migrations.RemoveField(model_name="materialalias", name="material"),
        migrations.AddField(
            model_name="materialalias",
            name="variety",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="aliases", to="core.materialvariety", verbose_name="品种规格"),
        ),
        migrations.AddConstraint(
            model_name="materialalias",
            constraint=models.UniqueConstraint(fields=("variety", "alias_name"), name="unique_material_alias"),
        ),
        migrations.RemoveField(model_name="materialunitconversion", name="material"),
        migrations.AddField(
            model_name="materialunitconversion",
            name="variety",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="unit_conversions", to="core.materialvariety", verbose_name="品种规格"),
        ),
    ]
