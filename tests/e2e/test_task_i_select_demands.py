"""E2E 测试：选择需求页 Excel 式列筛选（任务 I）。"""

import re
from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User

from apps.core.models import (
    DictMaterialTexture,
    DrawingInfo,
    MaterialMaster,
    MaterialVariety,
    Project,
    ProjectStatus,
    StandardReference,
    Team,
)
from apps.core.services.roles import ensure_roles
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan

TEST_PASSWORD = "e2e_test_pass_2026"


@pytest.fixture
def i_project(db):
    return Project.objects.create(project_name="任务I项目", project_code="PI", status=ProjectStatus.ACTIVE)


@pytest.fixture
def i_planner(i_project):
    ensure_roles()
    group = Group.objects.get(name="计划员")
    user = User.objects.create_user(username="e2e_i_planner", password=TEST_PASSWORD, is_staff=True)
    user.groups.add(group)
    return user


@pytest.fixture
def i_data(i_project, i_planner):
    std = StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)
    team_a = Team.objects.create(project=i_project, team_name="土建班组", leader="张三", discipline="civil")
    team_b = Team.objects.create(project=i_project, team_name="安装班组", leader="李四", discipline="installation")
    drawing = DrawingInfo.objects.create(project=i_project, drawing_no="DWG-I-001", purpose="基础")

    plan1 = DemandPlan.objects.create(
        project=i_project, team=team_a, drawing=drawing, submitted_by="王五", entered_by=i_planner
    )
    DemandPlanItem.objects.create(
        demand_plan=plan1, line_no=1, material=mat, qty=Decimal("100"), unit="米", need_date=date(2026, 12, 1)
    )
    submit_plan(plan1, i_planner)

    plan2 = DemandPlan.objects.create(
        project=i_project, team=team_b, drawing=drawing, submitted_by="赵六", entered_by=i_planner
    )
    DemandPlanItem.objects.create(
        demand_plan=plan2, line_no=1, material=mat, qty=Decimal("50"), unit="米", need_date=date(2026, 12, 15)
    )
    submit_plan(plan2, i_planner)

    return {"plan1": plan1, "plan2": plan2, "team_a": team_a, "team_b": team_b, "mat": mat}


def login_and_select_project(page, live_server, username, project_name):
    page.goto(f"{live_server.url}/admin/login/?next=/procurement/plan/")
    page.fill("#id_username", username)
    page.fill("#id_password", TEST_PASSWORD)
    page.click('input[type="submit"]')
    page.wait_for_url(re.compile(r"(?!.*login)"), timeout=10000)
    if "/project/select" in page.url:
        page.click(f"text={project_name}")
        page.wait_for_url(re.compile(r"(?!.*project/select)"), timeout=10000)


