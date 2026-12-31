"""E2E: 列筛选框内部操作不关闭弹出框（Playwright 真实浏览器）。"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

TEST_PASSWORD = "e2e_test_pass_2026"


def login_planner(page: Page, live_server, project_name: str = "合同测试项目"):
    page.goto(f"{live_server.url}/admin/login/?next=/procurement/plan/")
    page.fill("#id_username", "ct_planner")
    page.fill("#id_password", TEST_PASSWORD)
    page.click('input[type="submit"]')
    page.wait_for_url(re.compile(r"(?!.*login)"), timeout=10000)
    if "/project/select" in page.url:
        page.click(f"text={project_name}")
        page.wait_for_url(re.compile(r"(?!.*project/select)"), timeout=10000)


@pytest.mark.e2e
def test_filter_panel_stays_open_on_internal_scroll(page: Page, live_server, contract_test_data):
    """在筛选框内滚动鼠标滚轮，框不应关闭。"""
    login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/")
    page.wait_for_load_state("networkidle")

    plan_icon = page.locator('.filter-icon[data-field="plan_no"]')
    expect(plan_icon).to_be_visible()
    plan_icon.click()

    panel = page.locator('[data-filter-panel="plan_no"]')
    expect(panel).to_be_visible(timeout=3000)

    page.evaluate("""() => {
        var panel = document.querySelector('[data-filter-panel="plan_no"]');
        panel.style.maxHeight = '100px';
        panel.style.overflowY = 'scroll';
        var content = panel.querySelector('.filter-checkbox-list');
        if (content) {
            for (var i = 0; i < 20; i++) {
                var item = document.createElement('div');
                item.className = 'filter-option';
                item.innerHTML = '<label><input type="checkbox"> Test item ' + i + '</label>';
                content.appendChild(item);
            }
        }
    }""")
    page.wait_for_timeout(100)

    panel_box = panel.bounding_box()
    assert panel_box is not None

    center_x = panel_box["x"] + panel_box["width"] / 2
    center_y = panel_box["y"] + panel_box["height"] / 2

    page.mouse.move(center_x, center_y)
    page.mouse.wheel(0, 50)
    page.wait_for_timeout(300)

    expect(panel).to_be_visible()


@pytest.mark.e2e
def test_filter_panel_stays_open_on_scrollbar_drag(page: Page, live_server, contract_test_data):
    """拖动筛选框内的滚动条，框不应关闭。"""
    login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/")
    page.wait_for_load_state("networkidle")

    plan_icon = page.locator('.filter-icon[data-field="plan_no"]')
    expect(plan_icon).to_be_visible()
    plan_icon.click()

    panel = page.locator('[data-filter-panel="plan_no"]')
    expect(panel).to_be_visible(timeout=3000)

    page.evaluate("""() => {
        var panel = document.querySelector('[data-filter-panel="plan_no"]');
        panel.style.maxHeight = '100px';
        panel.style.overflowY = 'scroll';
    }""")
    page.wait_for_timeout(100)

    panel_box = panel.bounding_box()
    assert panel_box is not None

    scrollbar_x = panel_box["x"] + panel_box["width"] - 5
    scrollbar_y = panel_box["y"] + 10

    page.mouse.move(scrollbar_x, scrollbar_y)
    page.mouse.down()
    page.mouse.move(scrollbar_x, scrollbar_y + 30, steps=5)
    page.mouse.up()
    page.wait_for_timeout(300)

    expect(panel).to_be_visible()


@pytest.mark.e2e
def test_filter_panel_stays_open_on_internal_click(page: Page, live_server, contract_test_data):
    """点击筛选框内的标题或空白处，框不应关闭。"""
    login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/")
    page.wait_for_load_state("networkidle")

    plan_icon = page.locator('.filter-icon[data-field="plan_no"]')
    expect(plan_icon).to_be_visible()
    plan_icon.click()

    panel = page.locator('[data-filter-panel="plan_no"]')
    expect(panel).to_be_visible(timeout=3000)

    panel_title = panel.locator(".filter-panel-title")
    if panel_title.count() > 0:
        panel_title.first.click()
        page.wait_for_timeout(200)
        expect(panel).to_be_visible()

    panel_box = panel.bounding_box()
    assert panel_box is not None

    center_x = panel_box["x"] + panel_box["width"] / 2
    center_y = panel_box["y"] + panel_box["height"] / 2

    page.mouse.click(center_x, center_y)
    page.wait_for_timeout(200)

    expect(panel).to_be_visible()


@pytest.mark.e2e
def test_filter_panel_closes_on_external_click(page: Page, live_server, contract_test_data):
    """点击筛选框外部，框应关闭。"""
    login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/")
    page.wait_for_load_state("networkidle")

    plan_icon = page.locator('.filter-icon[data-field="plan_no"]')
    expect(plan_icon).to_be_visible()
    plan_icon.click()

    panel = page.locator('[data-filter-panel="plan_no"]')
    expect(panel).to_be_visible(timeout=3000)

    page.mouse.click(10, 10)
    page.wait_for_timeout(300)

    expect(panel).not_to_be_visible()


@pytest.mark.e2e
def test_filter_panel_closes_on_page_scroll(page: Page, live_server, contract_test_data):
    """页面滚动时，框应关闭。"""
    login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/")
    page.wait_for_load_state("networkidle")

    plan_icon = page.locator('.filter-icon[data-field="plan_no"]')
    expect(plan_icon).to_be_visible()
    plan_icon.click()

    panel = page.locator('[data-filter-panel="plan_no"]')
    expect(panel).to_be_visible(timeout=3000)

    page.mouse.wheel(0, 200)
    page.wait_for_timeout(300)

    expect(panel).not_to_be_visible()


@pytest.mark.e2e
def test_filter_panel_closes_on_escape(page: Page, live_server, contract_test_data):
    """按 Esc 键，框应关闭。"""
    login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/")
    page.wait_for_load_state("networkidle")

    plan_icon = page.locator('.filter-icon[data-field="plan_no"]')
    expect(plan_icon).to_be_visible()
    plan_icon.click()

    panel = page.locator('[data-filter-panel="plan_no"]')
    expect(panel).to_be_visible(timeout=3000)

    page.keyboard.press("Escape")
    page.wait_for_timeout(300)

    expect(panel).not_to_be_visible()


@pytest.mark.e2e
def test_contract_list_filter_stays_open_on_internal_scroll(page: Page, live_server, contract_test_data):
    """合同列表页：在筛选框内滚动鼠标滚轮，框不应关闭。"""
    login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/")
    page.wait_for_load_state("networkidle")

    system_icon = page.locator('.filter-icon[data-field="system_no"]')
    expect(system_icon).to_be_visible()
    system_icon.click()

    panel = page.locator('[data-filter-panel="system_no"]')
    expect(panel).to_be_visible(timeout=3000)

    page.evaluate("""() => {
        var panel = document.querySelector('[data-filter-panel="system_no"]');
        panel.style.maxHeight = '100px';
        panel.style.overflowY = 'scroll';
        var content = panel.querySelector('.filter-checkbox-list');
        if (content) {
            for (var i = 0; i < 20; i++) {
                var item = document.createElement('div');
                item.className = 'filter-option';
                item.innerHTML = '<label><input type="checkbox"> Test item ' + i + '</label>';
                content.appendChild(item);
            }
        }
    }""")
    page.wait_for_timeout(100)

    panel_box = panel.bounding_box()
    assert panel_box is not None

    center_x = panel_box["x"] + panel_box["width"] / 2
    center_y = panel_box["y"] + panel_box["height"] / 2

    page.mouse.move(center_x, center_y)
    page.mouse.wheel(0, 50)
    page.wait_for_timeout(300)

    expect(panel).to_be_visible()


@pytest.mark.e2e
def test_filter_panel_not_closed_by_click_scroll(page: Page, live_server, contract_test_data):
    """汇总页很宽，点最右侧列的筛选图标时页面会横向滚动，
    而浏览器在这次点击之后才派发 scroll 事件，面板不能被它关掉。"""
    login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/summary/")
    page.wait_for_load_state("networkidle")

    icon = page.locator('.filter-icon[data-field="group_system_no"]')
    expect(icon).to_be_visible()
    icon.click()

    panel = page.locator('.filter-panel[data-filter-panel="group_system_no"]')
    expect(panel).to_be_visible(timeout=5000)
    page.wait_for_timeout(600)
    expect(panel).to_be_visible()
