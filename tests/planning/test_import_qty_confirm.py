"""T4-4b2: 数量确认红灯测试。

验证 needs_qty_confirm 行在未提供确认数量时被服务端拒绝，且不创建任何草稿。
"""

from __future__ import annotations

import io
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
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
from apps.planning.models import DemandPlan, DemandPlanImportBatch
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
def qc_project(db):
    return Project.objects.create(project_name="数量确认测试", project_code="QC", status=ProjectStatus.ACTIVE)


@pytest.fixture
def qc_team(qc_project):
    return Team.objects.create(project=qc_project, team_name="安装一班")


@pytest.fixture
def qc_drawing(qc_project):
    return DrawingInfo.objects.create(project=qc_project, drawing_no="J1001", purpose="主体结构")


@pytest.fixture
def qc_std(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
        status=StandardStatus.ACTIVE,
    )


@pytest.fixture
def qc_material_ton(qc_std):
    """登记单位为"kg"的无缝钢管，带米→吨换算记录。"""
    from apps.core.models import DictMaterialTexture, MaterialVariety

    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    m = MaterialMaster(variety=variety, material_texture=texture, standard_reference=qc_std)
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
def qc_user(db):
    user = User.objects.create_user(username="qc_tester", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.mark.django_db
class TestQtyConfirmServiceReject:
    """a. 服务层：needs_qty_confirm 行不带确认数量 → 拒绝，无草稿。"""

    def test_confirm_without_qty_rejected(
        self, qc_project, qc_team, qc_drawing, qc_material_ton, qc_user, tmp_path, settings
    ):
        """Excel 单位"米"，登记单位"kg"→ needs_qty_confirm=True。
        不传 qty_confirmed → 服务端 ValidationError，含行号和中文原因。
        """
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row(unit="米", qty="100")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", qc_project)

        row_data = parse_result["rows"][0]
        assert row_data["needs_qty_confirm"] is True, "预检：该行应标记为需确认数量"

        staging_id = save_staging(parse_result, content, qc_user, qc_project, qc_team.pk, "张三")

        initial_plans = DemandPlan.objects.count()
        initial_batches = DemandPlanImportBatch.objects.count()

        with pytest.raises(ValidationError, match="第.*行.*数量"):
            confirm_import(staging_id, qc_user, qc_project, [], {})

        assert DemandPlan.objects.count() == initial_plans, "不应创建草稿"
        assert DemandPlanImportBatch.objects.count() == initial_batches, "不应创建批次"

    def test_confirm_with_empty_qty_rejected(
        self, qc_project, qc_team, qc_drawing, qc_material_ton, qc_user, tmp_path, settings
    ):
        """qty_confirmed 传空字符串 → 同样被拒绝。"""
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row(unit="米", qty="100")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", qc_project)
        staging_id = save_staging(parse_result, content, qc_user, qc_project, qc_team.pk, "张三")

        excel_row = parse_result["rows"][0]["excel_row"]
        with pytest.raises(ValidationError, match="第.*行.*数量"):
            confirm_import(staging_id, qc_user, qc_project, [], {}, {excel_row: ""})

    def test_confirm_with_zero_qty_rejected(
        self, qc_project, qc_team, qc_drawing, qc_material_ton, qc_user, tmp_path, settings
    ):
        """qty_confirmed 传 0 → 拒绝。"""
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row(unit="米", qty="100")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", qc_project)
        staging_id = save_staging(parse_result, content, qc_user, qc_project, qc_team.pk, "张三")

        excel_row = parse_result["rows"][0]["excel_row"]
        with pytest.raises(ValidationError, match="第.*行.*大于 0"):
            confirm_import(staging_id, qc_user, qc_project, [], {}, {excel_row: "0"})

    def test_confirm_with_valid_qty_succeeds(
        self, qc_project, qc_team, qc_drawing, qc_material_ton, qc_user, tmp_path, settings
    ):
        """qty_confirmed 传有效数量 → 成功，明细单位=登记单位，数量=确认值。"""
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [_good_row(unit="米", qty="100")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", qc_project)
        staging_id = save_staging(parse_result, content, qc_user, qc_project, qc_team.pk, "张三")

        excel_row = parse_result["rows"][0]["excel_row"]
        result = confirm_import(staging_id, qc_user, qc_project, [], {}, {excel_row: "2.264"})

        plan = result["plan"]
        item = plan.items.first()
        assert item.unit == "kg", f"单位应为登记单位'吨'，实际为'{item.unit}'"
        assert item.qty == Decimal("2.264"), f"数量应为用户确认的 2.264，实际为 {item.qty}"

    def test_confirm_mixed_rows_only_qty_confirm_needs_input(
        self, qc_project, qc_team, qc_drawing, qc_material_ton, qc_user, tmp_path, settings
    ):
        """两行：第一行单位一致（吨→吨），第二行单位不一致（米→吨）。
        只为第二行提供 qty_confirmed，第一行自动采用 Excel 数量。
        """
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        rows = [
            _good_row(unit="kg", qty="5"),
            _good_row(unit="米", qty="100"),
        ]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", qc_project)
        staging_id = save_staging(parse_result, content, qc_user, qc_project, qc_team.pk, "张三")

        row2_excel = parse_result["rows"][1]["excel_row"]
        result = confirm_import(staging_id, qc_user, qc_project, [], {}, {row2_excel: "2.264"})

        items = list(result["plan"].items.order_by("line_no"))
        assert len(items) == 2
        assert items[0].unit == "kg"
        assert items[0].qty == Decimal("5")
        assert items[1].unit == "kg"
        assert items[1].qty == Decimal("2.264")


@pytest.mark.django_db
class TestQtyConfirmViewReject:
    """视图层：AJAX 确认不带数量 → 400。"""

    def test_ajax_confirm_without_qty_returns_400(
        self, qc_project, qc_team, qc_drawing, qc_material_ton, qc_user, tmp_path, settings
    ):
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
        client = Client()
        client.force_login(qc_user)
        session = client.session
        session["current_project_id"] = qc_project.pk
        session.save()

        rows = [_good_row(unit="米", qty="100")]
        content = _make_workbook(rows, DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "test.xlsx", qc_project)
        staging_id = save_staging(parse_result, content, qc_user, qc_project, qc_team.pk, "张三")

        resp = client.post(
            f"/planning/import/confirm/{staging_id}/",
            {},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
            HTTP_ACCEPT="application/json",
        )
        assert resp.status_code == 400
        data = resp.json()
        assert data["ok"] is False
        assert "数量" in data["error"]
