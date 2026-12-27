"""T1: 物资编码服务（lineage 归一化、编码生成、重复检查）。"""

from __future__ import annotations

import re
import unicodedata
import uuid
from typing import TYPE_CHECKING

from django.db import connection, transaction

from apps.core.exceptions import MaterialDuplicateError

if TYPE_CHECKING:
    from apps.core.models import MaterialMaster, StandardReference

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


def compute_lineage_group_id(
    name: str, spec_model: str, material_texture: str, standard_reference: StandardReference | None
) -> uuid.UUID:
    family_code = standard_reference.standard_family_code if standard_reference else ""
    key = f"{normalize_for_lineage(name)}|{normalize_for_lineage(spec_model)}|{normalize_for_lineage(material_texture)}|{normalize_standard_family(family_code)}"
    return uuid.uuid5(LINEAGE_NAMESPACE, key)


def _check_duplicate(
    name: str, spec_model: str, material_texture: str, standard_reference: StandardReference | None, exclude_pk=None
) -> None:
    from django.core.exceptions import ValidationError

    from apps.core.models import MaterialMaster

    norm_name = normalize_for_lineage(name)
    norm_spec = normalize_for_lineage(spec_model)
    norm_texture = normalize_for_lineage(material_texture)
    norm_std = normalize_for_lineage(standard_reference.standard_no if standard_reference else "")

    existing = MaterialMaster.objects.all()
    if exclude_pk is not None:
        existing = existing.exclude(pk=exclude_pk)
    for m in existing:
        m_std = normalize_for_lineage(m.standard_reference.standard_no if m.standard_reference else "")
        if (
            normalize_for_lineage(m.name) == norm_name
            and normalize_for_lineage(m.spec_model) == norm_spec
            and normalize_for_lineage(m.material_texture) == norm_texture
            and m_std == norm_std
        ):
            raise ValidationError(f"物资已存在：{m.material_code} {m.name} {m.spec_model}")


def _next_material_code() -> str:
    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval('core_material_code_seq')")
        num = cursor.fetchone()[0]
    return f"M{num:08d}"


def insert_material_code(after_material) -> str:
    from apps.core.models import MaterialMaster

    current_num = int(after_material.material_code[1:])

    with transaction.atomic():
        next_mat = (
            MaterialMaster.objects.filter(material_code__gt=after_material.material_code)
            .order_by("material_code")
            .select_for_update()
            .first()
        )

        if next_mat is None:
            return _next_material_code()

        next_num = int(next_mat.material_code[1:])
        gap = next_num - current_num

        if gap <= 1:
            return _next_material_code()

        mid_num = current_num + gap // 2
        return f"M{mid_num:08d}"


@transaction.atomic
def create_material(
    name: str,
    spec_model: str,
    material_texture: str,
    standard_reference: StandardReference | None = None,
    category=None,
    base_unit: str = "",
    site_unit: str = "",
    has_theoretical_weight: bool = False,
    default_is_pressure_pipe: bool = False,
    source_project=None,
    remark: str = "",
) -> MaterialMaster:
    from django.core.exceptions import ValidationError

    from apps.core.models import MaterialMaster

    # save() 会自动做重复检查和 lineage 计算，这里捕获 ValidationError 并转为 MaterialDuplicateError
    m = MaterialMaster(
        name=name,
        spec_model=spec_model,
        material_texture=material_texture,
        standard_reference=standard_reference,
        category=category,
        base_unit=base_unit,
        site_unit=site_unit,
        has_theoretical_weight=has_theoretical_weight,
        default_is_pressure_pipe=default_is_pressure_pipe,
        source_project=source_project,
        remark=remark,
    )
    try:
        m.save()
    except ValidationError as e:
        raise MaterialDuplicateError(str(e)) from e
    return m
