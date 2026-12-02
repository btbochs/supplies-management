"""T4-4d1: 预览页需用日期的行内修正（e2e 测试）。"""

from __future__ import annotations

import io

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


def _save_excel(content, tmp_path, name="import_date.xlsx"):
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


def test_date_unrecognized_shows_input_and_blocks_confirm(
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
    """日期写"下周一"的行：预览页出现日期输入框；确认按钮灰色；
    填入合法日期后按钮可用；确认后数据库里 need_date 是填的日期，
    batch.report 里有修正记录。
    """
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    login_as_planner(page, live_server)

    rows = [_row(need_date="下周一")]
    content = _make_workbook(rows)
    file_path = _save_excel(content, tmp_path)

    _upload(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    row_tr = page.locator("#row-2")
    date_input = row_tr.locator("input[type='date'].date-fix-input")
    expect(date_input).to_be_visible(timeout=5000)

    confirm_btn = page.locator("#confirm-btn")
    expect(confirm_btn).to_be_disabled(timeout=5000)

    confirm_hint = page.locator("#confirm-hint")
    hint_text = confirm_hint.inner_text()
    assert "需修正" in hint_text or "修正" in hint_text, f"expected 需修正 in hint, got: {hint_text!r}"

    fixed_date = "2027-03-15"
    date_input.fill(fixed_date)
    page.wait_for_timeout(300)

    expect(confirm_btn).to_be_enabled(timeout=5000)

    page.expect_response(
        lambda resp: "/import/confirm" in resp.url or "/import/result" in resp.url,
        timeout=30000,
    )
    confirm_btn.click()

    page.wait_for_timeout(3000)

    from apps.planning.models import DemandPlan, DemandPlanImportBatch, DemandPlanItem

    plan = DemandPlan.objects.order_by("-id").first()
    assert plan is not None, "import should have created a DemandPlan"

    items = DemandPlanItem.objects.filter(demand_plan=plan)
    assert items.count() == 1, f"expected 1 item, got {items.count()}"

    item = items.first()
    assert str(item.need_date) == fixed_date, f"expected need_date={fixed_date}, got {item.need_date}"

    batch = DemandPlanImportBatch.objects.filter(demand_plan=plan).first()
    assert batch is not None, "expected a DemandPlanImportBatch"

    report = batch.report or {}
    corrections = report.get("corrections", [])
    assert len(corrections) >= 1, f"expected at least 1 correction in batch.report, got {corrections!r}"

    corr = corrections[0]
    assert corr.get("field") == "需用日期", f"expected field='需用日期', got {corr!r}"
    assert corr.get("old_value") == "下周一", f"expected old_value='下周一', got {corr!r}"
    assert corr.get("new_value") == fixed_date, f"expected new_value={fixed_date}, got {corr!r}"


def test_qty_non_numeric_shows_input_and_blocks_confirm(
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
    """数量写"abc"的行：预览页数量列出现输入框；确认按钮灰色；
    填入合法数量后按钮可用；确认后数据库里 qty 是填的数量，
    batch.report 里有修正记录。
    """
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    login_as_planner(page, live_server)

    rows = [_row(qty="abc")]
    content = _make_workbook(rows)
    file_path = _save_excel(content, tmp_path)

    _upload(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    row_tr = page.locator("#row-2")
    qty_input = row_tr.locator(".qty-fix-input")
    expect(qty_input).to_be_visible(timeout=5000)

    confirm_btn = page.locator("#confirm-btn")
    expect(confirm_btn).to_be_disabled(timeout=5000)

    confirm_hint = page.locator("#confirm-hint")
    hint_text = confirm_hint.inner_text()
    assert "需修正" in hint_text or "修正" in hint_text, f"expected 需修正 in hint, got: {hint_text!r}"

    fixed_qty = "50"
    qty_input.fill(fixed_qty)
    page.wait_for_timeout(300)

    expect(confirm_btn).to_be_enabled(timeout=5000)

    page.expect_response(
        lambda resp: "/import/confirm" in resp.url or "/import/result" in resp.url,
        timeout=30000,
    )
    confirm_btn.click()

    page.wait_for_timeout(3000)

    from decimal import Decimal

    from apps.planning.models import DemandPlan, DemandPlanImportBatch, DemandPlanItem

    plan = DemandPlan.objects.order_by("-id").first()
    assert plan is not None, "import should have created a DemandPlan"

    items = DemandPlanItem.objects.filter(demand_plan=plan)
    assert items.count() == 1, f"expected 1 item, got {items.count()}"

    item = items.first()
    assert item.qty == Decimal(fixed_qty), f"expected qty={fixed_qty}, got {item.qty}"

    batch = DemandPlanImportBatch.objects.filter(demand_plan=plan).first()
    assert batch is not None, "expected a DemandPlanImportBatch"

    report = batch.report or {}
    corrections = report.get("corrections", [])
    qty_corrections = [c for c in corrections if c.get("field") == "数量"]
    assert len(qty_corrections) >= 1, f"expected qty correction in batch.report, got {corrections!r}"

    corr = qty_corrections[0]
    assert corr.get("old_value") == "abc", f"expected old_value='abc', got {corr!r}"
    assert corr.get("new_value") == fixed_qty, f"expected new_value={fixed_qty}, got {corr!r}"
