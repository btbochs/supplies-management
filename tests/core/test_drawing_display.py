"""图号统一显示函数测试（缺陷修复）。

规则：所有显示图号的地方用一处共用函数：
- 有图号：图号-用途（用途为空只显示图号）；
- 无图号：无图号-使用部位（如"无图号-高加转运"，部位为空只显示"无图号"）；
- 图号列筛选值：无图号的按使用部位筛选（哨兵值 loc:使用部位）。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
from django.urls import reverse

from apps.core.models import (
    DrawingInfo,
    MaterialVariety,
    Project,
    ProjectStatus,
    Supplier,
    SupplierStatus,
    Team,
    TeamDiscipline,
)
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan
from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementSource,
)
from apps.procurement.services.contract import create_contract
from apps.procurement.services.procurement_plan import create_procurement_plan_from_demands, mark_reported
from apps.procurement.services.summary import build_summary

pytestmark = pytest.mark.django_db

NO_DRAWING_LOC = "高加转运"
DRAWING_LABEL = "DWG-001-主体结构"
NO_DRAWING_LABEL = f"无图号-{NO_DRAWING_LOC}"


def _make_user(username, group_name):
    user = User.objects.create_user(username=username, password="x", is_staff=True)
    user.groups.add(Group.objects.get(name=group_name))
    return user


@pytest.fixture
def dw_project(db):
    return Project.objects.create(project_name="图号项目", project_code="DW", status=ProjectStatus.ACTIVE)


@pytest.fixture
def dw_team(dw_project):
    return Team.objects.create(project=dw_project, team_name="图号班组", leader="张三", discipline=TeamDiscipline.CIVIL)


@pytest.fixture
def dw_drawing(dw_project):
    return DrawingInfo.objects.create(
        project=dw_project, drawing_no="DWG-001", drawing_version="v1", purpose="主体结构"
    )


@pytest.fixture
def dw_material(db):
    variety = MaterialVariety.objects.create(name="图号钢管", spec_model="Φ150", base_unit="米")
    return variety.concrete_materials.create()


@pytest.fixture
def dw_planner(db):
    return _make_user("dw_planner", "计划员")


@pytest.fixture
def dw_su(db):
    return User.objects.create_superuser(username="dw_su", password="x", email="dw@su.com")


def _make_plan(project, team, material, user, drawing=None, usage_location=""):
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        usage_location=usage_location,
        submitted_by="张三",
        entered_by=user,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan, line_no=1, material=material, qty=Decimal("10"), unit="米", need_date=date(2026, 12, 1)
    )
    submit_plan(plan, user)
    return plan


def _login(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()


class TestFormatFunction:
    def test_drawing_with_purpose(self, dw_drawing):
        from apps.core.utils import format_drawing_display

        assert format_drawing_display(dw_drawing) == DRAWING_LABEL

    def test_drawing_without_purpose(self, dw_project):
        from apps.core.utils import format_drawing_display

        d = DrawingInfo.objects.create(project=dw_project, drawing_no="DWG-002", purpose="")
        assert format_drawing_display(d) == "DWG-002"

    def test_no_drawing_with_location(self):
        from apps.core.utils import format_drawing_display

        assert format_drawing_display(None, NO_DRAWING_LOC) == NO_DRAWING_LABEL

    def test_no_drawing_no_location(self):
        from apps.core.utils import format_drawing_display

        assert format_drawing_display(None, "") == "无图号"
        assert format_drawing_display(None) == "无图号"


class TestDemandPlanPages:
    def test_list_shows_both_forms(self, client, dw_project, dw_team, dw_drawing, dw_material, dw_planner):
        _make_plan(dw_project, dw_team, dw_material, dw_planner, drawing=dw_drawing)
        _make_plan(dw_project, dw_team, dw_material, dw_planner, usage_location=NO_DRAWING_LOC)
        _login(client, dw_planner, dw_project)
        content = client.get(reverse("planning:demand_plan_list")).content.decode()
        assert DRAWING_LABEL in content
        assert NO_DRAWING_LABEL in content

    def test_list_filter_panel_has_no_drawing_option(
        self, client, dw_project, dw_team, dw_drawing, dw_material, dw_planner
    ):
        _make_plan(dw_project, dw_team, dw_material, dw_planner, drawing=dw_drawing)
        _make_plan(dw_project, dw_team, dw_material, dw_planner, usage_location=NO_DRAWING_LOC)
        _login(client, dw_planner, dw_project)
        content = client.get(reverse("planning:demand_plan_list")).content.decode()
        assert f'value="loc:{NO_DRAWING_LOC}"' in content
        assert NO_DRAWING_LABEL in content

    def test_list_filter_by_location(self, client, dw_project, dw_team, dw_drawing, dw_material, dw_planner):
        p_draw = _make_plan(dw_project, dw_team, dw_material, dw_planner, drawing=dw_drawing)
        p_loc = _make_plan(dw_project, dw_team, dw_material, dw_planner, usage_location=NO_DRAWING_LOC)
        _login(client, dw_planner, dw_project)

        resp = client.get(reverse("planning:demand_plan_list") + f"?drawing_id=loc:{NO_DRAWING_LOC}")
        body = resp.content.decode()
        assert f"/planning/demand-plan/{p_loc.pk}/" in body
        assert f"/planning/demand-plan/{p_draw.pk}/" not in body

        # 真实图号 id 仍然可筛
        resp = client.get(reverse("planning:demand_plan_list") + f"?drawing_id={dw_drawing.pk}")
        body = resp.content.decode()
        assert f"/planning/demand-plan/{p_draw.pk}/" in body
        assert f"/planning/demand-plan/{p_loc.pk}/" not in body

    def test_filter_options_api(self, client, dw_project, dw_team, dw_drawing, dw_material, dw_planner):
        _make_plan(dw_project, dw_team, dw_material, dw_planner, drawing=dw_drawing)
        _make_plan(dw_project, dw_team, dw_material, dw_planner, usage_location=NO_DRAWING_LOC)
        _login(client, dw_planner, dw_project)
        resp = client.get("/planning/api/demand-filter-options/?column=drawing_id")
        values = {v["value"]: v["label"] for v in resp.json()["values"]}
        assert values.get(f"loc:{NO_DRAWING_LOC}") == NO_DRAWING_LABEL
        assert values.get(str(dw_drawing.pk)) == DRAWING_LABEL

    def test_detail_shows_no_drawing(self, client, dw_project, dw_team, dw_material, dw_planner):
        plan = _make_plan(dw_project, dw_team, dw_material, dw_planner, usage_location=NO_DRAWING_LOC)
        _login(client, dw_planner, dw_project)
        content = client.get(reverse("planning:demand_plan_detail", args=[plan.pk])).content.decode()
        assert NO_DRAWING_LABEL in content

    def test_edit_dropdown_uses_shared_label(self, client, dw_project, dw_team, dw_drawing, dw_material, dw_planner):
        _login(client, dw_planner, dw_project)
        content = client.get(reverse("planning:demand_plan_new")).content.decode()
        assert DRAWING_LABEL in content

    def test_import_result_page(self, client, dw_project, dw_team, dw_material, dw_planner):
        plan = _make_plan(dw_project, dw_team, dw_material, dw_planner, usage_location=NO_DRAWING_LOC)
        _login(client, dw_planner, dw_project)
        content = client.get(reverse("planning:import_result", args=[plan.pk])).content.decode()
        assert NO_DRAWING_LABEL in content


class TestProcurementPages:
    def _chain(self, dw_project, dw_team, dw_material, dw_planner, usage_location):
        dp = _make_plan(dw_project, dw_team, dw_material, dw_planner, usage_location=usage_location)
        item = dp.items.first()
        pp = create_procurement_plan_from_demands(dw_project, dw_planner, [item.pk])
        mark_reported(pp, user=dw_planner)
        return dp, pp

    def test_select_demands_page(self, client, dw_project, dw_team, dw_material, dw_planner):
        dp = _make_plan(dw_project, dw_team, dw_material, dw_planner, usage_location=NO_DRAWING_LOC)
        _login(client, dw_planner, dw_project)
        content = client.get(reverse("procurement:plan_new")).content.decode()
        assert NO_DRAWING_LABEL in content
        assert f'data-drawing="{NO_DRAWING_LABEL}"' in content
        assert dp.plan_no in content

    def test_plan_list_column_and_filter(self, client, dw_project, dw_team, dw_drawing, dw_material, dw_planner):
        _dp1, pp1 = self._chain(dw_project, dw_team, dw_material, dw_planner, NO_DRAWING_LOC)
        dp2 = _make_plan(dw_project, dw_team, dw_material, dw_planner, drawing=dw_drawing)
        pp2 = create_procurement_plan_from_demands(dw_project, dw_planner, [dp2.items.first().pk])
        mark_reported(pp2, user=dw_planner)

        _login(client, dw_planner, dw_project)
        content = client.get(reverse("procurement:plan_list")).content.decode()
        assert NO_DRAWING_LABEL in content
        assert DRAWING_LABEL in content
        # 图号筛选支持无图号（按使用部位）
        content = client.get(reverse("procurement:plan_list") + f"?drawing=loc:{NO_DRAWING_LOC}").content.decode()
        # 表格行（详情链接）只含命中的计划；筛选面板会列出全部编号，不能用编号全文断言
        assert f"/procurement/plan/{pp1.pk}/" in content
        assert f"/procurement/plan/{pp2.pk}/" not in content

    def test_plan_filter_options_api(self, client, dw_project, dw_team, dw_material, dw_planner):
        self._chain(dw_project, dw_team, dw_material, dw_planner, NO_DRAWING_LOC)
        _login(client, dw_planner, dw_project)
        resp = client.get("/procurement/api/plan-filter-options/?column=drawing")
        values = {v["value"]: v["label"] for v in resp.json()["values"]}
        assert values.get(f"loc:{NO_DRAWING_LOC}") == NO_DRAWING_LABEL

    def test_plan_detail_source_table(self, client, dw_project, dw_team, dw_material, dw_planner):
        _dp, pp = self._chain(dw_project, dw_team, dw_material, dw_planner, NO_DRAWING_LOC)
        _login(client, dw_planner, dw_project)
        content = client.get(reverse("procurement:plan_detail", args=[pp.pk])).content.decode()
        assert NO_DRAWING_LABEL in content

    def test_summary_row_and_export(self, client, dw_project, dw_team, dw_material, dw_planner):
        _dp, pp = self._chain(dw_project, dw_team, dw_material, dw_planner, NO_DRAWING_LOC)
        supplier = Supplier.objects.create(supplier_name="图号供应商", status=SupplierStatus.QUALIFIED)
        create_contract(
            project=dw_project,
            user=dw_planner,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="图号合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[
                {
                    "procurement_plan_item": pp.items.first(),
                    "contracted_qty": Decimal("5"),
                    "unit_price_incl_tax": Decimal("10"),
                    "tax_rate": Decimal("13"),
                }
            ],
        )
        result = build_summary(dw_project, user=dw_planner)
        assert result["table_rows"][0]["usage_location"] == NO_DRAWING_LABEL

        _login(client, dw_planner, dw_project)
        resp = client.get("/procurement/summary/export/")
        assert resp.status_code == 200


class TestAdminDrawingColumn:
    def test_admin_list_uses_shared_label(self, client, dw_su, dw_project, dw_team, dw_material, dw_planner):
        _make_plan(dw_project, dw_team, dw_material, dw_planner, usage_location=NO_DRAWING_LOC)
        client.force_login(dw_su)
        content = client.get("/admin/planning/demandplan/").content.decode()
        assert NO_DRAWING_LABEL in content
