"""E2E: 列筛选弹出框背景不透明、文字对比度达标（Playwright 真实浏览器）。

覆盖所有使用列筛选的页面：需求计划列表、采购计划列表、合同列表、
选择需求页、合同新建、合同修改。
"""

from __future__ import annotations

import re
from decimal import Decimal

import pytest
from playwright.sync_api import Page, expect

TEST_PASSWORD = "e2e_test_pass_2026"

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


CONTRAST_CHECK_JS = """
() => {
    function srgbToLinear(c) {
        c = c / 255;
        return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    }
    function luminance(r, g, b) {
        return 0.2126 * srgbToLinear(r) + 0.7152 * srgbToLinear(g) + 0.0722 * srgbToLinear(b);
    }
    function parseColor(s) {
        var m = s.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?\\)/);
        if (!m) return null;
        return {r: +m[1], g: +m[2], b: +m[3], a: m[4] !== undefined ? +m[4] : 1};
    }
    var panel = document.querySelector('.filter-panel[style*="display: block"], .filter-panel[style*="display:block"]');
    if (!panel) return {error: 'no visible panel'};
    var bg = parseColor(getComputedStyle(panel).backgroundColor);
    if (!bg) return {error: 'cannot parse bg'};
    var h4 = panel.querySelector('h4');
    var textEl = h4 || panel.querySelector('.filter-option') || panel;
    var fg = parseColor(getComputedStyle(textEl).color);
    if (!fg) return {error: 'cannot parse text color'};
    var lBg = luminance(bg.r, bg.g, bg.b);
    var lFg = luminance(fg.r, fg.g, fg.b);
    var ratio = (Math.max(lBg, lFg) + 0.05) / (Math.min(lBg, lFg) + 0.05);
    return {bgAlpha: bg.a, ratio: Math.round(ratio * 100) / 100};
}
"""


def _login_planner(page: Page, live_server, project_name="筛选面板测试项目"):
    page.goto(f"{live_server.url}/admin/login/?next=/planning/demand-plan/")
    page.fill("#id_username", "fp_planner")
    page.fill("#id_password", TEST_PASSWORD)
    page.click('input[type="submit"]')
    page.wait_for_url(re.compile(r"(?!.*login)"), timeout=10000)
    if "/project/select" in page.url:
        page.click(f"text={project_name}")
        page.wait_for_url(re.compile(r"(?!.*project/select)"), timeout=10000)


@pytest.fixture
def filter_panel_test_data(db):
    from datetime import date

    from django.contrib.auth.models import Group, User

    from apps.core.models import (
        DrawingInfo,
        MaterialMaster,
        Project,
        StandardReference,
        Supplier,
        Team,
    )
    from apps.core.services.roles import ensure_roles
    from apps.planning.models import DemandPlan, DemandPlanItem, DemandPlanStatus
    from apps.procurement.models import (
        ProcurementPlan,
        ProcurementPlanItem,
        ProcurementPlanStatus,
    )

    ensure_roles()

    project = Project.objects.create(
        project_name="筛选面板测试项目",
        project_code="FP",
        status="active",
    )

    planner = User.objects.create_user(username="fp_planner", password=TEST_PASSWORD, is_staff=True)
    planner.groups.add(Group.objects.get(name="计划员"))

    supplier = Supplier.objects.create(
        supplier_name="面板测试供应商",
        contact_person="李经理",
        contact_phone="13800002222",
    )

    std = StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB 8163",
        standard_name="输送流体用无缝钢管",
    )
    mat = MaterialMaster(
        name="无缝钢管",
        spec_model="Φ159×6",
        material_texture="20",
        standard_reference=std,
        base_unit="米",
    )
    mat.save()

    team = Team.objects.create(project=project, team_name="安装一班", discipline="installation")
    drawing = DrawingInfo.objects.create(project=project, drawing_no="D-FP-001", purpose="主厂房管道")

    demand_plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        submitted_by="张工",
        entered_by=planner,
        status=DemandPlanStatus.SUBMITTED,
        submit_date="2026-01-15T10:00:00+08:00",
    )
    DemandPlanItem.objects.create(
        demand_plan=demand_plan,
        line_no=1,
        material=mat,
        qty=Decimal("100"),
        unit="米",
        need_date=date(2026, 3, 1),
    )

    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=planner,
        status=ProcurementPlanStatus.REPORTED,
        group_system_no="JT-FP-001",
    )
    plan_item = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        material=mat,
        discipline="civil",
        qty_needed_total=Decimal("100"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("100"),
        unit="米",
        line_no=1,
    )

    return {
        "project": project,
        "planner": planner,
        "supplier": supplier,
        "materials": [mat],
        "plan": plan,
        "plan_items": [plan_item],
    }


