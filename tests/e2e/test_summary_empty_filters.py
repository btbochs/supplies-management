"""E2E：采购汇总页"无采购计划""无集团编号"两种行的列筛选（真实浏览器）。"""

from __future__ import annotations

from decimal import Decimal

import pytest
from playwright.sync_api import Page, expect

from apps.core.models import (
    DictMaterialTexture,
    MaterialMaster,
    MaterialVariety,
    Supplier,
)
from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementContract,
    ProcurementContractItem,
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanStatus,
    ProcurementSource,
    TeamDiscipline,
)
from tests.e2e.conftest import login, select_project

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def _make_material(name: str, spec: str, unit: str) -> MaterialMaster:
    variety = MaterialVariety.objects.create(name=name, spec_model=spec, base_unit=unit)
    texture, _ = DictMaterialTexture.objects.get_or_create(texture_name="20")
    material = MaterialMaster(variety=variety, material_texture=texture)
    material.save()
    return material


def _make_contract_item(project, user, supplier, material, plan_item=None):
    contract = ProcurementContract.objects.create(
        project=project,
        created_by=user,
        contract_type=ContractType.NORMAL,
        supplier=supplier,
        procurement_source=ProcurementSource.PROJECT_SELF,
        contract_subject="E2E汇总合同",
        pricing_method=PricingMethod.FIXED_UNIT,
        contract_no=f"HT-E2E-{material.variety.name}",
    )
    ProcurementContractItem.objects.create(
        contract=contract,
        procurement_plan_item=plan_item,
        line_no=1,
        material=material,
        discipline=TeamDiscipline.CIVIL,
        contracted_qty=Decimal("10"),
        unit=material.variety.base_unit,
        unit_price_incl_tax=Decimal("100.00"),
        tax_rate=Decimal("13"),
    )
    return contract


@pytest.fixture
def summary_rows(e2e_project, e2e_planner):
    """一行有采购计划和集团编号，一行无采购计划。"""
    supplier = Supplier.objects.create(supplier_name="汇总供应商")
    mat_pipe = _make_material("无缝钢管", "Φ159×6", "kg")
    mat_plate = _make_material("钢板", "δ10", "kg")

    plan = ProcurementPlan.objects.create(
        project=e2e_project,
        created_by=e2e_planner,
        status=ProcurementPlanStatus.REPORTED,
        group_system_no="JT-E2E-001",
    )
    plan_item = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        line_no=1,
        material=mat_pipe,
        discipline=TeamDiscipline.CIVIL,
        qty_needed_total=Decimal("10"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("10"),
        unit="kg",
    )
    _make_contract_item(e2e_project, e2e_planner, supplier, mat_pipe, plan_item=plan_item)
    _make_contract_item(e2e_project, e2e_planner, supplier, mat_plate, plan_item=None)
    return {"plan": plan, "mat_pipe": mat_pipe, "mat_plate": mat_plate}


def _open_panel(page: Page, field: str):
    """打开列筛选面板。

    先把筛选图标滚进视口再点：页面滚动会触发 ColumnFilter 的 scroll 处理
    （滚动就关闭面板），如果让 click 自己去滚动，面板会在打开后立刻被关掉。
    """
    icon = page.locator(f'.filter-icon[data-field="{field}"]')
    icon.scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    icon.click()
    panel = page.locator(f'.filter-panel[data-filter-panel="{field}"]')
    panel.wait_for(state="visible", timeout=10000)
    page.wait_for_load_state("networkidle", timeout=15000)
    page.wait_for_timeout(500)
    expect(panel).to_be_visible()
    return panel


def _option_labels(panel) -> list[str]:
    labels = panel.locator(".filter-checkbox-list label")
    return [(labels.nth(i).text_content() or "").strip() for i in range(labels.count())]


def _goto_summary(page: Page, live_server):
    login(page, live_server, "e2e_planner", next_url="/procurement/summary/")
    select_project(page, live_server, "E2E测试项目")
    page.goto(f"{live_server.url}/procurement/summary/")
    page.wait_for_load_state("networkidle", timeout=15000)


def _body_rows(page: Page):
    rows = page.locator("table").first.locator("tbody tr")
    texts = []
    for i in range(rows.count()):
        text = (rows.nth(i).text_content() or "").strip()
        if text and "暂无数据" not in text:
            texts.append(text)
    return texts


def test_plan_no_panel_has_no_plan_option(page: Page, live_server, e2e_project, e2e_planner, summary_rows):
    """采购计划编号下拉里要有"无采购计划"，勾选后只剩无计划那一行。"""
    _goto_summary(page, live_server)
    assert len(_body_rows(page)) == 2

    panel = _open_panel(page, "plan_no")
    labels = _option_labels(panel)
    assert "无采购计划" in labels, f"下拉里应该有『无采购计划』，实际：{labels}"
    assert summary_rows["plan"].plan_no in labels

    panel.locator('.filter-checkbox-list input[value="__no_plan__"]').check()
    panel.locator(".filter-apply").click()
    page.wait_for_load_state("networkidle", timeout=15000)

    rows = _body_rows(page)
    assert len(rows) == 1, f"应只剩无采购计划的一行，实际：{rows}"
    assert "钢板" in rows[0]
    assert "无采购计划" in rows[0]

    tags = page.locator(".active-filter-tag")
    expect(tags.first).to_contain_text("无采购计划")


def test_group_no_panel_has_no_group_option(page: Page, live_server, e2e_project, e2e_planner, summary_rows):
    """集团编号下拉里要有"无集团编号"，勾选后只剩没有集团编号的行。"""
    _goto_summary(page, live_server)

    panel = _open_panel(page, "group_system_no")
    labels = _option_labels(panel)
    assert "无集团编号" in labels, f"下拉里应该有『无集团编号』，实际：{labels}"
    assert "JT-E2E-001" in labels

    panel.locator('.filter-checkbox-list input[value="__no_group__"]').check()
    panel.locator(".filter-apply").click()
    page.wait_for_load_state("networkidle", timeout=15000)

    rows = _body_rows(page)
    assert len(rows) == 1, f"应只剩无集团编号的一行，实际：{rows}"
    assert "钢板" in rows[0]


def test_group_no_panel_real_value_still_works(page: Page, live_server, e2e_project, e2e_planner, summary_rows):
    """选真实集团编号仍然只筛出对应行（不能被新选项影响）。"""
    _goto_summary(page, live_server)

    panel = _open_panel(page, "group_system_no")
    panel.locator('.filter-checkbox-list input[value="JT-E2E-001"]').check()
    panel.locator(".filter-apply").click()
    page.wait_for_load_state("networkidle", timeout=15000)

    rows = _body_rows(page)
    assert len(rows) == 1
    assert "无缝钢管" in rows[0]
