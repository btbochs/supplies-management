"""T2: 物资编码 Excel 导入测试（7 表格式）。"""

from __future__ import annotations

import tempfile
from pathlib import Path

import openpyxl
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core.models import (
    DictCategory,
    DictMaterialTexture,
    MaterialMaster,
    MaterialVariety,
    MaterialVarietyAlias,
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


def _format_errors(result: dict) -> str:
    msgs = []
    for sheet_name, sheet_data in result.get("sheets", {}).items():
        for row in sheet_data.get("rows", []):
            if row.get("status") == "error":
                msgs.append(f"{sheet_name} 行{row.get('row_num')}: {row.get('errors')}")
    return "种子数据验证失败：\n" + "\n".join(msgs)


def _empty_sheets():
    return {
        "分类": [("category_code", "parent_code", "分类名称")],
        "标准号": [
            ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注")
        ],
        "材质字典": [("材质",)],
        "压力等级字典": [("体系", "压力等级")],
        "品种规格": [
            (
                "品名",
                "规格型号",
                "分类编码",
                "基本单位",
                "现场单位",
                "理论重量(kg/现场单位)",
                "默认压力管道材料",
                "备注",
            )
        ],
        "具体物资": [("品名", "规格型号", "材质", "压力等级", "标准号", "理论重量覆盖", "状态", "备注", "核对状态")],
        "现场别名": [("品名", "别名")],
    }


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
        assert "材质字典" in result["sheets"]
        assert "压力等级字典" in result["sheets"]
        assert "品种规格" in result["sheets"]
        assert "具体物资" in result["sheets"]
        assert "现场别名" in result["sheets"]


class TestImportCategories:
    def test_import_categories_from_seed(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        assert not result.get("has_errors"), _format_errors(result)
        confirm_import(result)
        assert DictCategory.objects.count() >= 1
        assert DictCategory.objects.filter(category_code="01").exists()

    def test_category_with_invalid_parent(self):
        sheets = _empty_sheets()
        sheets["分类"] = [
            ("category_code", "parent_code", "分类名称"),
            ("01", None, "钢材"),
            ("99", "INVALID", "不存在的父分类"),
        ]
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
        assert not result.get("has_errors"), _format_errors(result)
        confirm_import(result)
        assert StandardReference.objects.count() >= 1
        assert (
            StandardReference.objects.filter(standard_no="GB 1499.2-2024").exists()
            or StandardReference.objects.filter(standard_no="GB/T 8163-2018").exists()
        )

    def test_standard_with_invalid_status(self):
        sheets = _empty_sheets()
        sheets["标准号"] = [
            ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注"),
            ("GB 9999", "GB/T 9999-2025", "测试标准", None, None, "无效状态", None, ""),
        ]
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["标准号"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "状态值无效" in errors[0]["errors"][0]


class TestImportTextures:
    def test_import_textures_from_seed(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        assert not result.get("has_errors"), _format_errors(result)
        confirm_import(result)
        assert DictMaterialTexture.objects.count() >= 1

    def test_texture_empty_name_rejected(self):
        sheets = _empty_sheets()
        sheets["材质字典"] = [("材质",), ("",)]
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["材质字典"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "不能为空" in errors[0]["errors"][0]


class TestImportPressureGrades:
    def test_import_pressure_grades_from_seed(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        assert not result.get("has_errors"), _format_errors(result)
        confirm_import(result)

    def test_pressure_grade_empty_system_rejected(self):
        sheets = _empty_sheets()
        sheets["压力等级字典"] = [("体系", "压力等级"), ("", "PN16")]
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["压力等级字典"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "不能为空" in errors[0]["errors"][0]


class TestImportVarieties:
    def test_import_varieties_from_seed(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        assert not result.get("has_errors"), _format_errors(result)
        confirm_import(result)
        assert MaterialVariety.objects.count() >= 1
        assert MaterialVariety.objects.filter(name="热轧带肋钢筋").exists()

    def test_variety_code_auto_generated(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        assert not result.get("has_errors"), _format_errors(result)
        confirm_import(result)
        v = MaterialVariety.objects.filter(name="热轧带肋钢筋").first()
        assert v is not None
        assert v.variety_code.startswith("M")

    def test_variety_missing_base_unit_rejected(self):
        sheets = _empty_sheets()
        sheets["品种规格"] = [
            (
                "品名",
                "规格型号",
                "分类编码",
                "基本单位",
                "现场单位",
                "理论重量(kg/现场单位)",
                "默认压力管道材料",
                "备注",
            ),
            ("测试物资", "Φ10", "", "", "", None, "否", ""),
        ]
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["品种规格"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "基本单位" in errors[0]["errors"][0]

    def test_variety_invalid_pressure_pipe_flag(self):
        sheets = _empty_sheets()
        sheets["品种规格"] = [
            (
                "品名",
                "规格型号",
                "分类编码",
                "基本单位",
                "现场单位",
                "理论重量(kg/现场单位)",
                "默认压力管道材料",
                "备注",
            ),
            ("测试物资", "Φ10", "", "kg", "", None, "也许", ""),
        ]
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["品种规格"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "压力管道标识无效" in errors[0]["errors"][0]

    def test_variety_category_not_exists(self):
        sheets = _empty_sheets()
        sheets["品种规格"] = [
            (
                "品名",
                "规格型号",
                "分类编码",
                "基本单位",
                "现场单位",
                "理论重量(kg/现场单位)",
                "默认压力管道材料",
                "备注",
            ),
            ("测试物资", "Φ10", "99.99.99", "kg", "", None, "否", ""),
        ]
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["品种规格"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "分类编码不存在" in errors[0]["errors"][0]


class TestImportConcreteMaterials:
    def test_import_concrete_from_seed(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        assert not result.get("has_errors"), _format_errors(result)
        confirm_import(result)
        assert MaterialMaster.objects.count() >= 1

    def test_concrete_variety_not_exists(self):
        DictCategory.objects.create(category_code="01.01.01", category_name="测试分类")
        StandardReference.objects.create(
            standard_family_code="GB 9999",
            standard_no="GB/T 9999-2025",
            standard_name="测试",
            status="active",
        )
        DictMaterialTexture.objects.create(texture_name="Q235")
        sheets = _empty_sheets()
        sheets["具体物资"] = [
            ("品名", "规格型号", "材质", "压力等级", "标准号", "理论重量覆盖", "状态", "备注", "核对状态"),
            ("不存在的品种", "Φ10", "Q235", "", "GB/T 9999-2025", None, "启用", "", ""),
        ]
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["具体物资"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "品种规格不存在" in errors[0]["errors"][0]

    def test_concrete_standard_not_registered(self):
        DictCategory.objects.create(category_code="01.01.01", category_name="测试分类")
        DictMaterialTexture.objects.create(texture_name="Q235")
        sheets = _empty_sheets()
        sheets["品种规格"] = [
            (
                "品名",
                "规格型号",
                "分类编码",
                "基本单位",
                "现场单位",
                "理论重量(kg/现场单位)",
                "默认压力管道材料",
                "备注",
            ),
            ("测试物资", "Φ10", "01.01.01", "kg", "米", None, "否", ""),
        ]
        sheets["具体物资"] = [
            ("品名", "规格型号", "材质", "压力等级", "标准号", "理论重量覆盖", "状态", "备注", "核对状态"),
            ("测试物资", "Φ10", "Q235", "", "GB/T 9999-2099", None, "启用", "", ""),
        ]
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["具体物资"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "标准号未登记" in errors[0]["errors"][0]

    def test_concrete_texture_not_registered(self):
        DictCategory.objects.create(category_code="01.01.01", category_name="测试分类")
        StandardReference.objects.create(
            standard_family_code="GB 9999",
            standard_no="GB/T 9999-2025",
            standard_name="测试",
            status="active",
        )
        sheets = _empty_sheets()
        sheets["品种规格"] = [
            (
                "品名",
                "规格型号",
                "分类编码",
                "基本单位",
                "现场单位",
                "理论重量(kg/现场单位)",
                "默认压力管道材料",
                "备注",
            ),
            ("测试物资", "Φ10", "01.01.01", "kg", "米", None, "否", ""),
        ]
        sheets["具体物资"] = [
            ("品名", "规格型号", "材质", "压力等级", "标准号", "理论重量覆盖", "状态", "备注", "核对状态"),
            ("测试物资", "Φ10", "未知材质", "", "GB/T 9999-2025", None, "启用", "", ""),
        ]
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        errors = [r for r in result["sheets"]["具体物资"]["rows"] if r["status"] == "error"]
        assert len(errors) == 1
        assert "材质未登记" in errors[0]["errors"][0]

    def test_duplicate_identity_rejected(self):
        DictCategory.objects.create(category_code="01.01.01", category_name="测试分类")
        StandardReference.objects.create(
            standard_family_code="GB 9999",
            standard_no="GB/T 9999-2025",
            standard_name="测试",
            status="active",
        )
        DictMaterialTexture.objects.create(texture_name="Q235")
        sheets = _empty_sheets()
        sheets["品种规格"] = [
            (
                "品名",
                "规格型号",
                "分类编码",
                "基本单位",
                "现场单位",
                "理论重量(kg/现场单位)",
                "默认压力管道材料",
                "备注",
            ),
            ("测试物资", "Φ10", "01.01.01", "kg", "米", None, "否", ""),
        ]
        sheets["具体物资"] = [
            ("品名", "规格型号", "材质", "压力等级", "标准号", "理论重量覆盖", "状态", "备注", "核对状态"),
            ("测试物资", "Φ10", "Q235", "", "GB/T 9999-2025", None, "启用", "", ""),
            ("测试物资", "Φ10", "Q235", "", "GB/T 9999-2025", None, "启用", "", ""),
        ]
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        rows = result["sheets"]["具体物资"]["rows"]
        assert rows[0]["status"] == "new"
        assert rows[1]["status"] == "error"
        assert "重复" in rows[1]["errors"][0]


class TestImportAliases:
    def test_import_aliases_from_seed(self):
        if not SEED_FILE.exists():
            pytest.skip("种子数据文件不存在")
        content = SEED_FILE.read_bytes()
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        assert not result.get("has_errors"), _format_errors(result)
        confirm_import(result)
        assert MaterialVarietyAlias.objects.count() >= 1

    def test_alias_variety_not_found(self):
        sheets = _empty_sheets()
        sheets["现场别名"] = [("品名", "别名"), ("不存在的物资", "别名1")]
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
        assert not result1.get("has_errors"), _format_errors(result1)
        confirm_import(result1)
        count_before = MaterialMaster.objects.count()
        variety_count_before = MaterialVariety.objects.count()
        uploaded2 = _create_uploaded_file(content)
        result2 = validate_import_file(uploaded2)
        existing_varieties = [r for r in result2["sheets"]["品种规格"]["rows"] if r["status"] == "existing"]
        existing_concretes = [r for r in result2["sheets"]["具体物资"]["rows"] if r["status"] == "existing"]
        assert len(existing_varieties) == variety_count_before
        assert len(existing_concretes) == count_before
        confirm_import(result2)
        assert MaterialMaster.objects.count() == count_before
        assert MaterialVariety.objects.count() == variety_count_before


class TestTransactionRollback:
    def test_error_in_alias_rolls_back_all(self):
        sheets = _empty_sheets()
        sheets["分类"] = [
            ("category_code", "parent_code", "分类名称"),
            ("01", None, "钢材"),
        ]
        sheets["标准号"] = [
            ("标准族编号", "标准号", "标准名称", "发布日期", "实施日期", "状态", "代替的旧标准号", "核对状态/备注"),
            ("GB 9999", "GB/T 9999-2025", "测试", None, None, "现行", None, ""),
        ]
        sheets["材质字典"] = [("材质",), ("Q235",)]
        sheets["品种规格"] = [
            (
                "品名",
                "规格型号",
                "分类编码",
                "基本单位",
                "现场单位",
                "理论重量(kg/现场单位)",
                "默认压力管道材料",
                "备注",
            ),
            ("测试物资", "Φ10", "01", "kg", "米", None, "否", ""),
        ]
        sheets["具体物资"] = [
            ("品名", "规格型号", "材质", "压力等级", "标准号", "理论重量覆盖", "状态", "备注", "核对状态"),
            ("测试物资", "Φ10", "Q235", "", "GB/T 9999-2025", None, "启用", "", ""),
        ]
        sheets["现场别名"] = [("品名", "别名"), ("不存在的物资", "别名1")]
        content = _create_excel_file(sheets)
        uploaded = _create_uploaded_file(content)
        result = validate_import_file(uploaded)
        has_error = any(r["status"] == "error" for r in result["sheets"]["现场别名"]["rows"])
        if has_error:
            with pytest.raises(ImportValidationError):
                confirm_import(result)
            assert DictCategory.objects.filter(category_code="01").count() == 0
            assert StandardReference.objects.filter(standard_no="GB/T 9999-2025").count() == 0
            assert MaterialVariety.objects.filter(name="测试物资").count() == 0
            assert MaterialMaster.objects.count() == 0
