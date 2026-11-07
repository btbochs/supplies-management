"""T2: 物资编码 Excel 导出服务。"""

from __future__ import annotations

from collections import defaultdict
from io import BytesIO

import openpyxl

from apps.core.models import (
    DictCategory,
    MaterialAlias,
    MaterialMaster,
    MaterialStatus,
    MaterialUnitConversion,
    StandardReference,
    StandardStatus,
)
from apps.core.services.material import normalize_for_lineage


def export_materials_to_excel() -> bytes:
    wb = openpyxl.Workbook()

    _export_categories(wb)
    _export_standards(wb)
    _export_materials(wb)
    _export_aliases(wb)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _export_categories(wb: openpyxl.Workbook) -> None:
    ws = wb.active
    ws.title = "分类"
    ws.append(["category_code", "parent_code", "分类名称"])

    categories = DictCategory.objects.select_related("parent").order_by("category_code")
    for cat in categories:
        parent_code = cat.parent.category_code if cat.parent else None
        ws.append([cat.category_code, parent_code, cat.category_name])


def _export_standards(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("标准号")
    ws.append(["标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注"])

    standards = StandardReference.objects.select_related("replaces_standard").order_by("standard_no")
    for std in standards:
        replaces_no = std.replaces_standard.standard_no if std.replaces_standard else None
        status_str = "现行" if std.status == StandardStatus.ACTIVE else "废止"
        ws.append(
            [
                std.standard_family_code,
                std.standard_no,
                std.standard_name,
                std.publish_date,
                std.implement_date,
                status_str,
                replaces_no,
                None,
            ]
        )


def _export_materials(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("物资编码")
    ws.append(
        [
            "material_code",
            "品名",
            "规格型号",
            "材质",
            "标准号",
            "分类编码",
            "基本单位",
            "现场单位",
            "理论重量(kg/现场单位)",
            "默认压力管道材料",
            "状态",
            "备注",
            "核对状态",
        ]
    )

    materials = MaterialMaster.objects.select_related("standard_reference", "category").order_by("material_code")
    conversions = {conv.material_id: conv for conv in MaterialUnitConversion.objects.all()}

    for m in materials:
        std_no = m.standard_reference.standard_no if m.standard_reference else ""
        cat_code = m.category.category_code if m.category else ""
        status_str = "启用" if m.status == MaterialStatus.ACTIVE else "停用"
        pressure_str = "是" if m.default_is_pressure_pipe else "否"

        conv = conversions.get(m.pk)
        weight = conv.theoretical_weight_per_site_unit if conv else None
        if weight is not None:
            weight = float(weight)

        ws.append(
            [
                m.material_code,
                m.name,
                m.spec_model,
                m.material_texture,
                std_no,
                cat_code,
                m.base_unit,
                m.site_unit,
                weight,
                pressure_str,
                status_str,
                m.remark or None,
                None,
            ]
        )


def _export_aliases(wb: openpyxl.Workbook) -> None:
    ws_common = wb.create_sheet("现场别名")
    ws_common.append(["品名", "别名"])

    ws_specific = wb.create_sheet("个别别名")
    ws_specific.append(["material_code", "别名"])

    materials_by_name = defaultdict(list)
    for m in MaterialMaster.objects.all():
        materials_by_name[normalize_for_lineage(m.name)].append(m)

    aliases_by_name_alias = defaultdict(set)
    for alias in MaterialAlias.objects.select_related("material").all():
        norm_name = normalize_for_lineage(alias.material.name)
        aliases_by_name_alias[(norm_name, alias.alias_name)].add(alias.material_id)

    written_common = set()
    written_specific = set()

    for (norm_name, alias_name), material_ids in sorted(aliases_by_name_alias.items()):
        materials = materials_by_name.get(norm_name, [])
        if not materials:
            continue

        material_count = len(materials)
        alias_count = len(material_ids)

        if alias_count == material_count:
            if norm_name not in written_common:
                actual_name = materials[0].name
                ws_common.append([actual_name, alias_name])
                written_common.add(norm_name)
        else:
            for m in materials:
                if m.pk in material_ids and (m.material_code, alias_name) not in written_specific:
                    ws_specific.append([m.material_code, alias_name])
                    written_specific.add((m.material_code, alias_name))
