"""T5a 任务 C：e2e 测试 — 纳入数量修改后立即更新汇总，回车不提交。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from playwright.sync_api import expect

from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan
from apps.procurement.models import (
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanItemDemandLink,
    ProcurementPlanStatus,
)
from tests.e2e.conftest import login_as_planner

pytestmark = pytest.mark.e2e


@pytest.fixture()
def e2e_procurement_plan(e2e_project, e2e_planner, e2e_team, e2e_drawing, e2e_material_seamless):
    demand_plan = DemandPlan.objects.create(
        project=e2e_project,
        team=e2e_team,
        drawing=e2e_drawing,
        submitted_by="测试申报人",
        entered_by=e2e_planner,
    )
    item = DemandPlanItem.objects.create(
        demand_plan=demand_plan,
        line_no=1,
        material=e2e_material_seamless,
        qty=Decimal("100"),
        unit="米",
        need_date=date(2027, 6, 1),
    )
    submit_plan(demand_plan, e2e_planner)

    proc_plan = ProcurementPlan.objects.create(
        project=e2e_project,
        created_by=e2e_planner,
        status=ProcurementPlanStatus.DRAFT,
    )
    proc_item = ProcurementPlanItem.objects.create(
        procurement_plan=proc_plan,
        line_no=1,
        material=e2e_material_seamless,
        discipline="installation",
        unit="米",
        qty_needed_total=Decimal("100"),
        qty_to_purchase=Decimal("100"),
    )
    ProcurementPlanItemDemandLink.objects.create(
        procurement_plan_item=proc_item,
        demand_plan_item=item,
        allocated_qty=Decimal("100"),
    )
    return proc_plan


def test_alloc_qty_immediate_recalc_and_enter_no_submit(
    page,
    live_server,
    e2e_planner,
    e2e_procurement_plan,
):
    login_as_planner(page, live_server)

    plan = e2e_procurement_plan
    edit_url = f"/procurement/plan/{plan.pk}/edit/"
    page.goto(f"{live_server.url}{edit_url}")
    page.wait_for_selector(".toggle-btn", timeout=10000)
    page.locator(".toggle-btn").first.click()
    page.wait_for_selector(".alloc-qty-input", timeout=10000)

    qty_input = page.locator(".alloc-qty-input").first
    needed_cell = page.locator(".qty-needed-total").first
    purchase_cell = page.locator(".qty-to-purchase").first

    expect(needed_cell).to_have_text("100.0000")
    expect(purchase_cell).to_have_text("100.0000")

    qty_input.click()
    qty_input.press("Control+a")
    qty_input.press("Backspace")

    page.keyboard.type("55", delay=80)

    expect(needed_cell).to_have_text("55")
    expect(purchase_cell).to_have_text("55")

    url_before = page.url
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    url_after = page.url
    assert url_before == url_after, "按回车后地址不应变化（表单不应提交）"
    assert qty_input.input_value() == "55", "按回车后输入框内容应保留"


def test_alloc_qty_clear_then_type_valid(
    page,
    live_server,
    e2e_planner,
    e2e_procurement_plan,
):
    login_as_planner(page, live_server)

    plan = e2e_procurement_plan
    edit_url = f"/procurement/plan/{plan.pk}/edit/"
    page.goto(f"{live_server.url}{edit_url}")
    page.wait_for_selector(".toggle-btn", timeout=10000)
    page.locator(".toggle-btn").first.click()
    page.wait_for_selector(".alloc-qty-input", timeout=10000)

    qty_input = page.locator(".alloc-qty-input").first
    needed_cell = page.locator(".qty-needed-total").first

    qty_input.click()
    qty_input.press("Control+a")
    qty_input.press("Backspace")
    expect(needed_cell).to_have_text("0")

    page.keyboard.type("42", delay=80)
    expect(needed_cell).to_have_text("42")


def test_remove_checkbox_immediate_update(
    page,
    live_server,
    e2e_planner,
    e2e_procurement_plan,
):
    login_as_planner(page, live_server)

    plan = e2e_procurement_plan
    edit_url = f"/procurement/plan/{plan.pk}/edit/"
    page.goto(f"{live_server.url}{edit_url}")
    page.wait_for_selector(".toggle-btn", timeout=10000)
    page.locator(".toggle-btn").first.click()
    page.wait_for_selector(".alloc-qty-input", timeout=10000)

    checkbox = page.locator(".alloc-remove-checkbox").first
    needed_cell = page.locator(".qty-needed-total").first

    expect(needed_cell).to_have_text("100.0000")
    checkbox.check()
    expect(needed_cell).to_have_text("0")

    all_removed_hint = page.locator(".all-removed-hint").first
    expect(all_removed_hint).to_be_visible()
