"""T2: 物资编码 Excel 导出测试（7 表格式）。"""

from __future__ import annotations

from decimal import Decimal
from io import BytesIO
from pathlib import Path

import openpyxl
import pytest

from apps.core.models import (
    DictCategory,
    DictMaterialTexture,
    MaterialMaster,
    MaterialVariety,
    MaterialVarietyAlias,
    StandardReference,
)
from apps.core.services.export_material import export_materials_to_excel
from apps.core.services.material import create_concrete_material, create_variety

pytestmark = pytest.mark.django_db

SEED_FILE = Path("docs/seed/物资编码种子数据.xlsx")


def _format_errors(result: dict) -> str:
    msgs = []
    for sheet_name, sheet_data in result.get("sheets", {}).items():
        for row in sheet_data.get("rows", []):
            if row.get("status") == "error":
                msgs.append(f"{sheet_name} 行{row.get('row_num')}: {row.get('errors')}")
    return "种子数据验证失败：\n" + "\n".join(msgs)


class TestExportMaterials:
    def test_export_has_seven_sheets(self):
        DictCategory.objects.create(category_code="01", category_name="钢材")
        StandardReference.objects.create(
            standard_family_code="GB 9999",
            standard_no="GB/T 9999-2025",
            standard_name="测试",
            status="active",
        )
        DictMaterialTexture.objects.create(texture_name="Q235")
        variety = create_variety(
            name="测试物资",
            spec_model="Φ10",
            category=DictCategory.objects.get(category_code="01"),
            base_unit="kg",
        )
        create_concrete_material(
            variety=variety,
            material_texture=DictMaterialTexture.objects.get(texture_name="Q235"),
            standard_reference=StandardReference.objects.get(standard_no="GB/T 9999-2025"),
        )
        excel_bytes = export_materials_to_excel()
        wb = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=True)
        assert "分类" in wb.sheetnames
        assert "标准号" in wb.sheetnames
        assert "材质字典" in wb.sheetnames
        assert "压力等级字典" in wb.sheetnames
        assert "品种规格" in wb.sheetnames
        assert "具体物资" in wb.sheetnames
        assert "现场别名" in wb.sheetnames

    def test_export_concrete_material_columns(self):
        cat = DictCategory.objects.create(category_code="01", category_name="钢材")
        std = StandardReference.objects.create(
            standard_family_code="GB 9999",
            standard_no="GB/T 9999-2025",
            standard_name="测试",
            status="active",
        )
        texture = DictMaterialTexture.objects.create(texture_name="Q235")
        variety = create_variety(name="测试物资", spec_model="Φ10", category=cat, base_unit="kg")
        create_concrete_material(variety=variety, material_texture=texture, standard_reference=std)
        excel_bytes = export_materials_to_excel()
        wb = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=True)
        ws = wb["具体物资"]
        header = [cell.value for cell in ws[1]]
        assert header[0] == "品名"
        assert header[1] == "规格型号"
        data_row = [cell.value for cell in ws[2]]
        assert data_row[0] == "测试物资"

    def test_export_variety_sheet(self):
        DictCategory.objects.create(category_code="01", category_name="钢材")
        MaterialVariety.objects.create(
            name="测试物资",
            spec_model="Φ10",
            category=DictCategory.objects.get(category_code="01"),
            base_unit="kg",
            site_unit="米",
        )
        excel_bytes = export_materials_to_excel()
        wb = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=True)
        ws = wb["品种规格"]
        header = [cell.value for cell in ws[1]]
        assert "品名" in header
        assert "规格型号" in header
        data_row = [cell.value for cell in ws[2]]
        name_idx = header.index("品名")
        spec_idx = header.index("规格型号")
        assert data_row[name_idx] == "测试物资"
        assert data_row[spec_idx] == "Φ10"

    def test_export_texture_sheet(self):
        DictMaterialTexture.objects.create(texture_name="Q235")
        DictMaterialTexture.objects.create(texture_name="20号")
        excel_bytes = export_materials_to_excel()
        wb = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=True)
        ws = wb["材质字典"]
        header = [cell.value for cell in ws[1]]
        assert header[0] == "材质"
        rows = [row[0].value for row in ws.iter_rows(min_row=2)]
        assert "Q235" in rows
        assert "20号" in rows

    def test_export_aliases(self):
        create_variety(name="钢筋", spec_model="Φ10", base_unit="kg")
        create_variety(name="钢筋", spec_model="Φ12", base_unit="kg")
        MaterialVarietyAlias.objects.create(name="钢筋", alias_name="盘丝")
        excel_bytes = export_materials_to_excel()
        wb = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=True)
        ws = wb["现场别名"]
        aliases = [(row[0].value, row[1].value) for row in ws.iter_rows(min_row=2)]
        assert ("钢筋", "盘丝") in aliases


class TestExportAndReimport:
    def test_export_then_reimport_all_existing(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        from django.core.files.uploadedfile import SimpleUploadedFile

        from apps.core.services.import_material import confirm_import, validate_import_file

        content = SEED_FILE.read_bytes()
        uploaded = SimpleUploadedFile("test.xlsx", content)
        result = validate_import_file(uploaded)
        assert not result.get("has_errors"), _format_errors(result)
        confirm_import(result)
        count_before = MaterialMaster.objects.count()
        excel_bytes = export_materials_to_excel()
        uploaded2 = SimpleUploadedFile("exported.xlsx", excel_bytes)
        result2 = validate_import_file(uploaded2)
        existing_rows = [r for r in result2["sheets"]["具体物资"]["rows"] if r["status"] == "existing"]
        assert len(existing_rows) == count_before
        confirm_import(result2)
        assert MaterialMaster.objects.count() == count_before


class TestExportWithUnitConversion:
    def test_export_theoretical_weight(self):
        cat = DictCategory.objects.create(category_code="01", category_name="钢材")
        std = StandardReference.objects.create(
            standard_family_code="GB 9999",
            standard_no="GB/T 9999-2025",
            standard_name="测试",
            status="active",
        )
        texture = DictMaterialTexture.objects.create(texture_name="Q235")
        variety = create_variety(
            name="工字钢",
            spec_model="10#",
            category=cat,
            base_unit="kg",
            site_unit="米",
            default_theoretical_weight=Decimal("11.2610"),
        )
        create_concrete_material(variety=variety, material_texture=texture, standard_reference=std)
        excel_bytes = export_materials_to_excel()
        wb = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=True)
        ws = wb["品种规格"]
        header = [cell.value for cell in ws[1]]
        weight_col = header.index("理论重量(kg/现场单位)")
        data_row = [cell.value for cell in ws[2]]
        assert data_row[weight_col] is not None
