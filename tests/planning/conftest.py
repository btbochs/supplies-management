"""T3a: 需求计划测试 fixtures。"""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth.models import Group, User

from apps.core.models import (
    DictMaterialTexture,
    DictPressurePipeGrade,
    DrawingInfo,
    MaterialMaster,
    MaterialVariety,
    Project,
    ProjectStatus,
    StandardReference,
    Team,
)
from apps.planning.models import DemandPlan, DemandPlanItem


@pytest.fixture
def project(db):
    return Project.objects.create(project_name="测试项目", project_code="P001", status=ProjectStatus.ACTIVE)


@pytest.fixture
def project2(db):
    return Project.objects.create(project_name="测试项目2", project_code="P002", status=ProjectStatus.ACTIVE)


@pytest.fixture
def team(project):
    return Team.objects.create(project=project, team_name="测试班组", leader="张三")


@pytest.fixture
def team2(project2):
    return Team.objects.create(project=project2, team_name="其他项目班组", leader="李四")


@pytest.fixture
def drawing(project):
    return DrawingInfo.objects.create(project=project, drawing_no="DWG-001", drawing_version="v1", purpose="主体结构")


@pytest.fixture
def drawing2(project2):
    return DrawingInfo.objects.create(project=project2, drawing_no="DWG-002", drawing_version="v1", purpose="其他用途")


@pytest.fixture
def material(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 8163", standard_no="GB/T 8163-2018", standard_name="输送流体用无缝钢管"
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def material2(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 1499.2", standard_no="GB 1499.2-2024", standard_name="钢筋混凝土用钢"
    )
    variety = MaterialVariety.objects.create(name="螺纹钢", spec_model="HRB400 Φ16", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="HRB400")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def pressure_pipe_grade(db):
    return DictPressurePipeGrade.objects.create(
        grade_code="GC1",
        grade_name="GC1级",
        default_required_documents="质量证明书、无损检测报告",
    )


@pytest.fixture
def planner_user(db):
    user = User.objects.create_user(username="test_planner_t3a", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def info_admin_user(db):
    user = User.objects.create_user(username="test_info_t3a", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="信息管理员"))
    return user


@pytest.fixture
def keeper_user(db):
    user = User.objects.create_user(username="test_keeper_t3a", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="仓库管理员"))
    return user


@pytest.fixture
def superuser(db):
    """超级用户，用于测试后台管理功能"""
    return User.objects.create_superuser(username="test_superuser", password="test123", email="super@example.com")


@pytest.fixture
def draft_plan(project, team, drawing, planner_user, material):
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        submitted_by="王五",
        entered_by=planner_user,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=10,
        unit="米",
        need_date=date(2026, 12, 1),
    )
    return plan


@pytest.fixture
def draft_plan_with_material(project, team, drawing, planner_user, material):
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        submitted_by="王五",
        entered_by=planner_user,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=100,
        unit="米",
        need_date=date(2026, 12, 1),
    )
    return plan


@pytest.fixture
def submitted_plan(project, team, drawing, planner_user, material):
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        submitted_by="王五",
        entered_by=planner_user,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=100,
        unit="米",
        need_date=date(2026, 12, 1),
    )
    from apps.planning.services.demand_plan import submit_plan

    submit_plan(plan, planner_user)
    return plan
