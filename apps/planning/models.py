"""T3a: 需求计划模型（demand_plan, demand_plan_item, demand_plan_cancellation, demand_plan_import_batch）。"""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Trim, Upper

from apps.core.models import (
    DictPressurePipeGrade,
    DrawingInfo,
    MaterialMaster,
    Project,
    Team,
)


class DemandPlanStatus(models.TextChoices):
    DRAFT = "draft", "草稿"
    SUBMITTED = "submitted", "已提交"
    CANCELLED = "cancelled", "已作废"


class ApprovalStatus(models.TextChoices):
    NOT_REQUIRED = "not_required", "不需要"
    PENDING = "pending", "未报审"
    IN_PROGRESS = "in_progress", "报审流转中"
    REJECTED = "rejected", "退回"
    COMPLETED = "completed", "已报审闭环"


class CancellationReasonType(models.TextChoices):
    DESIGN_CHANGE = "design_change", "设计变更"
    DRAWING_REVISION = "drawing_revision", "图纸升版"
    PLAN_ERROR = "plan_error", "计划错误"
    OTHER = "other", "其他"


class DemandPlan(models.Model):
    """
    需求计划主表。

    提交后业务内容字段锁定，三个状态跟踪字段例外：
    - 表头 group_system_demand_no
    - 明细 approval_status、current_submission_no
    """

    plan_no = models.CharField("计划编号", max_length=20, unique=True, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT, verbose_name="项目", related_name="demand_plans")
    team = models.ForeignKey(Team, on_delete=models.PROTECT, verbose_name="申报班组", related_name="demand_plans")
    drawing = models.ForeignKey(
        DrawingInfo,
        on_delete=models.PROTECT,
        verbose_name="图号",
        null=True,
        blank=True,
        related_name="demand_plans",
    )
    usage_location = models.CharField("使用部位", max_length=200, blank=True, default="")
    origin_plan = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        verbose_name="重报原计划",
        null=True,
        blank=True,
        related_name="resubmitted_plans",
    )
    submitted_by = models.CharField("申报人", max_length=100, help_text="班组人员姓名")
    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        verbose_name="实际操作人",
        related_name="entered_demand_plans",
    )
    responsible_planner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        verbose_name="责任计划员",
        related_name="responsible_demand_plans",
    )
    submit_date = models.DateTimeField("提交时间", null=True, blank=True)
    status = models.CharField(
        "状态",
        max_length=20,
        choices=DemandPlanStatus.choices,
        default=DemandPlanStatus.DRAFT,
    )
    group_system_demand_no = models.CharField("集团系统需求编号", max_length=100, blank=True, default="")
    remark = models.TextField("备注", blank=True, default="")
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "需求计划"
        verbose_name_plural = "需求计划"
        constraints = [
            models.UniqueConstraint(
                Upper(Trim("group_system_demand_no")),
                "project",
                name="unique_group_system_demand_no_per_project",
                condition=~models.Q(status="cancelled") & ~models.Q(group_system_demand_no=""),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.plan_no} ({self.get_status_display()})"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            old = DemandPlan.objects.get(pk=self.pk)
            if old.status == DemandPlanStatus.SUBMITTED:
                self._check_locked_fields(old)
        if self.pk is None and not self.plan_no:
            self.plan_no = _next_plan_no()
        if self.pk is None and self.responsible_planner_id is None and self.entered_by_id is not None:
            self.responsible_planner_id = self.entered_by_id
        super().save(*args, **kwargs)

    def _check_locked_fields(self, old: DemandPlan) -> None:
        locked = ["team_id", "drawing_id", "submitted_by", "remark", "usage_location"]
        for field_name in locked:
            old_val = getattr(old, field_name)
            new_val = getattr(self, field_name)
            if old_val != new_val:
                raise ValidationError(
                    f"已提交的需求计划不允许修改业务字段：{self._meta.get_field(field_name).verbose_name}"
                )

    @property
    def is_draft(self) -> bool:
        return self.status == DemandPlanStatus.DRAFT

    @property
    def is_submitted(self) -> bool:
        return self.status == DemandPlanStatus.SUBMITTED

    @property
    def is_cancelled(self) -> bool:
        return self.status == DemandPlanStatus.CANCELLED

    @property
    def has_partial_cancellation(self) -> bool:
        """是否有部分明细被作废（计划仍为已提交状态）。"""
        if self.status != DemandPlanStatus.SUBMITTED:
            return False
        return self.cancellations.filter(demand_plan_item__isnull=False).exists()


class DemandPlanItem(models.Model):
    """需求计划明细。"""

    demand_plan = models.ForeignKey(DemandPlan, on_delete=models.CASCADE, verbose_name="需求计划", related_name="items")
    line_no = models.PositiveIntegerField("序号", validators=[MinValueValidator(1)])
    material = models.ForeignKey(
        MaterialMaster,
        on_delete=models.PROTECT,
        verbose_name="物资",
        related_name="demand_plan_items",
    )
    spec_text_snapshot = models.CharField(
        "规格快照",
        max_length=500,
        blank=True,
        default="",
        help_text="提交时由系统自动生成",
    )
    qty = models.DecimalField("数量", max_digits=12, decimal_places=4)
    unit = models.CharField("计量单位", max_length=50)
    need_date = models.DateField("需用日期")
    is_pressure_pipe = models.BooleanField("是否压力管道材料", default=False)
    pressure_pipe_grade = models.ForeignKey(
        DictPressurePipeGrade,
        on_delete=models.SET_NULL,
        verbose_name="压力管道等级",
        null=True,
        blank=True,
    )
    required_documents_note = models.TextField("所需资料说明", blank=True, default="")
    brand_or_special_requirement = models.TextField("品牌或特殊要求", blank=True, default="")
    approval_status = models.CharField(
        "到货报审状态",
        max_length=20,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.PENDING,
    )
    current_submission_no = models.CharField("当前报审表编号", max_length=100, blank=True, default="")
    remark = models.TextField("备注", blank=True, default="")
    approval_status_updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        verbose_name="报审状态修改人",
        null=True,
        blank=True,
        related_name="+",
    )
    approval_status_updated_at = models.DateTimeField("报审状态修改时间", null=True, blank=True)
    current_submission_no_updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        verbose_name="报审编号修改人",
        null=True,
        blank=True,
        related_name="+",
    )
    current_submission_no_updated_at = models.DateTimeField("报审编号修改时间", null=True, blank=True)
    import_batch = models.ForeignKey(
        "DemandPlanImportBatch",
        on_delete=models.SET_NULL,
        verbose_name="导入批次",
        null=True,
        blank=True,
        related_name="items",
    )

    class Meta:
        verbose_name = "需求计划明细"
        verbose_name_plural = "需求计划明细"
        ordering = ["line_no"]
        constraints = [
            models.UniqueConstraint(
                fields=["demand_plan", "line_no"],
                name="unique_line_no_per_plan",
            )
        ]

    def __str__(self) -> str:
        return f"{self.demand_plan.plan_no} - {self.material.material_code}"

    BUSINESS_LOCKED_FIELDS = [
        "line_no",
        "material_id",
        "spec_text_snapshot",
        "qty",
        "unit",
        "need_date",
        "is_pressure_pipe",
        "pressure_pipe_grade_id",
        "required_documents_note",
        "brand_or_special_requirement",
        "remark",
    ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            plan = self.demand_plan
            if plan.status == DemandPlanStatus.SUBMITTED:
                old = DemandPlanItem.objects.get(pk=self.pk)
                for field_name in self.BUSINESS_LOCKED_FIELDS:
                    old_val = getattr(old, field_name)
                    new_val = getattr(self, field_name)
                    if old_val != new_val:
                        raise ValidationError(
                            f"已提交的需求计划不允许修改业务字段：{self._meta.get_field(field_name).verbose_name}"
                        )
        super().save(*args, **kwargs)


class DemandPlanCancellation(models.Model):
    """
    需求计划作废记录。

    一旦创建，不可修改、不可删除、不可撤销。
    同一条明细不能重复作废。
    """

    demand_plan = models.ForeignKey(
        DemandPlan,
        on_delete=models.PROTECT,
        verbose_name="需求计划",
        related_name="cancellations",
    )
    demand_plan_item = models.ForeignKey(
        DemandPlanItem,
        on_delete=models.PROTECT,
        verbose_name="需求计划明细",
        null=True,
        blank=True,
        related_name="cancellations",
    )
    reason_type = models.CharField("原因类型", max_length=30, choices=CancellationReasonType.choices)
    reason_desc = models.TextField("原因说明")
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        verbose_name="记录人",
        related_name="recorded_cancellations",
    )
    record_date = models.DateTimeField("记录时间", auto_now_add=True)
    group_id = models.UUIDField("分组编号", null=True, blank=True)

    class Meta:
        verbose_name = "需求计划作废记录"
        verbose_name_plural = "需求计划作废记录"

    def __str__(self) -> str:
        if self.demand_plan_item_id:
            return f"作废明细 {self.demand_plan_item_id} ({self.get_reason_type_display()})"
        return f"作废计划 {self.demand_plan.plan_no} ({self.get_reason_type_display()})"


