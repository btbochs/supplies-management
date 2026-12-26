"""T5b Step 2B: 采购合同列表、编辑、作废 e2e 测试。"""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.core.models import Supplier
from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementSource,
)
from apps.procurement.services.contract import create_contract
from tests.e2e.conftest import login, select_project

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def _login_planner(page, live_server, username="ct_planner", project_name="合同测试项目"):
    login(page, live_server, username, next_url="/procurement/contract/")
    select_project(page, live_server, project_name)


def _ensure_tax_rates():
    from apps.core.models import DictTaxRate

    for rate, is_default in [("13", True), ("10", False), ("9", False), ("3", False)]:
        DictTaxRate.objects.get_or_create(
            rate=Decimal(rate),
            defaults={"is_active": True, "is_default": is_default},
        )


def _create_contract(contract_test_data, qty: Decimal, plan_item_index: int = 0, *, supplier=None):
    _ensure_tax_rates()
    project = contract_test_data["project"]
    planner = contract_test_data["planner"]
    plan_item = contract_test_data["plan_items"][plan_item_index]
    sup = supplier or contract_test_data["supplier"]
    items_data = [
        {
            "procurement_plan_item": plan_item,
            "contracted_qty": qty,
            "tax_rate": Decimal("13"),
            "unit_price_incl_tax": Decimal("10.00"),
        }
    ]
    contract = create_contract(
        project=project,
        user=planner,
        contract_type=ContractType.NORMAL,
        supplier=sup,
        procurement_source=ProcurementSource.COMPANY_CENTRALIZED,
        contract_subject="测试合同标的",
        pricing_method=PricingMethod.FIXED_UNIT,
        items_data=items_data,
    )
    return contract


def test_edit_qty_updates_pending_purchase(page, live_server, contract_test_data):
    contract = _create_contract(contract_test_data, Decimal("50"))

    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/")
    page.wait_for_selector("text=合同详情", timeout=10000)

    page.click("text=修改")
    page.wait_for_selector("text=修改采购合同", timeout=10000)

    page.wait_for_selector('#contractItemsBody [data-field="qty"]', timeout=10000)
    qty_input = page.locator('#contractItemsBody [data-field="qty"]').first
    qty_input.click(click_count=3)
    page.keyboard.type("80", delay=50)
    page.keyboard.press("Tab")
    page.wait_for_timeout(500)

    page.evaluate("""
        var items = window.ContractNew.getContractItems();
        var data = items.map(function(item) {
            var obj = {
                contracted_qty: item.contractedQty,
                unit_price_incl_tax: item.unitPriceInclTax,
                tax_rate: item.taxRate,
                remark: item.remark || ""
            };
            if (item.planItemId) {
                obj.procurement_plan_item_id = item.planItemId;
            } else {
                obj.material_id = item.materialId || "";
                obj.discipline = item.discipline || "";
            }
            return obj;
        });
        document.getElementById('itemsJson').value = JSON.stringify(data);
        document.getElementById('confirmedField').value = '0';
        document.getElementById('contractForm').submit();
    """)
    page.wait_for_load_state("networkidle", timeout=15000)
    page.wait_for_url("**/procurement/contract/*/", timeout=30000)

    page.wait_for_selector("text=合同详情", timeout=10000)
    qty_cells = page.locator(".data-table tbody tr td:nth-child(5)")
    assert qty_cells.count() > 0
    qty_text = qty_cells.first.text_content().strip()
    assert qty_text in ("80", "80.0000"), f"详情页应显示新数量 80，实际: {qty_text}"

    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle", timeout=10000)

    plan_rows = page.query_selector_all("tr.plan-row")
    pending_values = []
    found = False
    for row in plan_rows:
        cells = row.query_selector_all("td")
        if len(cells) >= 10:
            pending_text = cells[-1].text_content().strip()
            pending_values.append(pending_text)
            if pending_text in ("20", "20.0000"):
                found = True
    assert found, f"采购计划明细的待采购数量应为 20，实际待采购值: {pending_values}"


def test_leave_edit_without_saving(page, live_server, contract_test_data):
    contract = _create_contract(contract_test_data, Decimal("50"))

    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_selector("text=修改采购合同", timeout=10000)

    page.wait_for_selector('[data-field="qty"]', timeout=10000)
    qty_input = page.locator('[data-field="qty"]').first
    qty_input.click()
    qty_input.fill("999")
    qty_input.press("Tab")
    page.wait_for_timeout(500)

    page.goto(f"{live_server.url}/procurement/contract/")
    page.wait_for_load_state("networkidle", timeout=10000)

    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/")
    page.wait_for_selector("text=合同详情", timeout=10000)

    item_cells = page.locator(".data-table tbody td").all_text_contents()
    qty_found = False
    for text in item_cells:
        stripped = text.strip()
        if stripped == "50" or stripped == "50.0000":
            qty_found = True
            break
    assert qty_found, f"未保存修改后，数量应仍为 50，实际明细：{item_cells}"


