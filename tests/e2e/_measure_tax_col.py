import pytest
from playwright.sync_api import Page

from tests.e2e.conftest import TEST_PASSWORD, login, select_project

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def measure_data(db):
    from decimal import Decimal

    from django.contrib.auth.models import Group, User

    from apps.core.models import DictTaxRate, MaterialMaster, Project, StandardReference, Supplier
    from apps.core.services.roles import ensure_roles
    from apps.procurement.models import (
        ContractType,
        PricingMethod,
        ProcurementPlan,
        ProcurementPlanItem,
        ProcurementPlanStatus,
        ProcurementSource,
    )
    from apps.procurement.services.contract import create_contract

    ensure_roles()
    project = Project.objects.create(project_name="测量项目", project_code="MS", status="active")
    planner = User.objects.create_user(username="ms_planner", password=TEST_PASSWORD, is_staff=True)
    planner.groups.add(Group.objects.get(name="计划员"))
    supplier = Supplier.objects.create(supplier_name="测量供应商")
    std = StandardReference.objects.create(
        standard_no="GB/T 8163-2018", standard_family_code="GB 8163", standard_name="test"
    )
    mat = MaterialMaster(
        name="钢管", spec_model="Φ159×6", material_texture="20", standard_reference=std, base_unit="米"
    )
    mat.save()
    for rate, is_default in [("13", True), ("10", False), ("9", False), ("3", False)]:
        DictTaxRate.objects.get_or_create(rate=Decimal(rate), defaults={"is_active": True, "is_default": is_default})
    plan = ProcurementPlan.objects.create(
        project=project, created_by=planner, status=ProcurementPlanStatus.REPORTED, group_system_no="JT-MS-001"
    )
    pi = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        material=mat,
        discipline="civil",
        qty_needed_total=Decimal("100"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("100"),
        unit="米",
        line_no=1,
    )
    contract = create_contract(
        project=project,
        user=planner,
        contract_type=ContractType.NORMAL,
        supplier=supplier,
        procurement_source=ProcurementSource.COMPANY_CENTRALIZED,
        contract_subject="test",
        pricing_method=PricingMethod.FIXED_UNIT,
        items_data=[
            {
                "procurement_plan_item": pi,
                "contracted_qty": Decimal("50"),
                "tax_rate": Decimal("13"),
                "unit_price_incl_tax": Decimal("100.00"),
            }
        ],
    )
    return {"project": project, "planner": planner, "contract": contract}


def test_measure_tax_column(page: Page, live_server, measure_data):
    login(page, live_server, "ms_planner", next_url="/procurement/contract/")
    select_project(page, live_server, "测量项目")
    contract = measure_data["contract"]
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("#contractItemsBody tr", timeout=10000)
    page.wait_for_timeout(1000)
    info = page.evaluate("""() => {
        var sel = document.querySelector('#contractItemsBody tr:first-child select[data-field="tax"]');
        var td = sel ? sel.closest('td') : null;
        var th = document.querySelector('#contractItemsTable thead tr th:nth-child(7)');
        return {
            selectWidth: sel ? sel.offsetWidth : null,
            tdWidth: td ? td.offsetWidth : null,
            thWidth: th ? th.offsetWidth : null,
            thMinWidth: th ? getComputedStyle(th).minWidth : null,
            selectMinWidth: sel ? getComputedStyle(sel).minWidth : null,
        };
    }""")
    print(f"\n=== MEASURE RESULT: {info} ===")
    raise AssertionError(f"Measure complete: {info}")
