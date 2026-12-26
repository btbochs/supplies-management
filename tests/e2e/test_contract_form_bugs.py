"""采购合同新建/修改页三个 bug 的红灯 e2e 测试。

1. 列筛选选了值之后筛不出正确的行
2. 数量和价格表的"采购计划编号""采购计划集团编号"全是"—"
3. 税率列太窄，选中文字被截断
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from playwright.sync_api import Page

from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementSource,
)
from apps.procurement.services.contract import create_contract
from tests.e2e.conftest import login, select_project

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def _login_planner(page: Page, live_server, username="ct_planner", project="合同测试项目"):
    login(page, live_server, username, next_url="/procurement/contract/new/")
    select_project(page, live_server, project)


def _ensure_tax_rates():
    from apps.core.models import DictTaxRate

    for rate, is_default in [("13", True), ("10", False), ("9", False), ("3", False)]:
        DictTaxRate.objects.get_or_create(
            rate=Decimal(rate),
            defaults={"is_active": True, "is_default": is_default},
        )


def _create_contract_for_edit(contract_test_data):
    _ensure_tax_rates()
    plan_items = contract_test_data["plan_items"]
    items_data = [
        {
            "procurement_plan_item": plan_items[0],
            "contracted_qty": Decimal("50"),
            "tax_rate": Decimal("13"),
            "unit_price_incl_tax": Decimal("100.00"),
        },
    ]
    return create_contract(
        project=contract_test_data["project"],
        user=contract_test_data["planner"],
        contract_type=ContractType.NORMAL,
        supplier=contract_test_data["supplier"],
        procurement_source=ProcurementSource.COMPANY_CENTRALIZED,
        contract_subject="测试标的",
        pricing_method=PricingMethod.FIXED_UNIT,
        items_data=items_data,
    )


# ──────────────────────────────────────────────────
# Bug 1: 列筛选不生效
# ──────────────────────────────────────────────────


def test_new_page_column_filter_shows_only_matching_rows(page: Page, live_server, contract_test_data):
    """新建页：选了专业筛选值后，只有匹配的行可见。"""
    _ensure_tax_rates()
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle")

    rows = page.locator(".plan-select-panel tbody tr.plan-row")
    assert rows.count() == 2

    disciplines = page.evaluate("""() => {
        var rows = document.querySelectorAll('.plan-select-panel tbody tr.plan-row');
        return Array.from(rows).map(r => r.getAttribute('data-discipline'));
    }""")
    assert len(set(disciplines)) == 2, f"需要两个不同专业的明细: {disciplines}"
    target_discipline = disciplines[0]
    expected_visible = sum(1 for d in disciplines if d == target_discipline)

    page.click('.filter-icon[data-field="discipline"]')
    page.wait_for_timeout(600)

    panel = page.locator('body > .filter-panel[data-filter-panel="discipline"]')
    assert panel.is_visible(), "筛选面板应显示在 body 下"

    cb = panel.locator(f'input[type="checkbox"][value="{target_discipline}"]')
    assert cb.count() == 1, f"面板中应有 {target_discipline} 选项"
    cb.check()

    page.locator("body > .filter-panel .filter-apply").click()
    page.wait_for_timeout(500)

    visible_count = page.evaluate("""() => {
        var rows = document.querySelectorAll('.plan-select-panel tbody tr.plan-row');
        return Array.from(rows).filter(r => r.style.display !== 'none').length;
    }""")
    assert visible_count == expected_visible, f"筛选后应有 {expected_visible} 行可见，实际 {visible_count} 行"


def test_edit_page_column_filter_shows_only_matching_rows(page: Page, live_server, contract_test_data):
    """修改页：选了专业筛选值后，只有匹配的行可见。"""
    contract = _create_contract_for_edit(contract_test_data)

    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_load_state("networkidle")

    plan_panel = page.locator(".plan-select-panel")
    if plan_panel.count() == 0:
        pytest.skip("修改页未显示计划明细选择面板")

    rows = page.locator(".plan-select-panel tbody tr.plan-row")
    row_count = rows.count()
    if row_count < 2:
        pytest.skip(f"只有 {row_count} 行计划明细，无法测试筛选")

    disciplines = page.evaluate("""() => {
        var rows = document.querySelectorAll('.plan-select-panel tbody tr.plan-row');
        return Array.from(rows).map(r => r.getAttribute('data-discipline'));
    }""")
    unique_disciplines = set(disciplines)
    if len(unique_disciplines) < 2:
        target_discipline = list(unique_disciplines)[0]
        expected_visible = len(disciplines)
    else:
        target_discipline = disciplines[0]
        expected_visible = sum(1 for d in disciplines if d == target_discipline)

    page.click('.filter-icon[data-field="discipline"]')
    page.wait_for_timeout(600)

    panel = page.locator('body > .filter-panel[data-filter-panel="discipline"]')
    if panel.count() == 0:
        panel = page.locator('.filter-panel[data-filter-panel="discipline"]')
    assert panel.is_visible(), "筛选面板应可见"

    cb = panel.locator(f'input[type="checkbox"][value="{target_discipline}"]')
    if cb.count() == 0:
        pytest.skip(f"面板中无 {target_discipline} 选项")
    cb.check()

    page.locator("body > .filter-panel .filter-apply").click()
    page.wait_for_timeout(500)

    visible_count = page.evaluate("""() => {
        var rows = document.querySelectorAll('.plan-select-panel tbody tr.plan-row');
        return Array.from(rows).filter(r => r.style.display !== 'none').length;
    }""")
    assert visible_count == expected_visible, f"筛选后应有 {expected_visible} 行可见，实际 {visible_count} 行"


# ──────────────────────────────────────────────────
# Bug 2: 采购计划编号 / 集团编号 显示 "—"
# ──────────────────────────────────────────────────


def test_new_page_plan_numbers_not_dash(page: Page, live_server, contract_test_data):
    """新建页：勾选计划明细后，数量和价格表的采购计划编号和集团编号不应为"—"。"""
    _ensure_tax_rates()
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle")

    plan_cb = page.locator(".plan-select-panel tbody tr.plan-row input.plan-item-check").first
    plan_cb.check()
    page.wait_for_timeout(500)

    contract_rows = page.locator("#contractItemsBody tr")
    assert contract_rows.count() == 1

    plan_no_cell = contract_rows.first.locator("td:nth-child(12)")
    group_no_cell = contract_rows.first.locator("td:nth-child(13)")

    plan_no_text = plan_no_cell.text_content().strip()
    group_no_text = group_no_cell.text_content().strip()

    expected_plan_no = contract_test_data["plan"].plan_no
    expected_group_no = contract_test_data["plan"].group_system_no

    assert plan_no_text != "—", f"采购计划编号不应为'—'，应为 {expected_plan_no}"
    assert plan_no_text == expected_plan_no, f"采购计划编号应为 {expected_plan_no}，实际 {plan_no_text}"
    assert group_no_text != "—", f"采购计划集团编号不应为'—'，应为 {expected_group_no}"
    assert group_no_text == expected_group_no, f"集团编号应为 {expected_group_no}，实际 {group_no_text}"


def test_edit_page_existing_items_plan_numbers_not_dash(page: Page, live_server, contract_test_data):
    """修改页：原有明细的采购计划编号和集团编号不应为'—'。"""
    contract = _create_contract_for_edit(contract_test_data)

    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("#contractItemsBody tr", timeout=10000)
    page.wait_for_timeout(500)

    contract_rows = page.locator("#contractItemsBody tr")
    assert contract_rows.count() >= 1

    first_row = contract_rows.first
    plan_no_cell = first_row.locator("td:nth-child(12)")
    group_no_cell = first_row.locator("td:nth-child(13)")

    plan_no_text = plan_no_cell.text_content().strip()
    group_no_text = group_no_cell.text_content().strip()

    expected_plan_no = contract_test_data["plan"].plan_no
    expected_group_no = contract_test_data["plan"].group_system_no

    assert plan_no_text != "—", f"原有明细采购计划编号不应为'—'，应为 {expected_plan_no}"
    assert plan_no_text == expected_plan_no, f"采购计划编号应为 {expected_plan_no}，实际 {plan_no_text}"
    assert group_no_text != "—", f"原有明细集团编号不应为'—'，应为 {expected_group_no}"
    assert group_no_text == expected_group_no, f"集团编号应为 {expected_group_no}，实际 {group_no_text}"


def test_edit_page_newly_added_items_plan_numbers_not_dash(page: Page, live_server, contract_test_data):
    """修改页：新勾选的计划明细添加到价格表后，编号不应为"—"。"""
    contract = _create_contract_for_edit(contract_test_data)

    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("#contractItemsBody tr", timeout=10000)
    page.wait_for_timeout(500)

    plan_items = contract_test_data["plan_items"]
    existing_plan_item_ids = {str(plan_items[0].pk)}
    new_plan_item = None
    for pi in plan_items:
        if str(pi.pk) not in existing_plan_item_ids:
            new_plan_item = pi
            break
    if new_plan_item is None:
        pytest.skip("没有可新勾选的计划明细")

    cb = page.locator(f'.plan-item-check[value="{new_plan_item.pk}"]')
    if cb.count() == 0:
        pytest.skip(f"页面中无计划明细 {new_plan_item.pk} 的复选框")
    if cb.is_disabled():
        pytest.skip("该计划明细复选框已禁用")
    if cb.is_checked():
        pytest.skip("该计划明细已被勾选")

    cb.check()
    page.wait_for_timeout(500)

    contract_rows = page.locator("#contractItemsBody tr")
    row_count = contract_rows.count()
    assert row_count >= 2, f"新勾选后应有至少2行，实际 {row_count} 行"

    last_row = contract_rows.nth(row_count - 1)
    plan_no_cell = last_row.locator("td:nth-child(12)")
    group_no_cell = last_row.locator("td:nth-child(13)")

    plan_no_text = plan_no_cell.text_content().strip()
    group_no_text = group_no_cell.text_content().strip()

    expected_plan_no = contract_test_data["plan"].plan_no
    expected_group_no = contract_test_data["plan"].group_system_no

    assert plan_no_text != "—", f"新增明细采购计划编号不应为'—'，应为 {expected_plan_no}"
    assert plan_no_text == expected_plan_no, f"采购计划编号应为 {expected_plan_no}，实际 {plan_no_text}"
    assert group_no_text != "—", f"新增明细集团编号不应为'—'，应为 {expected_group_no}"
    assert group_no_text == expected_group_no, f"集团编号应为 {expected_group_no}，实际 {group_no_text}"


# ──────────────────────────────────────────────────
# Bug 3: 税率列太窄
# ──────────────────────────────────────────────────


def test_new_page_tax_rate_select_not_truncated(page: Page, live_server, contract_test_data):
    """新建页：税率下拉框的选中文字应完整显示，不被截断。"""
    _ensure_tax_rates()
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle")

    plan_cb = page.locator(".plan-select-panel tbody tr.plan-row input.plan-item-check").first
    plan_cb.check()
    page.wait_for_timeout(500)

    tax_select = page.locator('#contractItemsBody tr:first-child select[data-field="tax"]')
    assert tax_select.count() == 1, "应找到税率下拉框"

    width_info = page.evaluate("""() => {
        var sel = document.querySelector('#contractItemsBody tr:first-child select[data-field="tax"]');
        if (!sel) return null;
        var opt = sel.options[sel.selectedIndex];
        var canvas = document.createElement('canvas');
        var ctx = canvas.getContext('2d');
        ctx.font = window.getComputedStyle(sel).font;
        var textWidth = ctx.measureText(opt.text + ' ▼').width;
        return {
            selectWidth: sel.offsetWidth,
            textWidth: Math.ceil(textWidth),
            selectedText: opt.text
        };
    }""")
    assert width_info is not None, "无法获取税率下拉框尺寸"
    assert width_info["selectWidth"] >= width_info["textWidth"], (
        f"税率下拉框宽度({width_info['selectWidth']}px)不足以完整显示"
        f"'{width_info['selectedText']}'及下拉箭头"
        f"（需要至少 {width_info['textWidth']}px）"
    )


def test_edit_page_tax_rate_select_not_truncated(page: Page, live_server, contract_test_data):
    """修改页：税率下拉框的选中文字应完整显示，不被截断。"""
    contract = _create_contract_for_edit(contract_test_data)

    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("#contractItemsBody tr", timeout=10000)
    page.wait_for_timeout(500)

    tax_select = page.locator('#contractItemsBody tr:first-child select[data-field="tax"]')
    assert tax_select.count() == 1, "应找到税率下拉框"

    width_info = page.evaluate("""() => {
        var sel = document.querySelector('#contractItemsBody tr:first-child select[data-field="tax"]');
        if (!sel) return null;
        var opt = sel.options[sel.selectedIndex];
        var canvas = document.createElement('canvas');
        var ctx = canvas.getContext('2d');
        ctx.font = window.getComputedStyle(sel).font;
        var textWidth = ctx.measureText(opt.text + ' ▼').width;
        return {
            selectWidth: sel.offsetWidth,
            textWidth: Math.ceil(textWidth),
            selectedText: opt.text
        };
    }""")
    assert width_info is not None, "无法获取税率下拉框尺寸"
    assert width_info["selectWidth"] >= width_info["textWidth"], (
        f"税率下拉框宽度({width_info['selectWidth']}px)不足以完整显示"
        f"'{width_info['selectedText']}'及下拉箭头"
        f"（需要至少 {width_info['textWidth']}px）"
    )
