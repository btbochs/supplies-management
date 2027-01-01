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

        if family_code_changed:
            for material in self.materials.select_related("variety", "material_texture", "pressure_grade").all():
                material.lineage_group_id = compute_lineage_group_id(material)
                MaterialMaster.objects.filter(pk=material.pk).update(lineage_group_id=material.lineage_group_id)


class DictMaterialTexture(models.Model):
    texture_name = models.CharField("材质名称", max_length=100, unique=True)
    is_active = models.BooleanField("启用", default=True)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "材质字典"
        verbose_name_plural = "材质字典"
        ordering = ["texture_name"]

    def __str__(self) -> str:
        return self.texture_name


class PressureSystem(models.TextChoices):
    PN = "PN", "PN"
    CLASS = "Class", "Class"
    LB = "LB", "LB"
    SCH = "Sch", "Sch"
    BAR = "bar", "bar"


class DictPressureGrade(models.Model):
    system = models.CharField("体系", max_length=10, choices=PressureSystem.choices)
    grade = models.CharField("压力等级", max_length=50)
    is_active = models.BooleanField("启用", default=True)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "压力等级字典"
        verbose_name_plural = "压力等级字典"
        ordering = ["system", "grade"]
        constraints = [
            models.UniqueConstraint(fields=["system", "grade"], name="unique_pressure_grade"),
        ]

    def __str__(self) -> str:
        return f"{self.system} {self.grade}"


class MaterialVariety(models.Model):
    """品种规格（物资两层编码的父层）。"""

    variety_code = models.CharField("品种编码", max_length=20, unique=True, editable=False)
    name = models.CharField("品名", max_length=200)
    spec_model = models.CharField("规格型号", max_length=200)
    category = models.ForeignKey(
        DictCategory,
        on_delete=models.SET_NULL,
        verbose_name="分类",
        null=True,
        blank=True,
        related_name="varieties",
    )
    base_unit = models.CharField("基本单位", max_length=20)
    site_unit = models.CharField("现场单位", max_length=20, blank=True, default="")
    default_theoretical_weight = models.DecimalField(
        "默认理论重量(kg/现场单位)", max_digits=12, decimal_places=4, null=True, blank=True
    )
    default_is_pressure_pipe = models.BooleanField("默认压力管道材料", default=False)
    status = models.CharField("状态", max_length=20, choices=MaterialStatus.choices, default=MaterialStatus.ACTIVE)
    source_project = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        verbose_name="来源项目",
        null=True,
        blank=True,
        related_name="sourced_varieties",
    )
    remark = models.TextField("备注", blank=True, default="")
    next_concrete_seq = models.PositiveIntegerField("下一个具体物资序号", default=1, editable=False)

    class Meta:
        verbose_name = "品种规格"
        verbose_name_plural = "品种规格"
        constraints = [
            models.UniqueConstraint(
                fields=["name", "spec_model"],
                name="unique_variety_identity",
                nulls_distinct=False,
            ),
        ]

    def __str__(self) -> str:
        parts = [p for p in (self.variety_code, self.name, self.spec_model) if p]
        return " ".join(parts)

    def save(self, *args, **kwargs):
        from apps.core.services.material import (
            _next_variety_code,
            insert_variety_code,
            normalize_for_lineage,
        )

        is_new = self.pk is None

        if not is_new:
            try:
                old = MaterialVariety.objects.get(pk=self.pk)
                name_or_spec_changed = normalize_for_lineage(old.name) != normalize_for_lineage(
                    self.name
                ) or normalize_for_lineage(old.spec_model) != normalize_for_lineage(self.spec_model)
            except MaterialVariety.DoesNotExist:
                name_or_spec_changed = True
        else:
            name_or_spec_changed = False

        _check_variety_duplicate(self.name, self.spec_model, exclude_pk=self.pk)

        if is_new and not self.variety_code:
            insert_after = getattr(self, "_insert_after", None)
            if insert_after is not None:
                self.variety_code = insert_variety_code(insert_after)
            else:
                self.variety_code = _next_variety_code()

        super().save(*args, **kwargs)
        if hasattr(self, "_insert_after"):
            self._insert_after = None

        if not is_new and name_or_spec_changed:
            from apps.core.services.material import compute_lineage_group_id

            for material in self.concrete_materials.select_related(
                "standard_reference", "material_texture", "pressure_grade"
            ).all():
                material.lineage_group_id = compute_lineage_group_id(material)
                MaterialMaster.objects.filter(pk=material.pk).update(lineage_group_id=material.lineage_group_id)