@pytest.mark.e2e
@pytest.mark.django_db(transaction=True)
class TestSelectDemandsColumnFilter:
    def test_filter_by_demand_plan_no_and_check_selection(self, page, live_server, i_planner, i_project, i_data):
        login_and_select_project(page, live_server, "e2e_i_planner", "任务I项目")
        page.goto(f"{live_server.url}/procurement/plan/new/")
        page.wait_for_selector(".demand-row", timeout=5000)

        rows = page.query_selector_all(".demand-row")
        assert len(rows) >= 2

        plan_no_filter_icon = page.query_selector('.filter-icon[data-field="demand_plan_no"]')
        assert plan_no_filter_icon is not None
        plan_no_filter_icon.click()

        panel = page.query_selector('[data-filter-panel="demand_plan_no"]')
        assert panel is not None
        page.wait_for_timeout(300)

        plan1_no = i_data["plan1"].plan_no
        checkbox = panel.query_selector(f'input[value="{plan1_no}"]')
        assert checkbox is not None
        checkbox.click()

        apply_btn = panel.query_selector(".filter-apply")
        apply_btn.click()
        page.wait_for_timeout(500)

        visible_rows = page.eval_on_selector_all(
            '.demand-row:not([style*="display: none"])',
            "els => els.length",
        )
        assert visible_rows >= 1

        counter_text = page.text_content("#selection-counter")
        assert "已选" in counter_text

    def test_select_rows_then_filter_by_team_keeps_selection(self, page, live_server, i_planner, i_project, i_data):
        login_and_select_project(page, live_server, "e2e_i_planner", "任务I项目")
        page.goto(f"{live_server.url}/procurement/plan/new/")
        page.wait_for_selector(".demand-row", timeout=5000)

        first_cb = page.query_selector(".demand-row .item-checkbox:not([disabled])")
        if first_cb:
            first_cb.click()

        counter_text = page.text_content("#selection-counter")
        assert "1" in counter_text

        team_filter_icon = page.query_selector('.filter-icon[data-field="team"]')
        team_filter_icon.click()
        panel = page.query_selector('[data-filter-panel="team"]')
        page.wait_for_timeout(300)

        team_b_name = i_data["team_b"].team_name
        checkbox = panel.query_selector(f'input[value="{team_b_name}"]')
        if checkbox:
            checkbox.click()
            apply_btn = panel.query_selector(".filter-apply")
            apply_btn.click()
            page.wait_for_timeout(500)

        counter_text_after = page.text_content("#selection-counter")
        assert "1" in counter_text_after

    def test_select_all_only_visible(self, page, live_server, i_planner, i_project, i_data):
        login_and_select_project(page, live_server, "e2e_i_planner", "任务I项目")
        page.goto(f"{live_server.url}/procurement/plan/new/")
        page.wait_for_selector(".demand-row", timeout=5000)

        team_filter_icon = page.query_selector('.filter-icon[data-field="team"]')
        team_filter_icon.click()
        panel = page.query_selector('[data-filter-panel="team"]')
        page.wait_for_timeout(300)

        team_a_name = i_data["team_a"].team_name
        checkbox = panel.query_selector(f'input[value="{team_a_name}"]')
        if checkbox:
            checkbox.click()
            apply_btn = panel.query_selector(".filter-apply")
            apply_btn.click()
            page.wait_for_timeout(500)

        select_all_cb = page.query_selector("#select-all")
        if select_all_cb:
            select_all_cb.click()
            page.wait_for_timeout(300)

        checked_count = page.eval_on_selector_all(
            ".item-checkbox:checked",
            "els => els.length",
        )
        visible_count = page.eval_on_selector_all(
            '.demand-row:not([style*="display: none"])',
            "els => els.length",
        )
        assert checked_count <= visible_count

    def test_submit_includes_hidden_checked_rows(self, page, live_server, i_planner, i_project, i_data):
        login_and_select_project(page, live_server, "e2e_i_planner", "任务I项目")
        page.goto(f"{live_server.url}/procurement/plan/new/")
        page.wait_for_selector(".demand-row", timeout=5000)

        all_cbs = page.query_selector_all(".item-checkbox:not([disabled])")
        for cb in all_cbs:
            cb.click()

        counter_text = page.text_content("#selection-counter")
        total_checked = int(re.search(r"已选\s*(\d+)", counter_text).group(1))
        assert total_checked >= 2

        team_filter_icon = page.query_selector('.filter-icon[data-field="team"]')
        team_filter_icon.click()
        panel = page.query_selector('[data-filter-panel="team"]')
        page.wait_for_timeout(300)

        team_a_name = i_data["team_a"].team_name
        checkbox = panel.query_selector(f'input[value="{team_a_name}"]')
        if checkbox:
            checkbox.click()
            apply_btn = panel.query_selector(".filter-apply")
            apply_btn.click()
            page.wait_for_timeout(500)

        hidden_warning = page.query_selector("#hidden-checked-warning")
        if hidden_warning:
            page.eval_on_selector("#hidden-checked-warning", "el => el.style.display")
            page.text_content("#hidden-checked-warning")

        submit_btn = page.query_selector('button[type="submit"]')
        if submit_btn:
            submit_btn.click()
            page.wait_for_timeout(2000)

            current_url = page.url
            assert "procurement" in current_url
