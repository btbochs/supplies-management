"""Task J: 需求计划列表 - 列筛选联动值列表 API 测试。"""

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
    PlannerKeeperLink,
    Project,
    ProjectStatus,
    StandardReference,
    Team,
    TeamDiscipline,
)
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan


def _setup_session(client: Client, user, project):
    client.force_login(user)
    s = client.session
    s["current_project_id"] = project.id
    s.save()


def _create_plan(project, team, drawing, submitter, user, material, status="submitted"):
    plan = DemandPlan.objects.create(
        project=project, team=team, drawing=drawing, submitted_by=submitter, entered_by=user
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=Decimal("100"),
        unit=material.variety.base_unit,
        need_date=date(2026, 12, 1),
    )
    if status == "submitted":
        submit_plan(plan, user)
    return plan


@pytest.fixture
def project_j(db):
    return Project.objects.create(project_name="J项目", project_code="PJ", status=ProjectStatus.ACTIVE)


@pytest.fixture
def project_j2(db):
    return Project.objects.create(project_name="J项目2", project_code="PJ2", status=ProjectStatus.ACTIVE)


@pytest.fixture
def team_j1(project_j):
    return Team.objects.create(project=project_j, team_name="土建A班", leader="A", discipline=TeamDiscipline.CIVIL)


@pytest.fixture
def team_j2(project_j):
    return Team.objects.create(
        project=project_j, team_name="安装B班", leader="B", discipline=TeamDiscipline.INSTALLATION
    )


@pytest.fixture
def drawing_j1(project_j):
    return DrawingInfo.objects.create(project=project_j, drawing_no="DWG-J-001", purpose="主体")


@pytest.fixture
def drawing_j2(project_j):
    return DrawingInfo.objects.create(project=project_j, drawing_no="DWG-J-002", purpose="管道")