def test_void_releases_plan_items_for_new_contract(page, live_server, contract_test_data):
    contract = _create_contract(contract_test_data, Decimal("100"))

    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/")
    page.wait_for_selector("text=合同详情", timeout=10000)

    page.click("text=作废")
    page.wait_for_selector("#voidModal", state="visible", timeout=5000)

    page.fill('#voidModal textarea[name="void_reason"]', "录入错误")

    page.click('#voidModal button[type="submit"]')
    page.wait_for_load_state("networkidle", timeout=15000)

    page.wait_for_selector("text=已作废", timeout=10000)
    expect_text = page.locator("body").text_content()
    assert "已作废" in expect_text
    assert "录入错误" in expect_text

    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle", timeout=10000)

    plan_rows = page.query_selector_all("tr.plan-row")
    assert len(plan_rows) >= 1, "作废合同后，采购计划明细应重新出现在可选列表中"


def test_contract_list_two_column_filter(page, live_server, contract_test_data):
    _ensure_tax_rates()
    project = contract_test_data["project"]
    planner = contract_test_data["planner"]

    supplier_b = Supplier.objects.create(
        supplier_name="测试供应商B",
        contact_person="李经理",
        contact_phone="13800002222",
    )
    supplier_c = Supplier.objects.create(
        supplier_name="测试供应商C",
        contact_person="王经理",
        contact_phone="13800003333",
    )

    sources = [
        ProcurementSource.COMPANY_CENTRALIZED,
        ProcurementSource.COMPANY_ENTRUSTED,
        ProcurementSource.PROJECT_SELF,
    ]
    suppliers = [contract_test_data["supplier"], supplier_b, supplier_c]

    plan_item = contract_test_data["plan_items"][0]
    for i, (src, sup) in enumerate(zip(sources, suppliers, strict=True)):
        item_data = {
            "procurement_plan_item": plan_item if i == 0 else None,
            "contracted_qty": Decimal("10"),
            "tax_rate": Decimal("13"),
            "unit_price_incl_tax": Decimal("5.00"),
        }
        if item_data["procurement_plan_item"] is None:
            item_data.pop("procurement_plan_item")
            item_data["material"] = contract_test_data["materials"][0]
            item_data["discipline"] = "civil"
            item_data["unit"] = "米"
        create_contract(
            project=project,
            user=planner,
            contract_type=ContractType.NORMAL,
            supplier=sup,
            procurement_source=src,
            contract_subject=f"筛选测试合同{i + 1}",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[item_data],
        )

    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/contract/")
    page.wait_for_selector("table tbody tr", timeout=10000)

    initial_rows = page.locator("table tbody tr").count()
    assert initial_rows == 3, f"初始应有 3 行合同，实际 {initial_rows}"

    page.click('.filter-icon[data-field="procurement_source"]')
    source_panel = page.locator('.filter-panel[data-filter-panel="procurement_source"]')
    source_panel.wait_for(state="visible", timeout=5000)

    source_checkboxes = source_panel.locator('.filter-checkbox-list input[type="checkbox"]')
    source_checkboxes.nth(0).check()
    source_panel.locator(".filter-apply").click()
    page.wait_for_load_state("networkidle", timeout=10000)

    after_source_rows = page.locator("table tbody tr").count()
    assert after_source_rows < initial_rows, f"筛选采购来源后行数应减少，初始 {initial_rows}，当前 {after_source_rows}"

    page.click('.filter-icon[data-field="supplier"]')
    supplier_panel = page.locator('.filter-panel[data-filter-panel="supplier"]')
    supplier_panel.wait_for(state="visible", timeout=5000)

    supplier_checkboxes = supplier_panel.locator('.filter-checkbox-list input[type="checkbox"]')
    supplier_checkboxes.nth(0).check()
    supplier_panel.locator(".filter-apply").click()
    page.wait_for_load_state("networkidle", timeout=10000)

    after_supplier_rows = page.locator("table tbody tr").count()
    assert after_supplier_rows <= after_source_rows, (
        f"叠加供方筛选后行数应进一步减少或不变，筛选来源后 {after_source_rows}，当前 {after_supplier_rows}"
    )

    page.click(".clear-all-filters")
    page.wait_for_load_state("networkidle", timeout=10000)

    final_rows = page.locator("table tbody tr").count()
    assert final_rows == initial_rows, f"清除筛选后应恢复所有行，初始 {initial_rows}，当前 {final_rows}"