def _check_variety_duplicate(name, spec_model, exclude_pk=None):
    from django.core.exceptions import ValidationError

    from apps.core.services.material import normalize_for_lineage

    norm_name = normalize_for_lineage(name)
    norm_spec = normalize_for_lineage(spec_model)

    qs = MaterialVariety.objects.all()
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)

    for v in qs:
        if normalize_for_lineage(v.name) == norm_name and normalize_for_lineage(v.spec_model) == norm_spec:
            raise ValidationError(f"品种规格已存在：{v.variety_code} {v.name} {v.spec_model}")


class UnitConversion(MaterialVariety):
    """单位换算维护入口（代理模型）。

    按 T5d，理论重量只存品种默认值和具体物资覆盖值，本模型不建表，
    数据即品种规格的换算字段（现场单位、基本单位、默认理论重量）。
    """

    class Meta:
        proxy = True
        verbose_name = "单位换算"
        verbose_name_plural = "单位换算"


class MaterialVarietyAlias(models.Model):
    """现场别名，按品名挂，对该品名下所有品种规格生效。"""

    name = models.CharField("品名", max_length=200)
    alias_name = models.CharField("现场别名", max_length=100)
    is_active = models.BooleanField("启用", default=True)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "品种现场别名"
        verbose_name_plural = "品种现场别名"
        constraints = [
            models.UniqueConstraint(fields=["name", "alias_name"], name="unique_variety_alias"),
        ]

    def __str__(self) -> str:
        return f"{self.name}: {self.alias_name}"


class MaterialMaster(models.Model):
    """
    具体物资（物资两层编码的子层）。

    编码 = 品种编码 + '-' + 3位顺序号，如 M00000012-003。
    唯一约束 (variety, material_texture, pressure_grade, standard_reference) NULLS NOT DISTINCT。
    """

    material_code = models.CharField("物资编码", max_length=30, unique=True, editable=False)
    variety = models.ForeignKey(
        MaterialVariety,
        on_delete=models.PROTECT,
        verbose_name="品种规格",
        related_name="concrete_materials",
    )
    material_texture = models.ForeignKey(
        DictMaterialTexture,
        on_delete=models.PROTECT,
        verbose_name="材质",
        null=True,
        blank=True,
        related_name="concrete_materials",
    )
    pressure_grade = models.ForeignKey(
        DictPressureGrade,
        on_delete=models.PROTECT,
        verbose_name="压力等级",
        null=True,
        blank=True,
        related_name="concrete_materials",
    )
    standard_reference = models.ForeignKey(
        StandardReference,
        on_delete=models.PROTECT,
        verbose_name="标准号",
        null=True,
        blank=True,
        related_name="materials",
    )
    lineage_group_id = models.UUIDField("归并组ID", null=True, blank=True, editable=False)
    theoretical_weight_override = models.DecimalField(
        "理论重量覆盖(kg/现场单位)", max_digits=12, decimal_places=4, null=True, blank=True
    )
    status = models.CharField("状态", max_length=20, choices=MaterialStatus.choices, default=MaterialStatus.ACTIVE)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "具体物资"
        verbose_name_plural = "具体物资"
        constraints = [
            models.UniqueConstraint(
                fields=["variety", "material_texture", "pressure_grade", "standard_reference"],
                name="unique_concrete_material",
                nulls_distinct=False,
            ),
        ]

    def __str__(self) -> str:
        from apps.core.utils import format_material_display

        return format_material_display(self)

    def save(self, *args, **kwargs):
        from apps.core.services.material import (
            _next_concrete_code,
            compute_lineage_group_id,
        )

        is_new = self.pk is None

        if is_new or self._lineage_fields_changed():
            self.lineage_group_id = compute_lineage_group_id(self)

        if is_new and not self.material_code:
            self.material_code = _next_concrete_code(self.variety)

        super().save(*args, **kwargs)

    def _lineage_fields_changed(self) -> bool:
        try:
            old = MaterialMaster.objects.get(pk=self.pk)
        except MaterialMaster.DoesNotExist:
            return True
        return (
            old.variety_id != self.variety_id
            or old.material_texture_id != self.material_texture_id
            or old.pressure_grade_id != self.pressure_grade_id
            or old.standard_reference_id != self.standard_reference_id
        )

    @property
    def name(self) -> str:
        return self.variety.name if self.variety_id else ""

    @property
    def spec_model(self) -> str:
        return self.variety.spec_model if self.variety_id else ""

    @property
    def category(self):
        return self.variety.category if self.variety_id else None

    @property
    def base_unit(self) -> str:
        return self.variety.base_unit if self.variety_id else ""

    @property
    def site_unit(self) -> str:
        return self.variety.site_unit if self.variety_id else ""


