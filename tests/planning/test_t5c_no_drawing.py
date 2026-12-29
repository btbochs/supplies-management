from datetime import date

import pytest
from django.core.exceptions import ValidationError

from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialVariety, Project, StandardReference, Team
from apps.planning.models import DemandPlan, DemandPlanItem, DemandPlanStatus
from apps.planning.services.demand_plan import submit_plan

pytestmark = pytest.mark.django_db


@pytest.fixture
def project(db):
    return Project.objects.create(project_name="T5c测试项目", project_code="T5C", status="active")


@pytest.fixture
def team(project):
    return Team.objects.create(project=project, team_name="测试班组", leader="张三")


@pytest.fixture
def material(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def planner_user(db):
    from django.contrib.auth.models import Group, User

    from apps.core.services.roles import ensure_roles

    ensure_roles()
    user = User.objects.create_user(username="t5c_planner", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


class TestNoDrawingDemandPlan:
    def test_create_plan_no_drawing_with_usage_location(self, project, team, planner_user, material):
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=None,
            usage_location="主厂房基础",
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=10,
            unit="kg",
            need_date=date(2026, 12, 1),
        )
        assert plan.drawing is None
        assert plan.usage_location == "主厂房基础"

    def test_submit_plan_no_drawing_with_usage_location(self, project, team, planner_user, material):
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=None,
            usage_location="主厂房基础",
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=10,
            unit="kg",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, planner_user)
        plan.refresh_from_db()
        assert plan.status == DemandPlanStatus.SUBMITTED

    def test_submit_plan_no_drawing_no_usage_location_fails(self, project, team, planner_user, material):
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=None,
            usage_location="",
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=10,
            unit="kg",
            need_date=date(2026, 12, 1),
        )
        with pytest.raises(ValidationError, match="无图号时必须填写使用部位"):
            submit_plan(plan, planner_user)

    def test_usage_location_locked_after_submit(self, project, team, planner_user, material):
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=None,
            usage_location="主厂房基础",
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=10,
            unit="kg",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, planner_user)
        plan.usage_location = "其他部位"
        with pytest.raises(ValidationError, match="不允许修改"):
            plan.save()
