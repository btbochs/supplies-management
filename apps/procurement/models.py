"""T5a/T5b: 采购计划与采购合同模型。"""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import (
    MaterialMaster,
    Project,
    Supplier,
    TeamDiscipline,
)
from apps.planning.models import DemandPlanItem


class ProcurementPlanStatus(models.TextChoices):
    DRAFT = "draft", "草稿"
    REPORTED = "reported", "已上报集团"
    COMPLETED = "completed", "已完成采购"
    VOIDED = "voided", "已作废"


class ProcurementPlan(models.Model):
    """采购计划主表。"""

    plan_no = models.CharField("计划编号", max_length=20, unique=True, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        verbose_name="项目",
        related_name="procurement_plans",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        verbose_name="实际操作人",
        related_name="created_procurement_plans",
    )
    responsible_planner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        verbose_name="责任计划员",
        related_name="responsible_procurement_plans",
    )
    create_date = models.DateField("创建日期", auto_now_add=True)
    status = models.CharField(
        "状态",
        max_length=20,
        choices=ProcurementPlanStatus.choices,
        default=ProcurementPlanStatus.DRAFT,
    )
    group_system_no = models.CharField("集团系统采购计划编号", max_length=100, blank=True, default="")
    remark = models.TextField("备注", blank=True, default="")
    void_reason = models.TextField("作废原因", blank=True, default="")
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        verbose_name="作废人",
        null=True,
        blank=True,
        related_name="+",
    )
    voided_at = models.DateTimeField("作废时间", null=True, blank=True)
    group_system_no_updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        verbose_name="集团编号修改人",
        null=True,
        blank=True,
        related_name="+",
    )
    group_system_no_updated_at = models.DateTimeField("集团编号修改时间", null=True, blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    BUSINESS_LOCKED_FIELDS = [
        "project_id",
        "remark",
    ]

    class Meta:
        verbose_name = "采购计划"
        verbose_name_plural = "采购计划"
        constraints = [
            models.UniqueConstraint(
                models.functions.Upper(models.functions.Trim("group_system_no")),
                "project",
                name="unique_group_system_no_per_project",
                condition=~models.Q(status="voided") & ~models.Q(group_system_no=""),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.plan_no} ({self.get_status_display()})"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            old = ProcurementPlan.objects.get(pk=self.pk)
            if old.status in (ProcurementPlanStatus.REPORTED, ProcurementPlanStatus.COMPLETED):
                self._check_locked_fields(old)
        if self.pk is None and not self.plan_no:
            self.plan_no = _next_plan_no()
        if self.pk is None and self.responsible_planner_id is None and self.created_by_id is not None:
            self.responsible_planner_id = self.created_by_id
        super().save(*args, **kwargs)

    def _check_locked_fields(self, old: ProcurementPlan) -> None:
        for field_name in self.BUSINESS_LOCKED_FIELDS:
            old_val = getattr(old, field_name)
            new_val = getattr(self, field_name)
            if old_val != new_val:
                raise ValidationError(
                    f"已上报的采购计划不允许修改业务字段：{self._meta.get_field(field_name).verbose_name}"
                )

    @property
    def is_draft(self) -> bool:
        return self.status == ProcurementPlanStatus.DRAFT

    @property
    def is_reported(self) -> bool:
        return self.status == ProcurementPlanStatus.REPORTED

    @property
    def is_completed(self) -> bool:
        return self.status == ProcurementPlanStatus.COMPLETED

    @property
    def is_voided(self) -> bool:
        return self.status == ProcurementPlanStatus.VOIDED


class ProcurementPlanItem(models.Model):
    """采购计划明细。"""

    procurement_plan = models.ForeignKey(
        ProcurementPlan,
        on_delete=models.CASCADE,
        verbose_name="采购计划",
        related_name="items",
    )
    line_no = models.PositiveIntegerField("序号", validators=[MinValueValidator(1)])
    material = models.ForeignKey(
        MaterialMaster,
        on_delete=models.PROTECT,
        verbose_name="物资",
        related_name="procurement_plan_items",
    )
    discipline = models.CharField("专业", max_length=20, choices=TeamDiscipline.choices)
    qty_needed_total = models.DecimalField("需求汇总数量", max_digits=14, decimal_places=4)
    qty_from_stock = models.DecimalField("库存平衡数量", max_digits=14, decimal_places=4, default=0)
    qty_to_purchase = models.DecimalField("需采购数量", max_digits=14, decimal_places=4)
    unit = models.CharField("计量单位", max_length=50)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "采购计划明细"
        verbose_name_plural = "采购计划明细"
        ordering = ["line_no"]
        constraints = [
            models.UniqueConstraint(
                fields=["procurement_plan", "material", "discipline"],
                name="unique_material_discipline_per_plan",
            )
        ]

    def __str__(self) -> str:
        return f"{self.procurement_plan.plan_no} - {self.material.material_code} ({self.get_discipline_display()})"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            plan = self.procurement_plan
            if plan.status in (ProcurementPlanStatus.REPORTED, ProcurementPlanStatus.COMPLETED):
                old = ProcurementPlanItem.objects.get(pk=self.pk)
                locked = [
                    "material_id",
                    "discipline",
                    "qty_needed_total",
                    "qty_from_stock",
                    "qty_to_purchase",
                    "unit",
                    "remark",
                ]
                for field_name in locked:
                    old_val = getattr(old, field_name)
                    new_val = getattr(self, field_name)
                    if old_val != new_val:
                        raise ValidationError(
                            f"已上报的采购计划不允许修改业务字段：{self._meta.get_field(field_name).verbose_name}"
                        )
        super().save(*args, **kwargs)


class ProcurementPlanItemDemandLink(models.Model):
    """采购明细与需求明细关联表（多对多，带纳入数量）。"""

    procurement_plan_item = models.ForeignKey(
        ProcurementPlanItem,
        on_delete=models.CASCADE,
        verbose_name="采购计划明细",
        related_name="demand_links",
    )
    demand_plan_item = models.ForeignKey(
        DemandPlanItem,
        on_delete=models.PROTECT,
        verbose_name="需求计划明细",
        related_name="procurement_links",
    )
    allocated_qty = models.DecimalField(
        "纳入数量",
        max_digits=14,
        decimal_places=4,
        validators=[MinValueValidator(0)],
    )

    class Meta:
        verbose_name = "采购明细纳入关联"
        verbose_name_plural = "采购明细纳入关联"

    def __str__(self) -> str:
        return f"{self.procurement_plan_item} → {self.demand_plan_item} ({self.allocated_qty})"


def _next_plan_no() -> str:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval('procurement_plan_no_seq')")
        num = cursor.fetchone()[0]
    return f"CG{num:06d}"


class ContractType(models.TextChoices):
    NORMAL = "normal", "普通采购合同"
    FRAMEWORK = "framework", "框架合同"
    MALL_ORDER = "mall_order", "商城订单"


class PricingMethod(models.TextChoices):
    FIXED_UNIT = "fixed_unit", "固定单价"
    FIXED_TOTAL = "fixed_total", "固定总价"
    UNIT_ADJUSTABLE = "unit_adjustable", "单价可调"
    TOTAL_ADJUSTABLE = "total_adjustable", "总价可调"


class ProcurementSource(models.TextChoices):
    COMPANY_CENTRALIZED = "company_centralized", "公司集中采购"
    COMPANY_ENTRUSTED = "company_entrusted", "公司委托项目采购"
    PROJECT_SELF = "project_self", "项目自采"


class ContractStatus(models.TextChoices):
    ACTIVE = "active", "有效"
    VOIDED = "voided", "已作废"


class ProcurementContract(models.Model):
    system_no = models.CharField("系统编号", max_length=20, unique=True, editable=False)
    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        verbose_name="项目",
        related_name="procurement_contracts",
    )
    contract_type = models.CharField(
        "合同类型",
        max_length=20,
        choices=ContractType.choices,
        default=ContractType.NORMAL,
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        verbose_name="供应商",
        related_name="procurement_contracts",
    )
    contract_no = models.CharField("合同号", max_length=200, null=True, blank=True)
    sign_date = models.DateField("签订日期", null=True, blank=True)
    procurement_source = models.CharField(
        "采购来源",
        max_length=30,
        choices=ProcurementSource.choices,
    )
    entrust_info = models.CharField("委托说明", max_length=500, null=True, blank=True)
    contract_subject = models.CharField("合同标的", max_length=500)
    contract_amount = models.DecimalField("合同金额", max_digits=18, decimal_places=2, null=True, blank=True)
    contact_person = models.CharField("联系人", max_length=50, null=True, blank=True)
    contact_phone = models.CharField("联系方式", max_length=50, null=True, blank=True)
    pricing_method = models.CharField(
        "计价方式",
        max_length=30,
        choices=PricingMethod.choices,
        default=PricingMethod.FIXED_UNIT,
    )
    payment_method = models.CharField("付款方式", max_length=200, blank=True, default="")
    group_system_purchase_no = models.CharField("集团系统采购编号", max_length=100, null=True, blank=True)
    remark = models.TextField("备注", blank=True, default="")
    status = models.CharField(
        "状态",
        max_length=20,
        choices=ContractStatus.choices,
        default=ContractStatus.ACTIVE,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        verbose_name="实际操作人",
        related_name="created_procurement_contracts",
    )
    responsible_planner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        verbose_name="责任计划员",
        related_name="responsible_contracts",
    )
    created_at = models.DateTimeField("录入日期", auto_now_add=True)
    void_reason = models.TextField("作废原因", blank=True, default="")
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        verbose_name="作废人",
        null=True,
        blank=True,
        related_name="+",
    )
    voided_at = models.DateTimeField("作废时间", null=True, blank=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "采购合同"
        verbose_name_plural = "采购合同"
        constraints = [
            models.UniqueConstraint(
                models.functions.Upper(models.functions.Trim("contract_no")),
                "project",
                name="unique_contract_no_per_project",
                condition=~models.Q(status="voided") & ~models.Q(contract_no__isnull=True) & ~models.Q(contract_no=""),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.system_no} ({self.contract_no or '无合同号'})"

    def save(self, *args, **kwargs):
        if self.pk is None and not self.system_no:
            self.system_no = _next_contract_no()
        elif self.pk is not None:
            old = ProcurementContract.objects.get(pk=self.pk)
            if old.system_no != self.system_no:
                self.system_no = old.system_no
        if self.pk is None and self.responsible_planner_id is None and self.created_by_id is not None:
            self.responsible_planner_id = self.created_by_id
        super().save(*args, **kwargs)

    @property
    def is_voided(self) -> bool:
        return self.status == ContractStatus.VOIDED

    @property
    def is_active(self) -> bool:
        return self.status == ContractStatus.ACTIVE


class ProcurementContractItem(models.Model):
    contract = models.ForeignKey(
        ProcurementContract,
        on_delete=models.PROTECT,
        verbose_name="合同",
        related_name="items",
    )
    procurement_plan_item = models.ForeignKey(
        ProcurementPlanItem,
        on_delete=models.PROTECT,
        verbose_name="采购计划明细",
        null=True,
        blank=True,
        related_name="contract_items",
    )
    line_no = models.PositiveIntegerField("序号", validators=[MinValueValidator(1)])
    material = models.ForeignKey(
        MaterialMaster,
        on_delete=models.PROTECT,
        verbose_name="物资",
        related_name="procurement_contract_items",
    )
    discipline = models.CharField("专业", max_length=20, choices=TeamDiscipline.choices)
    contracted_qty = models.DecimalField(
        "合同数量",
        max_digits=14,
        decimal_places=4,
        validators=[MinValueValidator(0)],
    )
    unit = models.CharField("计量单位", max_length=50)
    unit_price_excl_tax = models.DecimalField(
        "不含税单价",
        max_digits=18,
        decimal_places=6,
        null=True,
        blank=True,
    )
    unit_price_incl_tax = models.DecimalField(
        "含税单价",
        max_digits=18,
        decimal_places=6,
        null=True,
        blank=True,
    )
    tax_rate = models.DecimalField("税率", max_digits=5, decimal_places=2, default=13)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "采购合同明细"
        verbose_name_plural = "采购合同明细"
        ordering = ["line_no"]
        constraints = [
            models.UniqueConstraint(
                fields=["contract", "procurement_plan_item"],
                name="unique_plan_item_per_contract",
                condition=models.Q(procurement_plan_item__isnull=False),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.contract.system_no} - {self.material.material_code} ({self.get_discipline_display()})"


def _next_contract_no() -> str:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval('procurement_contract_no_seq')")
        num = cursor.fetchone()[0]
    return f"HT{num:06d}"