class DemandPlanImportBatch(models.Model):
    """
    需求计划 Excel 导入批次记录。

    一次导入 = 一个班组 + 一个文件 = 一份需求计划草稿。
    批次与草稿一对一。
    """

    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        verbose_name="项目",
        related_name="import_batches",
    )
    team = models.ForeignKey(
        Team,
        on_delete=models.PROTECT,
        verbose_name="班组",
        related_name="import_batches",
    )
    applicant = models.CharField("申报人", max_length=100)
    source_file_name = models.CharField("原始文件名", max_length=500)
    source_sha256 = models.CharField("文件哈希", max_length=64)
    imported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        verbose_name="导入人",
        related_name="import_batches",
    )
    import_date = models.DateTimeField("导入时间", auto_now_add=True)
    total_rows = models.PositiveIntegerField("数据行总数")
    imported_rows = models.PositiveIntegerField("实际导入行数")
    excluded_rows = models.PositiveIntegerField("排除行数")
    demand_plan = models.OneToOneField(
        DemandPlan,
        on_delete=models.SET_NULL,
        verbose_name="需求计划",
        null=True,
        blank=True,
        related_name="import_batch",
    )
    report = models.JSONField("导入报告", default=dict, blank=True)

    class Meta:
        verbose_name = "导入批次"
        verbose_name_plural = "导入批次"

    def __str__(self) -> str:
        return f"导入批次 {self.pk} ({self.source_file_name})"


def _next_plan_no() -> str:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval('planning_demand_plan_no_seq')")
        num = cursor.fetchone()[0]
    return f"XQ{num:06d}"
