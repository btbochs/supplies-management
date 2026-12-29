from __future__ import annotations

from io import BytesIO

import openpyxl

from apps.core.models import (
    DictCategory,
    DictMaterialTexture,
    DictPressureGrade,
    MaterialMaster,
    MaterialStatus,
    MaterialVariety,
    MaterialVarietyAlias,
    StandardReference,
    StandardStatus,
)


def export_materials_to_excel() -> bytes:
    wb = openpyxl.Workbook()

    _export_categories(wb)
    _export_standards(wb)
    _export_textures(wb)
    _export_pressure_grades(wb)
    _export_varieties(wb)
    _export_materials(wb)
    _export_aliases(wb)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _export_categories(wb: openpyxl.Workbook) -> None:
    ws = wb.active
    ws.title = "分类"
    ws.append(["category_code", "parent_code", "分类名称"])

    for cat in DictCategory.objects.select_related("parent").order_by("category_code"):
        parent_code = cat.parent.category_code if cat.parent else None
        ws.append([cat.category_code, parent_code, cat.category_name])


def _export_standards(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("标准号")
    ws.append(["标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注"])

    for std in StandardReference.objects.select_related("replaces_standard").order_by("standard_no"):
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


def _export_textures(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("材质字典")
    ws.append(["材质"])

    for t in DictMaterialTexture.objects.order_by("texture_name"):
        ws.append([t.texture_name])


def _export_pressure_grades(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("压力等级字典")
    ws.append(["体系", "压力等级"])

    for pg in DictPressureGrade.objects.order_by("system", "grade"):
        ws.append([pg.system, pg.grade])


def _export_varieties(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("品种规格")
    ws.append(
        [
            "variety_code",
            "品名",
            "规格型号",
            "分类编码",
            "基本单位",
            "现场单位",
            "理论重量(kg/现场单位)",
            "默认压力管道材料",
            "状态",
            "备注",
        ]
    )

    for v in MaterialVariety.objects.select_related("category").order_by("variety_code"):
        cat_code = v.category.category_code if v.category else None
        weight = float(v.default_theoretical_weight) if v.default_theoretical_weight is not None else None
        pressure_str = "是" if v.default_is_pressure_pipe else "否"
        status_str = "启用" if v.status == MaterialStatus.ACTIVE else "停用"
        ws.append(
            [
                v.variety_code,
                v.name,
                v.spec_model,
                cat_code,
                v.base_unit,
                v.site_unit,
                weight,
                pressure_str,
                status_str,
                v.remark or None,
            ]
        )


def _export_materials(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("具体物资")
    ws.append(
        [
            "material_code",
            "品名",
            "规格型号",
            "材质",
            "压力等级",
            "标准号",
            "理论重量覆盖",
            "状态",
            "备注",
        ]
    )

    qs = MaterialMaster.objects.select_related(
        "variety",
        "material_texture",
        "pressure_grade",
        "standard_reference",
    ).order_by("material_code")

    for m in qs:
        texture = m.material_texture.texture_name if m.material_texture else ""
        pressure = f"{m.pressure_grade.system} {m.pressure_grade.grade}" if m.pressure_grade else ""
        std_no = m.standard_reference.standard_no if m.standard_reference else ""
        weight = float(m.theoretical_weight_override) if m.theoretical_weight_override is not None else None
        status_str = "启用" if m.status == MaterialStatus.ACTIVE else "停用"
        ws.append(
            [
                m.material_code,
                m.variety.name,
                m.variety.spec_model,
                texture,
                pressure,
                std_no,
                weight,
                status_str,
                m.remark or None,
            ]
        )


def _export_aliases(wb: openpyxl.Workbook) -> None:
    ws = wb.create_sheet("现场别名")
    ws.append(["品名", "别名"])

    for alias in MaterialVarietyAlias.objects.order_by("name", "alias_name"):
        ws.append([alias.name, alias.alias_name])
