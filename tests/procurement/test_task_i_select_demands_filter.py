"""测试选择需求页（/procurement/plan/new/）和追加来源页的申报人列和客户端筛选。"""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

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
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan


@pytest.fixture
def planner(db):
    from django.contrib.auth.models import Group, User

    from apps.core.services.roles import ensure_roles

    ensure_roles()
    user = User.objects.create_user(username="t9_planner", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def project_for_i(db):
    return Project.objects.create(project_name="任务I测试项目", project_code="PI001", status=ProjectStatus.ACTIVE)


@pytest.fixture
def two_plans_with_submitters(project_for_i, planner):
    std = StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )

    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)
    team_a = Team.objects.create(project=project_for_i, team_name="土建班组A", leader="张三", discipline="civil")
    team_b = Team.objects.create(project=project_for_i, team_name="安装班组B", leader="李四", discipline="installation")
    drawing = DrawingInfo.objects.create(project=project_for_i, drawing_no="DWG-I-001", purpose="基础")

    plan1 = DemandPlan.objects.create(
        project=project_for_i,
        team=team_a,
        drawing=drawing,
        submitted_by="王五",
        entered_by=planner,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan1, line_no=1, material=mat, qty=Decimal("100"), unit="米", need_date=date(2026, 12, 1)
    )
    submit_plan(plan1, planner)

    plan2 = DemandPlan.objects.create(
        project=project_for_i,
        team=team_b,
        drawing=drawing,
        submitted_by="赵六",
        entered_by=planner,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan2, line_no=1, material=mat, qty=Decimal("50"), unit="米", need_date=date(2026, 12, 15)
    )
    submit_plan(plan2, planner)

    return {
        "plan1": plan1,
        "plan2": plan2,
        "team_a": team_a,
        "team_b": team_b,
        "mat": mat,
        "drawing": drawing,
    }


@pytest.mark.django_db
class TestSelectDemandsColumnAndDataAttrs:
    def test_submitted_by_column_in_header(self, client, planner, project_for_i, two_plans_with_submitters):
        client.force_login(planner)
        session = client.session
        session["current_project_id"] = project_for_i.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200
        content = response.content.decode("utf-8")

        assert "申报人" in content
        thead_start = content.find("<thead>")
        thead_end = content.find("</thead>")
        assert thead_start > 0 and thead_end > 0
        thead = content[thead_start:thead_end]
        team_pos = thead.find("班组")
        submitter_pos = thead.find("申报人")
        discipline_pos = thead.find("专业")
        assert team_pos > 0, "班组列应存在"
        assert submitter_pos > 0, "申报人列应存在"
        assert discipline_pos > 0, "专业列应存在"
        assert team_pos < submitter_pos, "申报人列应在班组列之后"
        assert submitter_pos < discipline_pos, "申报人列应在专业列之前"

    def test_rows_have_filter_data_attributes(self, client, planner, project_for_i, two_plans_with_submitters):
        client.force_login(planner)
        session = client.session
        session["current_project_id"] = project_for_i.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        assert "data-demand_plan_no=" in content
        assert "data-team=" in content
        assert "data-submitted_by=" in content
        assert "data-discipline=" in content
        assert "data-date_range=" in content
        assert "data-material_text=" in content

    def test_submitted_by_values_in_rows(self, client, planner, project_for_i, two_plans_with_submitters):
        client.force_login(planner)
        session = client.session
        session["current_project_id"] = project_for_i.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        assert 'data-submitted_by="王五"' in content
        assert 'data-submitted_by="赵六"' in content

    def test_no_server_side_filter_form(self, client, planner, project_for_i, two_plans_with_submitters):
        client.force_login(planner)
        session = client.session
        session["current_project_id"] = project_for_i.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        assert 'class="filter-form"' not in content
        assert 'name="discipline"' not in content or "filter-panel" in content

    def test_filter_icons_present(self, client, planner, project_for_i, two_plans_with_submitters):
        client.force_login(planner)
        session = client.session
        session["current_project_id"] = project_for_i.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        assert "filter-icon" in content
        assert "filter-panel" in content
        assert "filter-checkbox-list" in content

    def test_selection_counter_present(self, client, planner, project_for_i, two_plans_with_submitters):
        client.force_login(planner)
        session = client.session
        session["current_project_id"] = project_for_i.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        assert 'id="selection-counter"' in content
        assert 'id="hidden-checked-warning"' in content

    def test_clear_all_filters_button(self, client, planner, project_for_i, two_plans_with_submitters):
        client.force_login(planner)
        session = client.session
        session["current_project_id"] = project_for_i.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        assert "清除" in content

    def test_column_filter_js_included(self, client, planner, project_for_i, two_plans_with_submitters):
        client.force_login(planner)
        session = client.session
        session["current_project_id"] = project_for_i.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        assert "column_filter.js" in content
        assert "select_demands_filter.js" in content

    def test_add_mode_also_has_columns(self, client, planner, project_for_i, two_plans_with_submitters):
        from apps.procurement.models import ProcurementPlan

        client.force_login(planner)
        session = client.session
        session["current_project_id"] = project_for_i.id
        session.save()

        plan = ProcurementPlan.objects.create(
            project=project_for_i,
            created_by=planner,
            status="draft",
        )

        response = client.get(reverse("procurement:plan_add", args=[plan.pk]))
        assert response.status_code == 200
        content = response.content.decode("utf-8")

        assert "申报人" in content
        assert "filter-icon" in content

    def test_2000_limit_hint_in_context(self, client, planner, project_for_i, two_plans_with_submitters):
        client.force_login(planner)
        session = client.session
        session["current_project_id"] = project_for_i.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200
        assert "total_pending_count" in response.context
        assert "is_truncated" in response.context
