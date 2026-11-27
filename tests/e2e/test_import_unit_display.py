"""T4-4b1: 预览页显示登记单位和折算提示（e2e 测试）。"""

from __future__ import annotations

import io
import re
from decimal import Decimal

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import login_as_planner

pytestmark = pytest.mark.e2e


def _make_workbook(rows, headers=None):
    from openpyxl import Workbook

    if headers is None:
        headers = [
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
    wb = Workbook()
    ws = wb.active
    ws.title = "需求计划"
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


def _row(**overrides):
    d = {
        "drawing": "D-E2E-001",
        "purpose": "主厂房管道",
        "name": "无缝钢管",
        "spec": "Φ159×6",
        "texture": "20",
        "std": "GB/T 8163-2018",
        "unit": "米",
        "qty": "100",
        "need_date": "2027-06-01",
        "pp": "否",
        "grade": "",
        "remark": "",
    }
    d.update(overrides)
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


def _save_excel(content, tmp_path, name="import.xlsx"):
    p = tmp_path / name
    p.write_bytes(content)
    return str(p)


def _upload(page, live_server, file_path):
    page.goto(f"{live_server.url}/planning/import/")
    page.wait_for_selector('select[name="team_id"]', timeout=10000)
    page.select_option('select[name="team_id"]', label="安装一班")
    page.fill('input[name="applicant"]', "测试申报人")
    page.set_input_files('input[type="file"]', file_path)
    page.click('button[type="submit"]')


@pytest.fixture
def material_with_conversion(e2e_standard):
    from apps.core.models import MaterialMaster, MaterialUnitConversion

    mat = MaterialMaster(
        name="无缝钢管",
        spec_model="Φ159×6",
        material_texture="20",
        standard_reference=e2e_standard,
        base_unit="吨",
        has_theoretical_weight=True,
        status="active",
    )
    mat.save()
    MaterialUnitConversion.objects.create(
        material=mat,
        site_unit="米",
        base_unit="吨",
        theoretical_weight_per_site_unit=Decimal("22.64"),
        is_active=True,
    )
    return mat


@pytest.fixture
def material_no_conversion(e2e_standard):
    from apps.core.models import MaterialMaster

    mat = MaterialMaster(
        name="钢板",
        spec_model="10×2000",
        material_texture="Q235B",
        standard_reference=e2e_standard,
        base_unit="吨",
        has_theoretical_weight=False,
        status="active",
    )
    mat.save()
    return mat


def test_unit_display_and_conversion_hint(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    material_with_conversion,
    tmp_path,
    settings,
):
    """a. 已匹配、表格单位写"米"的钢管行：单位列显示"吨"，有折算提示；状态徽章不为空。"""
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    login_as_planner(page, live_server)

    rows = [_row(unit="米", qty="100")]
    content = _make_workbook(rows)
    file_path = _save_excel(content, tmp_path)

    _upload(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    row_tr = page.locator("#row-2")
    unit_cell = row_tr.locator(".unit-cell")

    expect(unit_cell).to_contain_text("吨", timeout=5000)
    expect(unit_cell).to_contain_text(re.compile(r"折算|按理论重量"), timeout=5000)
    expect(unit_cell).to_contain_text(re.compile(r"2\.264"), timeout=5000)

    status_badge = page.locator("#status-2")
    badge_text = status_badge.inner_text().strip()
    assert badge_text != "", "status badge is empty! row match_status was not handled by JS"
    assert "已处理" in badge_text or "需确认" in badge_text or "已匹配" in badge_text, (
        f"unexpected badge text: '{badge_text}'"
    )

    cnt_matched = page.locator("#cnt-matched").inner_text()
    assert int(cnt_matched) >= 1, f"summary matched count should be >=1, got {cnt_matched}"


def test_unit_mismatch_no_conversion_hint(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    material_with_conversion,
    tmp_path,
    settings,
):
    """b. 表格单位写"根"的行：出现"没有换算数据，请自行填写"的提示。"""
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    login_as_planner(page, live_server)

    rows = [_row(unit="根", qty="50")]
    content = _make_workbook(rows)
    file_path = _save_excel(content, tmp_path)

    _upload(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    row_tr = page.locator("#row-2")
    unit_cell = row_tr.locator(".unit-cell")

    expect(unit_cell).to_contain_text("吨", timeout=5000)
    expect(unit_cell).to_contain_text("没有换算数据", timeout=5000)

    status_badge = page.locator("#status-2")
    badge_text = status_badge.inner_text().strip()
    assert badge_text != "", "status badge is empty for no-conversion row"


def test_unit_consistent_no_hint(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    material_with_conversion,
    tmp_path,
    settings,
):
    """e. 表格单位与登记一致的行：只显示单位，没有提示。"""
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    login_as_planner(page, live_server)

    rows = [_row(unit="吨", qty="5")]
    content = _make_workbook(rows)
    file_path = _save_excel(content, tmp_path)

    _upload(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    row_tr = page.locator("#row-2")
    unit_cell = row_tr.locator(".unit-cell")

    expect(unit_cell).to_contain_text("吨", timeout=5000)
    unit_text = unit_cell.inner_text()
    assert "折算" not in unit_text
    assert "没有换算" not in unit_text
    assert "表格" not in unit_text
