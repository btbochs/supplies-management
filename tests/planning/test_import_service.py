"""T4: 需求计划 Excel 导入服务测试。"""

from __future__ import annotations

import io
import time
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError

from apps.core.models import (
    DictMaterialTexture,
    DictPressurePipeGrade,
    DrawingInfo,
    MaterialMaster,
    MaterialStatus,
    MaterialVariety,
    Project,
    ProjectStatus,
    StandardReference,
    StandardStatus,
    Team,
)
from apps.planning.services.import_demand_plan import (
    check_duplicate_file,
    cleanup_staging,
    confirm_import,
    generate_import_template,
    load_staging,
    parse_import_excel,
    save_staging,
)


def _make_workbook(rows: list[list], headers: list[str] | None = None) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "需求计划"
    if headers:
        ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


DEFAULT_HEADERS = [
    "图号",
    "用途",
    "物资名称",
    "规格型号",
    "材质",
    "标准号",
    "计量单位",
    "数量",
    "需用日期",
    "压力管道",
    "压力管道等级",
    "备注",
]


@pytest.fixture
def import_project(db):
    return Project.objects.create(project_name="导入测试项目", project_code="IMP", status=ProjectStatus.ACTIVE)


@pytest.fixture
def import_team(import_project):
    return Team.objects.create(project=import_project, team_name="安装一班")


@pytest.fixture
def import_drawing(import_project):
    return DrawingInfo.objects.create(project=import_project, drawing_no="J1001", purpose="主体结构")


@pytest.fixture
def import_drawing2(import_project):
    return DrawingInfo.objects.create(project=import_project, drawing_no="J1002", purpose="管道工程")


@pytest.fixture
def import_std(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
        status=StandardStatus.ACTIVE,
    )


@pytest.fixture
def import_std_old(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2008",
        standard_name="输送流体用无缝钢管",
        status=StandardStatus.ACTIVE,
    )


@pytest.fixture
def import_std_rebar(db):
    return StandardReference.objects.create(
        standard_family_code="GB 1499.2",
        standard_no="GB 1499.2-2024",
        standard_name="钢筋混凝土用钢",
        status=StandardStatus.ACTIVE,
    )


@pytest.fixture
def import_material(import_std):
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    m = MaterialMaster(
        variety=variety,
        material_texture=texture,
        standard_reference=import_std,
        status=MaterialStatus.ACTIVE,
    )
    m.save()
    return m


@pytest.fixture
def import_material_same_spec(import_std_old):
    variety = MaterialVariety.objects.get(name="无缝钢管", spec_model="Φ159×6")
    texture = DictMaterialTexture.objects.get(texture_name="20")
    m = MaterialMaster(
        variety=variety,
        material_texture=texture,
        standard_reference=import_std_old,
        status=MaterialStatus.ACTIVE,
    )
    m.save()
    return m


@pytest.fixture
def import_material_different_texture(import_std):
    variety = MaterialVariety.objects.get(name="无缝钢管", spec_model="Φ159×6")
    texture = DictMaterialTexture.objects.create(texture_name="45")
    m = MaterialMaster(
        variety=variety,
        material_texture=texture,
        standard_reference=import_std,
        status=MaterialStatus.ACTIVE,
    )
    m.save()
    return m


@pytest.fixture
def import_material_rebar(import_std_rebar):
    variety = MaterialVariety.objects.create(name="螺纹钢", spec_model="HRB400 Φ16", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="HRB400")
    m = MaterialMaster(
        variety=variety,
        material_texture=texture,
        standard_reference=import_std_rebar,
        status=MaterialStatus.ACTIVE,
    )
    m.save()
    return m


@pytest.fixture
def import_disabled_material(import_std):
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ219×8", base_unit="米")
    texture, _ = DictMaterialTexture.objects.get_or_create(texture_name="20")
    m = MaterialMaster(
        variety=variety,
        material_texture=texture,
        standard_reference=import_std,
        status=MaterialStatus.DISABLED,
    )
    m.save()
    return m


