"""T5d: 物资两层编码服务（品种规格 + 具体物资）。"""

from __future__ import annotations

import re
import unicodedata
import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from django.db import IntegrityError, connection, transaction

if TYPE_CHECKING:
    from apps.core.models import (
        DictMaterialTexture,
        DictPressureGrade,
        MaterialMaster,
        MaterialVariety,
        StandardReference,
    )

LINEAGE_NAMESPACE = uuid.UUID("f47ac10b-58cc-4372-a567-0e02b2c3d479")


def normalize_for_lineage(value: str | None) -> str:
    s = unicodedata.normalize("NFKC", str(value or ""))
    s = re.sub(r"\s+", "", s)
    s = s.lower()
    s = s.replace("ø", "φ")
    s = s.replace("*", "×").replace("x", "×")
    return s


def normalize_standard_family(family_code: str | None) -> str:
    s = (family_code or "").strip()
    s = re.sub(r"/[Tt]", "", s)
    s = re.sub(r"-\d{2,4}\s*$", "", s)
    s = re.sub(r"\s+", "", s)
    s = s.lower()
    return s


def compute_lineage_group_id(material: MaterialMaster) -> uuid.UUID:
    variety_name = material.variety.name if material.variety else ""
    variety_spec = material.variety.spec_model if material.variety else ""
    texture_name = material.material_texture.texture_name if material.material_texture else ""
    pressure_str = (
        f"{material.pressure_grade.system}|{material.pressure_grade.grade}" if material.pressure_grade else ""
    )
    family_code = material.standard_reference.standard_family_code if material.standard_reference else ""
    key = (
        f"{normalize_for_lineage(variety_name)}"
        f"|{normalize_for_lineage(variety_spec)}"
        f"|{normalize_for_lineage(texture_name)}"
        f"|{normalize_for_lineage(pressure_str)}"
        f"|{normalize_standard_family(family_code)}"
    )
    return uuid.uuid5(LINEAGE_NAMESPACE, key)


def _next_variety_code() -> str:
    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval('core_material_code_seq')")
        num = cursor.fetchone()[0]
    return f"M{num:08d}"


def insert_variety_code(after_variety: MaterialVariety) -> str:
    from apps.core.models import MaterialVariety

    current_num = int(after_variety.variety_code[1:])

    with transaction.atomic():
        next_var = (
            MaterialVariety.objects.filter(variety_code__gt=after_variety.variety_code)
            .order_by("variety_code")
            .select_for_update()
            .first()
        )

        if next_var is None:
            return _next_variety_code()

        next_num = int(next_var.variety_code[1:])
        gap = next_num - current_num

        if gap <= 1:
            return _next_variety_code()

        mid_num = current_num + gap // 2
        return f"M{mid_num:08d}"


def _next_concrete_code(variety: MaterialVariety) -> str:
    from apps.core.models import MaterialVariety as MV

    with transaction.atomic():
        v = MV.objects.select_for_update().get(pk=variety.pk)
        seq = v.next_concrete_seq
        v.next_concrete_seq = seq + 1
        MV.objects.filter(pk=v.pk).update(next_concrete_seq=v.next_concrete_seq)
    return f"{variety.variety_code}-{seq:03d}"


@transaction.atomic
def create_variety(
    name: str,
    spec_model: str,
    category=None,
    base_unit: str = "",
    site_unit: str = "",
    default_theoretical_weight: Decimal | None = None,
    default_is_pressure_pipe: bool = False,
    source_project=None,
    remark: str = "",
    status: str = "active",
) -> MaterialVariety:
    from apps.core.models import MaterialStatus, MaterialVariety

    v = MaterialVariety(
        name=name,
        spec_model=spec_model,
        category=category,
        base_unit=base_unit,
        site_unit=site_unit,
        default_theoretical_weight=default_theoretical_weight,
        default_is_pressure_pipe=default_is_pressure_pipe,
        source_project=source_project,
        remark=remark,
        status=status if status in (MaterialStatus.ACTIVE, MaterialStatus.DISABLED) else MaterialStatus.ACTIVE,
    )
    v.save()
    return v


@transaction.atomic
def create_concrete_material(
    variety: MaterialVariety,
    material_texture: DictMaterialTexture | None = None,
    pressure_grade: DictPressureGrade | None = None,
    standard_reference: StandardReference | None = None,
    theoretical_weight_override: Decimal | None = None,
    status: str = "active",
    remark: str = "",
) -> MaterialMaster:
    from apps.core.models import MaterialMaster, MaterialStatus

    m = MaterialMaster(
        variety=variety,
        material_texture=material_texture,
        pressure_grade=pressure_grade,
        standard_reference=standard_reference,
        theoretical_weight_override=theoretical_weight_override,
        status=status if status in (MaterialStatus.ACTIVE, MaterialStatus.DISABLED) else MaterialStatus.ACTIVE,
        remark=remark,
    )
    m.save()
    return m


def find_concrete_combination(
    variety: MaterialVariety,
    material_texture: DictMaterialTexture | None = None,
    pressure_grade: DictPressureGrade | None = None,
    standard_reference: StandardReference | None = None,
) -> MaterialMaster | None:
    """按组合精确查找具体物资（含停用），没有则返回 None。"""
    from apps.core.models import MaterialMaster

    return (
        MaterialMaster.objects.filter(
            variety=variety,
            material_texture=material_texture,
            pressure_grade=pressure_grade,
            standard_reference=standard_reference,
        )
        .select_related("variety", "material_texture", "pressure_grade", "standard_reference")
        .first()
    )


@transaction.atomic
def get_or_create_concrete_material(
    variety: MaterialVariety,
    material_texture: DictMaterialTexture | None = None,
    pressure_grade: DictPressureGrade | None = None,
    standard_reference: StandardReference | None = None,
) -> tuple[MaterialMaster, bool]:
    """T5d 第 2、6 条：组合已存在则直接返回已有物资，不重复新建。

    返回 (物资, 是否新建)。以下情况抛 django ValidationError：
    - 品种已停用；
    - 组合已存在但已停用（不得自动选中，也不得重复新建，提示"该物资已停用"）。
    并发生成撞唯一约束时重新读取已有记录。
    """
    from django.core.exceptions import ValidationError as DjangoValidationError

    from apps.core.models import MaterialStatus

    if variety.status != MaterialStatus.ACTIVE:
        raise DjangoValidationError(f"品种已停用，不能生成具体物资：{variety}")

    existing = find_concrete_combination(variety, material_texture, pressure_grade, standard_reference)
    if existing is not None:
        if existing.status != MaterialStatus.ACTIVE:
            raise DjangoValidationError(f"该物资已停用：{existing}")
        return existing, False

    try:
        material = create_concrete_material(
            variety=variety,
            material_texture=material_texture,
            pressure_grade=pressure_grade,
            standard_reference=standard_reference,
        )
    except IntegrityError:
        existing = find_concrete_combination(variety, material_texture, pressure_grade, standard_reference)
        if existing is None:
            raise
        if existing.status != MaterialStatus.ACTIVE:
            raise DjangoValidationError(f"该物资已停用：{existing}") from None
        return existing, False
    return material, True


def get_theoretical_weight(material: MaterialMaster) -> Decimal | None:
    if material.theoretical_weight_override is not None:
        return material.theoretical_weight_override
    if material.variety_id:
        return material.variety.default_theoretical_weight
    return None
