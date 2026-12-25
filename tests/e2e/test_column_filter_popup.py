"""E2E: 列筛选弹出框短表格不被遮挡（Playwright 真实浏览器）。"""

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


@pytest.mark.e2e
def test_filter_panel_not_clipped_by_step3_header(page: Page, live_server, contract_test_data):
    """表格只有少量行时，筛选弹出框不被下方表格表头遮挡。"""
    login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle")

    page.set_viewport_size({"width": 1280, "height": 720})

    plan_icon = page.locator('.plan-select-panel .filter-icon[data-field="plan_no"]')
    expect(plan_icon).to_be_visible()
    plan_icon.click()

    panel = page.locator('[data-filter-panel="plan_no"]')
    expect(panel).to_be_visible(timeout=3000)

    is_on_body = page.evaluate("""() => {
        var panel = document.querySelector('[data-filter-panel="plan_no"]');
        return panel && panel.parentElement === document.body;
    }""")
    assert is_on_body, "筛选面板应被移到 document.body 以脱离父级层叠上下文"

    panel_box = panel.bounding_box()
    assert panel_box is not None, "面板应有可见尺寸"

    corners_and_buttons = page.evaluate(
        """(box) => {
        var results = [];
        var points = [
            {x: box.x + 5, y: box.y + 5, label: "左上角"},
            {x: box.x + box.width - 5, y: box.y + 5, label: "右上角"},
            {x: box.x + 5, y: box.y + box.height - 5, label: "左下角"},
            {x: box.x + box.width - 5, y: box.y + box.height - 5, label: "右下角"},
        ];

        var applyBtn = document.querySelector('[data-filter-panel="plan_no"] .filter-apply');
        if (applyBtn) {
            var btnRect = applyBtn.getBoundingClientRect();
            points.push({
                x: btnRect.x + btnRect.width / 2,
                y: btnRect.y + btnRect.height / 2,
                label: "应用按钮"
            });
        }

        var selectAllBtn = document.querySelector('[data-filter-panel="plan_no"] .filter-panel-actions button:first-child');
        if (selectAllBtn) {
            var saRect = selectAllBtn.getBoundingClientRect();
            points.push({
                x: saRect.x + saRect.width / 2,
                y: saRect.y + saRect.height / 2,
                label: "全选按钮"
            });
        }

        for (var i = 0; i < points.length; i++) {
            var el = document.elementFromPoint(points[i].x, points[i].y);
            var isPanel = el && (el.closest('.filter-panel') || el.classList.contains('filter-panel'));
            results.push({
                label: points[i].label,
                hitPanel: !!isPanel,
                tagName: el ? el.tagName : null,
                className: el ? el.className : null
            });
        }
        return results;
    }""",
        panel_box,
    )

    for r in corners_and_buttons:
        assert r["hitPanel"], f"{r['label']}处应取到筛选面板元素，实际取到: <{r['tagName']}> class='{r['className']}'"

    panel.locator(".filter-panel-actions button:first-child").click()
    cbs = panel.locator('.filter-checkbox-list input[type="checkbox"]')
    all_checked = True
    for i in range(cbs.count()):
        if not cbs.nth(i).is_checked():
            all_checked = False
            break
    assert all_checked, "全选按钮点击后所有复选框应被勾选"

    panel.locator(".filter-apply").click()
    expect(panel).not_to_be_visible(timeout=2000)
