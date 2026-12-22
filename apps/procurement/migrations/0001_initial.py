import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("core", "0002_setup_roles"),
        ("planning", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunSQL(
            "CREATE SEQUENCE IF NOT EXISTS procurement_plan_no_seq START WITH 1",
            "DROP SEQUENCE IF EXISTS procurement_plan_no_seq",
        ),
        migrations.CreateModel(
            name="ProcurementPlan",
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
                    "plan_no",
                    models.CharField(
                        editable=False, max_length=20, unique=True, verbose_name="计划编号"
                    ),
                ),
                ("create_date", models.DateField(auto_now_add=True, verbose_name="创建日期")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "草稿"),
                            ("reported", "已上报集团"),
                            ("completed", "已完成采购"),
                            ("voided", "已作废"),
                        ],
                        default="draft",
                        max_length=20,
                        verbose_name="状态",
                    ),
                ),
                (
                    "group_system_no",
                    models.CharField(
                        blank=True, default="", max_length=100, verbose_name="集团系统采购计划编号"
                    ),
                ),
                ("remark", models.TextField(blank=True, default="", verbose_name="备注")),
                (
                    "void_reason",
                    models.TextField(blank=True, default="", verbose_name="作废原因"),
                ),
                (
                    "voided_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="作废时间"),
                ),
                (
                    "group_system_no_updated_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="集团编号修改时间"),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="创建时间"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="更新时间"),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="created_procurement_plans",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="创建人",
                    ),
                ),
                (
                    "project",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="procurement_plans",
                        to="core.project",
                        verbose_name="项目",
                    ),
                ),
                (
                    "voided_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="作废人",
                    ),
                ),
                (
                    "group_system_no_updated_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="集团编号修改人",
                    ),
                ),
            ],
            options={
                "verbose_name": "采购计划",
                "verbose_name_plural": "采购计划",
            },
        ),
        migrations.CreateModel(
            name="ProcurementPlanItem",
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
                    "line_no",
                    models.PositiveIntegerField(
                        validators=[django.core.validators.MinValueValidator(1)],
                        verbose_name="序号",
                    ),
                ),
                (
                    "discipline",
                    models.CharField(
                        choices=[("civil", "土建"), ("installation", "安装")],
                        max_length=20,
                        verbose_name="专业",
                    ),
                ),
                (
                    "qty_needed_total",
                    models.DecimalField(
                        decimal_places=4, max_digits=14, verbose_name="需求汇总数量"
                    ),
                ),
                (
                    "qty_from_stock",
                    models.DecimalField(
                        decimal_places=4,
                        default=0,
                        max_digits=14,
                        verbose_name="库存平衡数量",
                    ),
                ),
                (
                    "qty_to_purchase",
                    models.DecimalField(
                        decimal_places=4, max_digits=14, verbose_name="需采购数量"
                    ),
                ),
                (
                    "unit",
                    models.CharField(max_length=50, verbose_name="计量单位"),
                ),
                ("remark", models.TextField(blank=True, default="", verbose_name="备注")),
                (
                    "material",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="procurement_plan_items",
                        to="core.materialmaster",
                        verbose_name="物资",
                    ),
                ),
                (
                    "procurement_plan",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="items",
                        to="procurement.procurementplan",
                        verbose_name="采购计划",
                    ),
                ),
            ],
            options={
                "verbose_name": "采购计划明细",
                "verbose_name_plural": "采购计划明细",
                "ordering": ["line_no"],
            },
        ),
        migrations.CreateModel(
            name="ProcurementPlanItemDemandLink",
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
                    "allocated_qty",
                    models.DecimalField(
                        decimal_places=4,
                        max_digits=14,
                        validators=[django.core.validators.MinValueValidator(0)],
                        verbose_name="纳入数量",
                    ),
                ),
                (
                    "demand_plan_item",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="procurement_links",
                        to="planning.demandplanitem",
                        verbose_name="需求计划明细",
                    ),
                ),
                (
                    "procurement_plan_item",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="demand_links",
                        to="procurement.procurementplanitem",
                        verbose_name="采购计划明细",
                    ),
                ),
            ],
            options={
                "verbose_name": "采购明细纳入关联",
                "verbose_name_plural": "采购明细纳入关联",
            },
        ),
        migrations.AddConstraint(
            model_name="procurementplanitem",
            constraint=models.UniqueConstraint(
                fields=("procurement_plan", "material", "discipline"),
                name="unique_material_discipline_per_plan",
            ),
        ),
    ]
