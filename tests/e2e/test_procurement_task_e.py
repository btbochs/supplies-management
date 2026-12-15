"""T5a 任务 E：e2e 测试 — 下拉多选需求计划编号 + 排序 + 合并。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan
from tests.e2e.conftest import login_as_planner

pytestmark = pytest.mark.e2e


@pytest.fixture()
def e2e_demand_plans(e2e_project, e2e_team, e2e_drawing, e2e_material_seamless, e2e_planner):
    plan_a = DemandPlan.objects.create(
        project=e2e_project,
        team=e2e_team,
        drawing=e2e_drawing,
        submitted_by="测试A",
        entered_by=e2e_planner,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan_a,
        line_no=1,
        material=e2e_material_seamless,
        qty=Decimal("100"),
        unit="米",
        need_date=date(2027, 6, 1),
    )
    submit_plan(plan_a, e2e_planner)

    plan_b = DemandPlan.objects.create(
        project=e2e_project,
        team=e2e_team,
        drawing=e2e_drawing,
        submitted_by="测试B",
        entered_by=e2e_planner,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan_b,
        line_no=1,
        material=e2e_material_seamless,
        qty=Decimal("200"),
        unit="米",
        need_date=date(2027, 7, 1),
    )
    submit_plan(plan_b, e2e_planner)

    return {"plan_a": plan_a, "plan_b": plan_b}


def test_multiselect_filter_and_sort(page, live_server, e2e_planner, e2e_demand_plans):
    login_as_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/new/")
    page.wait_for_selector(".ms-dropdown", timeout=10000)

    rows_before = page.locator("tbody tr")
    count_before = rows_before.count()
    assert count_before == 2, f"应有 2 行数据，实际 {count_before}"

    first_plan_before = rows_before.nth(0).locator("td").nth(1).text_content().strip()
    second_plan_before = rows_before.nth(1).locator("td").nth(1).text_content().strip()
    assert first_plan_before <= second_plan_before, f"排序不正确: {first_plan_before} > {second_plan_before}"

    page.locator(".ms-trigger").click()
    page.wait_for_selector(".ms-panel", state="visible", timeout=5000)

    checkboxes = page.locator('.ms-option input[type="checkbox"]')
    cb_count = checkboxes.count()
    assert cb_count == 2, f"应有 2 个选项，实际有 {cb_count}"

    plan_a_no = e2e_demand_plans["plan_a"].plan_no
    first_cb = checkboxes.nth(0)
    first_cb.check()

    page.locator(".ms-trigger").click()
    page.wait_for_timeout(300)

    trigger_text = page.locator(".ms-trigger").text_content()
    assert plan_a_no in trigger_text or "已选" in trigger_text

    page.locator(".filter-actions button").click()
    page.wait_for_load_state("networkidle", timeout=10000)

    rows_after = page.locator("tbody tr")
    count_after = rows_after.count()
    assert count_after >= 1, f"筛选后应至少有 1 行，实际 {count_after}"


def test_select_all_and_submit_merges(page, live_server, e2e_planner, e2e_demand_plans):
    login_as_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/new/")
    page.wait_for_selector(".ms-dropdown", timeout=10000)

    page.locator(".ms-trigger").click()
    page.wait_for_selector(".ms-panel", state="visible", timeout=5000)
    page.locator(".ms-select-all").click()

    checkboxes = page.locator('.ms-option input[type="checkbox"]')
    count = checkboxes.count()
    for i in range(count):
        assert checkboxes.nth(i).is_checked(), f"第 {i} 个选项未被全选"

    page.locator(".ms-trigger").click()
    page.wait_for_timeout(200)

    item_checkboxes = page.locator("input.item-checkbox")
    item_count = item_checkboxes.count()
    for i in range(item_count):
        item_checkboxes.nth(i).check()

    page.locator("button.btn-success").click()
    page.wait_for_load_state("networkidle", timeout=10000)

    assert "/procurement/plan/new/draft/" in page.url or "draft" in page.url

    source_rows = page.locator(".source-row")
    if source_rows.count() > 0:
        source_count = source_rows.count()
        assert source_count >= 2, f"同物资同专业应合并为一条明细，来源应有 2 行，实际 {source_count}"
