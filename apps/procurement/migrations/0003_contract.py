import django.core.validators
import django.db.models.deletion
import django.db.models.functions.text
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("procurement", "0002_procurementplan_unique_group_system_no_per_project"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunSQL(
            "CREATE SEQUENCE IF NOT EXISTS procurement_contract_no_seq START WITH 1",
            "DROP SEQUENCE IF EXISTS procurement_contract_no_seq",
        ),
        migrations.CreateModel(
            name="ProcurementContract",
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
                    "system_no",
                    models.CharField(
                        editable=False, max_length=20, unique=True, verbose_name="系统编号"
                    ),
                ),
                (
                    "contract_type",
                    models.CharField(
                        choices=[
                            ("normal", "普通采购合同"),
                            ("framework", "框架合同"),
                            ("mall_order", "商城订单"),
                        ],
                        default="normal",
                        max_length=20,
                        verbose_name="合同类型",
                    ),
                ),
                (
                    "contract_no",
                    models.CharField(
                        blank=True, max_length=200, null=True, verbose_name="合同号"
                    ),
                ),
                (
                    "sign_date",
                    models.DateField(blank=True, null=True, verbose_name="签订日期"),
                ),
                (
                    "procurement_source",
                    models.CharField(
                        choices=[
                            ("company_centralized", "公司集中采购"),
                            ("company_entrusted", "公司委托项目采购"),
                            ("project_self", "项目自采"),
                        ],
                        max_length=30,
                        verbose_name="采购来源",
                    ),
                ),
                (
                    "entrust_info",
                    models.CharField(
                        blank=True, max_length=500, null=True, verbose_name="委托说明"
                    ),
                ),
                (
                    "contract_subject",
                    models.CharField(max_length=500, verbose_name="合同标的"),
                ),
                (
                    "contract_amount",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        max_digits=18,
                        null=True,
                        verbose_name="合同金额",
                    ),
                ),
                (
                    "contact_person",
                    models.CharField(
                        blank=True, max_length=50, null=True, verbose_name="联系人"
                    ),
                ),
                (
                    "contact_phone",
                    models.CharField(
                        blank=True, max_length=50, null=True, verbose_name="联系方式"
                    ),
                ),
                (
                    "pricing_method",
                    models.CharField(
                        choices=[
                            ("fixed_unit", "固定单价"),
                            ("fixed_total", "固定总价"),
                            ("unit_adjustable", "单价可调"),
                            ("total_adjustable", "总价可调"),
                        ],
                        default="fixed_unit",
                        max_length=30,
                        verbose_name="计价方式",
                    ),
                ),
                (
                    "payment_method",
                    models.CharField(
                        blank=True, default="", max_length=200, verbose_name="付款方式"
                    ),
                ),
                (
                    "group_system_purchase_no",
                    models.CharField(
                        blank=True,
                        max_length=100,
                        null=True,
                        verbose_name="集团系统采购编号",
                    ),
                ),
                ("remark", models.TextField(blank=True, default="", verbose_name="备注")),
                (
                    "status",
                    models.CharField(
                        choices=[("active", "有效"), ("voided", "已作废")],
                        default="active",
                        max_length=20,
                        verbose_name="状态",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="录入日期"),
                ),
                (
                    "void_reason",
                    models.TextField(blank=True, default="", verbose_name="作废原因"),
                ),
                (
                    "voided_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="作废时间"),
                ),
                (
                    "project",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="procurement_contracts",
                        to="core.project",
                        verbose_name="项目",
                    ),
                ),
                (
                    "supplier",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="procurement_contracts",
                        to="core.supplier",
                        verbose_name="供应商",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="created_procurement_contracts",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="录入人",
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
            ],
            options={
                "verbose_name": "采购合同",
                "verbose_name_plural": "采购合同",
            },
        ),
        migrations.AddConstraint(
            model_name="procurementcontract",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Upper(
                    django.db.models.functions.text.Trim("contract_no")
                ),
                "project",
                condition=~models.Q(status="voided")
                & ~models.Q(contract_no__isnull=True)
                & ~models.Q(contract_no=""),
                name="unique_contract_no_per_project",
            ),
        ),
        migrations.CreateModel(
            name="ProcurementContractItem",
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
                    "contracted_qty",
                    models.DecimalField(
                        decimal_places=4,
                        max_digits=14,
                        validators=[django.core.validators.MinValueValidator(0)],
                        verbose_name="合同数量",
                    ),
                ),
                ("unit", models.CharField(max_length=50, verbose_name="计量单位")),
                (
                    "unit_price_excl_tax",
                    models.DecimalField(
                        blank=True,
                        decimal_places=6,
                        max_digits=18,
                        null=True,
                        verbose_name="不含税单价",
                    ),
                ),
                (
                    "tax_rate",
                    models.DecimalField(
                        decimal_places=2,
                        default=13,
                        max_digits=5,
                        verbose_name="税率",
                    ),
                ),
                ("remark", models.TextField(blank=True, default="", verbose_name="备注")),
                (
                    "contract",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="items",
                        to="procurement.procurementcontract",
                        verbose_name="合同",
                    ),
                ),
                (
                    "procurement_plan_item",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="contract_items",
                        to="procurement.procurementplanitem",
                        verbose_name="采购计划明细",
                    ),
                ),
                (
                    "material",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="procurement_contract_items",
                        to="core.materialmaster",
                        verbose_name="物资",
                    ),
                ),
            ],
            options={
                "verbose_name": "采购合同明细",
                "verbose_name_plural": "采购合同明细",
                "ordering": ["line_no"],
            },
        ),
        migrations.AddConstraint(
            model_name="procurementcontractitem",
            constraint=models.UniqueConstraint(
                condition=models.Q(("procurement_plan_item__isnull", False)),
                fields=("contract", "procurement_plan_item"),
                name="unique_plan_item_per_contract",
            ),
        ),
    ]
