"""E2E：合同列表页"无合同号""无集团系统采购编号"的列筛选（真实浏览器）。"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from apps.core.models import Supplier
from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementContract,
    ProcurementSource,
)
from apps.procurement.services.column_filters import (
    EMPTY_CONTRACT_NO_LABEL,
    EMPTY_FILTER_VALUE,
    EMPTY_GROUP_NO_LABEL,
)
from tests.e2e.conftest import login, select_project

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def two_contracts(e2e_project, e2e_planner):
    """一份合同号和集团编号都填了，另一份两个都没填。"""
    supplier = Supplier.objects.create(supplier_name="合同筛选供应商")
    full = ProcurementContract.objects.create(
        project=e2e_project,
        created_by=e2e_planner,
        contract_type=ContractType.NORMAL,
        supplier=supplier,
        procurement_source=ProcurementSource.PROJECT_SELF,
        contract_subject="填全了的合同",
        pricing_method=PricingMethod.FIXED_UNIT,
        contract_no="HT-E2E-FULL",
        group_system_purchase_no="JT-E2E-001",
    )
    empty = ProcurementContract.objects.create(
        project=e2e_project,
        created_by=e2e_planner,
        contract_type=ContractType.NORMAL,
        supplier=supplier,
        procurement_source=ProcurementSource.PROJECT_SELF,
        contract_subject="没填编号的合同",
        pricing_method=PricingMethod.FIXED_UNIT,
    )
    return {"full": full, "empty": empty}


def _goto_list(page: Page, live_server):
    login(page, live_server, "e2e_planner", next_url="/procurement/contract/")
    select_project(page, live_server, "E2E测试项目")
    page.goto(f"{live_server.url}/procurement/contract/")
    page.wait_for_load_state("networkidle", timeout=15000)


def _open_panel(page: Page, field: str):
    page.locator(f'.filter-icon[data-field="{field}"]').click()
    panel = page.locator(f'.filter-panel[data-filter-panel="{field}"]')
    panel.wait_for(state="visible", timeout=10000)
    page.wait_for_load_state("networkidle", timeout=15000)
    page.wait_for_timeout(500)
    expect(panel).to_be_visible()
    return panel


def _option_labels(panel) -> list[str]:
    labels = panel.locator(".filter-checkbox-list label")
    return [(labels.nth(i).text_content() or "").strip() for i in range(labels.count())]


def _rows(page: Page) -> list[str]:
    rows = page.locator("table").first.locator("tbody tr")
    return [(rows.nth(i).text_content() or "").strip() for i in range(rows.count())]


def test_group_no_panel_has_empty_option(page: Page, live_server, e2e_project, e2e_planner, two_contracts):
    """集团系统采购编号下拉里要有"无集团系统采购编号"，勾选后只剩没填的那份合同。"""
    _goto_list(page, live_server)
    assert len(_rows(page)) == 2

    panel = _open_panel(page, "group_system_purchase_no")
    labels = _option_labels(panel)
    assert EMPTY_GROUP_NO_LABEL in labels, f"下拉里应该有『{EMPTY_GROUP_NO_LABEL}』，实际：{labels}"
    assert "JT-E2E-001" in labels

    panel.locator(f'.filter-checkbox-list input[value="{EMPTY_FILTER_VALUE}"]').check()
    panel.locator(".filter-apply").click()
    page.wait_for_load_state("networkidle", timeout=15000)

    rows = _rows(page)
    assert len(rows) == 1, f"应只剩没填集团编号的合同，实际：{rows}"
    assert two_contracts["empty"].system_no in rows[0]
    expect(page.locator(".active-filter-tag").first).to_contain_text(EMPTY_GROUP_NO_LABEL)


def test_contract_no_panel_has_empty_option(page: Page, live_server, e2e_project, e2e_planner, two_contracts):
    """合同号下拉里要有"无合同号"。"""
    _goto_list(page, live_server)

    panel = _open_panel(page, "contract_no")
    labels = _option_labels(panel)
    assert EMPTY_CONTRACT_NO_LABEL in labels, f"下拉里应该有『{EMPTY_CONTRACT_NO_LABEL}』，实际：{labels}"
    assert "HT-E2E-FULL" in labels

    panel.locator(f'.filter-checkbox-list input[value="{EMPTY_FILTER_VALUE}"]').check()
    panel.locator(".filter-apply").click()
    page.wait_for_load_state("networkidle", timeout=15000)

    rows = _rows(page)
    assert len(rows) == 1
    assert two_contracts["empty"].system_no in rows[0]