class MaterialAlias(models.Model):
    variety = models.ForeignKey(
        MaterialVariety,
        on_delete=models.PROTECT,
        verbose_name="品种规格",
        related_name="aliases",
    )
    alias_name = models.CharField("现场别名", max_length=100)
    is_active = models.BooleanField("启用", default=True)
    remark = models.TextField("备注", blank=True, default="")

    class Meta:
        verbose_name = "物资别名"
        verbose_name_plural = "物资别名"
        constraints = [
            models.UniqueConstraint(fields=["variety", "alias_name"], name="unique_material_alias"),
        ]

    def __str__(self) -> str:
        return self.alias_name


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


class AppendOnlyQuerySet(models.QuerySet):
    """只增不改不删的 QuerySet（移交记录、单据操作记录用）。"""

    def delete(self):
        raise PermissionError(f"{self.model._meta.verbose_name}不可删除")

    def update(self, **kwargs):
        raise PermissionError(f"{self.model._meta.verbose_name}不可修改")


class AppendOnlyManager(models.Manager):
    def get_queryset(self):
        return AppendOnlyQuerySet(self.model, using=self._db)


class DelegationRole(models.TextChoices):
    PLANNER = "planner", "计划员"
    KEEPER = "keeper", "仓库管理员"
    INFO_ADMIN = "info_admin", "信息管理员"


