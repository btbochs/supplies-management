"""部门主管 e2e 测试：只读查看，无操作按钮。"""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth.models import Group, User
from playwright.sync_api import expect

from tests.e2e.conftest import TEST_PASSWORD, login, select_project

pytestmark = pytest.mark.e2e


@pytest.fixture
def e2e_manager(e2e_project):
    from apps.core.services.roles import ensure_roles

    ensure_roles()
    group = Group.objects.get(name="部门主管")
    user = User.objects.create_user(
        username="e2e_manager",
        password=TEST_PASSWORD,
        is_staff=True,
    )
    user.groups.add(group)
    return user


def login_as_manager(page, live_server, project_name="E2E测试项目"):
    login(page, live_server, "e2e_manager", next_url="/planning/demand-plan/")
    select_project(page, live_server, project_name)


def test_manager_demand_plan_list_no_action_buttons(
    page,
    live_server,
    e2e_project,
    e2e_team,
    e2e_drawing,
    e2e_material_seamless,
    e2e_planner,
    e2e_manager,
):
    login_as_manager(page, live_server)

    page.wait_for_selector(".action-bar", timeout=10000)
    expect(page.locator("body")).to_contain_text("需求计划")

    new_btn = page.locator('a:has-text("新建需求计划")')
    expect(new_btn).not_to_be_visible()

    import_btn = page.locator('a:has-text("导入")')
    expect(import_btn).not_to_be_visible()


def test_manager_demand_plan_detail_readonly(
    page,
    live_server,
    e2e_project,
    e2e_team,
    e2e_drawing,
    e2e_material_seamless,
    e2e_planner,
    e2e_manager,
):
    from apps.planning.models import DemandPlan, DemandPlanItem
    from apps.planning.services.demand_plan import submit_plan

    plan = DemandPlan.objects.create(
        project=e2e_project,
        team=e2e_team,
        drawing=e2e_drawing,
        submitted_by="张三",
        entered_by=e2e_planner,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=e2e_material_seamless,
        qty=10,
        unit="米",
        need_date=date(2026, 12, 1),
    )
    submit_plan(plan, e2e_planner)

    login_as_manager(page, live_server)

    page.goto(f"{live_server.url}/planning/demand-plan/{plan.pk}/")
    page.wait_for_selector(".readonly-page", timeout=10000)
    expect(page.locator("body")).to_contain_text("查看需求计划")

    cancel_btn = page.locator('a:has-text("作废")')
    expect(cancel_btn).not_to_be_visible()

    resubmit_btn = page.locator('a:has-text("重报")')
    expect(resubmit_btn).not_to_be_visible()

    group_no_form = page.locator('form[action*="group-no"]')
    expect(group_no_form).not_to_be_visible()


def test_manager_procurement_plan_list_no_action_buttons(
    page,
    live_server,
    e2e_project,
    e2e_manager,
):
    login_as_manager(page, live_server)

    page.goto(f"{live_server.url}/procurement/plan/")
    page.wait_for_load_state("networkidle", timeout=10000)
    expect(page.locator("body")).to_contain_text("采购计划")

    new_btn = page.locator('a:has-text("新建")')
    expect(new_btn).not_to_be_visible()


def test_manager_contract_list_no_action_buttons(
    page,
    live_server,
    e2e_project,
    e2e_manager,
):
    login_as_manager(page, live_server)

    page.goto(f"{live_server.url}/procurement/contract/")
    page.wait_for_load_state("networkidle", timeout=10000)
    expect(page.locator("body")).to_contain_text("采购合同")

    new_btn = page.locator('a:has-text("录入")')
    expect(new_btn).not_to_be_visible()


def test_manager_procurement_summary(
    page,
    live_server,
    e2e_project,
    e2e_manager,
):
    login_as_manager(page, live_server)

    page.goto(f"{live_server.url}/procurement/summary/")
    page.wait_for_load_state("networkidle", timeout=10000)
    expect(page.locator("body")).to_contain_text("采购汇总")
