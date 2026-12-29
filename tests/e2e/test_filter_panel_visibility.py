"""E2E: 列筛选弹出框默认不可见、图标尺寸正确。

覆盖三个列表页：需求计划列表、采购计划列表、采购合同列表。
"""

from __future__ import annotations

import re
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
from playwright.sync_api import Page

from apps.core.models import Project, Supplier
from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementContract,
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementSource,
)

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]

TEST_PASSWORD = "e2e_test_pass_2026"


@pytest.fixture
def filter_panel_test_data(db):
    from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialVariety, StandardReference
    from apps.core.services.roles import ensure_roles

    ensure_roles()

    project = Project.objects.create(
        project_name="筛选面板测试项目",
        project_code="FP",
        status="active",
    )

    user = User.objects.create_user(
        username="fp_planner",
        password=TEST_PASSWORD,
        is_staff=True,
    )
    user.groups.add(Group.objects.get(name="计划员"))

    supplier = Supplier.objects.create(
        supplier_name="测试供应商",
        contact_person="张经理",
        contact_phone="13800001111",
    )

    std = StandardReference.objects.create(
        standard_no="GB/T 700-2006",
        standard_name="碳素结构钢",
        standard_family_code="GB 700",
    )

    texture = DictMaterialTexture.objects.create(texture_name="Q235")
    v1 = MaterialVariety.objects.create(name="测试物料1", spec_model="规格1", base_unit="kg")
    mat1 = MaterialMaster(variety=v1, material_texture=texture, standard_reference=std)
    mat1.save()

    v2 = MaterialVariety.objects.create(name="测试物料2", spec_model="规格2", base_unit="kg")
    mat2 = MaterialMaster(variety=v2, material_texture=texture, standard_reference=std)
    mat2.save()

    plan1 = ProcurementPlan.objects.create(
        project=project,
        created_by=user,
    )
    plan2 = ProcurementPlan.objects.create(
        project=project,
        created_by=user,
    )

    ProcurementPlanItem.objects.create(
        procurement_plan=plan1,
        line_no=1,
        material=mat1,
        discipline="civil",
        qty_needed_total=Decimal("100"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("100"),
        unit="kg",
    )
    ProcurementPlanItem.objects.create(
        procurement_plan=plan2,
        line_no=1,
        material=mat2,
        discipline="civil",
        qty_needed_total=Decimal("200"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("200"),
        unit="kg",
    )

    ProcurementContract.objects.create(
        project=project,
        contract_no="C2026001",
        supplier=supplier,
        contract_type=ContractType.NORMAL,
        pricing_method=PricingMethod.FIXED_UNIT,
        procurement_source=ProcurementSource.COMPANY_CENTRALIZED,
        contract_subject="测试合同",
        created_by=user,
    )

    return {
        "project": project,
        "user": user,
        "plans": [plan1, plan2],
    }


def _login_planner(page: Page, live_server, username="fp_planner"):
    page.goto(f"{live_server.url}/admin/login/?next=/planning/demand-plan/")
    page.fill("#id_username", username)
    page.fill("#id_password", TEST_PASSWORD)
    page.click('input[type="submit"]')
    page.wait_for_url(re.compile(r"(?!.*login)"), timeout=10000)
    if "/project/select" in page.url:
        page.click("text=筛选面板测试项目")
        page.wait_for_url(re.compile(r"(?!.*project/select)"), timeout=10000)


def test_demand_plan_list_filter_panel_hidden(page: Page, live_server, filter_panel_test_data):
    """需求计划列表页：筛选弹出框默认不可见。"""
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/planning/demand-plan/")
    page.wait_for_load_state("networkidle")

    panels = page.locator(".filter-panel")
    count = panels.count()
    assert count > 0, "页面上应有筛选弹出框元素"

    for i in range(count):
        panel = panels.nth(i)
        assert not panel.is_visible(), f"筛选弹出框 {i} 应默认不可见"


def test_demand_plan_list_filter_icon_size(page: Page, live_server, filter_panel_test_data):
    """需求计划列表页：筛选图标宽高均为 16px。"""
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/planning/demand-plan/")
    page.wait_for_load_state("networkidle")

    icons = page.locator(".filter-icon")
    count = icons.count()
    assert count > 0, "页面上应有筛选图标"

    for i in range(count):
        icon = icons.nth(i)
        box = icon.bounding_box()
        assert box is not None, f"筛选图标 {i} 应有尺寸信息"
        assert abs(box["width"] - 16) < 1, f"筛选图标 {i} 宽度应为 16px，实际 {box['width']}"
        assert abs(box["height"] - 16) < 1, f"筛选图标 {i} 高度应为 16px，实际 {box['height']}"


def test_procurement_plan_list_filter_panel_hidden(page: Page, live_server, filter_panel_test_data):
    """采购计划列表页：筛选弹出框默认不可见。"""
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/")
    page.wait_for_load_state("networkidle")

    panels = page.locator(".filter-panel")
    count = panels.count()
    assert count > 0, "页面上应有筛选弹出框元素"

    for i in range(count):
        panel = panels.nth(i)
        assert not panel.is_visible(), f"筛选弹出框 {i} 应默认不可见"


def test_procurement_plan_list_filter_icon_size(page: Page, live_server, filter_panel_test_data):
    """采购计划列表页：筛选图标宽高均为 16px。"""
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/plan/")
    page.wait_for_load_state("networkidle")

    icons = page.locator(".filter-icon")
    count = icons.count()
    assert count > 0, "页面上应有筛选图标"

    for i in range(count):
        icon = icons.nth(i)
        box = icon.bounding_box()
        assert box is not None, f"筛选图标 {i} 应有尺寸信息"
        assert abs(box["width"] - 16) < 1, f"筛选图标 {i} 宽度应为 16px，实际 {box['width']}"
        assert abs(box["height"] - 16) < 1, f"筛选图标 {i} 高度应为 16px，实际 {box['height']}"


def test_contract_list_filter_panel_hidden(page: Page, live_server, filter_panel_test_data):
    """采购合同列表页：筛选弹出框默认不可见。"""
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/")
    page.wait_for_load_state("networkidle")

    panels = page.locator(".filter-panel")
    count = panels.count()
    assert count > 0, "页面上应有筛选弹出框元素"

    for i in range(count):
        panel = panels.nth(i)
        assert not panel.is_visible(), f"筛选弹出框 {i} 应默认不可见"


def test_contract_list_filter_icon_size(page: Page, live_server, filter_panel_test_data):
    """采购合同列表页：筛选图标宽高均为 16px。"""
    _login_planner(page, live_server)
    page.goto(f"{live_server.url}/procurement/contract/")
    page.wait_for_load_state("networkidle")

    icons = page.locator(".filter-icon")
    count = icons.count()
    assert count > 0, "页面上应有筛选图标"

    for i in range(count):
        icon = icons.nth(i)
        box = icon.bounding_box()
        assert box is not None, f"筛选图标 {i} 应有尺寸信息"
        assert abs(box["width"] - 16) < 1, f"筛选图标 {i} 宽度应为 16px，实际 {box['width']}"
        assert abs(box["height"] - 16) < 1, f"筛选图标 {i} 高度应为 16px，实际 {box['height']}"
