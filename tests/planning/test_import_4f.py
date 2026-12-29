"""T4-4f: 预览页三处修正测试。

1. 序号从 1 开始连续编号，下面小字显示 Excel 行号。
2. import-unit-hint 接口返回 remark_trace；需选择/未匹配行选物资后显示。
3. 系统警告/错误文字永远不写入需求计划的任何字段。
"""

from __future__ import annotations

import io
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
from django.test import Client

from apps.core.models import (
    DrawingInfo,
    MaterialMaster,
    MaterialUnitConversion,
    Project,
    ProjectStatus,
    StandardReference,
    StandardStatus,
    Team,
)
from apps.planning.services.import_demand_plan import (
    confirm_import,
    parse_import_excel,
    save_staging,
)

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


def _make_workbook(rows, headers=None):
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


def _good_row(**overrides):
    defaults = {
        "drawing": "J1001",
        "purpose": "主体结构",
        "name": "无缝钢管",
        "spec": "Φ159×6",
        "texture": "20",
        "std": "GB/T 8163-2018",
        "unit": "kg",
        "qty": "5",
        "need_date": "2026-12-01",
        "pp": "否",
        "grade": "",
        "remark": "",
    }
    defaults.update(overrides)
    d = defaults
    return [
        d["drawing"],
        d["purpose"],
        d["name"],
        d["spec"],
        d["texture"],
        d["std"],
        d["unit"],
        d["qty"],
        d["need_date"],
        d["pp"],
        d["grade"],
        d["remark"],
    ]


@pytest.fixture
def f4f_project(db):
    return Project.objects.create(project_name="4f测试", project_code="F4F", status=ProjectStatus.ACTIVE)


@pytest.fixture
def f4f_team(f4f_project):
    return Team.objects.create(project=f4f_project, team_name="安装一班")


@pytest.fixture
def f4f_drawing(f4f_project):
    return DrawingInfo.objects.create(project=f4f_project, drawing_no="J1001", purpose="主体结构")


@pytest.fixture
def f4f_std(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
        status=StandardStatus.ACTIVE,
    )


@pytest.fixture
def f4f_material(f4f_std):
    from apps.core.models import DictMaterialTexture, MaterialVariety

    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    m = MaterialMaster(variety=variety, material_texture=texture, standard_reference=f4f_std)
    m.save()
    MaterialUnitConversion.objects.create(
        variety=variety,
        site_unit="米",
        base_unit="kg",
        theoretical_weight_per_site_unit=Decimal("22.64"),
        is_active=True,
    )
    return m


@pytest.fixture
def f4f_user(db):
    u = User.objects.create_user(username="f4f_planner", password="test123", is_staff=True)
    u.groups.add(Group.objects.get(name="计划员"))
    return u


# ============================================================
# 4f-1: 序号（line_no）从 1 开始连续编号
# ============================================================


@pytest.mark.django_db
class TestRowNumbering:
    """预览页每行有 line_no（序号，从 1 开始）和 excel_row。"""

    def test_line_no_starts_from_1(self, f4f_project, f4f_team, f4f_drawing, f4f_material, f4f_user):
        """3 行数据：line_no 应为 1, 2, 3；excel_row 应为 2, 3, 4。"""
        content = _make_workbook(
            [_good_row(qty="5"), _good_row(qty="10"), _good_row(qty="15")],
            DEFAULT_HEADERS,
        )
        result = parse_import_excel(content, "test.xlsx", f4f_project)
        rows = result["rows"]
        assert len(rows) == 3
        for i, row in enumerate(rows, 1):
            assert row["line_no"] == i, f"第 {i} 行 line_no 应为 {i}，实际 {row['line_no']}"
            assert row["excel_row"] == i + 1, f"第 {i} 行 excel_row 应为 {i + 1}，实际 {row['excel_row']}"

    def test_empty_rows_skipped_in_line_no(self, f4f_project, f4f_team, f4f_drawing, f4f_material, f4f_user):
        """空行不占序号：中间有空行时 line_no 仍连续。"""
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.title = "需求计划"
        ws.append(DEFAULT_HEADERS)
        ws.append(_good_row(qty="5"))
        ws.append([""] * 12)
        ws.append(_good_row(qty="10"))
        buf = io.BytesIO()
        wb.save(buf)
        content = buf.getvalue()

        result = parse_import_excel(content, "test.xlsx", f4f_project)
        rows = result["rows"]
        assert len(rows) == 2
        assert rows[0]["line_no"] == 1
        assert rows[0]["excel_row"] == 2
        assert rows[1]["line_no"] == 2
        assert rows[1]["excel_row"] == 4


# ============================================================
# 4f-2: import-unit-hint 返回 remark_trace
# ============================================================


