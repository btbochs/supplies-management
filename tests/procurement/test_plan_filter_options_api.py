"""Task J: 采购计划列表 - 列筛选联动值列表 API 测试。"""

from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
from django.test import Client

from apps.core.models import (
    DictMaterialTexture,
    DrawingInfo,
    MaterialMaster,
    MaterialVariety,
    Project,
    ProjectStatus,
    StandardReference,
    Team,
    TeamDiscipline,
)
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan
from apps.procurement.models import (
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanItemDemandLink,
    ProcurementPlanStatus,
)


def _setup_session(client: Client, user, project):
    client.force_login(user)
    s = client.session
    s["current_project_id"] = project.id
    s.save()


def _create_demand_plan(project, team, drawing, submitter, user, material, qty="100"):
    plan = DemandPlan.objects.create(
        project=project, team=team, drawing=drawing, submitted_by=submitter, entered_by=user
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=Decimal(qty),
        unit=material.variety.base_unit,
        need_date=date(2026, 12, 1),
    )
    submit_plan(plan, user)
    return plan


def _create_procurement_plan_with_link(
    project, user, material, demand_plan, allocated_qty="100", status=ProcurementPlanStatus.REPORTED, group_system_no=""
):
    pp = ProcurementPlan.objects.create(
        project=project, created_by=user, status=status, group_system_no=group_system_no
    )
    item = ProcurementPlanItem.objects.create(
        procurement_plan=pp,
        line_no=1,
        material=material,
        discipline=TeamDiscipline.CIVIL,
        qty_needed_total=Decimal(allocated_qty),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal(allocated_qty),
        unit=material.variety.base_unit,
    )
    dpi = demand_plan.items.first()
    ProcurementPlanItemDemandLink.objects.create(
        procurement_plan_item=item, demand_plan_item=dpi, allocated_qty=Decimal(allocated_qty)
    )
    return pp


@pytest.fixture
def project_pj(db):
    return Project.objects.create(project_name="PJ项目", project_code="PPJ", status=ProjectStatus.ACTIVE)


@pytest.fixture
def project_pj2(db):
    return Project.objects.create(project_name="PJ项目2", project_code="PPJ2", status=ProjectStatus.ACTIVE)


@pytest.fixture
def team_pj1(project_pj):
    return Team.objects.create(project=project_pj, team_name="土建A班", leader="A", discipline=TeamDiscipline.CIVIL)


@pytest.fixture
def team_pj2(project_pj):
    return Team.objects.create(
        project=project_pj, team_name="安装B班", leader="B", discipline=TeamDiscipline.INSTALLATION
    )


@pytest.fixture
def drawing_pj1(project_pj):
    return DrawingInfo.objects.create(project=project_pj, drawing_no="DWG-PJ-001", purpose="主体")


@pytest.fixture
def drawing_pj2(project_pj):
    return DrawingInfo.objects.create(project=project_pj, drawing_no="DWG-PJ-002", purpose="管道")


