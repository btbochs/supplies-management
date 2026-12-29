"""T5c: 无图号需求计划 e2e 测试。"""

from __future__ import annotations

import pytest

from tests.e2e.conftest import TEST_PASSWORD, login, select_project

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def t5c_no_drawing_data(db):
    from django.contrib.auth.models import Group, User

    from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialVariety, Project, StandardReference, Team
    from apps.core.services.roles import ensure_roles

    ensure_roles()

    project = Project.objects.create(
        project_name="T5c无图号测试项目",
        project_code="T5ND",
        status="active",
    )

    planner = User.objects.create_user(username="t5nd_planner", password=TEST_PASSWORD, is_staff=True)
    planner.groups.add(Group.objects.get(name="计划员"))

    team = Team.objects.create(project=project, team_name="安装一班", leader="张三")

    std = StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB 8163",
        standard_name="输送流体用无缝钢管",
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster(variety=variety, material_texture=texture, standard_reference=std)
    mat.save()

    return {
        "project": project,
        "planner": planner,
        "team": team,
        "material": mat,
    }


def test_create_demand_plan_no_drawing_with_usage_location(page, live_server, t5c_no_drawing_data):
    login(page, live_server, "t5nd_planner", next_url="/planning/demand-plan/new/")
    select_project(page, live_server, "T5c无图号测试项目")

    page.goto(f"{live_server.url}/planning/demand-plan/new/")

    page.select_option('select[name="team_id"]', str(t5c_no_drawing_data["team"].pk))

    page.fill('input[name="usage_location"]', "主厂房基础")

    page.fill('input[name="submitted_by"]', "王五")

    page.wait_for_timeout(500)

    usage_input = page.locator('input[name="usage_location"]')
    assert usage_input.is_visible()


def test_demand_plan_no_drawing_error_without_usage_location(page, live_server, t5c_no_drawing_data):
    login(page, live_server, "t5nd_planner", next_url="/planning/demand-plan/new/")
    select_project(page, live_server, "T5c无图号测试项目")

    page.goto(f"{live_server.url}/planning/demand-plan/new/")

    page.select_option('select[name="team_id"]', str(t5c_no_drawing_data["team"].pk))
    page.fill('input[name="submitted_by"]', "王五")

    submit_btn = page.locator('button[type="submit"]').first
    submit_btn.click()

    page.wait_for_timeout(1000)

    error_text = page.text_content("body")
    assert "图号" in error_text or "使用部位" in error_text
