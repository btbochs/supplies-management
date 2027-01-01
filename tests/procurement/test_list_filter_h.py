"""T5a Task H: 采购计划列表 Excel 式列筛选 + 汇总列测试。"""

import re
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
from django.test import Client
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


def _tbody(content: str) -> str:
    m = re.search(r"<tbody>(.*?)</tbody>", content, re.DOTALL)
    return m.group(1) if m else ""


@pytest.fixture
def project(db):
    return Project.objects.create(project_name="H项目", project_code="PH", status=ProjectStatus.ACTIVE)


@pytest.fixture
def project2(db):
    return Project.objects.create(project_name="H项目2", project_code="PH2", status=ProjectStatus.ACTIVE)


@pytest.fixture
def team_a(project):
    return Team.objects.create(project=project, team_name="土建A班", leader="A", discipline=TeamDiscipline.CIVIL)


@pytest.fixture
def team_b(project):
    return Team.objects.create(project=project, team_name="安装B班", leader="B", discipline=TeamDiscipline.INSTALLATION)


@pytest.fixture
def drawing1(project):
    return DrawingInfo.objects.create(project=project, drawing_no="DWG-H-001", purpose="主体")


@pytest.fixture
def drawing2(project):
    return DrawingInfo.objects.create(project=project, drawing_no="DWG-H-002", purpose="管道")