@pytest.fixture
def material_pj1(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 8163", standard_no="GB/T 8163-2018", standard_name="无缝钢管"
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def material_pj2(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 1499.2", standard_no="GB 1499.2-2024", standard_name="螺纹钢"
    )
    variety = MaterialVariety.objects.create(name="螺纹钢", spec_model="HRB400 Φ16", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="HRB400")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def planner_pj(db):
    u = User.objects.create_user(username="pj_planner", password="t", is_staff=True)
    u.groups.add(Group.objects.get(name="计划员"))
    return u


@pytest.fixture
def keeper_pj(db):
    u = User.objects.create_user(username="pj_keeper", password="t", is_staff=True)
    u.groups.add(Group.objects.get(name="仓库管理员"))
    return u


@pytest.fixture
def info_admin_pj(db):
    u = User.objects.create_user(username="pj_info", password="t", is_staff=True)
    u.groups.add(Group.objects.get(name="信息管理员"))
    return u


API_URL = "/procurement/api/plan-filter-options/"


@pytest.mark.django_db
class TestProcurementPlanFilterOptionsAPI:
    def test_no_filter_returns_all_values(self, client, planner_pj, project_pj, team_pj1, drawing_pj1, material_pj1):
        dp = _create_demand_plan(project_pj, team_pj1, drawing_pj1, "张三", planner_pj, material_pj1)
        _create_procurement_plan_with_link(project_pj, planner_pj, material_pj1, dp)

        _setup_session(client, planner_pj, project_pj)
        resp = client.get(API_URL + "?column=team")
        assert resp.status_code == 200
        data = resp.json()
        labels = [v["label"] for v in data["values"]]
        assert "土建A班" in labels

    def test_other_column_filter_narrows_values(
        self, client, planner_pj, project_pj, team_pj1, team_pj2, drawing_pj1, material_pj1
    ):
        dp1 = _create_demand_plan(project_pj, team_pj1, drawing_pj1, "张三", planner_pj, material_pj1)
        _create_procurement_plan_with_link(project_pj, planner_pj, material_pj1, dp1)
        dp2 = _create_demand_plan(project_pj, team_pj2, drawing_pj1, "李四", planner_pj, material_pj1)
        _create_procurement_plan_with_link(project_pj, planner_pj, material_pj1, dp2)

        _setup_session(client, planner_pj, project_pj)
        resp = client.get(API_URL + f"?column=submitted_by&team={team_pj1.id}")
        data = resp.json()
        labels = [v["label"] for v in data["values"]]
        assert "张三" in labels
        assert "李四" not in labels

    def test_own_filter_does_not_affect_own_values(
        self, client, planner_pj, project_pj, team_pj1, team_pj2, drawing_pj1, material_pj1
    ):
        dp1 = _create_demand_plan(project_pj, team_pj1, drawing_pj1, "张三", planner_pj, material_pj1)
        _create_procurement_plan_with_link(project_pj, planner_pj, material_pj1, dp1)
        dp2 = _create_demand_plan(project_pj, team_pj2, drawing_pj1, "李四", planner_pj, material_pj1)
        _create_procurement_plan_with_link(project_pj, planner_pj, material_pj1, dp2)

        _setup_session(client, planner_pj, project_pj)
        resp = client.get(API_URL + f"?column=team&team={team_pj1.id}")
        data = resp.json()
        labels = [v["label"] for v in data["values"]]
        assert "土建A班" in labels
        assert "安装B班" in labels

    def test_keeper_cannot_see_draft_values(
        self, client, keeper_pj, planner_pj, project_pj, team_pj1, drawing_pj1, material_pj1
    ):
        from apps.core.models import PlannerKeeperLink

        PlannerKeeperLink.objects.create(planner=planner_pj, keeper=keeper_pj)
        dp1 = _create_demand_plan(project_pj, team_pj1, drawing_pj1, "张三", planner_pj, material_pj1)
        _create_procurement_plan_with_link(
            project_pj, planner_pj, material_pj1, dp1, status=ProcurementPlanStatus.DRAFT
        )
        dp2 = _create_demand_plan(project_pj, team_pj1, drawing_pj1, "李四", planner_pj, material_pj1)
        _create_procurement_plan_with_link(
            project_pj, planner_pj, material_pj1, dp2, status=ProcurementPlanStatus.REPORTED
        )

        _setup_session(client, keeper_pj, project_pj)
        resp = client.get(API_URL + "?column=status")
        data = resp.json()
        values = [v["value"] for v in data["values"]]
        assert "reported" in values
        assert "draft" not in values

    def test_project_isolation(self, client, planner_pj, project_pj, project_pj2, team_pj1, drawing_pj1, material_pj1):
        dp1 = _create_demand_plan(project_pj, team_pj1, drawing_pj1, "张三", planner_pj, material_pj1)
        _create_procurement_plan_with_link(project_pj, planner_pj, material_pj1, dp1)

        team_other = Team.objects.create(
            project=project_pj2, team_name="其他班组", leader="X", discipline=TeamDiscipline.CIVIL
        )
        drawing_other = DrawingInfo.objects.create(project=project_pj2, drawing_no="DWG-OTHER", purpose="其他")
        dp2 = _create_demand_plan(project_pj2, team_other, drawing_other, "王五", planner_pj, material_pj1)
        _create_procurement_plan_with_link(project_pj2, planner_pj, material_pj1, dp2)

        _setup_session(client, planner_pj, project_pj)
        resp = client.get(API_URL + "?column=team")
        data = resp.json()
        labels = [v["label"] for v in data["values"]]
        assert "土建A班" in labels
        assert "其他班组" not in labels

    def test_invalid_column_returns_400(self, client, planner_pj, project_pj):
        _setup_session(client, planner_pj, project_pj)
        resp = client.get(API_URL + "?column=invalid_field")
        assert resp.status_code == 400

    def test_missing_column_returns_400(self, client, planner_pj, project_pj):
        _setup_session(client, planner_pj, project_pj)
        resp = client.get(API_URL)
        assert resp.status_code == 400

    def test_query_count_fixed(
        self, client, planner_pj, project_pj, team_pj1, drawing_pj1, material_pj1, django_assert_max_num_queries
    ):
        for i in range(20):
            d = DrawingInfo.objects.create(project=project_pj, drawing_no=f"DWG-QC-{i}", purpose="测试")
            dp = _create_demand_plan(project_pj, team_pj1, d, f"申报人{i}", planner_pj, material_pj1)
            _create_procurement_plan_with_link(project_pj, planner_pj, material_pj1, dp)

        _setup_session(client, planner_pj, project_pj)
        with django_assert_max_num_queries(12):
            resp = client.get(API_URL + "?column=submitted_by")
        assert resp.status_code == 200