@pytest.fixture
def material_j1(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 8163", standard_no="GB/T 8163-2018", standard_name="无缝钢管"
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def material_j2(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 1499.2", standard_no="GB 1499.2-2024", standard_name="螺纹钢"
    )
    variety = MaterialVariety.objects.create(name="螺纹钢", spec_model="HRB400 Φ16", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="HRB400")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def planner_j(db):
    u = User.objects.create_user(username="j_planner", password="t", is_staff=True)
    u.groups.add(Group.objects.get(name="计划员"))
    return u


@pytest.fixture
def keeper_j(db):
    u = User.objects.create_user(username="j_keeper", password="t", is_staff=True)
    u.groups.add(Group.objects.get(name="仓库管理员"))
    return u


@pytest.fixture
def info_admin_j(db):
    u = User.objects.create_user(username="j_info", password="t", is_staff=True)
    u.groups.add(Group.objects.get(name="信息管理员"))
    return u


API_URL = "/planning/api/demand-filter-options/"


@pytest.mark.django_db
class TestDemandFilterOptionsAPI:
    def test_no_filter_returns_all_values(
        self, client, planner_j, project_j, team_j1, team_j2, drawing_j1, material_j1
    ):
        _create_plan(project_j, team_j1, drawing_j1, "张三", planner_j, material_j1)
        _create_plan(project_j, team_j2, drawing_j1, "李四", planner_j, material_j1)

        _setup_session(client, planner_j, project_j)
        resp = client.get(API_URL + "?column=team_id")
        assert resp.status_code == 200
        data = resp.json()
        values = [v["value"] for v in data["values"]]
        assert str(team_j1.id) in values
        assert str(team_j2.id) in values

    def test_other_column_filter_narrows_values(
        self, client, planner_j, project_j, team_j1, team_j2, drawing_j1, material_j1
    ):
        _create_plan(project_j, team_j1, drawing_j1, "张三", planner_j, material_j1)
        _create_plan(project_j, team_j2, drawing_j1, "李四", planner_j, material_j1)

        _setup_session(client, planner_j, project_j)
        resp = client.get(API_URL + f"?column=submitted_by&team_id={team_j1.id}")
        data = resp.json()
        labels = [v["label"] for v in data["values"]]
        assert "张三" in labels
        assert "李四" not in labels

    def test_own_filter_does_not_affect_own_values(
        self, client, planner_j, project_j, team_j1, team_j2, drawing_j1, material_j1
    ):
        _create_plan(project_j, team_j1, drawing_j1, "张三", planner_j, material_j1)
        _create_plan(project_j, team_j2, drawing_j1, "李四", planner_j, material_j1)

        _setup_session(client, planner_j, project_j)
        resp = client.get(API_URL + f"?column=team_id&team_id={team_j1.id}")
        data = resp.json()
        values = [v["value"] for v in data["values"]]
        assert str(team_j1.id) in values
        assert str(team_j2.id) in values

    def test_keeper_cannot_see_draft_submitted_by(
        self, client, keeper_j, planner_j, project_j, team_j1, drawing_j1, material_j1
    ):
        _create_plan(project_j, team_j1, drawing_j1, "草稿人", planner_j, material_j1, status="draft")
        _create_plan(project_j, team_j1, drawing_j1, "已提交人", planner_j, material_j1, status="submitted")
        PlannerKeeperLink.objects.create(planner=planner_j, keeper=keeper_j)

        _setup_session(client, keeper_j, project_j)
        resp = client.get(API_URL + "?column=submitted_by")
        data = resp.json()
        labels = [v["label"] for v in data["values"]]
        assert "已提交人" in labels
        assert "草稿人" not in labels

    def test_project_isolation(self, client, planner_j, project_j, project_j2, team_j1, drawing_j1, material_j1):
        _create_plan(project_j, team_j1, drawing_j1, "张三", planner_j, material_j1)
        team_other = Team.objects.create(
            project=project_j2, team_name="其他班组", leader="X", discipline=TeamDiscipline.CIVIL
        )
        drawing_other = DrawingInfo.objects.create(project=project_j2, drawing_no="DWG-OTHER", purpose="其他")
        _create_plan(project_j2, team_other, drawing_other, "王五", planner_j, material_j1)

        _setup_session(client, planner_j, project_j)
        resp = client.get(API_URL + "?column=team_id")
        data = resp.json()
        labels = [v["label"] for v in data["values"]]
        assert "土建A班" in labels
        assert "其他班组" not in labels

    def test_invalid_column_returns_400(self, client, planner_j, project_j):
        _setup_session(client, planner_j, project_j)
        resp = client.get(API_URL + "?column=invalid_field")
        assert resp.status_code == 400

    def test_missing_column_returns_400(self, client, planner_j, project_j):
        _setup_session(client, planner_j, project_j)
        resp = client.get(API_URL)
        assert resp.status_code == 400

    def test_status_filter_narrows_team(self, client, planner_j, project_j, team_j1, team_j2, drawing_j1, material_j1):
        _create_plan(project_j, team_j1, drawing_j1, "张三", planner_j, material_j1, status="submitted")
        _create_plan(project_j, team_j2, drawing_j1, "李四", planner_j, material_j1, status="draft")

        _setup_session(client, planner_j, project_j)
        resp = client.get(API_URL + "?column=team_id&status=submitted")
        data = resp.json()
        values = [v["value"] for v in data["values"]]
        assert str(team_j1.id) in values
        assert str(team_j2.id) not in values

    def test_material_column_returns_values(
        self, client, planner_j, project_j, team_j1, drawing_j1, material_j1, material_j2
    ):
        _create_plan(project_j, team_j1, drawing_j1, "张三", planner_j, material_j1)
        plan2 = DemandPlan.objects.create(
            project=project_j, team=team_j1, drawing=drawing_j1, submitted_by="李四", entered_by=planner_j
        )
        DemandPlanItem.objects.create(
            demand_plan=plan2,
            line_no=1,
            material=material_j2,
            qty=Decimal("50"),
            unit="kg",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan2, planner_j)

        _setup_session(client, planner_j, project_j)
        resp = client.get(API_URL + "?column=material_id")
        data = resp.json()
        values = [v["value"] for v in data["values"]]
        assert str(material_j1.id) in values
        assert str(material_j2.id) in values

    def test_query_count_fixed(
        self, client, planner_j, project_j, team_j1, drawing_j1, material_j1, django_assert_max_num_queries
    ):
        for i in range(20):
            d = DrawingInfo.objects.create(project=project_j, drawing_no=f"DWG-QC-{i}", purpose="测试")
            _create_plan(project_j, team_j1, d, f"申报人{i}", planner_j, material_j1)

        _setup_session(client, planner_j, project_j)
        # T5e：可见范围共用函数带来少量固定查询（用户组、经手记录、代办授权），数量不随行数增长
        with django_assert_max_num_queries(12):
            resp = client.get(API_URL + "?column=submitted_by")
        assert resp.status_code == 200
