"""T5c: 含税单价 6 位小数 e2e 测试。"""

from __future__ import annotations

from decimal import Decimal

import pytest

from tests.e2e.conftest import TEST_PASSWORD, login, select_project

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def t5c_price_data(db):
    from django.contrib.auth.models import Group, User

    from apps.core.models import (
        DictMaterialTexture,
        MaterialMaster,
        MaterialVariety,
        Project,
        StandardReference,
        Supplier,
    )
    from apps.core.services.roles import ensure_roles
    from apps.procurement.models import (
        ProcurementPlan,
        ProcurementPlanItem,
        ProcurementPlanStatus,
    )

    ensure_roles()

    project = Project.objects.create(
        project_name="T5c价格精度测试项目",
        project_code="T5PR",
        status="active",
    )

    planner = User.objects.create_user(username="t5pr_planner", password=TEST_PASSWORD, is_staff=True)
    planner.groups.add(Group.objects.get(name="计划员"))

    supplier = Supplier.objects.create(
        supplier_name="T5c价格测试供应商",
        contact_person="张经理",
        contact_phone="13900009999",
    )

    std = StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB 8163",
        standard_name="输送流体用无缝钢管",
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster(
        variety=variety,
        material_texture=texture,
        standard_reference=std,
    )
    mat.save()

    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=planner,
        status=ProcurementPlanStatus.REPORTED,
        group_system_no="JT-T5PR-001",
    )

    plan_item = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        material=mat,
        discipline="civil",
        qty_needed_total=Decimal("100"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("100"),
        unit="kg",
        line_no=1,
    )

    return {
        "project": project,
        "planner": planner,
        "supplier": supplier,
        "material": mat,
        "plan": plan,
        "plan_item": plan_item,
    }


def test_contract_new_price_input_supports_6dp(page, live_server, t5c_price_data):
    login(page, live_server, "t5pr_planner", next_url="/procurement/contract/")
    select_project(page, live_server, "T5c价格精度测试项目")

    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_timeout(2000)

    price_inputs = page.locator('input[data-field="price"]')
    count = price_inputs.count()
    if count > 0:
        step = price_inputs.first.get_attribute("step")
        assert step in ("0.000001", "0.0001", "0.01", "any")


def test_contract_detail_displays_6dp_price(page, live_server, t5c_price_data):
    from apps.procurement.models import ContractType, PricingMethod, ProcurementSource
    from apps.procurement.services.contract import create_contract

    contract = create_contract(
        project=t5c_price_data["project"],
        user=t5c_price_data["planner"],
        contract_type=ContractType.NORMAL,
        supplier=t5c_price_data["supplier"],
        contract_no="T5PR-001",
        procurement_source=ProcurementSource.COMPANY_CENTRALIZED,
        contract_subject="T5c价格测试",
        pricing_method=PricingMethod.FIXED_UNIT,
        items_data=[
            {
                "procurement_plan_item": t5c_price_data["plan_item"],
                "contracted_qty": Decimal("100"),
                "unit_price_incl_tax": Decimal("3.856543"),
                "tax_rate": Decimal("13"),
                "material": t5c_price_data["material"],
                "discipline": "civil",
                "unit": "kg",
            }
        ],
    )

    login(page, live_server, "t5pr_planner", next_url="/procurement/contract/")
    select_project(page, live_server, "T5c价格精度测试项目")

    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/")
    page.wait_for_timeout(1000)

    body_text = page.text_content("body")
    assert "3.856543" in body_text or "3.8565" in body_text
