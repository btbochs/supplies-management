"""T4-4d-fix: 数量框共用（needsQtyConfirm + needsQtyFix 同时存在），逐字输入后状态变为已处理。"""

from __future__ import annotations

import io

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import login_as_planner

pytestmark = pytest.mark.e2e


def make_import_workbook(rows, headers=None):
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


def save_temp_excel(content, tmp_path, name="import_4d.xlsx"):
    p = tmp_path / name
    p.write_bytes(content)
    return str(p)


def test_shared_qty_input_keyboard(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    e2e_material_seamless,
    tmp_path,
    settings,
):
    """数量非法 + 单位不一致时，共用数量框逐字输入合法值后状态变为已处理。"""
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")

    login_as_planner(page, live_server)

    rows = [
        [
            "D-E2E-001",
            "主厂房管道",
            "无缝钢管",
            "Φ159×6",
            "20",
            "GB/T 8163-2018",
            "米",
            "abc",
            "2027-06-01",
            "否",
            "",
            "",
        ],
    ]
    content = make_import_workbook(rows)
    file_path = save_temp_excel(content, tmp_path)

    page.goto(f"{live_server.url}/planning/import/")
    page.wait_for_selector('select[name="team_id"]', timeout=10000)
    page.select_option('select[name="team_id"]', label="安装一班")
    page.fill('input[name="applicant"]', "测试")
    page.set_input_files('input[type="file"]', file_path)
    page.click('button[type="submit"]')

    page.wait_for_selector("#preview-table", timeout=15000)

    qty_input = page.locator(".qty-confirm-input").first
    if qty_input.count() == 0:
        qty_input = page.locator(".qty-fix-input").first
    qty_input.click()
    page.keyboard.type("2.264", delay=50)

    badge = page.locator(".status-badge").first
    expect(badge).to_have_text("已处理", timeout=3000)

    fix_count = page.locator("#cnt-needs-fix")
    if fix_count.count() > 0:
        expect(fix_count).to_have_text("0", timeout=2000)

    qty_input.click()
    for _ in range(6):
        page.keyboard.press("Backspace")

    expect(badge).not_to_have_text("已处理", timeout=3000)
