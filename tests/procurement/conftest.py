"""T5a: 采购计划测试 fixtures。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User

from apps.core.models import (
    DrawingInfo,
    MaterialMaster,
    Project,
    ProjectStatus,
    StandardReference,
    Team,
    TeamDiscipline,
)
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan


@pytest.fixture
def project(db):
    return Project.objects.create(project_name="测试项目", project_code="P001", status=ProjectStatus.ACTIVE)


@pytest.fixture
def project2(db):
    return Project.objects.create(project_name="测试项目2", project_code="P002", status=ProjectStatus.ACTIVE)


@pytest.fixture
def team_civil(project):
    return Team.objects.create(
        project=project,
        team_name="土建班组",
        leader="张三",
        discipline=TeamDiscipline.CIVIL,
    )


@pytest.fixture
def team_installation(project):
    return Team.objects.create(
        project=project,
        team_name="安装班组",
        leader="李四",
        discipline=TeamDiscipline.INSTALLATION,
    )


@pytest.fixture
def team_no_discipline(project):
    return Team.objects.create(project=project, team_name="无专业班组", leader="王五", discipline="")


@pytest.fixture
def drawing(project):
    return DrawingInfo.objects.create(project=project, drawing_no="DWG-001", drawing_version="v1", purpose="主体结构")


@pytest.fixture
def material(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )
    return MaterialMaster.objects.create(
        name="无缝钢管",
        spec_model="Φ159×6",
        material_texture="20",
        standard_reference=std,
        base_unit="米",
    )


@pytest.fixture
def material2(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 1499.2",
        standard_no="GB 1499.2-2024",
        standard_name="钢筋混凝土用钢",
    )
    return MaterialMaster.objects.create(
        name="螺纹钢",
        spec_model="HRB400 Φ16",
        material_texture="HRB400",
        standard_reference=std,
        base_unit="吨",
    )


@pytest.fixture
def planner_user(db):
    user = User.objects.create_user(username="test_planner_t5a", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def info_admin_user(db):
    user = User.objects.create_user(username="test_info_t5a", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="信息管理员"))
    return user


@pytest.fixture
def keeper_user(db):
    user = User.objects.create_user(username="test_keeper_t5a", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="仓库管理员"))
    return user


@pytest.fixture
def submitted_demand_plan(project, team_civil, drawing, planner_user, material):
    """已提交的需求计划，含一条明细。"""
    plan = DemandPlan.objects.create(
        project=project,
        team=team_civil,
        drawing=drawing,
        submitted_by="张三",
        entered_by=planner_user,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=Decimal("100"),
        unit="米",
        need_date=date(2026, 12, 1),
    )
    submit_plan(plan, planner_user)
    return plan


@pytest.fixture
def submitted_demand_plan_installation(project, team_installation, drawing, planner_user, material):
    """已提交的需求计划（安装专业），含一条明细。"""
    plan = DemandPlan.objects.create(
        project=project,
        team=team_installation,
        drawing=drawing,
        submitted_by="李四",
        entered_by=planner_user,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=Decimal("50"),
        unit="米",
        need_date=date(2026, 12, 15),
    )
    submit_plan(plan, planner_user)
    return plan


@pytest.fixture
def draft_demand_plan(project, team_civil, drawing, planner_user, material):
    """草稿状态的需求计划（不应出现在待汇总中）。"""
    plan = DemandPlan.objects.create(
        project=project,
        team=team_civil,
        drawing=drawing,
        submitted_by="张三",
        entered_by=planner_user,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=Decimal("200"),
        unit="米",
        need_date=date(2026, 12, 1),
    )
    return plan


@pytest.fixture
def user(db):
    return User.objects.create_user(username="test_user_t5a", password="test123", is_staff=True)


@pytest.fixture
def user2(db):
    return User.objects.create_user(username="test_user2_t5a", password="test123", is_staff=True)


@pytest.fixture
def demand_plan_item(submitted_demand_plan, material):
    return submitted_demand_plan.items.first()


@pytest.fixture
def demand_plan_with_items(project, team_civil, drawing, planner_user, material):
    """已提交的需求计划，含多条明细，用于追加测试。"""
    plan = DemandPlan.objects.create(
        project=project,
        team=team_civil,
        drawing=drawing,
        submitted_by="张三",
        entered_by=planner_user,
    )
    # 创建多条明细
    for i in range(3):
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=i + 1,
            material=material,
            qty=Decimal("100") * (i + 1),
            unit="米",
            need_date=date(2026, 12, 1),
        )
    submit_plan(plan, planner_user)
    return plan


@pytest.fixture
def demand_plan_with_items_3(project, team_civil, drawing, planner_user, material):
    """已提交的需求计划，含一条数量为3的明细，用于追加数量测试。"""
    plan = DemandPlan.objects.create(
        project=project,
        team=team_civil,
        drawing=drawing,
        submitted_by="张三",
        entered_by=planner_user,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=Decimal("3"),
        unit="米",
        need_date=date(2026, 12, 1),
    )
    submit_plan(plan, planner_user)
    return plan


@pytest.fixture
def demand_plan_with_items_installation(project, team_installation, drawing, planner_user, material):
    """已提交的需求计划（安装专业），含一条明细。"""
    plan = DemandPlan.objects.create(
        project=project,
        team=team_installation,
        drawing=drawing,
        submitted_by="李四",
        entered_by=planner_user,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=Decimal("100"),
        unit="米",
        need_date=date(2026, 12, 1),
    )
    submit_plan(plan, planner_user)
    return plan
