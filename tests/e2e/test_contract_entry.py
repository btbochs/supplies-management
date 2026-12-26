"""E2E 测试：采购合同录入页（Playwright 真实浏览器）。"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

TEST_PASSWORD = "e2e_test_pass_2026"


def login_planner(page: Page, live_server, project_name: str = "合同测试项目"):
    page.goto(f"{live_server.url}/admin/login/?next=/procurement/contract/new/")
    page.fill("#id_username", "ct_planner")
    page.fill("#id_password", TEST_PASSWORD)
    page.click('input[type="submit"]')
    page.wait_for_url(re.compile(r"(?!.*login)"), timeout=10000)
    if "/project/select" in page.url:
        page.click(f"text={project_name}")
        page.wait_for_url(re.compile(r"(?!.*project/select)"), timeout=10000)


def login_keeper(page: Page, live_server, project_name: str = "合同测试项目"):
    page.goto(f"{live_server.url}/admin/login/?next=/procurement/contract/")
    page.fill("#id_username", "ct_keeper")
    page.fill("#id_password", TEST_PASSWORD)
    page.click('input[type="submit"]')
    page.wait_for_url(re.compile(r"(?!.*login)"), timeout=10000)
    if "/project/select" in page.url:
        page.click(f"text={project_name}")
        page.wait_for_url(re.compile(r"(?!.*project/select)"), timeout=10000)


@pytest.mark.e2e
def test_select_all_only_affects_visible_rows(page: Page, live_server, contract_test_data):
    """筛选后全选只影响可见行；已勾选的隐藏行保持不变；取消全选也只影响可见行。"""
    login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle")

    panel = page.locator(".plan-select-panel")
    expect(panel).to_be_visible()

    rows = panel.locator("tbody tr.plan-row")
    expect(rows).to_have_count(2)

    result = page.evaluate("""() => {
        var rows = document.querySelectorAll('.plan-select-panel tbody tr.plan-row');
        var disciplines = [];
        for (var i = 0; i < rows.length; i++) {
            disciplines.push(rows[i].getAttribute('data-discipline'));
        }
        return disciplines;
    }""")
    assert len(result) == 2
    hide_discipline = result[0] if result[0] != result[1] else None
    if hide_discipline is None:
        hide_discipline = result[0]
    keep_discipline = [d for d in result if d != hide_discipline][0] if result[0] != result[1] else result[1]

    page.evaluate(
        """(keepVal) => {
        var container = document.querySelector('.plan-select-panel');
        var panel = container.querySelector('[data-filter-panel="discipline"]');
        var list = panel.querySelector('.filter-checkbox-list');
        list.innerHTML = '<div class="filter-option"><input type="checkbox" name="discipline" value="'
            + keepVal + '" checked><label>' + keepVal + '</label></div>';
        if (typeof window.applyFilters === 'function') window.applyFilters();
    }""",
        keep_discipline,
    )
    page.wait_for_timeout(500)

    visibility = page.evaluate("""() => {
        var rows = document.querySelectorAll('.plan-select-panel tbody tr.plan-row');
        var result = [];
        for (var i = 0; i < rows.length; i++) {
            result.push(rows[i].style.display === 'none' ? 'hidden' : 'visible');
        }
        return result;
    }""")
    assert "hidden" in visibility, f"Filter didn't hide any row: {visibility}"
    assert "visible" in visibility, f"Filter hid all rows: {visibility}"

    page.evaluate("""() => {
        var rows = document.querySelectorAll('.plan-select-panel tbody tr.plan-row');
        for (var i = 0; i < rows.length; i++) {
            if (rows[i].style.display === 'none') {
                var cb = rows[i].querySelector('input.plan-item-check');
                if (cb && !cb.disabled) {
                    cb.checked = true;
                    cb.dispatchEvent(new Event('change', {bubbles: true}));
                }
            }
        }
    }""")
    page.wait_for_timeout(500)

    hidden_checked_before = page.evaluate("""() => {
        var rows = document.querySelectorAll('.plan-select-panel tbody tr.plan-row');
        for (var i = 0; i < rows.length; i++) {
            if (rows[i].style.display === 'none') {
                var cb = rows[i].querySelector('input.plan-item-check');
                return cb ? cb.checked : false;
            }
        }
        return false;
    }""")
    assert hidden_checked_before, "Hidden row should be checked after manual check"

    page.evaluate("""() => {
        var selectAll = document.getElementById('selectAllPlanItems');
        selectAll.checked = true;
        selectAll.dispatchEvent(new Event('change', {bubbles: true}));
    }""")
    page.wait_for_timeout(500)

    state_after_select_all = page.evaluate("""() => {
        var rows = document.querySelectorAll('.plan-select-panel tbody tr.plan-row');
        var result = {};
        for (var i = 0; i < rows.length; i++) {
            var cb = rows[i].querySelector('input.plan-item-check');
            var display = rows[i].style.display === 'none' ? 'hidden' : 'visible';
            result[display] = cb ? cb.checked : false;
        }
        return result;
    }""")

    assert state_after_select_all.get("visible") is True, "Visible row should be checked after select-all"
    assert state_after_select_all.get("hidden") is True, (
        "Hidden row that was previously checked should REMAIN checked after select-all "
        "(select-all should NOT toggle hidden rows)"
    )

    contract_items_count = page.evaluate("""() => {
        return document.querySelectorAll('#contractItemsBody tr').length;
    }""")
    assert contract_items_count == 2, (
        f"Expected 2 contract items (1 visible + 1 hidden-checked), got {contract_items_count}. "
        "Select-all should NOT have added the hidden row again."
    )

    page.evaluate("""() => {
        var selectAll = document.getElementById('selectAllPlanItems');
        selectAll.checked = false;
        selectAll.dispatchEvent(new Event('change', {bubbles: true}));
    }""")
    page.wait_for_timeout(500)

    state_after_uncheck = page.evaluate("""() => {
        var rows = document.querySelectorAll('.plan-select-panel tbody tr.plan-row');
        var result = {};
        for (var i = 0; i < rows.length; i++) {
            var cb = rows[i].querySelector('input.plan-item-check');
            var display = rows[i].style.display === 'none' ? 'hidden' : 'visible';
            result[display] = cb ? cb.checked : false;
        }
        return result;
    }""")

    assert state_after_uncheck.get("visible") is False, "Visible row should be unchecked after uncheck-all"
    assert state_after_uncheck.get("hidden") is True, (
        "Hidden row that was checked before uncheck-all should REMAIN checked"
    )

    contract_items_after_uncheck = page.evaluate("""() => {
        return document.querySelectorAll('#contractItemsBody tr').length;
    }""")
    assert contract_items_after_uncheck >= 1, "Hidden-checked row should still have a contract item after uncheck-all"


@pytest.mark.e2e
def test_step3_material_shows_full_text_not_id(page: Page, live_server, contract_test_data):
    """第三步合同明细表物资列应显示完整物资名称（名称、规格、材质、标准号），不能是数字 ID。"""
    login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle")

    panel = page.locator(".plan-select-panel")
    first_cb = panel.locator("tbody tr.plan-row input.plan-item-check").first
    first_cb.check()
    page.wait_for_timeout(500)

    contract_items = page.locator("#contractItemsBody tr")
    expect(contract_items).to_have_count(1)

    material_cell = contract_items.first.locator("td:nth-child(2)")
    cell_text = material_cell.text_content()

    assert cell_text, "Material cell is empty"
    assert not cell_text.strip().isdigit(), f"Material cell shows a number ID '{cell_text}' instead of descriptive text"
    assert any(keyword in cell_text for keyword in ["无缝钢管", "Φ159", "20", "GB", "M0"]), (
        f"Material cell '{cell_text}' does not contain expected material info"
    )


@pytest.mark.e2e
def test_step3_discipline_shows_chinese(page: Page, live_server, contract_test_data):
    """第三步合同明细表专业列应显示中文（土建/安装），不能是英文代码（civil/installation）。"""
    login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle")

    panel = page.locator(".plan-select-panel")
    cbs = panel.locator("tbody tr.plan-row input.plan-item-check")
    cbs.first.check()
    page.wait_for_timeout(500)

    contract_items = page.locator("#contractItemsBody tr")
    expect(contract_items).to_have_count(1)

    discipline_cell = contract_items.first.locator("td:nth-child(3)")
    cell_text = discipline_cell.text_content().strip()

    assert cell_text in ("土建", "安装"), f"Discipline cell shows '{cell_text}' instead of Chinese label (土建/安装)"


@pytest.mark.e2e
def test_step3_no_plan_row_discipline_shows_chinese(page: Page, live_server, contract_test_data):
    """无采购计划添加行的专业列也应显示中文，不能是英文代码。"""
    login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle")

    add_btn = page.locator("#addNoPlanRow")
    add_btn.click()
    page.wait_for_timeout(500)

    contract_items = page.locator("#contractItemsBody tr")
    expect(contract_items).to_have_count(1)

    discipline_cell = contract_items.first.locator("td:nth-child(3)")
    cell_text = discipline_cell.text_content().strip()

    if cell_text and cell_text not in ("土建", "安装"):
        select = discipline_cell.locator("select")
        if select.count() > 0:
            selected_text = select.locator("option:checked").text_content()
            cell_text = selected_text.strip() if selected_text else cell_text

    assert cell_text in ("土建", "安装"), f"No-plan row discipline shows '{cell_text}' instead of Chinese (土建/安装)"
