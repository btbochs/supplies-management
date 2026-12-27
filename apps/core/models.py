"""T1: 基础数据模型（11 张表）。"""

from __future__ import annotations

from django.db import models


class ProjectStatus(models.TextChoices):
    ACTIVE = "active", "进行中"
    ARCHIVED = "archived", "已归档"


class TeamDiscipline(models.TextChoices):
    CIVIL = "civil", "土建"
    INSTALLATION = "installation", "安装"


class StandardStatus(models.TextChoices):
    ACTIVE = "active", "现行"
    ABOLISHED = "abolished", "废止"


class MaterialStatus(models.TextChoices):
    ACTIVE = "active", "启用"
    DISABLED = "disabled", "停用"


class SupplierStatus(models.TextChoices):
    QUALIFIED = "qualified", "合格"
    BLACKLIST = "blacklist", "黑名单"
    DISABLED = "disabled", "停用"


class Project(models.Model):
    project_name = models.CharField("项目名称", max_length=200)
    project_code = models.CharField("项目编码", max_length=50)
    start_date = models.DateField("开始日期", null=True, blank=True)
    end_date = models.DateField("结束日期", null=True, blank=True)
    status = models.CharField("状态", max_length=20, choices=ProjectStatus.choices, default=ProjectStatus.ACTIVE)
    archived_at = models.DateTimeField("归档时间", null=True, blank=True)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "项目"
        verbose_name_plural = "项目"

    def __str__(self) -> str:
        return f"{self.project_code} {self.project_name}"


class Team(models.Model):
    project = models.ForeignKey(Project, on_delete=models.PROTECT, verbose_name="项目", related_name="teams")
    team_name = models.CharField("班组名称", max_length=100)
    leader = models.CharField("班组负责人", max_length=50, blank=True, default="")
    discipline = models.CharField("专业", max_length=20, choices=TeamDiscipline.choices, blank=True, default="")
    is_active = models.BooleanField("启用", default=True)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "班组"
        verbose_name_plural = "班组"

    def __str__(self) -> str:
        return self.team_name


class DictCategory(models.Model):
    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, verbose_name="上级分类", null=True, blank=True, related_name="children"
    )
    category_code = models.CharField("分类编码", max_length=50)
    category_name = models.CharField("分类名称", max_length=100)
    level = models.PositiveSmallIntegerField("层级", default=1)
    is_active = models.BooleanField("启用", default=True)

    class Meta:
        verbose_name = "物资分类"
        verbose_name_plural = "物资分类"

    def __str__(self) -> str:
        return f"{self.category_code} {self.category_name}"

    def save(self, *args, **kwargs):
        if self.parent_id:
            self.level = self.parent.level + 1
        else:
            self.level = 1
        super().save(*args, **kwargs)


class DictWarehouse(models.Model):
    project = models.ForeignKey(Project, on_delete=models.PROTECT, verbose_name="项目", related_name="warehouses")
    warehouse_name = models.CharField("仓库名称", max_length=100)
    is_active = models.BooleanField("启用", default=True)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "仓库/库别"
        verbose_name_plural = "仓库/库别"

    def __str__(self) -> str:
        return self.warehouse_name


class StandardReference(models.Model):
    standard_family_code = models.CharField("标准族编号", max_length=50, help_text="如 GB/T 8163（不含年份）")
    standard_no = models.CharField("完整标准号", max_length=100, help_text="如 GB/T 8163-2018")
    standard_name = models.CharField("标准名称", max_length=200, blank=True, default="")
    publish_date = models.DateField("发布日期", null=True, blank=True)
    implement_date = models.DateField("实施日期", null=True, blank=True)
    replaces_standard = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        verbose_name="替代旧标准",
        null=True,
        blank=True,
        related_name="replaced_by",
    )
    status = models.CharField("状态", max_length=20, choices=StandardStatus.choices, default=StandardStatus.ACTIVE)

    class Meta:
        verbose_name = "标准号"
        verbose_name_plural = "标准号"

    def __str__(self) -> str:
        return self.standard_no

    def save(self, *args, **kwargs):
        """
        保存标准号，当 standard_family_code 变化时，级联重算所有引用该标准号的物资的 lineage_group_id。

        禁止对 standard_family_code 字段使用 queryset.update()，必须通过此方法保存。
        """
        from apps.core.services.material import compute_lineage_group_id, normalize_standard_family

        is_new = self.pk is None
        family_code_changed = False
        if not is_new:
            try:
                old = StandardReference.objects.get(pk=self.pk)
                family_code_changed = normalize_standard_family(old.standard_family_code) != normalize_standard_family(
                    self.standard_family_code
                )
            except StandardReference.DoesNotExist:
                family_code_changed = True

        super().save(*args, **kwargs)

        # 级联更新：standard_family_code 变化时，重算所有引用物资的 lineage
        if family_code_changed:
            for material in self.materials.all():
                material.lineage_group_id = compute_lineage_group_id(
                    material.name, material.spec_model, material.material_texture, self
                )
                # 直接 update 以避免再次触发 save() 里的重复检查（族编号变化不改变四要素的规范化值）
                MaterialMaster.objects.filter(pk=material.pk).update(lineage_group_id=material.lineage_group_id)


