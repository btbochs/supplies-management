"""E2E: 采购计划详情页展开按钮功能（Playwright 真实浏览器）。"""

from __future__ import annotations

import re
from decimal import Decimal

import pytest
from playwright.sync_api import Page, expect

TEST_PASSWORD = "e2e_test_pass_2026"


def login_planner(page: Page, live_server, project_name: str = "展开测试项目"):
    page.goto(f"{live_server.url}/admin/login/?next=/procurement/plan/")
    page.fill("#id_username", "expand_planner")
    page.fill("#id_password", TEST_PASSWORD)
    page.click('input[type="submit"]')
    page.wait_for_url(re.compile(r"(?!.*login)"), timeout=10000)
    if "/project/select" in page.url:
        page.click(f"text={project_name}")
        page.wait_for_url(re.compile(r"(?!.*project/select)"), timeout=10000)


@pytest.fixture
def expand_test_data(db):
    """采购计划展开按钮测试数据。"""
    from django.contrib.auth.models import Group, User

    from apps.core.models import (
        DictMaterialTexture,
        DrawingInfo,
        MaterialMaster,
        MaterialVariety,
        Project,
        StandardReference,
        Supplier,
        Team,
    )
    from apps.core.services.roles import ensure_roles
    from apps.planning.models import DemandPlan, DemandPlanItem
    from apps.procurement.models import (
        ProcurementContract,
        ProcurementContractItem,
        ProcurementPlan,
        ProcurementPlanItem,
        ProcurementPlanItemDemandLink,
        ProcurementPlanStatus,
    )

    ensure_roles()

    project = Project.objects.create(
        project_name="展开测试项目",
        project_code="EXP",
        status="active",
    )

    planner = User.objects.create_user(username="expand_planner", password=TEST_PASSWORD, is_staff=True)
    planner.groups.add(Group.objects.get(name="计划员"))

    team = Team.objects.create(project=project, team_name="安装一班", discipline="installation")

    drawing = DrawingInfo.objects.create(project=project, drawing_no="D-EXP-001", purpose="主厂房管道")

    std = StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB 8163",
        standard_name="输送流体用无缝钢管",
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster(variety=variety, material_texture=texture, standard_reference=std)
    mat.save()

    supplier = Supplier.objects.create(
        supplier_name="测试供应商",
        contact_person="张经理",
        contact_phone="13800001111",
    )

    demand_plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        submitted_by=planner,
        entered_by=planner,
        status="submitted",
    )
    demand_item = DemandPlanItem.objects.create(
        demand_plan=demand_plan,
        material=mat,
        qty=Decimal("100"),
        need_date="2026-06-01",
        line_no=1,
    )

    proc_plan = ProcurementPlan.objects.create(
        project=project,
        created_by=planner,
        status=ProcurementPlanStatus.REPORTED,
    )

    plan_item = ProcurementPlanItem.objects.create(
        procurement_plan=proc_plan,
        material=mat,
        discipline="installation",
        qty_needed_total=Decimal("100"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("100"),
        unit="米",
        line_no=1,
    )

    ProcurementPlanItemDemandLink.objects.create(
        procurement_plan_item=plan_item,
        demand_plan_item=demand_item,
        allocated_qty=Decimal("100"),
    )

    contract = ProcurementContract.objects.create(
        project=project,
        supplier=supplier,
        created_by=planner,
        status="active",
        procurement_source="centralized",
        contract_no="HT-2026-001",
    )

    ProcurementContractItem.objects.create(
        contract=contract,
        procurement_plan_item=plan_item,
        material=mat,
        line_no=1,
        discipline="installation",
        contracted_qty=Decimal("100"),
        unit_price_incl_tax=Decimal("50.00"),
        unit="米",
    )

    return {
        "project": project,
        "planner": planner,
        "plan": proc_plan,
        "plan_item": plan_item,
    }


@pytest.mark.e2e
def test_plan_detail_source_expand_and_collapse(page: Page, live_server, expand_test_data):
    """需求来源展开按钮：点击展开，再点击收起。"""
    login_planner(page, live_server)
    plan = expand_test_data["plan"]
    page.goto(f"{live_server.url}/procurement/plan/{plan.pk}/")
    page.wait_for_load_state("networkidle")

    source_btn = page.locator(".toggle-btn:has-text('条来源')")
    expect(source_btn).to_be_visible()

    item_id = expand_test_data["plan_item"].id
    source_row = page.locator(f"#sources-{item_id}")

    expect(source_row).not_to_be_visible()

    source_btn.click()
    page.wait_for_timeout(300)
    expect(source_row).to_be_visible()

    source_btn.click()
    page.wait_for_timeout(300)
    expect(source_row).not_to_be_visible()


@pytest.mark.e2e
def test_plan_detail_contract_expand_and_collapse(page: Page, live_server, expand_test_data):
    """相关合同展开按钮：点击展开，再点击收起。"""
    login_planner(page, live_server)
    plan = expand_test_data["plan"]
    page.goto(f"{live_server.url}/procurement/plan/{plan.pk}/")
    page.wait_for_load_state("networkidle")

    contract_btn = page.locator(".toggle-btn:has-text('条合同')")
    expect(contract_btn).to_be_visible()

    item_id = expand_test_data["plan_item"].id
    contract_row = page.locator(f"#contracts-{item_id}")

    expect(contract_row).not_to_be_visible()

    contract_btn.click()
    page.wait_for_timeout(300)
    expect(contract_row).to_be_visible()

    contract_btn.click()
    page.wait_for_timeout(300)
    expect(contract_row).not_to_be_visible()