def _create_contract(filter_panel_test_data):
    from apps.core.models import DictTaxRate
    from apps.procurement.models import (
        ContractType,
        PricingMethod,
        ProcurementSource,
    )
    from apps.procurement.services.contract import create_contract

    for rate, is_default in [("13", True), ("10", False), ("9", False), ("3", False)]:
        DictTaxRate.objects.get_or_create(
            rate=Decimal(rate),
            defaults={"is_active": True, "is_default": is_default},
        )

    project = filter_panel_test_data["project"]
    planner = filter_panel_test_data["planner"]
    supplier = filter_panel_test_data["supplier"]
    plan_items = filter_panel_test_data["plan_items"]

    items_data = [
        {
            "procurement_plan_item": plan_items[0],
            "contracted_qty": Decimal("50"),
            "tax_rate": Decimal("13"),
            "unit_price_incl_tax": Decimal("100.00"),
            "remark": "测试明细",
        },
    ]
    return create_contract(
        project=project,
        user=planner,
        contract_type=ContractType.NORMAL,
        supplier=supplier,
        procurement_source=ProcurementSource.COMPANY_CENTRALIZED,
        contract_subject="面板测试合同",
        pricing_method=PricingMethod.FIXED_UNIT,
        items_data=items_data,
    )


def _open_panel_and_check(page: Page, icon_selector: str):
    """打开筛选面板，返回 {bgAlpha, ratio}。"""
    icon = page.locator(icon_selector).first
    expect(icon).to_be_visible(timeout=5000)
    icon.click()
    panel = page.locator(".filter-panel").last
    expect(panel).to_be_visible(timeout=3000)
    return page.evaluate(CONTRAST_CHECK_JS)


def _check_page(page: Page, label: str, icon_selector: str, color_scheme: str = "light"):
    page.emulate_media(color_scheme=color_scheme)
    result = _open_panel_and_check(page, icon_selector)
    assert "error" not in result, f"[{label}/{color_scheme}] {result.get('error')}"
    assert result["bgAlpha"] == 1, f"[{label}/{color_scheme}] 面板背景应不透明(alpha=1)，实际 alpha={result['bgAlpha']}"
    assert result["ratio"] >= 4.5, f"[{label}/{color_scheme}] 文字与背景对比度应>=4.5，实际={result['ratio']}"


# ---------- 需求计划列表 ----------


def test_demand_plan_list_filter_panel_light(page: Page, live_server, filter_panel_test_data):
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/planning/demand-plan/")
    page.wait_for_load_state("networkidle")
    _check_page(page, "需求计划列表", '.filter-icon[data-field="status"]', "light")


def test_demand_plan_list_filter_panel_dark(page: Page, live_server, filter_panel_test_data):
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/planning/demand-plan/")
    page.wait_for_load_state("networkidle")
    _check_page(page, "需求计划列表", '.filter-icon[data-field="status"]', "dark")


# ---------- 采购计划列表 ----------


def test_plan_list_filter_panel_light(page: Page, live_server, filter_panel_test_data):
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/")
    page.wait_for_load_state("networkidle")
    _check_page(page, "采购计划列表", '.filter-icon[data-field="status"]', "light")


def test_plan_list_filter_panel_dark(page: Page, live_server, filter_panel_test_data):
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/")
    page.wait_for_load_state("networkidle")
    _check_page(page, "采购计划列表", '.filter-icon[data-field="status"]', "dark")


# ---------- 合同列表 ----------


def test_contract_list_filter_panel_light(page: Page, live_server, filter_panel_test_data):
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/")
    page.wait_for_load_state("networkidle")
    _check_page(page, "合同列表", '.filter-icon[data-field="status"]', "light")


def test_contract_list_filter_panel_dark(page: Page, live_server, filter_panel_test_data):
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/")
    page.wait_for_load_state("networkidle")
    _check_page(page, "合同列表", '.filter-icon[data-field="status"]', "dark")


# ---------- 选择需求页 ----------


def test_select_demands_filter_panel_light(page: Page, live_server, filter_panel_test_data):
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/new/")
    page.wait_for_load_state("networkidle")
    _check_page(page, "选择需求页", '.filter-icon[data-field="discipline"]', "light")


def test_select_demands_filter_panel_dark(page: Page, live_server, filter_panel_test_data):
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/new/")
    page.wait_for_load_state("networkidle")
    _check_page(page, "选择需求页", '.filter-icon[data-field="discipline"]', "dark")


# ---------- 合同新建 ----------


def test_contract_new_filter_panel_light(page: Page, live_server, filter_panel_test_data):
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle")
    _check_page(page, "合同新建", '.filter-icon[data-field="plan_no"]', "light")


def test_contract_new_filter_panel_dark(page: Page, live_server, filter_panel_test_data):
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle")
    _check_page(page, "合同新建", '.filter-icon[data-field="plan_no"]', "dark")


# ---------- 合同修改 ----------


def test_contract_edit_filter_panel_light(page: Page, live_server, filter_panel_test_data):
    contract = _create_contract(filter_panel_test_data)
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_load_state("networkidle")
    _check_page(page, "合同修改", '.filter-icon[data-field="plan_no"]', "light")


def test_contract_edit_filter_panel_dark(page: Page, live_server, filter_panel_test_data):
    contract = _create_contract(filter_panel_test_data)
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_load_state("networkidle")
    _check_page(page, "合同修改", '.filter-icon[data-field="plan_no"]', "dark")