class MaterialMaster(models.Model):
    """
    物资主数据（物资编码表）。

    重要字段保护说明：
    - material_code: 由数据库序列自动生成，保存后不可修改
    - lineage_group_id: 由四要素（name, spec_model, material_texture, standard_reference）自动计算，保存后自动重算

    禁止操作：
    - 禁止对 material_code、lineage_group_id、name、spec_model、material_texture、standard_reference
      这 6 个字段使用 queryset.update() 或 bulk_create()，否则会绕过 save() 层的 lineage 重算和重复检查。
    - 必须使用 Model.save() 或 create_material() 服务函数保存物资。
    """

    material_code = models.CharField("物资编码", max_length=20, unique=True, editable=False)
    name = models.CharField("名称", max_length=200)
    spec_model = models.CharField("规格型号", max_length=200)
    material_texture = models.CharField("材质", max_length=100)
    standard_reference = models.ForeignKey(
        StandardReference,
        on_delete=models.PROTECT,
        verbose_name="标准号",
        null=True,
        blank=True,
        related_name="materials",
    )
    category = models.ForeignKey(
        DictCategory,
        on_delete=models.SET_NULL,
        verbose_name="分类",
        null=True,
        blank=True,
        related_name="materials",
    )
    lineage_group_id = models.UUIDField("归并组ID", null=True, blank=True, editable=False)
    base_unit = models.CharField("计量单位", max_length=20)
    site_unit = models.CharField("现场单位", max_length=20, blank=True, default="")
    has_theoretical_weight = models.BooleanField("有理论重量换算", default=False)
    default_is_pressure_pipe = models.BooleanField("默认压力管道", default=False)
    status = models.CharField("状态", max_length=20, choices=MaterialStatus.choices, default=MaterialStatus.ACTIVE)
    source_project = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        verbose_name="来源项目",
        null=True,
        blank=True,
        related_name="sourced_materials",
    )
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "物资编码"
        verbose_name_plural = "物资编码"
        constraints = [
            models.UniqueConstraint(
                fields=["name", "spec_model", "material_texture", "standard_reference"],
                name="unique_material_identity",
            ),
        ]

    def __str__(self) -> str:
        from apps.core.utils import format_material_display

        return format_material_display(self)

    def save(self, *args, **kwargs):
        """
        保存物资，自动处理：
        1. 首次创建时生成 material_code（由数据库序列）
        2. 计算或重算 lineage_group_id（由四要素决定）
        3. 检查规范化后重复（抛 ValidationError）

        禁止对四要素字段使用 queryset.update() 或 bulk_create()，必须通过此方法保存。
        """
        from apps.core.services.material import (
            _check_duplicate,
            _next_material_code,
            compute_lineage_group_id,
            normalize_for_lineage,
        )

        is_new = self.pk is None

        # 检测四要素是否变化（仅更新时）
        four_fields_changed = False
        if not is_new:
            try:
                old = MaterialMaster.objects.get(pk=self.pk)
                four_fields_changed = (
                    normalize_for_lineage(old.name) != normalize_for_lineage(self.name)
                    or normalize_for_lineage(old.spec_model) != normalize_for_lineage(self.spec_model)
                    or normalize_for_lineage(old.material_texture) != normalize_for_lineage(self.material_texture)
                    or old.standard_reference_id != self.standard_reference_id
                )
            except MaterialMaster.DoesNotExist:
                four_fields_changed = True

        # 首次创建或四要素变化时：重算 lineage + 检查重复
        if is_new or four_fields_changed:
            # 检查规范化后重复
            _check_duplicate(
                self.name, self.spec_model, self.material_texture, self.standard_reference, exclude_pk=self.pk
            )
            # 重算 lineage
            self.lineage_group_id = compute_lineage_group_id(
                self.name, self.spec_model, self.material_texture, self.standard_reference
            )

        # 首次创建时生成 material_code
        if is_new and not self.material_code:
            insert_after = getattr(self, "_insert_after", None)
            if insert_after is not None:
                from apps.core.services.material import insert_material_code

                self.material_code = insert_material_code(insert_after)
            else:
                self.material_code = _next_material_code()

        super().save(*args, **kwargs)
        if hasattr(self, "_insert_after"):
            self._insert_after = None


class MaterialAlias(models.Model):
    material = models.ForeignKey(MaterialMaster, on_delete=models.PROTECT, verbose_name="物资", related_name="aliases")
    alias_name = models.CharField("现场别名", max_length=100)
    is_active = models.BooleanField("启用", default=True)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "物资别名"
        verbose_name_plural = "物资别名"
        constraints = [
            models.UniqueConstraint(fields=["material", "alias_name"], name="unique_material_alias"),
        ]

    def __str__(self) -> str:
        return self.alias_name


