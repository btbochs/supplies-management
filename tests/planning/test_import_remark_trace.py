"""T4-4e: 表格原值写入备注留痕测试。

规则：
- 表格单位与物资登记单位不同（规范化后比较，等价写法不算不同）时，
  确认导入时把"表格原值：100 米"追加到该明细的 brand_or_special_requirement；
- 有原备注时追加在后面，用"；"隔开；
- 单位一致或没填的行不写；
- 同一行不会重复追加；
- e2e: 导入后打开草稿，备注列里能看到这句话。
"""

from __future__ import annotations

import io
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User

from apps.core.models import (
    DictMaterialTexture,
    DrawingInfo,
    MaterialMaster,
    MaterialStatus,
    MaterialUnitConversion,
    MaterialVariety,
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
        "unit": "米",
        "qty": "100",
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
def project(db):
    return Project.objects.create(project_name="备注留痕测试", project_code="RM", status=ProjectStatus.ACTIVE)


@pytest.fixture
def team(project):
    return Team.objects.create(project=project, team_name="安装一班")


@pytest.fixture
def drawing(project):
    return DrawingInfo.objects.create(project=project, drawing_no="J1001", purpose="主体结构")


@pytest.fixture
def std(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
        status=StandardStatus.ACTIVE,
    )


@pytest.fixture
def material_ton(std):
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    m = MaterialMaster(
        variety=variety,
        material_texture=texture,
        standard_reference=std,
        status=MaterialStatus.ACTIVE,
    )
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
def user(db):
    u = User.objects.create_user(username="rm_tester", password="test123", is_staff=True)
    u.groups.add(Group.objects.get(name="计划员"))
    return u


def _do_import(project, team, material, user, rows, tmp_path, settings, qty_confirmed=None):
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    content = _make_workbook(rows, DEFAULT_HEADERS)
    parse_result = parse_import_excel(content, "test.xlsx", project)
    staging_id = save_staging(parse_result, content, user, project, team.pk, "张三")

    excel_rows = parse_result["rows"]
    qc = qty_confirmed or {}
    if not qc:
        for r in excel_rows:
            if r.get("needs_qty_confirm"):
                qc[r["excel_row"]] = "2.264"

    return confirm_import(staging_id, user, project, [], {}, qc)


@pytest.mark.django_db
class TestRemarkTraceService:
    """服务层：单位不一致时追加"表格原值"到 brand_or_special_requirement。"""

    def test_unit_mismatch_appends_original_value(self, project, team, drawing, material_ton, user, tmp_path, settings):
        """表格写"米"、登记"kg" → 确认后备注包含"表格原值：100 米"。"""
        result = _do_import(
            project,
            team,
            material_ton,
            user,
            [_good_row(unit="米", qty="100")],
            tmp_path,
            settings,
        )
        item = result["plan"].items.first()
        assert "表格原值：100 米" in item.brand_or_special_requirement, (
            f"备注应包含'表格原值：100 米'，实际为'{item.brand_or_special_requirement}'"
        )

    def test_unit_mismatch_appends_after_existing_remark(
        self, project, team, drawing, material_ton, user, tmp_path, settings
    ):
        """表格有原备注"宝钢" + 单位不一致 → "宝钢；表格原值：100 米"。"""
        result = _do_import(
            project,
            team,
            material_ton,
            user,
            [_good_row(unit="米", qty="100", remark="宝钢")],
            tmp_path,
            settings,
        )
        item = result["plan"].items.first()
        expected = "宝钢；表格原值：100 米"
        assert expected in item.brand_or_special_requirement, (
            f"备注应包含'{expected}'，实际为'{item.brand_or_special_requirement}'"
        )

    def test_unit_consistent_no_trace(self, project, team, drawing, material_ton, user, tmp_path, settings):
        """单位一致（吨→吨）→ 备注不包含"表格原值"。"""
        result = _do_import(
            project,
            team,
            material_ton,
            user,
            [_good_row(unit="kg", qty="5")],
            tmp_path,
            settings,
        )
        item = result["plan"].items.first()
        assert "表格原值" not in item.brand_or_special_requirement, (
            f"单位一致时不应追加表格原值，实际为'{item.brand_or_special_requirement}'"
        )

    def test_unit_empty_no_trace(self, project, team, drawing, material_ton, user, tmp_path, settings):
        """单位没填 → 备注不包含"表格原值"。"""
        result = _do_import(
            project,
            team,
            material_ton,
            user,
            [_good_row(unit="", qty="5")],
            tmp_path,
            settings,
        )
        item = result["plan"].items.first()
        assert "表格原值" not in item.brand_or_special_requirement, (
            f"单位没填时不应追加表格原值，实际为'{item.brand_or_special_requirement}'"
        )

    def test_unit_equivalent_no_trace(self, project, team, drawing, material_ton, user, tmp_path, settings):
        """等价写法"m"与"kg"不等价 → 应追加。
        但"m"与"米"等价，如果登记单位是"米"则不追加。
        这里物资登记单位是"kg"，"m"不等于"kg" → 追加。
        """
        result = _do_import(
            project,
            team,
            material_ton,
            user,
            [_good_row(unit="m", qty="100")],
            tmp_path,
            settings,
        )
        item = result["plan"].items.first()
        assert "表格原值：100 m" in item.brand_or_special_requirement, (
            f"单位'm'与'吨'不同，应追加表格原值，实际为'{item.brand_or_special_requirement}'"
        )

    def test_unit_equivalent_meter_no_trace(self, std, project, team, drawing, user, tmp_path, settings):
        """等价写法：表格写"m"、登记"米" → 规范化后相同，不追加。"""
        variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
        texture = DictMaterialTexture.objects.create(texture_name="20")
        m = MaterialMaster(
            variety=variety,
            material_texture=texture,
            standard_reference=std,
            status=MaterialStatus.ACTIVE,
        )
        m.save()
        result = _do_import(
            project,
            team,
            m,
            user,
            [_good_row(unit="m", qty="100")],
            tmp_path,
            settings,
        )
        item = result["plan"].items.first()
        assert "表格原值" not in item.brand_or_special_requirement, (
            f"等价写法'm'与'米'不应追加表格原值，实际为'{item.brand_or_special_requirement}'"
        )

    def test_no_duplicate_append(self, project, team, drawing, material_ton, user, tmp_path, settings):
        """同一行不会重复追加：已包含"表格原值："时不再追加。"""
        result = _do_import(
            project,
            team,
            material_ton,
            user,
            [_good_row(unit="米", qty="100", remark="表格原值：100 米")],
            tmp_path,
            settings,
        )
        item = result["plan"].items.first()
        count = item.brand_or_special_requirement.count("表格原值")
        assert count == 1, (
            f"不应重复追加，'表格原值'应出现1次，实际出现{count}次：'{item.brand_or_special_requirement}'"
        )

    def test_remark_not_in_remark_field(self, project, team, drawing, material_ton, user, tmp_path, settings):
        """Excel 的"备注"内容应写入 brand_or_special_requirement，不是 remark 字段。"""
        result = _do_import(
            project,
            team,
            material_ton,
            user,
            [_good_row(unit="kg", qty="5", remark="宝钢")],
            tmp_path,
            settings,
        )
        item = result["plan"].items.first()
        assert "宝钢" in item.brand_or_special_requirement, (
            f"Excel备注'宝钢'应写入brand_or_special_requirement，实际为'{item.brand_or_special_requirement}'"
        )
        assert "宝钢" not in item.remark, f"Excel备注不应写入remark字段，实际remark为'{item.remark}'"