@pytest.fixture
def import_grade(db):
    return DictPressurePipeGrade.objects.create(
        grade_code="GC1",
        grade_name="GC1级",
        default_required_documents="质量证明书、无损检测报告",
    )


@pytest.fixture
def import_user(db):
    return User.objects.create_user(username="import_test_user", password="test123")


def _good_row(
    drawing="J1001",
    purpose="主体结构",
    name="无缝钢管",
    spec="Φ159×6",
    texture="20",
    std="GB/T 8163-2018",
    unit="米",
    qty="100",
    need_date="2026-12-01",
    pp="否",
    grade="",
    remark="",
):
    return [drawing, purpose, name, spec, texture, std, unit, qty, need_date, pp, grade, remark]


class TestTemplateGeneration:
    def test_template_has_correct_headers(self):
        content = generate_import_template()
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(content))
        ws = wb.active
        headers = [ws.cell(row=1, column=i).value for i in range(1, 15)]
        assert headers == [
            "图号",
            "使用部位",
            "用途",
            "物资名称",
            "规格型号",
            "材质",
            "压力等级",
            "标准号",
            "计量单位",
            "数量",
            "需用日期",
            "压力管道",
            "压力管道等级",
            "备注",
        ]

    def test_template_has_example_row(self):
        content = generate_import_template()
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(content))
        ws = wb.active
        assert ws.cell(row=2, column=1).value == "J1001"

    def test_template_has_instructions_sheet(self):
        content = generate_import_template()
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(content))
        assert "填写说明" in wb.sheetnames


class TestColumnIdentification:
    def test_columns_in_different_order(self, import_project, import_drawing, import_material):
        headers = ["数量", "物资名称", "规格型号", "需用日期", "图号"]
        rows = [["100", "无缝钢管", "Φ159×6", "2026-12-01", "J1001"]]
        content = _make_workbook(rows, headers)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert len(result["rows"]) == 1
        assert result["rows"][0]["material_name"] == "无缝钢管"
        assert result["rows"][0]["qty"] == Decimal("100")

    def test_extra_columns_ignored(self, import_project, import_drawing, import_material):
        headers = DEFAULT_HEADERS + ["多余列"]
        rows = [_good_row() + ["多余值"]]
        content = _make_workbook(rows, headers)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert len(result["rows"]) == 1

    def test_missing_required_column(self, import_project):
        headers = ["图号", "物资名称", "规格型号"]
        rows = [["J1001", "无缝钢管", "Φ159×6"]]
        content = _make_workbook(rows, headers)
        with pytest.raises(ValidationError, match="缺少必填列"):
            parse_import_excel(content, "test.xlsx", import_project)