class MaterialUnitConversion(models.Model):
    material = models.ForeignKey(
        MaterialMaster,
        on_delete=models.PROTECT,
        verbose_name="物资",
        related_name="unit_conversions",
    )
    site_unit = models.CharField("现场单位", max_length=20)
    base_unit = models.CharField("计量单位", max_length=20)
    theoretical_weight_per_site_unit = models.DecimalField("理论重量", max_digits=12, decimal_places=4)
    is_active = models.BooleanField("启用", default=True)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "单位换算"
        verbose_name_plural = "单位换算"

    def __str__(self) -> str:
        return f"{self.material.material_code} {self.site_unit}→{self.base_unit}"

    def full_clean(self, *args, **kwargs):
        if not self.material.has_theoretical_weight:
            from django.core.exceptions import ValidationError

            raise ValidationError("只有 has_theoretical_weight=True 的物资才能建立单位换算")
        super().full_clean(*args, **kwargs)


class Supplier(models.Model):
    supplier_name = models.CharField("供应商名称", max_length=200)
    credit_code = models.CharField("统一社会信用代码", max_length=50, blank=True, default="")
    contact_person = models.CharField("联系人", max_length=50, blank=True, default="")
    contact_phone = models.CharField("联系电话", max_length=50, blank=True, default="")
    status = models.CharField("状态", max_length=20, choices=SupplierStatus.choices, default=SupplierStatus.QUALIFIED)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "供应商"
        verbose_name_plural = "供应商"

    def __str__(self) -> str:
        return self.supplier_name


class DrawingInfo(models.Model):
    project = models.ForeignKey(Project, on_delete=models.PROTECT, verbose_name="项目", related_name="drawings")
    drawing_no = models.CharField("图号", max_length=100)
    drawing_version = models.CharField("图纸版本", max_length=20, blank=True, default="")
    purpose = models.CharField("用途", max_length=200, blank=True, default="")
    upload_date = models.DateField("上传日期", null=True, blank=True)
    is_active = models.BooleanField("启用", default=True)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "图号信息"
        verbose_name_plural = "图号信息"
        constraints = [
            models.UniqueConstraint(fields=["project", "drawing_no", "drawing_version"], name="unique_drawing"),
        ]

    def __str__(self) -> str:
        return f"{self.drawing_no} v{self.drawing_version}"


class DictPressurePipeGrade(models.Model):
    grade_code = models.CharField("等级代号", max_length=20, unique=True)
    grade_name = models.CharField("等级名称", max_length=100)
    default_required_documents = models.TextField("默认所需资料", blank=True, default="")
    is_active = models.BooleanField("启用", default=True)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "压力管道等级"
        verbose_name_plural = "压力管道等级"

    def __str__(self) -> str:
        return f"{self.grade_code} {self.grade_name}"


class DictTaxRate(models.Model):
    rate = models.DecimalField("税率", max_digits=5, decimal_places=2, unique=True)
    is_active = models.BooleanField("启用", default=True)
    is_default = models.BooleanField("默认", default=False)

    class Meta:
        verbose_name = "税率"
        verbose_name_plural = "税率"
        ordering = ["-rate"]

    def __str__(self) -> str:
        return f"{self.rate}%"


class SystemSetting(models.Model):
    """
    系统设置（键值存储）。

    设置项在代码里声明类型和默认值，计划员可以在后台修改值，不能新增或删除设置项。
    """

    key = models.CharField("设置项", max_length=100, unique=True)
    value = models.CharField("值", max_length=500)

    class Meta:
        verbose_name = "系统设置"
        verbose_name_plural = "系统设置"

    def __str__(self) -> str:
        return f"{self.key} = {self.value}"


class DeletionLogQuerySet(models.QuerySet):
    """删除日志的 QuerySet，禁止 update 和 delete。"""

    def delete(self):
        raise PermissionError("删除日志不可删除")

    def update(self, **kwargs):
        raise PermissionError("删除日志不可修改")


class DeletionLogManager(models.Manager):
    """删除日志的 Manager，使用自定义 QuerySet。"""

    def get_queryset(self):
        return DeletionLogQuerySet(self.model, using=self._db)


class DeletionLog(models.Model):
    """
    删除日志，记录所有物理删除操作。

    不可修改、不可删除（包括 queryset.update/delete）。
    """

    object_type = models.CharField("对象类型", max_length=100)
    object_id = models.PositiveBigIntegerField("对象编号")
    object_name = models.CharField("对象名称", max_length=500)
    snapshot = models.JSONField("快照", default=dict)
    project = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="所属项目",
        related_name="deletion_logs",
    )
    reason = models.TextField("删除原因")
    deleted_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        verbose_name="删除人",
        related_name="deletion_logs",
    )
    deleted_at = models.DateTimeField("删除时间", auto_now_add=True)

    objects = DeletionLogManager()

    class Meta:
        verbose_name = "删除日志"
        verbose_name_plural = "删除日志"
        ordering = ["-deleted_at"]

    def __str__(self) -> str:
        return f"{self.object_type} #{self.object_id} - {self.object_name}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionError("删除日志不可修改")
        super().save(*args, **kwargs)

    def delete(self, using=None, keep_parents=False):
        raise PermissionError("删除日志不可删除")