@pytest.mark.django_db
class TestUnitHintRemarkTrace:
    """import_unit_hint 接口返回 remark_trace。"""

    def test_unit_hint_returns_remark_trace_when_mismatch(self, f4f_user, f4f_material):
        """表格单位'米'与登记单位'吨'不同 → remark_trace 非空。"""
        client = Client()
        client.force_login(f4f_user)
        resp = client.get(f"/planning/api/import-unit-hint/?material_id={f4f_material.pk}&excel_unit=米&excel_qty=100")
        assert resp.status_code == 200
        data = resp.json()
        assert "remark_trace" in data, f"接口应返回 remark_trace，实际 keys: {list(data.keys())}"
        assert data["remark_trace"] != "", f"单位不同时 remark_trace 不应为空，实际: '{data['remark_trace']}'"
        assert "表格原值" in data["remark_trace"], f"remark_trace 应包含'表格原值'，实际: '{data['remark_trace']}'"

    def test_unit_hint_no_remark_trace_when_consistent(self, f4f_user, f4f_material):
        """表格单位'吨'与登记单位'吨'一致 → remark_trace 为空。"""
        client = Client()
        client.force_login(f4f_user)
        resp = client.get(f"/planning/api/import-unit-hint/?material_id={f4f_material.pk}&excel_unit=千克&excel_qty=5")
        assert resp.status_code == 200
        data = resp.json()
        assert "remark_trace" in data
        assert data["remark_trace"] == "", f"单位一致时 remark_trace 应为空，实际: '{data['remark_trace']}'"

    def test_unit_hint_no_remark_trace_when_empty(self, f4f_user, f4f_material):
        """表格单位没填 → remark_trace 为空。"""
        client = Client()
        client.force_login(f4f_user)
        resp = client.get(f"/planning/api/import-unit-hint/?material_id={f4f_material.pk}&excel_unit=&excel_qty=5")
        assert resp.status_code == 200
        data = resp.json()
        assert data.get("remark_trace", "") == ""


# ============================================================
# 4f-3: 系统警告不写入需求计划字段
# ============================================================


WARNING_WORDS = [
    "写法不同",
    "用途不一致",
    "单位不一致",
    "等价写法",
    "不一致",
    "警告",
    "小写",
]


@pytest.mark.django_db
class TestWarningsNotInPlanFields:
    """系统的出错提示、警告提示只在预览页显示，永远不写进需求计划的任何字段。"""

    def _do_import(self, project, team, user, rows, tmp_path, settings, selections=None, qty_confirmed=None):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", project)
        staging_id = save_staging(parse_result, content, user, project, team.pk, "张三")
        return confirm_import(
            staging_id,
            user,
            project,
            [],
            selections or {},
            qty_confirmed or {},
        )

    def test_no_warning_text_in_brand_when_empty_remark(
        self, f4f_project, f4f_team, f4f_drawing, f4f_material, f4f_user, tmp_path, settings
    ):
        """单位不一致（表格米 vs 登记吨），Excel 备注为空 →
        导入后 brand_or_special_requirement 只有'表格原值：...'，不含任何警告文字。
        """
        result = self._do_import(
            f4f_project,
            f4f_team,
            f4f_user,
            [_good_row(unit="米", qty="100", remark="")],
            tmp_path,
            settings,
            qty_confirmed={2: "2.264"},
        )
        item = result["plan"].items.first()
        brand = item.brand_or_special_requirement or ""
        remark = item.remark or ""
        for w in WARNING_WORDS:
            assert w not in brand, f"brand 不应包含警告文字'{w}'，实际: '{brand}'"
            assert w not in remark, f"remark 不应包含警告文字'{w}'，实际: '{remark}'"
        assert "表格原值：100 米" in brand, f"brand 应包含'表格原值：100 米'，实际: '{brand}'"

    def test_existing_remark_plus_trace_no_warning(
        self, f4f_project, f4f_team, f4f_drawing, f4f_material, f4f_user, tmp_path, settings
    ):
        """Excel 备注有值'宝钢' + 单位不一致 →
        导入后 brand = '宝钢；表格原值：100 米'，不含警告文字。
        """
        result = self._do_import(
            f4f_project,
            f4f_team,
            f4f_user,
            [_good_row(unit="米", qty="100", remark="宝钢")],
            tmp_path,
            settings,
            qty_confirmed={2: "2.264"},
        )
        item = result["plan"].items.first()
        brand = item.brand_or_special_requirement or ""
        expected = "宝钢；表格原值：100 米"
        assert expected in brand, f"brand 应包含'{expected}'，实际: '{brand}'"
        for w in WARNING_WORDS:
            assert w not in brand, f"brand 不应包含警告文字'{w}'，实际: '{brand}'"

    def test_no_warning_text_when_unit_consistent(
        self, f4f_project, f4f_team, f4f_drawing, f4f_material, f4f_user, tmp_path, settings
    ):
        """单位一致（吨→吨），Excel 备注为空 → brand 为空，不含任何警告文字。"""
        result = self._do_import(
            f4f_project,
            f4f_team,
            f4f_user,
            [_good_row(unit="kg", qty="5", remark="")],
            tmp_path,
            settings,
        )
        item = result["plan"].items.first()
        brand = item.brand_or_special_requirement or ""
        remark = item.remark or ""
        for w in WARNING_WORDS:
            assert w not in brand, f"brand 不应包含警告文字'{w}'，实际: '{brand}'"
            assert w not in remark, f"remark 不应包含警告文字'{w}'，实际: '{remark}'"
        assert "表格原值" not in brand, f"单位一致时不应有'表格原值'，实际: '{brand}'"

    def test_purpose_mismatch_warning_not_in_plan(
        self, f4f_project, f4f_team, f4f_material, f4f_user, tmp_path, settings
    ):
        """用途不一致的警告只出现在预览页，不写入计划字段。"""
        DrawingInfo.objects.create(project=f4f_project, drawing_no="J1001", purpose="主体结构")
        result = self._do_import(
            f4f_project,
            f4f_team,
            f4f_user,
            [_good_row(purpose="装饰装修", unit="kg", qty="5", remark="")],
            tmp_path,
            settings,
        )
        item = result["plan"].items.first()
        brand = item.brand_or_special_requirement or ""
        remark = item.remark or ""
        for w in ["用途", "不一致", "装饰装修", "警告"]:
            assert w not in brand, f"brand 不应包含'{w}'，实际: '{brand}'"
            assert w not in remark, f"remark 不应包含'{w}'，实际: '{remark}'"
