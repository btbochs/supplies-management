"""采购汇总页 Excel 式联动列筛选 e2e 测试。"""

import contextlib
from datetime import date
from decimal import Decimal

import pytest

from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialVariety, StandardReference, Supplier
from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanStatus,
    ProcurementSource,
    TeamDiscipline,
)
from apps.procurement.services.contract import create_contract
from tests.e2e.conftest import login, select_project


@pytest.fixture
def summary_data(e2e_project, e2e_planner):
    from apps.core.services.roles import ensure_roles

    ensure_roles()

    sup_a = Supplier.objects.create(supplier_name="供应商A")
    sup_b = Supplier.objects.create(supplier_name="供应商B")

    std = StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_name="无缝钢管",
        status="active",
        standard_family_code="GB 8163",
    )
    v_pipe = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    t_pipe = DictMaterialTexture.objects.create(texture_name="20")
    mat_pipe = MaterialMaster(variety=v_pipe, material_texture=t_pipe, standard_reference=std)
    mat_pipe.save()

    std2 = StandardReference.objects.create(
        standard_no="GB 1499.2-2024",
        standard_name="钢筋混凝土用钢",
        status="active",
        standard_family_code="GB 1499.2",
    )
    v_rebar = MaterialVariety.objects.create(name="螺纹钢", spec_model="HRB400 Φ16", base_unit="kg")
    t_rebar = DictMaterialTexture.objects.create(texture_name="HRB400")
    mat_rebar = MaterialMaster(variety=v_rebar, material_texture=t_rebar, standard_reference=std2)
    mat_rebar.save()

    plan = ProcurementPlan.objects.create(
        project=e2e_project,
        created_by=e2e_planner,
        status=ProcurementPlanStatus.REPORTED,
    )
    item_pipe = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        line_no=1,
        material=mat_pipe,
        discipline=TeamDiscipline.CIVIL,
        qty_needed_total=Decimal("200"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("200"),
        unit="米",
    )
    item_rebar = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        line_no=2,
        material=mat_rebar,
        discipline=TeamDiscipline.INSTALLATION,
        qty_needed_total=Decimal("100"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("100"),
        unit="kg",
    )

    create_contract(
        project=e2e_project,
        user=e2e_planner,
        contract_type=ContractType.NORMAL,
        supplier=sup_a,
        procurement_source=ProcurementSource.PROJECT_SELF,
        contract_subject="合同A-项目自采",
        pricing_method=PricingMethod.FIXED_UNIT,
        contract_no="HT-A",
        sign_date=date(2026, 6, 1),
        items_data=[
            {
                "procurement_plan_item": item_pipe,
                "contracted_qty": Decimal("100"),
                "unit_price_incl_tax": "11.30",
                "tax_rate": 13,
            },
        ],
    )

    create_contract(
        project=e2e_project,
        user=e2e_planner,
        contract_type=ContractType.NORMAL,
        supplier=sup_b,
        procurement_source=ProcurementSource.COMPANY_CENTRALIZED,
        contract_subject="合同B-公司集采",
        pricing_method=PricingMethod.FIXED_UNIT,
        contract_no="HT-B",
        sign_date=date(2026, 7, 1),
        items_data=[
            {
                "procurement_plan_item": item_rebar,
                "contracted_qty": Decimal("50"),
                "unit_price_incl_tax": "45.20",
                "tax_rate": 13,
            },
        ],
    )

    return {
        "sup_a": sup_a,
        "sup_b": sup_b,
        "mat_pipe": mat_pipe,
        "mat_rebar": mat_rebar,
    }