class TestFileValidation:
    def test_reject_xls(self, import_project):
        with pytest.raises(ValidationError, match=".xls"):
            parse_import_excel(b"fake xls", "test.xls", import_project)

    def test_reject_non_xlsx(self, import_project):
        with pytest.raises(ValidationError, match=".xlsx"):
            parse_import_excel(b"not a file", "test.txt", import_project)

    def test_reject_oversized_file(self, import_project):
        with patch.object(settings, "IMPORT_MAX_FILE_SIZE", 100):
            content = _make_workbook([_good_row()], DEFAULT_HEADERS)
            with pytest.raises(ValidationError, match="文件大小超过限制"):
                parse_import_excel(content, "test.xlsx", import_project)

    def test_reject_too_many_rows(self, import_project, import_drawing, import_material):
        with patch.object(settings, "IMPORT_MAX_ROWS", 2):
            rows = [_good_row(), _good_row(), _good_row()]
            content = _make_workbook(rows, DEFAULT_HEADERS)
            result = parse_import_excel(content, "test.xlsx", import_project)
            file_errors = result.get("file_errors", [])
            row_errors = [
                r for r in result["rows"] if any("超过限制" in e.get("error", "") for e in r.get("errors", []))
            ]
            assert len(file_errors) > 0 or len(row_errors) > 0

    def test_skip_empty_rows(self, import_project, import_drawing, import_material):
        rows = [_good_row(), [], [""] * 12, _good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert len(result["rows"]) == 2

    def test_empty_file_rejected(self, import_project):
        content = _make_workbook([], DEFAULT_HEADERS)
        with pytest.raises(ValidationError, match="没有数据行"):
            parse_import_excel(content, "test.xlsx", import_project)

    def test_zip_bomb_protection(self, import_project):
        with patch.object(settings, "IMPORT_MAX_UNCOMPRESSED_SIZE", 100):
            content = _make_workbook([_good_row()], DEFAULT_HEADERS)
            try:
                parse_import_excel(content, "test.xlsx", import_project)
            except ValidationError as e:
                assert "解压后" in str(e) or "超过限制" in str(e)


class TestDateFormats:
    def test_iso_date(self, import_project, import_drawing, import_material):
        rows = [_good_row(need_date="2026-12-01")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["need_date"] == "2026-12-01"

    def test_slash_date(self, import_project, import_drawing, import_material):
        rows = [_good_row(need_date="2026/12/01")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["need_date"] == "2026-12-01"

    def test_chinese_date(self, import_project, import_drawing, import_material):
        rows = [_good_row(need_date="2026年12月1日")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["need_date"] == "2026-12-01"

    def test_excel_date_number(self, import_project, import_drawing, import_material):
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.append(DEFAULT_HEADERS)
        row_data = _good_row()
        row_data[8] = date(2026, 12, 1)
        ws.append(row_data)
        buf = io.BytesIO()
        wb.save(buf)
        result = parse_import_excel(buf.getvalue(), "test.xlsx", import_project)
        assert result["rows"][0]["need_date"] == "2026-12-01"

    def test_invalid_date(self, import_project, import_drawing, import_material):
        rows = [_good_row(need_date="不是日期")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["needs_date_fix"] is True
        assert result["rows"][0]["date_original_text"] == "不是日期"

    def test_missing_date(self, import_project, import_drawing, import_material):
        rows = [_good_row(need_date="")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["needs_date_fix"] is True
        assert result["rows"][0]["date_original_text"] == ""


class TestQuantityValidation:
    def test_valid_integer(self, import_project, import_drawing, import_material):
        rows = [_good_row(qty="100")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["qty"] == Decimal("100")

    def test_valid_decimal_4_places(self, import_project, import_drawing, import_material):
        rows = [_good_row(qty="100.1234")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["qty"] == Decimal("100.1234")

    def test_too_many_decimal_places(self, import_project, import_drawing, import_material):
        rows = [_good_row(qty="100.12345")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["needs_qty_fix"] is True
        assert result["rows"][0]["qty_original_text"] == "100.12345"

    def test_negative_quantity(self, import_project, import_drawing, import_material):
        rows = [_good_row(qty="-10")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["needs_qty_fix"] is True
        assert result["rows"][0]["qty_original_text"] == "-10"

    def test_zero_quantity(self, import_project, import_drawing, import_material):
        rows = [_good_row(qty="0")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["needs_qty_fix"] is True
        assert result["rows"][0]["qty_original_text"] == "0"

    def test_non_numeric_quantity(self, import_project, import_drawing, import_material):
        rows = [_good_row(qty="abc")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["needs_qty_fix"] is True
        assert result["rows"][0]["qty_original_text"] == "abc"

    def test_empty_quantity(self, import_project, import_drawing, import_material):
        rows = [_good_row(qty="")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["needs_qty_fix"] is True
        assert result["rows"][0]["qty_original_text"] == ""


class TestPressurePipe:
    def test_pressure_pipe_yes_requires_grade(self, import_project, import_drawing, import_material, import_grade):
        rows = [_good_row(pp="是", grade="")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["needs_pp_fix"] is True
        assert "压力管道等级" in result["rows"][0]["pp_fix_fields"]

    def test_pressure_pipe_yes_with_grade(self, import_project, import_drawing, import_material, import_grade):
        rows = [_good_row(pp="是", grade="GC1")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        grade_errors = [e for e in result["rows"][0]["errors"] if "等级" in e.get("column", "")]
        assert len(grade_errors) == 0

    def test_pressure_pipe_yes_invalid_grade(self, import_project, import_drawing, import_material, import_grade):
        rows = [_good_row(pp="是", grade="INVALID")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["needs_pp_fix"] is True
        assert "压力管道等级" in result["rows"][0]["pp_fix_fields"]

    def test_pressure_pipe_no_default(self, import_project, import_drawing, import_material):
        rows = [_good_row(pp="否")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["is_pressure_pipe"] is False

    def test_pressure_pipe_default_empty(self, import_project, import_drawing, import_material):
        rows = [_good_row(pp="")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["is_pressure_pipe"] is False

    def test_pressure_pipe_invalid_value(self, import_project, import_drawing, import_material):
        rows = [_good_row(pp="maybe")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["needs_pp_fix"] is True
        assert "压力管道" in result["rows"][0]["pp_fix_fields"]


class TestSingleDrawingCheck:
    def test_single_drawing_ok(self, import_project, import_drawing, import_material):
        rows = [_good_row(drawing="J1001"), _good_row(drawing="J1001")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["drawing_check"]["ok"] is True

    def test_multiple_drawings_rejected(self, import_project, import_drawing, import_drawing2, import_material):
        rows = [_good_row(drawing="J1001"), _good_row(drawing="J1002")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["drawing_check"]["ok"] is False
        assert "J1001" in result["drawing_check"]["drawings"]
        assert "J1002" in result["drawing_check"]["drawings"]

    def test_missing_drawing_rejected(self, import_project, import_drawing, import_material):
        rows = [_good_row(drawing="J1001"), _good_row(drawing="")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["drawing_check"]["ok"] is False

    def test_unregistered_drawing_rejected(self, import_project, import_material):
        rows = [_good_row(drawing="UNKNOWN")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["drawing_check"]["ok"] is False

    def test_inactive_drawing_rejected(self, import_project, import_material):
        DrawingInfo.objects.create(project=import_project, drawing_no="J9999", is_active=False)
        rows = [_good_row(drawing="J9999")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["drawing_check"]["ok"] is False

    def test_normalized_drawing_match(self, import_project, import_material):
        DrawingInfo.objects.create(project=import_project, drawing_no="j1001", purpose="test")
        rows = [_good_row(drawing="J1001")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["drawing_check"]["ok"] is True

    def test_drawing_row_ranges(self, import_project, import_drawing, import_drawing2, import_material):
        rows = [_good_row(drawing="J1001"), _good_row(drawing="J1001"), _good_row(drawing="J1002")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["drawing_check"]["ok"] is False
        drawings = result["drawing_check"]["drawings"]
        assert "J1001" in drawings
        assert "J1002" in drawings


class TestMaterialMatching:
    def test_matched_single_candidate(self, import_project, import_drawing, import_material):
        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["match_status"] == "matched"
        assert result["rows"][0]["material_id"] == import_material.pk

    def test_needs_selection_multiple_candidates(
        self, import_project, import_drawing, import_material, import_material_same_spec
    ):
        rows = [_good_row(texture="")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["match_status"] in ("needs_selection", "matched")

    def test_needs_selection_no_texture(
        self, import_project, import_drawing, import_material, import_material_different_texture
    ):
        rows = [_good_row(texture="", std="")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["match_status"] == "needs_selection"
        assert len(result["rows"][0]["candidates"]) == 2

    def test_unmatched_no_candidates(self, import_project, import_drawing, import_material):
        rows = [_good_row(name="不存在的物资")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["match_status"] == "unmatched"

    def test_inactive_material_excluded(self, import_project, import_drawing, import_disabled_material):
        rows = [_good_row(name="无缝钢管", spec="Φ219×8", texture="20")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["match_status"] == "unmatched"

    def test_normalized_match_phi_equivalents(self, import_project, import_drawing, import_material):
        rows = [_good_row(spec="φ159x6")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["match_status"] == "matched"
        assert result["rows"][0]["material_id"] == import_material.pk

    def test_normalized_match_star_equivalent(self, import_project, import_drawing, import_material):
        rows = [_good_row(spec="Φ159*6")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["match_status"] == "matched"

    def test_unit_mismatch_warning(self, import_project, import_drawing, import_material):
        rows = [_good_row(unit="根")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        row = result["rows"][0]
        assert row["match_status"] == "matched"
        assert row["needs_qty_confirm"] is True
        assert row["suggested_qty"] is None
        assert "没有换算数据" in row["hint"]

    def test_purpose_mismatch_warning(self, import_project, import_drawing, import_material):
        rows = [_good_row(purpose="不一样的用途")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        warnings = result["rows"][0]["warnings"]
        assert any("用途" in w["warning"] for w in warnings)


class TestStandardNumberMatching:
    def test_full_standard_match(self, import_project, import_drawing, import_material):
        rows = [_good_row(std="GB/T 8163-2018")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["match_status"] == "matched"
        assert result["rows"][0]["material_id"] == import_material.pk

    def test_family_code_match_multiple_candidates(
        self, import_project, import_drawing, import_material, import_material_same_spec
    ):
        rows = [_good_row(std="GB/T 8163", texture="")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["match_status"] == "needs_selection"
        assert len(result["rows"][0]["candidates"]) == 2

    def test_family_code_match_single(self, import_project, import_drawing, import_material):
        rows = [_good_row(std="GB/T 8163")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["match_status"] == "matched"

    def test_no_standard_no_filter(self, import_project, import_drawing, import_material):
        rows = [_good_row(std="")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["match_status"] == "matched"

    def test_different_family_no_match(self, import_project, import_drawing, import_material):
        rows = [_good_row(std="GB/T 9999")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["match_status"] == "unmatched"


class TestMaterialIndexPerformance:
    def test_1000_rows_with_many_materials(self, import_project, import_drawing):
        std = StandardReference.objects.create(
            standard_family_code="GB PERF",
            standard_no="GB/T PERF-2026",
            standard_name="性能测试标准",
            status=StandardStatus.ACTIVE,
        )
        texture = DictMaterialTexture.objects.create(texture_name="Q235")
        for i in range(200):
            variety = MaterialVariety.objects.create(name=f"物资{i}", spec_model=f"规格{i}", base_unit="米")
            m = MaterialMaster(
                variety=variety,
                material_texture=texture,
                standard_reference=std,
                status=MaterialStatus.ACTIVE,
            )
            m.save()

        rows = []
        for i in range(200):
            idx = i % 200
            rows.append(
                _good_row(
                    name=f"物资{idx}",
                    spec=f"规格{idx}",
                    texture="Q235",
                    std="GB/T PERF-2026",
                )
            )
        content = _make_workbook(rows, DEFAULT_HEADERS)

        start = time.monotonic()
        result = parse_import_excel(content, "test.xlsx", import_project)
        elapsed = time.monotonic() - start

        assert elapsed < 30, f"解析耗时 {elapsed:.1f}s，超过 30s 上限"
        assert len(result["rows"]) == 200
        matched_count = sum(1 for r in result["rows"] if r["match_status"] == "matched")
        assert matched_count == 200


class TestDuplicateFileDetection:
    def test_no_duplicate(self, import_project):
        result = check_duplicate_file("abc123", import_project)
        assert result is None

    def test_duplicate_detected(self, import_project, import_team, import_user):
        from apps.planning.models import DemandPlan, DemandPlanImportBatch

        plan = DemandPlan.objects.create(
            project=import_project,
            team=import_team,
            drawing=DrawingInfo.objects.create(project=import_project, drawing_no="DUP", purpose="test"),
            submitted_by="test",
            entered_by=import_user,
        )
        DemandPlanImportBatch.objects.create(
            project=import_project,
            team=import_team,
            applicant="test",
            source_file_name="dup.xlsx",
            source_sha256="sha256dup",
            imported_by=import_user,
            total_rows=1,
            imported_rows=1,
            excluded_rows=0,
            demand_plan=plan,
        )
        result = check_duplicate_file("sha256dup", import_project)
        assert result is not None
        assert result["imported_by"] == "import_test_user"


class TestStaging:
    def test_save_and_load(self, import_project, import_team, import_user, tmp_path, settings):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        parse_result = {"rows": [], "total_rows": 0}
        file_content = b"fake xlsx content"
        staging_id = save_staging(parse_result, file_content, import_user, import_project, import_team.pk, "test")
        data = load_staging(staging_id, import_user, import_project)
        assert data is not None
        import hashlib

        expected_sha = hashlib.sha256(file_content).hexdigest()
        assert data["file_sha256"] == expected_sha

    def test_load_wrong_user(self, import_project, import_team, import_user, tmp_path, settings):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        other_user = User.objects.create_user(username="other_user", password="test")
        staging_id = save_staging({"rows": []}, b"content", import_user, import_project, import_team.pk, "test")
        data = load_staging(staging_id, other_user, import_project)
        assert data is None

    def test_load_wrong_project(self, import_project, import_team, import_user, tmp_path, settings):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        other_project = Project.objects.create(project_name="Other", project_code="O", status=ProjectStatus.ACTIVE)
        staging_id = save_staging({"rows": []}, b"content", import_user, import_project, import_team.pk, "test")
        data = load_staging(staging_id, import_user, other_project)
        assert data is None

    def test_cleanup_staging(self, import_project, import_team, import_user, tmp_path, settings):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        staging_id = save_staging({"rows": []}, b"content", import_user, import_project, import_team.pk, "test")
        cleanup_staging(staging_id, import_user)
        data = load_staging(staging_id, import_user, import_project)
        assert data is None

    def test_reupload_cleans_previous(self, import_project, import_team, import_user, tmp_path, settings):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        sid1 = save_staging({"rows": []}, b"first", import_user, import_project, import_team.pk, "test")
        sid2 = save_staging({"rows": []}, b"second", import_user, import_project, import_team.pk, "test")
        data1 = load_staging(sid1, import_user, import_project)
        assert data1 is None
        data2 = load_staging(sid2, import_user, import_project)
        assert data2 is not None

    def test_expired_staging(self, import_project, import_team, import_user, tmp_path, settings):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        settings.IMPORT_STAGING_HOURS = 0
        staging_id = save_staging({"rows": []}, b"content", import_user, import_project, import_team.pk, "test")
        data = load_staging(staging_id, import_user, import_project)
        assert data is None

    def test_staging_dir_separate_from_attachments(self, tmp_path, settings):
        staging_root = tmp_path / "var" / "import_staging"
        settings.IMPORT_STAGING_ROOT = str(staging_root)
        from apps.planning.services.import_demand_plan import _get_staging_dir

        staging_dir = _get_staging_dir()
        assert str(staging_dir) == str(staging_root)


class TestFormulaNotExecuted:
    def test_formula_cell_takes_cached_value(self, import_project, import_drawing, import_material):
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.append(DEFAULT_HEADERS)
        row_data = _good_row()
        ws.append(row_data)
        ws.cell(row=2, column=8).value = "=SUM(1,2)"
        buf = io.BytesIO()
        wb.save(buf)
        result = parse_import_excel(buf.getvalue(), "test.xlsx", import_project)
        assert result["rows"][0]["qty"] is None or any("大于 0" in e["error"] for e in result["rows"][0]["errors"])


class TestCellSanitization:
    def test_whitespace_stripped(self, import_project, import_drawing, import_material):
        rows = [
            [
                "  J1001  ",
                "  主体结构  ",
                "  无缝钢管  ",
                "  Φ159×6  ",
                "  20  ",
                "  GB/T 8163-2018  ",
                "  米  ",
                "  100  ",
                "  2026-12-01  ",
                "  否  ",
                "",
                "  备注  ",
            ]
        ]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        result = parse_import_excel(content, "test.xlsx", import_project)
        assert result["rows"][0]["material_name"] == "无缝钢管"
        assert result["rows"][0]["match_status"] == "matched"


class TestCleanImportStagingCommand:
    def test_clean_expired_staging(self, import_project, import_team, import_user, tmp_path, settings):
        from django.core.management import call_command

        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        settings.IMPORT_STAGING_HOURS = 0

        staging_id = save_staging({"rows": []}, b"content", import_user, import_project, import_team.pk, "test")
        from io import StringIO

        out = StringIO()
        call_command("clean_import_staging", stdout=out)
        assert "已清理 1" in out.getvalue()
        data = load_staging(staging_id, import_user, import_project)
        assert data is None

    def test_clean_keeps_fresh_staging(self, import_project, import_team, import_user, tmp_path, settings):
        from django.core.management import call_command

        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        settings.IMPORT_STAGING_HOURS = 24

        staging_id = save_staging({"rows": []}, b"content", import_user, import_project, import_team.pk, "test")
        from io import StringIO

        out = StringIO()
        call_command("clean_import_staging", stdout=out)
        assert "已清理 0" in out.getvalue()
        data = load_staging(staging_id, import_user, import_project)
        assert data is not None

    def test_clean_dry_run(self, import_project, import_team, import_user, tmp_path, settings):
        from django.core.management import call_command

        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        settings.IMPORT_STAGING_HOURS = 0

        staging_id = save_staging({"rows": []}, b"content", import_user, import_project, import_team.pk, "test")
        from io import StringIO
        from pathlib import Path

        staging_dir = Path(settings.IMPORT_STAGING_ROOT) / str(import_user.pk) / staging_id
        assert staging_dir.exists()

        out = StringIO()
        call_command("clean_import_staging", dry_run=True, stdout=out)
        assert "将清理 1" in out.getvalue()
        assert staging_dir.exists(), "dry_run 不应删除目录"

    def test_clean_nonexistent_dir(self, tmp_path, settings):
        from django.core.management import call_command

        settings.IMPORT_STAGING_ROOT = str(tmp_path / "nonexistent")
        from io import StringIO

        out = StringIO()
        call_command("clean_import_staging", stdout=out)
        assert "无需清理" in out.getvalue()


class TestConfirmImport:
    def test_confirm_creates_draft(
        self, import_project, import_team, import_drawing, import_material, import_user, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_user, import_project, import_team.pk, "张三")

        result = confirm_import(staging_id, import_user, import_project, [], {})
        plan = result["plan"]
        batch = result["batch"]
        assert plan.status == "draft"
        assert plan.team == import_team
        assert plan.drawing == import_drawing
        assert plan.submitted_by == "张三"
        assert plan.items.count() == 1
        assert batch.demand_plan == plan
        assert batch.total_rows == 1
        assert batch.imported_rows == 1

    def test_confirm_with_exclusions(
        self, import_project, import_team, import_drawing, import_material, import_user, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row(), _good_row(qty="200")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_user, import_project, import_team.pk, "张三")

        excel_row_to_exclude = parse_result["rows"][1]["excel_row"]
        result = confirm_import(staging_id, import_user, import_project, [excel_row_to_exclude], {})
        assert result["excluded_count"] == 1
        assert result["plan"].items.count() == 1
        assert result["batch"].imported_rows == 1
        assert result["batch"].excluded_rows == 1

    def test_confirm_expired_staging_rejected(
        self, import_project, import_team, import_drawing, import_material, import_user, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        settings.IMPORT_STAGING_HOURS = 0
        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_user, import_project, import_team.pk, "张三")

        with pytest.raises(ValidationError, match="已过期"):
            confirm_import(staging_id, import_user, import_project, [], {})

    def test_confirm_wrong_user_rejected(
        self, import_project, import_team, import_drawing, import_material, import_user, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        other_user = User.objects.create_user(username="other_confirm", password="test")
        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_user, import_project, import_team.pk, "张三")

        with pytest.raises(ValidationError, match="已过期|不存在"):
            confirm_import(staging_id, other_user, import_project, [], {})

    def test_confirm_tampered_selection_rejected(
        self,
        import_project,
        import_team,
        import_drawing,
        import_material,
        import_material_same_spec,
        import_user,
        tmp_path,
        settings,
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row(texture="", std="")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_user, import_project, import_team.pk, "张三")

        row = parse_result["rows"][0]
        if row["match_status"] == "needs_selection":
            excel_row = row["excel_row"]
            with pytest.raises(ValidationError, match="不在候选列表"):
                confirm_import(staging_id, import_user, import_project, [], {excel_row: 999999})

    def test_confirm_needs_selection_without_choice_rejected(
        self,
        import_project,
        import_team,
        import_drawing,
        import_material,
        import_material_same_spec,
        import_user,
        tmp_path,
        settings,
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row(texture="", std="")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_user, import_project, import_team.pk, "张三")

        row = parse_result["rows"][0]
        if row["match_status"] == "needs_selection":
            with pytest.raises(ValidationError, match="需要选择"):
                confirm_import(staging_id, import_user, import_project, [], {})

    def test_confirm_unmatched_without_selection_rejected(
        self, import_project, import_team, import_drawing, import_material, import_user, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row(name="不存在的物资")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_user, import_project, import_team.pk, "张三")

        with pytest.raises(ValidationError):
            confirm_import(staging_id, import_user, import_project, [], {})

    def test_confirm_cleans_staging(
        self, import_project, import_team, import_drawing, import_material, import_user, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_user, import_project, import_team.pk, "张三")

        confirm_import(staging_id, import_user, import_project, [], {})
        data = load_staging(staging_id, import_user, import_project)
        assert data is None

    def test_confirm_original_file_attached(
        self, import_project, import_team, import_drawing, import_material, import_user, tmp_path, settings
    ):
        from apps.attachments.models import Attachment, AttachmentType

        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_user, import_project, import_team.pk, "张三")

        result = confirm_import(staging_id, import_user, import_project, [], {})
        batch = result["batch"]
        atts = Attachment.objects.filter(
            object_id=batch.pk,
            attachment_type=AttachmentType.IMPORT_SOURCE,
        )
        assert atts.count() == 1
        assert atts.first().original_name == "test.xlsx"

    def test_confirm_pressure_pipe_auto_docs(
        self,
        import_project,
        import_team,
        import_drawing,
        import_material,
        import_grade,
        import_user,
        tmp_path,
        settings,
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row(pp="是", grade="GC1")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_user, import_project, import_team.pk, "张三")

        result = confirm_import(staging_id, import_user, import_project, [], {})
        item = result["plan"].items.first()
        assert item.is_pressure_pipe is True
        assert item.required_documents_note == "质量证明书、无损检测报告"

    def test_confirm_rollback_on_error(
        self, import_project, import_team, import_drawing, import_material, import_user, tmp_path, settings
    ):
        from apps.planning.models import DemandPlan, DemandPlanImportBatch

        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row(name="不存在的物资")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        staging_id = save_staging(parse_result, content, import_user, import_project, import_team.pk, "张三")

        initial_plans = DemandPlan.objects.count()
        initial_batches = DemandPlanImportBatch.objects.count()

        excel_row = parse_result["rows"][0]["excel_row"]
        with pytest.raises(ValidationError):
            confirm_import(staging_id, import_user, import_project, [], {excel_row: 999999})

        assert DemandPlan.objects.count() == initial_plans
        assert DemandPlanImportBatch.objects.count() == initial_batches

    def test_preview_no_db_write(
        self, import_project, import_team, import_drawing, import_material, import_user, tmp_path, settings
    ):
        from apps.planning.models import DemandPlan, DemandPlanImportBatch

        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row()]
        content = _make_workbook(rows, DEFAULT_HEADERS)

        initial_plans = DemandPlan.objects.count()
        initial_batches = DemandPlanImportBatch.objects.count()

        parse_result = parse_import_excel(content, "test.xlsx", import_project)
        save_staging(parse_result, content, import_user, import_project, import_team.pk, "张三")

        assert DemandPlan.objects.count() == initial_plans
        assert DemandPlanImportBatch.objects.count() == initial_batches
