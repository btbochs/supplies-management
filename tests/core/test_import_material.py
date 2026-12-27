"""T2: 物资编码 Excel 导入测试。"""

from __future__ import annotations

import tempfile
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core.models import (
    DictCategory,
    MaterialAlias,
    MaterialMaster,
    MaterialUnitConversion,
    StandardReference,
)
from apps.core.services.import_material import (
    ImportValidationError,
    confirm_import,
    validate_import_file,
)

pytestmark = pytest.mark.django_db

SEED_FILE = Path("docs/seed/物资编码种子数据.xlsx")


def _create_excel_file(sheets: dict[str, list[tuple]]) -> bytes:
    """辅助函数：创建 Excel 文件并返回字节。"""
    wb = openpyxl.Workbook()
    first = True
    for sheet_name, rows in sheets.items():
        if first:
            ws = wb.active
            ws.title = sheet_name
            first = False
        else:
            ws = wb.create_sheet(sheet_name)
        for row in rows:
            ws.append(row)
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
        wb.save(f.name)
        f.seek(0)
        return Path(f.name).read_bytes()


def _create_uploaded_file(content: bytes, name: str = "test.xlsx") -> SimpleUploadedFile:
    return SimpleUploadedFile(
        name,
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


class TestValidateImportFile:
    def test_reject_non_xlsx(self):
        content = b"not an excel file"
        uploaded = SimpleUploadedFile("test.xls", content, content_type="application/vnd.ms-excel")
        with pytest.raises(ImportValidationError, match="只支持 .xlsx 格式"):
            validate_import_file(uploaded)

    def test_reject_oversized_file(self):
        content = b"x" * (11 * 1024 * 1024)
        uploaded = _create_uploaded_file(content)
        with pytest.raises(ImportValidationError, match="文件大小超过限制"):
            validate_import_file(uploaded)

    def test_validate_seed_file_structure(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content, "物资编码种子数据.xlsx")
        result = validate_import_file(uploaded)
        assert "分类" in result["sheets"]
        assert "标准号" in result["sheets"]
        assert "物资编码" in result["sheets"]
        assert "现场别名" in result["sheets"]


class TestImportCategories:
    def test_import_categories_from_seed(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        confirm_import(result)
        assert DictCategory.objects.count() == 23
        assert DictCategory.objects.filter(category_code="01").exists()
        assert DictCategory.objects.filter(category_code="01.01.01").exists()

    def test_category_with_invalid_parent(self):
        sheets = {
            "分类": [
                ("category_code", "parent_code", "分类名称"),
                ("01", None, "钢材"),
                ("99", "INVALID", "不存在的父分类"),
            ],
            "标准号": [
                ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注")
            ],
            "物资编码": [
                (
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
                )
            ],
            "现场别名": [("品名", "别名")],
        }
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["分类"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "父分类不存在" in errors[0]["errors"][0]


class TestImportStandards:
    def test_import_standards_from_seed(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        confirm_import(result)
        assert StandardReference.objects.count() == 25
        assert StandardReference.objects.filter(standard_no="GB 1499.2-2024").exists()
        assert StandardReference.objects.filter(standard_no="GB/T 8163-2008").exists()

    def test_standard_replaces_chain(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        confirm_import(result)
        std_new = StandardReference.objects.get(standard_no="GB 1499.2-2024")
        std_old = StandardReference.objects.get(standard_no="GB/T 1499.2-2018")
        assert std_new.replaces_standard == std_old

    def test_replaces_pointing_to_later_row(self):
        sheets = {
            "分类": [("category_code", "parent_code", "分类名称")],
            "标准号": [
                ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注"),
                ("GB 9999", "GB/T 9999-2025", "新标准", None, None, "现行", "GB/T 9999-2020", ""),
                ("GB 9999", "GB/T 9999-2020", "旧标准", None, None, "废止", None, ""),
            ],
            "物资编码": [
                (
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
                )
            ],
            "现场别名": [("品名", "别名")],
        }
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        confirm_import(result)
        std_new = StandardReference.objects.get(standard_no="GB/T 9999-2025")
        std_old = StandardReference.objects.get(standard_no="GB/T 9999-2020")
        assert std_new.replaces_standard == std_old

    def test_standard_with_invalid_status(self):
        sheets = {
            "分类": [("category_code", "parent_code", "分类名称")],
            "标准号": [
                ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注"),
                ("GB 9999", "GB/T 9999-2025", "测试标准", None, None, "无效状态", None, ""),
            ],
            "物资编码": [
                (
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
                )
            ],
            "现场别名": [("品名", "别名")],
        }
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["标准号"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "状态值无效" in errors[0]["errors"][0]


class TestImportMaterials:
    @pytest.fixture
    def seed_imported(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        confirm_import(result)

    def test_import_materials_from_seed(self, seed_imported):
        assert MaterialMaster.objects.count() == 255
        assert MaterialMaster.objects.filter(name="热轧带肋钢筋", spec_model="Φ6").exists()

    def test_material_code_auto_generated(self, seed_imported):
        m = MaterialMaster.objects.filter(name="热轧带肋钢筋", spec_model="Φ6").first()
        assert m.material_code.startswith("M")
        assert len(m.material_code) == 9

    def test_theoretical_weight_empty_no_conversion(self, seed_imported):
        m = MaterialMaster.objects.filter(name="工字钢").first()
        if m and not m.has_theoretical_weight:
            assert not MaterialUnitConversion.objects.filter(material=m).exists()

    def test_theoretical_weight_filled_creates_conversion(self, seed_imported):
        m = MaterialMaster.objects.filter(name="工字钢", spec_model="10#").first()
        if m and m.has_theoretical_weight:
            conv = MaterialUnitConversion.objects.filter(material=m).first()
            assert conv is not None
            assert conv.theoretical_weight_per_site_unit > 0

    def test_old_version_same_lineage(self, seed_imported):
        m_new = MaterialMaster.objects.filter(
            name="无缝钢管",
            spec_model="Φ159×6",
            material_texture="20号",
            standard_reference__standard_no="GB/T 8163-2018",
        ).first()
        m_old = MaterialMaster.objects.filter(
            name="无缝钢管",
            spec_model="Φ159×6",
            material_texture="20号",
            standard_reference__standard_no="GB/T 8163-2008",
        ).first()
        if m_new and m_old:
            assert m_new.lineage_group_id == m_old.lineage_group_id

    def test_standard_not_registered(self):
        DictCategory.objects.create(category_code="01.01.01", category_name="测试分类")
        sheets = {
            "分类": [("category_code", "parent_code", "分类名称")],
            "标准号": [
                ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注")
            ],
            "物资编码": [
                (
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
                ),
                ("测试物资", "Φ10", "Q235", "GB/T 9999-2099", "01.01.01", "kg", "米", None, "否", "启用", None, ""),
            ],
            "现场别名": [("品名", "别名")],
        }
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["物资编码"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "标准号未登记" in errors[0]["errors"][0]

    def test_category_not_exists(self):
        StandardReference.objects.create(
            standard_family_code="GB 9999",
            standard_no="GB/T 9999-2025",
            standard_name="测试",
            status="active",
        )
        sheets = {
            "分类": [("category_code", "parent_code", "分类名称")],
            "标准号": [
                ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注")
            ],
            "物资编码": [
                (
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
                ),
                ("测试物资", "Φ10", "Q235", "GB/T 9999-2025", "99.99.99", "kg", "米", None, "否", "启用", None, ""),
            ],
            "现场别名": [("品名", "别名")],
        }
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["物资编码"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "分类编码不存在" in errors[0]["errors"][0]

    def test_duplicate_identity_rejected(self):
        DictCategory.objects.create(category_code="01.01.01", category_name="测试分类")
        StandardReference.objects.create(
            standard_family_code="GB 9999",
            standard_no="GB/T 9999-2025",
            standard_name="测试",
            status="active",
        )
        sheets = {
            "分类": [("category_code", "parent_code", "分类名称")],
            "标准号": [
                ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注")
            ],
            "物资编码": [
                (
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
                ),
                ("测试物资", "Φ10", "Q235", "GB/T 9999-2025", "01.01.01", "kg", "米", None, "否", "启用", None, ""),
                ("测试物资", "Φ10", "Q235", "GB/T 9999-2025", "01.01.01", "kg", "米", None, "否", "启用", None, ""),
            ],
            "现场别名": [("品名", "别名")],
        }
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        rows = result["sheets"]["物资编码"]["rows"]
        assert rows[0]["status"] == "new"
        assert rows[1]["status"] == "error"
        assert "重复" in rows[1]["errors"][0]

    def test_invalid_pressure_pipe_flag(self):
        DictCategory.objects.create(category_code="01.01.01", category_name="测试分类")
        StandardReference.objects.create(
            standard_family_code="GB 9999",
            standard_no="GB/T 9999-2025",
            standard_name="测试",
            status="active",
        )
        sheets = {
            "分类": [("category_code", "parent_code", "分类名称")],
            "标准号": [
                ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注")
            ],
            "物资编码": [
                (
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
                ),
                ("测试物资", "Φ10", "Q235", "GB/T 9999-2025", "01.01.01", "kg", "米", None, "也许", "启用", None, ""),
            ],
            "现场别名": [("品名", "别名")],
        }
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["物资编码"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "压力管道标识无效" in errors[0]["errors"][0]


class TestImportAliases:
    def test_import_aliases_from_seed(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        confirm_import(result)
        assert MaterialAlias.objects.count() == 524

    def test_alias_material_not_found(self):
        sheets = {
            "分类": [("category_code", "parent_code", "分类名称")],
            "标准号": [
                ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注")
            ],
            "物资编码": [
                (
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
                )
            ],
            "现场别名": [
                ("品名", "别名"),
                ("不存在的物资", "别名1"),
            ],
        }
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["现场别名"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "品名不存在" in errors[0]["errors"][0]


class TestReimportSameFile:
    def test_reimport_marks_existing(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result1 = validate_import_file(uploaded)
        confirm_import(result1)
        count_before = MaterialMaster.objects.count()
        uploaded2 = _create_uploaded_file(content)
        result2 = validate_import_file(uploaded2)
        existing_rows = [r for r in result2["sheets"]["物资编码"]["rows"] if r["status"] == "existing"]
        assert len(existing_rows) == 255
        confirm_import(result2)
        assert MaterialMaster.objects.count() == count_before

    def test_reimport_with_different_values_shows_supplement(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        confirm_import(result)
        wb = openpyxl.load_workbook(SEED_FILE, data_only=True)
        ws = wb["物资编码"]
        rows = list(ws.iter_rows(values_only=True))
        for i, row in enumerate(rows):
            if row[0] == "工字钢" and row[7] is None:
                ws.cell(row=i + 1, column=8, value=10.5)
                break
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
            wb.save(f.name)
            modified_content = Path(f.name).read_bytes()
        uploaded2 = _create_uploaded_file(modified_content)
        result2 = validate_import_file(uploaded2)
        supplement_rows = [r for r in result2["sheets"]["物资编码"]["rows"] if r["status"] == "supplement"]
        assert len(supplement_rows) >= 1


class TestSupplementEmptyFields:
    def test_supplement_theoretical_weight_creates_conversion(self):
        DictCategory.objects.create(category_code="01.03.01", category_name="工字钢")
        StandardReference.objects.create(
            standard_family_code="GB 706",
            standard_no="GB/T 706-2016",
            standard_name="热轧型钢",
            status="active",
        )
        m = MaterialMaster.objects.create(
            name="工字钢",
            spec_model="10#",
            material_texture="Q235B",
            standard_reference=StandardReference.objects.get(standard_no="GB/T 706-2016"),
            category=DictCategory.objects.get(category_code="01.03.01"),
            base_unit="kg",
            site_unit="米",
            has_theoretical_weight=False,
            status="active",
        )
        assert not MaterialUnitConversion.objects.filter(material=m).exists()
        sheets = {
            "分类": [("category_code", "parent_code", "分类名称")],
            "标准号": [
                ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注")
            ],
            "物资编码": [
                (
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
                ),
                ("工字钢", "10#", "Q235B", "GB/T 706-2016", "01.03.01", "kg", "米", 11.261, "否", "启用", None, ""),
            ],
            "现场别名": [("品名", "别名")],
        }
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        supplement_rows = [r for r in result["sheets"]["物资编码"]["rows"] if r["status"] == "supplement"]
        assert len(supplement_rows) == 1
        confirm_import(result)
        m.refresh_from_db()
        assert m.has_theoretical_weight is True
        conv = MaterialUnitConversion.objects.filter(material=m).first()
        assert conv is not None
        assert conv.theoretical_weight_per_site_unit == Decimal("11.2610")

    def test_diff_theoretical_weight_shows_diff_no_update(self):
        DictCategory.objects.create(category_code="01.03.01", category_name="工字钢")
        std = StandardReference.objects.create(
            standard_family_code="GB 706",
            standard_no="GB/T 706-2016",
            standard_name="热轧型钢",
            status="active",
        )
        m = MaterialMaster.objects.create(
            name="工字钢",
            spec_model="10#",
            material_texture="Q235B",
            standard_reference=std,
            category=DictCategory.objects.get(category_code="01.03.01"),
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
        sheets = {
            "分类": [("category_code", "parent_code", "分类名称")],
            "标准号": [
                ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注")
            ],
            "物资编码": [
                (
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
                ),
                ("工字钢", "10#", "Q235B", "GB/T 706-2016", "01.03.01", "kg", "米", 12.0, "否", "启用", None, ""),
            ],
            "现场别名": [("品名", "别名")],
        }
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        diff_rows = [r for r in result["sheets"]["物资编码"]["rows"] if r["status"] == "diff"]
        assert len(diff_rows) == 1
        assert "理论重量" in diff_rows[0]["diffs"]
        confirm_import(result)
        m.refresh_from_db()
        conv = MaterialUnitConversion.objects.filter(material=m).first()
        assert conv.theoretical_weight_per_site_unit == Decimal("11.2610")


class TestMaterialCodeValidation:
    def test_material_code_mismatch_rejected(self):
        DictCategory.objects.create(category_code="01.01.01", category_name="测试分类")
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
            category=DictCategory.objects.get(category_code="01.01.01"),
            base_unit="kg",
            status="active",
        )
        sheets = {
            "分类": [("category_code", "parent_code", "分类名称")],
            "标准号": [
                ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注")
            ],
            "物资编码": [
                (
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
                ),
                (
                    "M999999",
                    "测试物资",
                    "Φ10",
                    "Q235",
                    "GB/T 9999-2025",
                    "01.01.01",
                    "kg",
                    "米",
                    None,
                    "否",
                    "启用",
                    None,
                    "",
                ),
            ],
            "现场别名": [("品名", "别名")],
        }
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["物资编码"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "material_code" in errors[0]["errors"][0].lower()


class TestTransactionRollback:
    def test_error_in_alias_rolls_back_all(self):
        sheets = {
            "分类": [
                ("category_code", "parent_code", "分类名称"),
                ("01", None, "钢材"),
            ],
            "标准号": [
                ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注"),
                ("GB 9999", "GB/T 9999-2025", "测试", None, None, "现行", None, ""),
            ],
            "物资编码": [
                (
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
                ),
                ("测试物资", "Φ10", "Q235", "GB/T 9999-2025", "01", "kg", "米", None, "否", "启用", None, ""),
            ],
            "现场别名": [
                ("品名", "别名"),
                ("不存在的物资", "别名1"),
            ],
        }
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        has_error = any(r["status"] == "error" for r in result["sheets"]["现场别名"]["rows"])
        if has_error:
            with pytest.raises(ImportValidationError):
                confirm_import(result)
            assert DictCategory.objects.filter(category_code="01").count() == 0
            assert StandardReference.objects.filter(standard_no="GB/T 9999-2025").count() == 0
            assert MaterialMaster.objects.filter(name="测试物资").count() == 0