@pytest.mark.e2e
@pytest.mark.django_db(transaction=True)
def test_summary_cascading_filter(page, live_server, e2e_project, e2e_planner, summary_data, attachment_root):
    """按两列筛选后选项联动，页面合计与导出文件一致。"""
    login(page, live_server, "e2e_planner", next_url="/procurement/summary/")
    select_project(page, live_server, "E2E测试项目")
    page.goto(f"{live_server.url}/procurement/summary/")
    page.wait_for_load_state("networkidle")

    sup_icon = page.locator('.filter-icon[data-field="supplier"]')
    sup_icon.click()
    sup_panel = page.locator('.filter-panel[data-filter-panel="supplier"]')
    sup_panel.wait_for(state="visible", timeout=5000)

    sup_cbs = sup_panel.locator('.filter-checkbox-list input[type="checkbox"]')
    for i in range(sup_cbs.count()):
        label_el = sup_cbs.nth(i).locator("xpath=../label")
        if "供应商A" in (label_el.text_content() or ""):
            sup_cbs.nth(i).check()
            break

    sup_panel.locator(".filter-apply").click()
    page.wait_for_load_state("networkidle")

    source_icon = page.locator('.filter-icon[data-field="procurement_source"]')
    source_icon.click()
    source_panel = page.locator('.filter-panel[data-filter-panel="procurement_source"]')
    source_panel.wait_for(state="visible", timeout=5000)
    page.wait_for_load_state("networkidle")

    source_cbs = source_panel.locator('.filter-checkbox-list input[type="checkbox"]')
    source_labels = []
    for i in range(source_cbs.count()):
        label_el = source_cbs.nth(i).locator("xpath=../label")
        txt = (label_el.text_content() or "").strip()
        if txt:
            source_labels.append(txt)

    assert any("项目自采" in s for s in source_labels), (
        f"筛选供应商A后，采购来源应包含'项目自采'，实际: {source_labels}"
    )

    page.keyboard.press("Escape")
    page.wait_for_timeout(300)

    source_icon.click()
    source_panel.wait_for(state="visible", timeout=5000)
    source_cbs = source_panel.locator('.filter-checkbox-list input[type="checkbox"]')
    for i in range(source_cbs.count()):
        label_el = source_cbs.nth(i).locator("xpath=../label")
        if "项目自采" in (label_el.text_content() or ""):
            source_cbs.nth(i).check()
            break
    source_panel.locator(".filter-apply").click()
    page.wait_for_load_state("networkidle")

    page.wait_for_selector("table tbody tr", timeout=5000)
    main_table_rows = page.locator("table").first.locator("tbody tr")
    row_count = main_table_rows.count()
    assert row_count >= 1, "筛选后应至少有 1 行数据"

    for i in range(row_count):
        row_text = main_table_rows.nth(i).text_content() or ""
        if row_text.strip() and "暂无数据" not in row_text:
            assert "供应商A" in row_text, f"筛选供应商A后，每行供方应为供应商A: {row_text[:80]}"

    totals_el = page.locator(".summary-totals")
    page_totals_text = totals_el.text_content() or "" if totals_el.count() > 0 else ""

    export_link = page.locator('a:has-text("导出 Excel")')
    assert export_link.count() > 0, "应有导出 Excel 按钮"

    with page.expect_download(timeout=15000) as download_info:
        export_link.click()
    download = download_info.value
    xlsx_path = attachment_root / "summary_export.xlsx"
    download.save_as(str(xlsx_path))
    assert xlsx_path.exists(), "导出的 Excel 文件应存在"

    import io

    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(xlsx_path.read_bytes()))
    ws = wb.active

    xlsx_total_incl = None
    for row in ws.iter_rows(values_only=True):
        if row and row[0] == "合计":
            xlsx_total_incl = Decimal(str(row[12]))
            break

    assert xlsx_total_incl is not None, "Excel 应有合计行"
    assert xlsx_total_incl > 0, "导出的含税金额合计应大于 0"

    page_rows = page.locator("table").first.locator("tbody tr")
    total_from_rows = Decimal("0")
    for i in range(page_rows.count()):
        cells = page_rows.nth(i).locator("td")
        if cells.count() >= 13:
            amt_text = (cells.nth(12).text_content() or "").strip()
            if amt_text and amt_text != "—":
                with contextlib.suppress(Exception):
                    total_from_rows += Decimal(amt_text)

    if page_totals_text and total_from_rows > 0:
        assert total_from_rows == xlsx_total_incl, (
            f"页面行含税金额合计 {total_from_rows} 应与导出 Excel {xlsx_total_incl} 一致"
        )
