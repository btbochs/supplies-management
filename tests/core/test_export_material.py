"""T2: 物资编码 Excel 导出测试。"""

from __future__ import annotations

from decimal import Decimal
from io import BytesIO
from pathlib import Path

import openpyxl
import pytest

from apps.core.models import (
    DictCategory,
    MaterialAlias,
    MaterialMaster,
    MaterialUnitConversion,
    StandardReference,
)
from apps.core.services.export_material import export_materials_to_excel

pytestmark = pytest.mark.django_db

SEED_FILE = Path("docs/seed/物资编码种子数据.xlsx")


class TestExportMaterials:
    def test_export_has_five_sheets(self):
        DictCategory.objects.create(category_code="01", category_name="钢材")
        StandardReference.objects.create(
            standard_family_code="GB 9999",
            standard_no="GB/T 9999-2025",
            standard_name="测试",
            status="active",
        )
        MaterialMaster.objects.create(
            name="测试物资",
            spec_model="Φ10",
            material_texture="Q235",
            standard_reference=StandardReference.objects.get(standard_no="GB/T 9999-2025"),
            category=DictCategory.objects.get(category_code="01"),
            base_unit="kg",
            status="active",
        )
        excel_bytes = export_materials_to_excel()
        wb = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=True)
        assert "分类" in wb.sheetnames
        assert "标准号" in wb.sheetnames
        assert "物资编码" in wb.sheetnames
        assert "现场别名" in wb.sheetnames
        assert "个别别名" in wb.sheetnames

    def test_export_material_code_column(self):
        cat = DictCategory.objects.create(category_code="01", category_name="钢材")
        std = StandardReference.objects.create(
            standard_family_code="GB 9999",
            standard_no="GB/T 9999-2025",
            standard_name="测试",
            status="active",
        )
        m = MaterialMaster.objects.create(
            name="测试物资",
            spec_model="Φ10",
            material_texture="Q235",
            standard_reference=std,
            category=cat,
            base_unit="kg",
            status="active",
        )
        excel_bytes = export_materials_to_excel()
        wb = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=True)
        ws = wb["物资编码"]
        header = [cell.value for cell in ws[1]]
        assert header[0] == "material_code"
        assert header[1] == "品名"
        data_row = [cell.value for cell in ws[2]]
        assert data_row[0] == m.material_code

    def test_export_common_aliases(self):
        cat = DictCategory.objects.create(category_code="01", category_name="钢材")
        std = StandardReference.objects.create(
            standard_family_code="GB 9999",
            standard_no="GB/T 9999-2025",
            standard_name="测试",
            status="active",
        )
        m1 = MaterialMaster.objects.create(
            name="钢筋",
            spec_model="Φ10",
            material_texture="Q235",
            standard_reference=std,
            category=cat,
            base_unit="kg",
            status="active",
        )
        m2 = MaterialMaster.objects.create(
            name="钢筋",
            spec_model="Φ12",
            material_texture="Q235",
            standard_reference=std,
            category=cat,
            base_unit="kg",
            status="active",
        )
        MaterialAlias.objects.create(material=m1, alias_name="盘丝")
        MaterialAlias.objects.create(material=m2, alias_name="盘丝")
        excel_bytes = export_materials_to_excel()
        wb = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=True)
        ws_common = wb["现场别名"]
        common_aliases = [(row[0].value, row[1].value) for row in ws_common.iter_rows(min_row=2)]
        assert ("钢筋", "盘丝") in common_aliases
        ws_specific = wb["个别别名"]
        specific_aliases = [(row[0].value, row[1].value) for row in ws_specific.iter_rows(min_row=2)]
        assert ("钢筋", "盘丝") not in specific_aliases

    def test_export_specific_aliases(self):
        cat = DictCategory.objects.create(category_code="01", category_name="钢材")
        std = StandardReference.objects.create(
            standard_family_code="GB 9999",
            standard_no="GB/T 9999-2025",
            standard_name="测试",
            status="active",
        )
        m1 = MaterialMaster.objects.create(
            name="钢筋",
            spec_model="Φ10",
            material_texture="Q235",
            standard_reference=std,
            category=cat,
            base_unit="kg",
            status="active",
        )
        MaterialMaster.objects.create(
            name="钢筋",
            spec_model="Φ12",
            material_texture="Q235",
            standard_reference=std,
            category=cat,
            base_unit="kg",
            status="active",
        )
        MaterialAlias.objects.create(material=m1, alias_name="特殊别名")
        excel_bytes = export_materials_to_excel()
        wb = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=True)
        ws_specific = wb["个别别名"]
        specific_aliases = [(row[0].value, row[1].value) for row in ws_specific.iter_rows(min_row=2)]
        assert (m1.material_code, "特殊别名") in specific_aliases
        ws_common = wb["现场别名"]
        common_aliases = [(row[0].value, row[1].value) for row in ws_common.iter_rows(min_row=2)]
        assert ("钢筋", "特殊别名") not in common_aliases


class TestExportAndReimport:
    def test_export_then_reimport_all_existing(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        from django.core.files.uploadedfile import SimpleUploadedFile

        from apps.core.services.import_material import confirm_import, validate_import_file

        content = SEED_FILE.read_bytes()
        uploaded = SimpleUploadedFile("test.xlsx", content)
        result = validate_import_file(uploaded)
        confirm_import(result)
        count_before = MaterialMaster.objects.count()
        excel_bytes = export_materials_to_excel()
        uploaded2 = SimpleUploadedFile("exported.xlsx", excel_bytes)
        result2 = validate_import_file(uploaded2)
        existing_rows = [r for r in result2["sheets"]["物资编码"]["rows"] if r["status"] == "existing"]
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
        m = MaterialMaster.objects.create(
            name="工字钢",
            spec_model="10#",
            material_texture="Q235",
            standard_reference=std,
            category=cat,
            base_unit="kg",
            site_unit="米",
            has_theoretical_weight=True,
            status="active",
        )
        MaterialUnitConversion.objects.create(
            material=m,
            site_unit="米",
            base_unit="kg",
            theoretical_weight_per_site_unit=Decimal("11.2610"),
        )
        excel_bytes = export_materials_to_excel()
        wb = openpyxl.load_workbook(BytesIO(excel_bytes), data_only=True)
        ws = wb["物资编码"]
        header = [cell.value for cell in ws[1]]
        weight_col = header.index("理论重量(kg/现场单位)")
        data_row = [cell.value for cell in ws[2]]
        assert data_row[weight_col] == 11.261 or data_row[weight_col] == Decimal("11.2610")