class PlannerKeeperLink(models.Model):
    """T5e: 计划员与仓库管理员的直属关系（多对多，超级用户维护）。"""

    planner = models.ForeignKey(
        "auth.User",
        on_delete=models.CASCADE,
        verbose_name="计划员",
        related_name="subordinate_keeper_links",
    )
    keeper = models.ForeignKey(
        "auth.User",
        on_delete=models.CASCADE,
        verbose_name="仓库管理员",
        related_name="supervisor_planner_links",
    )
    created_by = models.ForeignKey(
        "auth.User",
        on_delete=models.PROTECT,
        verbose_name="创建人",
        related_name="+",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        verbose_name = "计划员-仓库管理员直属关系"
        verbose_name_plural = "计划员-仓库管理员直属关系"
        constraints = [
            models.UniqueConstraint(fields=["planner", "keeper"], name="unique_planner_keeper_link"),
        ]

    def __str__(self) -> str:
        return f"{self.planner.get_username()} → {self.keeper.get_username()}"

    def save(self, *args, **kwargs):
        from django.core.exceptions import ValidationError

        from apps.core.services.staff import validate_keeper, validate_planner

        if self.planner_id is not None and self.keeper_id is not None and self.planner_id == self.keeper_id:
            raise ValidationError("计划员和仓库管理员不能是同一人")
        if self.planner_id is not None:
            validate_planner(self.planner)
        if self.keeper_id is not None:
            validate_keeper(self.keeper)
        super().save(*args, **kwargs)


class KeeperWarehouseAssignment(models.Model):
    """T5e: 仓库管理员分管的库别（同一项目内一个库别只归一人，超级用户维护）。"""

    keeper = models.ForeignKey(
        "auth.User",
        on_delete=models.CASCADE,
        verbose_name="仓库管理员",
        related_name="warehouse_assignments",
    )
    warehouse = models.ForeignKey(
        DictWarehouse,
        on_delete=models.CASCADE,
        verbose_name="仓库/库别",
        related_name="keeper_assignments",
    )
    created_by = models.ForeignKey(
        "auth.User",
        on_delete=models.PROTECT,
        verbose_name="创建人",
        related_name="+",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        verbose_name = "仓库管理员分管库别"
        verbose_name_plural = "仓库管理员分管库别"
        constraints = [
            models.UniqueConstraint(fields=["warehouse"], name="unique_keeper_per_warehouse"),
        ]

    def __str__(self) -> str:
        return f"{self.keeper.get_username()} 分管 {self.warehouse.warehouse_name}"

    def save(self, *args, **kwargs):
        from apps.core.services.staff import validate_keeper

        if self.keeper_id is not None:
            validate_keeper(self.keeper)
        super().save(*args, **kwargs)


class CategoryWarehouseMap(models.Model):
    """T5e: 物资分类 → 库别映射（按项目，超级用户维护）。

    物资经 variety.category 沿分类树向上就近解析到库别；未映射的物资视为"无库别"。
    """

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        verbose_name="项目",
        related_name="category_warehouse_maps",
    )
    category = models.ForeignKey(
        DictCategory,
        on_delete=models.CASCADE,
        verbose_name="物资分类",
        related_name="warehouse_maps",
    )
    warehouse = models.ForeignKey(
        DictWarehouse,
        on_delete=models.CASCADE,
        verbose_name="仓库/库别",
        related_name="category_maps",
    )
    created_by = models.ForeignKey(
        "auth.User",
        on_delete=models.PROTECT,
        verbose_name="创建人",
        related_name="+",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        verbose_name = "分类-库别映射"
        verbose_name_plural = "分类-库别映射"
        constraints = [
            models.UniqueConstraint(fields=["project", "category"], name="unique_category_warehouse_per_project"),
        ]

    def __str__(self) -> str:
        return f"{self.project.project_code} {self.category.category_name} → {self.warehouse.warehouse_name}"

    def save(self, *args, **kwargs):
        from django.core.exceptions import ValidationError

        if (
            self.warehouse_id is not None
            and self.project_id is not None
            and self.warehouse.project_id != self.project_id
        ):
            raise ValidationError("库别必须属于同一项目")
        super().save(*args, **kwargs)


class DelegationGrant(models.Model):
    """T5e: 代办授权（超级用户维护）。

    授权期间代办人拥有被代办人的可见和可改范围；可提前结束，到期自动失效。
    有效性用 is_active_on(localdate()) 按日判断，不需要定时任务。
    """

    delegator = models.ForeignKey(
        "auth.User",
        on_delete=models.PROTECT,
        verbose_name="被代办人",
        related_name="delegations_granted",
    )
    delegate = models.ForeignKey(
        "auth.User",
        on_delete=models.PROTECT,
        verbose_name="代办人",
        related_name="delegations_received",
    )
    role = models.CharField("角色", max_length=20, choices=DelegationRole.choices)
    start_date = models.DateField("开始日期")
    end_date = models.DateField("结束日期")
    actual_end_date = models.DateField(
        "实际结束日期",
        null=True,
        blank=True,
        help_text="提前结束时填写，填写后授权在该日之后失效",
    )
    remark = models.TextField("备注", blank=True, default="")
    created_by = models.ForeignKey(
        "auth.User",
        on_delete=models.PROTECT,
        verbose_name="创建人",
        related_name="+",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        verbose_name = "代办授权"
        verbose_name_plural = "代办授权"
        ordering = ["-start_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.delegate.get_username()} 代办 {self.delegator.get_username()}（{self.get_role_display()}）"

    @property
    def effective_end_date(self):
        return self.actual_end_date or self.end_date

    def is_active_on(self, day) -> bool:
        return self.start_date <= day <= self.effective_end_date

    def end_early(self, day) -> None:
        from django.core.exceptions import ValidationError

        if day < self.start_date:
            raise ValidationError("实际结束日期不能早于开始日期")
        if day > self.end_date:
            raise ValidationError("实际结束日期不能晚于结束日期")
        self.actual_end_date = day
        self.save(update_fields=["actual_end_date"])

    def save(self, *args, **kwargs):
        from django.core.exceptions import ValidationError

        from apps.core.services.staff import validate_role_group

        if self.delegator_id is not None and self.delegate_id is not None and self.delegator_id == self.delegate_id:
            raise ValidationError("代办人不能是被代办人本人")
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValidationError("开始日期不能晚于结束日期")
        if self.actual_end_date:
            if self.start_date and self.actual_end_date < self.start_date:
                raise ValidationError("实际结束日期不能早于开始日期")
            if self.end_date and self.actual_end_date > self.end_date:
                raise ValidationError("实际结束日期不能晚于结束日期")
        if self.role:
            if self.delegator_id is not None:
                validate_role_group(self.delegator, self.role, label="被代办人")
            if self.delegate_id is not None:
                validate_role_group(self.delegate, self.role, label="代办人")
        super().save(*args, **kwargs)


class ResponsibilityTransferLog(models.Model):
    """T5e: 移交责任记录（离职交接），只增不改不删。"""

    from_user = models.ForeignKey(
        "auth.User",
        on_delete=models.PROTECT,
        verbose_name="原责任人",
        related_name="responsibility_transfers_out",
    )
    to_user = models.ForeignKey(
        "auth.User",
        on_delete=models.PROTECT,
        verbose_name="新责任人",
        related_name="responsibility_transfers_in",
    )
    model_name = models.CharField("单据类型", max_length=100)
    object_id = models.PositiveBigIntegerField("单据编号")
    object_repr = models.CharField("单据描述", max_length=500)
    reason = models.TextField("移交原因", blank=True, default="")
    transferred_by = models.ForeignKey(
        "auth.User",
        on_delete=models.PROTECT,
        verbose_name="操作人",
        related_name="+",
    )
    created_at = models.DateTimeField("移交时间", auto_now_add=True)

    objects = AppendOnlyManager()

    class Meta:
        verbose_name = "移交责任记录"
        verbose_name_plural = "移交责任记录"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.from_user.get_username()} → {self.to_user.get_username()}：{self.object_repr}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionError("移交责任记录不可修改")
        super().save(*args, **kwargs)

    def delete(self, using=None, keep_parents=False):
        raise PermissionError("移交责任记录不可删除")


class DocumentOperationRecord(models.Model):
    """T5e 调整 B: 单据操作记录，"经手过"的依据。只增不改不删。"""

    model_name = models.CharField("单据类型", max_length=100, help_text="如 planning.DemandPlan")
    object_id = models.PositiveBigIntegerField("单据编号")
    user = models.ForeignKey(
        "auth.User",
        on_delete=models.CASCADE,
        verbose_name="操作人",
        related_name="document_operations",
    )
    action = models.CharField("操作", max_length=30)
    created_at = models.DateTimeField("操作时间", auto_now_add=True)

    objects = AppendOnlyManager()

    class Meta:
        verbose_name = "单据操作记录"
        verbose_name_plural = "单据操作记录"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["model_name", "object_id"], name="doc_op_model_object_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.model_name} #{self.object_id} {self.action} by {self.user.get_username()}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionError("单据操作记录不可修改")
        super().save(*args, **kwargs)

    def delete(self, using=None, keep_parents=False):
        raise PermissionError("单据操作记录不可删除")
