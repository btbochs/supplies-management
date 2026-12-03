"""T4-4d2: 预览页压力管道及等级的行内修正（e2e 测试）。"""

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


def _save_excel(content, tmp_path, name="import_pp.xlsx"):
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


def test_pp_yes_missing_grade_shows_dropdown_and_blocks_confirm(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    e2e_material_seamless,
    e2e_grade,
    tmp_path,
    settings,
):
    """压力管道选"是"但没写等级：预览页应出现等级下拉；确认按钮灰色；
    选了等级后按钮可用；确认后数据库里 is_pressure_pipe=True，
    pressure_pipe_grade 是选的等级，所需资料已带出，
    batch.report 里有修正记录。
    """
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    login_as_planner(page, live_server)

    rows = [_row(pp="是", grade="")]
    content = _make_workbook(rows)
    file_path = _save_excel(content, tmp_path)

    _upload(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    row_tr = page.locator("#row-2")
    grade_select = row_tr.locator("select.pp-grade-select")
    expect(grade_select).to_be_visible(timeout=5000)

    confirm_btn = page.locator("#confirm-btn")
    expect(confirm_btn).to_be_disabled(timeout=5000)

    confirm_hint = page.locator("#confirm-hint")
    hint_text = confirm_hint.inner_text()
    assert "需修正" in hint_text or "修正" in hint_text, f"expected 需修正 in hint, got: {hint_text!r}"

    pp_yes_radio = row_tr.locator("#pp-yes-2")
    pp_yes_radio.click()
    page.wait_for_timeout(300)

    grade_select.select_option(label="GC2 级")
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
    assert item.is_pressure_pipe is True, f"expected is_pressure_pipe=True, got {item.is_pressure_pipe}"
    assert item.pressure_pipe_grade is not None, "expected pressure_pipe_grade to be set"
    assert item.pressure_pipe_grade.grade_code == "GC2", f"expected grade GC2, got {item.pressure_pipe_grade}"
    assert item.required_documents_note == "质量证明书、无损检测报告", (
        f"expected required_documents_note, got {item.required_documents_note!r}"
    )

    batch = DemandPlanImportBatch.objects.filter(demand_plan=plan).first()
    assert batch is not None, "expected a DemandPlanImportBatch"

    report = batch.report or {}
    corrections = report.get("corrections", [])
    grade_corrections = [c for c in corrections if c.get("field") == "压力管道等级"]
    assert len(grade_corrections) >= 1, f"expected grade correction in batch.report, got {corrections!r}"

    corr = grade_corrections[0]
    assert corr.get("old_value") == "", f"expected old_value='', got {corr!r}"
    assert corr.get("new_value") == "GC2", f"expected new_value='GC2', got {corr!r}"