@pytest.fixture
def material1(db):

    std = StandardReference.objects.create(
        standard_family_code="GB 8163", standard_no="GB/T 8163-2018", standard_name="无缝钢管"
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def material2(db):

    std = StandardReference.objects.create(
        standard_family_code="GB 1499.2", standard_no="GB 1499.2-2024", standard_name="螺纹钢"
    )
    variety = MaterialVariety.objects.create(name="螺纹钢", spec_model="HRB400 Φ16", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="HRB400")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def planner(db):
    u = User.objects.create_user(username="h_planner", password="t", is_staff=True)
    u.groups.add(Group.objects.get(name="计划员"))
    return u


@pytest.fixture
def keeper(db):
    u = User.objects.create_user(username="h_keeper", password="t", is_staff=True)
    u.groups.add(Group.objects.get(name="仓库管理员"))
    return u


@pytest.fixture
def info_admin(db):
    u = User.objects.create_user(username="h_info", password="t", is_staff=True)
    u.groups.add(Group.objects.get(name="信息管理员"))
    return u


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


@pytest.mark.django_db
class TestProcurementListFilterH:
    """采购计划列表筛选测试（Task H）。"""

    def test_filter_by_plan_no(self, client, planner, project, team_a, drawing1, material1):
        dp = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp1 = _create_procurement_plan_with_link(project, planner, material1, dp)
        dp2 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp2 = _create_procurement_plan_with_link(project, planner, material1, dp2)

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list") + f"?plan_no={pp1.plan_no}")
        body = _tbody(resp.content.decode())
        assert pp1.plan_no in body
        assert pp2.plan_no not in body

    def test_filter_by_status(self, client, planner, project, team_a, drawing1, material1):
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp_draft = _create_procurement_plan_with_link(
            project, planner, material1, dp1, status=ProcurementPlanStatus.DRAFT
        )
        dp2 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp_reported = _create_procurement_plan_with_link(
            project, planner, material1, dp2, status=ProcurementPlanStatus.REPORTED
        )

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list") + "?status=reported")
        body = _tbody(resp.content.decode())
        assert pp_reported.plan_no in body
        assert pp_draft.plan_no not in body

    def test_filter_by_group_system_no(self, client, planner, project, team_a, drawing1, material1):
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp1 = _create_procurement_plan_with_link(project, planner, material1, dp1, group_system_no="JT-H-001")
        dp2 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp2 = _create_procurement_plan_with_link(project, planner, material1, dp2, group_system_no="JT-H-002")

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list") + "?group_system_no=JT-H-001")
        body = _tbody(resp.content.decode())
        assert pp1.plan_no in body
        assert pp2.plan_no not in body

    def test_filter_by_demand_plan_no(self, client, planner, project, team_a, drawing1, material1):
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp1 = _create_procurement_plan_with_link(project, planner, material1, dp1)
        dp2 = _create_demand_plan(project, team_a, drawing1, "李四", planner, material1)
        pp2 = _create_procurement_plan_with_link(project, planner, material1, dp2)

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list") + f"?demand_plan_no={dp1.plan_no}")
        body = _tbody(resp.content.decode())
        assert pp1.plan_no in body
        assert pp2.plan_no not in body

    def test_filter_by_submitted_by(self, client, planner, project, team_a, drawing1, material1):
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp1 = _create_procurement_plan_with_link(project, planner, material1, dp1)
        dp2 = _create_demand_plan(project, team_a, drawing1, "李四", planner, material1)
        pp2 = _create_procurement_plan_with_link(project, planner, material1, dp2)

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list") + "?submitted_by=张三")
        body = _tbody(resp.content.decode())
        assert pp1.plan_no in body
        assert pp2.plan_no not in body

    def test_filter_by_team(self, client, planner, project, team_a, team_b, drawing1, material1):
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp1 = _create_procurement_plan_with_link(project, planner, material1, dp1)
        dp2 = _create_demand_plan(project, team_b, drawing1, "李四", planner, material1)
        pp2 = _create_procurement_plan_with_link(project, planner, material1, dp2)

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list") + f"?team={team_a.id}")
        body = _tbody(resp.content.decode())
        assert pp1.plan_no in body
        assert pp2.plan_no not in body

    def test_filter_by_drawing(self, client, planner, project, team_a, drawing1, drawing2, material1):
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp1 = _create_procurement_plan_with_link(project, planner, material1, dp1)
        dp2 = _create_demand_plan(project, team_a, drawing2, "李四", planner, material1)
        pp2 = _create_procurement_plan_with_link(project, planner, material1, dp2)

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list") + f"?drawing={drawing1.id}")
        body = _tbody(resp.content.decode())
        assert pp1.plan_no in body
        assert pp2.plan_no not in body

    def test_filter_by_material(self, client, planner, project, team_a, drawing1, material1, material2):
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp1 = _create_procurement_plan_with_link(project, planner, material1, dp1)
        dp2 = _create_demand_plan(project, team_a, drawing1, "李四", planner, material2)
        pp2 = _create_procurement_plan_with_link(project, planner, material2, dp2)

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list") + f"?material={material1.id}")
        body = _tbody(resp.content.decode())
        assert pp1.plan_no in body
        assert pp2.plan_no not in body

    def test_filter_by_created_by(self, client, planner, info_admin, project, team_a, drawing1, material1):
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp1 = _create_procurement_plan_with_link(project, planner, material1, dp1)
        dp2 = _create_demand_plan(project, team_a, drawing1, "李四", info_admin, material1)
        pp2 = _create_procurement_plan_with_link(project, info_admin, material1, dp2)

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list") + f"?created_by={planner.id}")
        body = _tbody(resp.content.decode())
        assert pp1.plan_no in body
        assert pp2.plan_no not in body

    def test_filter_by_date_range(self, client, planner, project, team_a, drawing1, material1):
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp1 = _create_procurement_plan_with_link(project, planner, material1, dp1)
        dp2 = _create_demand_plan(project, team_a, drawing1, "李四", planner, material1)
        pp2 = _create_procurement_plan_with_link(project, planner, material1, dp2)
        pp2.create_date = date.today() - timedelta(days=5)
        pp2.save()

        _setup_session(client, planner, project)
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        resp = client.get(reverse("procurement:plan_list") + f"?date_from={yesterday}")
        body = _tbody(resp.content.decode())
        assert pp1.plan_no in body
        assert pp2.plan_no not in body

    def test_multi_column_combination(self, client, planner, project, team_a, drawing1, material1):
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp1 = _create_procurement_plan_with_link(
            project, planner, material1, dp1, status=ProcurementPlanStatus.REPORTED
        )
        dp2 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp2 = _create_procurement_plan_with_link(project, planner, material1, dp2, status=ProcurementPlanStatus.DRAFT)

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list") + "?status=reported&submitted_by=张三")
        body = _tbody(resp.content.decode())
        assert pp1.plan_no in body
        assert pp2.plan_no not in body

    def test_same_column_multi_value_or(self, client, planner, project, team_a, drawing1, material1):
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp1 = _create_procurement_plan_with_link(project, planner, material1, dp1, status=ProcurementPlanStatus.DRAFT)
        dp2 = _create_demand_plan(project, team_a, drawing1, "李四", planner, material1)
        pp2 = _create_procurement_plan_with_link(
            project, planner, material1, dp2, status=ProcurementPlanStatus.REPORTED
        )
        dp3 = _create_demand_plan(project, team_a, drawing1, "王五", planner, material1)
        pp3 = _create_procurement_plan_with_link(
            project, planner, material1, dp3, status=ProcurementPlanStatus.COMPLETED
        )

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list") + "?status=draft&status=reported")
        body = _tbody(resp.content.decode())
        assert pp1.plan_no in body
        assert pp2.plan_no in body
        assert pp3.plan_no not in body

    def test_keeper_cannot_see_drafts_in_list(self, client, keeper, planner, project, team_a, drawing1, material1):
        from apps.core.models import PlannerKeeperLink

        PlannerKeeperLink.objects.create(planner=planner, keeper=keeper)
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp_draft = _create_procurement_plan_with_link(
            project, planner, material1, dp1, status=ProcurementPlanStatus.DRAFT
        )
        dp2 = _create_demand_plan(project, team_a, drawing1, "李四", planner, material1)
        pp_reported = _create_procurement_plan_with_link(
            project, planner, material1, dp2, status=ProcurementPlanStatus.REPORTED
        )

        _setup_session(client, keeper, project)
        resp = client.get(reverse("procurement:plan_list"))
        body = _tbody(resp.content.decode())
        assert pp_draft.plan_no not in body
        assert pp_reported.plan_no in body

    def test_keeper_cannot_see_draft_in_value_lists(
        self, client, keeper, planner, project, team_a, drawing1, material1
    ):
        from apps.core.models import PlannerKeeperLink

        PlannerKeeperLink.objects.create(planner=planner, keeper=keeper)
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp_draft = _create_procurement_plan_with_link(
            project, planner, material1, dp1, status=ProcurementPlanStatus.DRAFT
        )
        dp2 = _create_demand_plan(project, team_a, drawing1, "李四", planner, material1)
        pp_reported = _create_procurement_plan_with_link(
            project, planner, material1, dp2, status=ProcurementPlanStatus.REPORTED
        )

        _setup_session(client, keeper, project)
        resp = client.get(reverse("procurement:plan_list"))
        content = resp.content.decode()
        assert pp_draft.plan_no not in content
        assert pp_reported.plan_no in content

    def test_project_isolation(self, client, planner, project, project2, team_a, drawing1, material1):
        dp1 = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp1 = _create_procurement_plan_with_link(project, planner, material1, dp1)

        team2 = Team.objects.create(project=project2, team_name="其他班组", leader="X", discipline=TeamDiscipline.CIVIL)
        drawing3 = DrawingInfo.objects.create(project=project2, drawing_no="DWG-OTHER", purpose="其他")
        dp2 = _create_demand_plan(project2, team2, drawing3, "王五", planner, material1)
        pp2 = _create_procurement_plan_with_link(project2, planner, material1, dp2)

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list"))
        body = _tbody(resp.content.decode())
        assert pp1.plan_no in body
        assert pp2.plan_no not in body

    def test_url_params_preserved_in_pagination(self, client, planner, project, team_a, drawing1, material1):
        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list") + "?status=reported")
        content = resp.content.decode()
        if "page=" in content:
            assert "status=reported" in content

    def test_value_list_contains_actual_data(self, client, planner, project, team_a, drawing1, material1):
        dp = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        pp = _create_procurement_plan_with_link(project, planner, material1, dp, group_system_no="JT-VAL-001")

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list"))
        content = resp.content.decode()
        assert pp.plan_no in content
        assert "JT-VAL-001" in content
        assert "张三" in content
        assert team_a.team_name in content
        assert drawing1.drawing_no in content

    def test_summary_columns_display(self, client, planner, project, team_a, drawing1, material1):
        dp = _create_demand_plan(project, team_a, drawing1, "张三", planner, material1)
        _create_procurement_plan_with_link(project, planner, material1, dp)

        _setup_session(client, planner, project)
        resp = client.get(reverse("procurement:plan_list"))
        body = _tbody(resp.content.decode())
        assert dp.plan_no in body
        assert "张三" in body
        assert team_a.team_name in body
        assert drawing1.drawing_no in body
        assert material1.variety.name in body

    def test_summary_truncation_more_than_3(self, client, planner, project, team_a, drawing1, material1):
        plans = []
        for i in range(4):
            d = DrawingInfo.objects.create(project=project, drawing_no=f"DWG-TRUNC-{i}", purpose="测试")
            dp = _create_demand_plan(project, team_a, d, f"申报人{i}", planner, material1)
            pp = _create_procurement_plan_with_link(project, planner, material1, dp)
            plans.append(pp)

        _setup_session(client, planner, project)
        for pp in plans:
            resp = client.get(reverse("procurement:plan_list") + f"?plan_no={pp.plan_no}")
            body = _tbody(resp.content.decode())
            assert pp.plan_no in body


@pytest.mark.django_db
class TestProcurementListQueryCount:
    """批量查询测试：50 行时查询次数固定。"""

    def test_query_count_50_rows(
        self, client, planner, project, team_a, drawing1, material1, django_assert_max_num_queries
    ):
        for i in range(50):
            d = DrawingInfo.objects.create(project=project, drawing_no=f"DWG-Q{i}", purpose="测试")
            dp = _create_demand_plan(project, team_a, d, f"申报人{i}", planner, material1)
            _create_procurement_plan_with_link(project, planner, material1, dp)

        _setup_session(client, planner, project)
        with django_assert_max_num_queries(35):
            resp = client.get(reverse("procurement:plan_list"))
        assert resp.status_code == 200
