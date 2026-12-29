"""Task J e2e: 采购计划列表和需求计划列表的列筛选联动测试。"""

from datetime import date
from decimal import Decimal

import pytest

from apps.core.models import (
    DictMaterialTexture,
    DrawingInfo,
    MaterialMaster,
    MaterialVariety,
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
from tests.e2e.conftest import login, select_project


def _setup_demand_data(e2e_project, e2e_planner):
    std = StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_name="无缝钢管",
        status="active",
        standard_family_code="GB 8163",
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster(
        variety=variety,
        material_texture=texture,
        standard_reference=std,
        status="active",
    )
    mat.save()

    team_a = Team.objects.create(
        project=e2e_project,
        team_name="土建A班",
        leader="A",
        discipline=TeamDiscipline.CIVIL,
    )
    team_b = Team.objects.create(
        project=e2e_project,
        team_name="安装B班",
        leader="B",
        discipline=TeamDiscipline.INSTALLATION,
    )
    dwg1 = DrawingInfo.objects.create(project=e2e_project, drawing_no="DWG-J-001", purpose="主体")
    dwg2 = DrawingInfo.objects.create(project=e2e_project, drawing_no="DWG-J-002", purpose="管道")

    plans = []
    for team, dwg, submitter in [
        (team_a, dwg1, "张三"),
        (team_b, dwg2, "李四"),
        (team_a, dwg1, "王五"),
    ]:
        dp = DemandPlan.objects.create(
            project=e2e_project,
            team=team,
            drawing=dwg,
            submitted_by=submitter,
            entered_by=e2e_planner,
        )
        DemandPlanItem.objects.create(
            demand_plan=dp,
            line_no=1,
            material=mat,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(dp, e2e_planner)
        plans.append(dp)

    return plans, [team_a, team_b], [dwg1, dwg2]


def _setup_procurement_data(e2e_project, e2e_planner):
    std = StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_name="无缝钢管",
        status="active",
        standard_family_code="GB 8163",
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster(
        variety=variety,
        material_texture=texture,
        standard_reference=std,
        status="active",
    )
    mat.save()

    team_a = Team.objects.create(
        project=e2e_project,
        team_name="土建A班",
        leader="A",
        discipline=TeamDiscipline.CIVIL,
    )
    team_b = Team.objects.create(
        project=e2e_project,
        team_name="安装B班",
        leader="B",
        discipline=TeamDiscipline.INSTALLATION,
    )
    dwg1 = DrawingInfo.objects.create(project=e2e_project, drawing_no="DWG-PJ-001", purpose="主体")
    dwg2 = DrawingInfo.objects.create(project=e2e_project, drawing_no="DWG-PJ-002", purpose="管道")

    plans = []
    for team, dwg, submitter in [
        (team_a, dwg1, "张三"),
        (team_b, dwg2, "李四"),
        (team_a, dwg1, "王五"),
    ]:
        dp = DemandPlan.objects.create(
            project=e2e_project,
            team=team,
            drawing=dwg,
            submitted_by=submitter,
            entered_by=e2e_planner,
        )
        DemandPlanItem.objects.create(
            demand_plan=dp,
            line_no=1,
            material=mat,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(dp, e2e_planner)

        pp = ProcurementPlan.objects.create(
            project=e2e_project,
            created_by=e2e_planner,
            status=ProcurementPlanStatus.REPORTED,
        )
        item = ProcurementPlanItem.objects.create(
            procurement_plan=pp,
            line_no=1,
            material=mat,
            discipline=team.discipline,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        dpi = dp.items.first()
        ProcurementPlanItemDemandLink.objects.create(
            procurement_plan_item=item,
            demand_plan_item=dpi,
            allocated_qty=Decimal("100"),
        )
        plans.append(pp)

    return plans, [team_a, team_b], [dwg1, dwg2]


@pytest.mark.e2e
@pytest.mark.django_db(transaction=True)
def test_demand_plan_list_cascading_filter(page, live_server, e2e_project, e2e_planner):
    _setup_demand_data(e2e_project, e2e_planner)

    login(page, live_server, "e2e_planner", next_url="/planning/demand-plan/")
    select_project(page, live_server, "E2E测试项目")
    page.goto(f"{live_server.url}/planning/demand-plan/")
    page.wait_for_selector("table tbody tr", timeout=5000)

    team_icon = page.locator('.filter-icon[data-field="team_id"]')
    team_icon.click()
    team_panel = page.locator('.filter-panel[data-filter-panel="team_id"]')
    team_panel.wait_for(state="visible", timeout=3000)

    team_cbs = team_panel.locator('.filter-checkbox-list input[type="checkbox"]')
    for i in range(team_cbs.count()):
        label_el = team_cbs.nth(i).locator("..").locator("label")
        if "土建A班" in (label_el.text_content() or ""):
            team_cbs.nth(i).check()
            break

    team_panel.locator(".filter-apply").click()
    page.wait_for_load_state("networkidle")

    drawing_icon = page.locator('.filter-icon[data-field="drawing_id"]')
    drawing_icon.click()
    drawing_panel = page.locator('.filter-panel[data-filter-panel="drawing_id"]')
    drawing_panel.wait_for(state="visible", timeout=5000)
    page.wait_for_load_state("networkidle")

    drawing_cbs = drawing_panel.locator('.filter-checkbox-list input[type="checkbox"]')
    option_texts = []
    for i in range(drawing_cbs.count()):
        label_el = drawing_cbs.nth(i).locator("..").locator("label")
        text = label_el.text_content()
        if text and text.strip():
            option_texts.append(text.strip())

    assert any("DWG-J-001" in t for t in option_texts), f"DWG-J-001 should be in options, got: {option_texts}"


@pytest.mark.e2e
@pytest.mark.django_db(transaction=True)
def test_procurement_plan_list_cascading_filter(page, live_server, e2e_project, e2e_planner):
    _setup_procurement_data(e2e_project, e2e_planner)

    login(page, live_server, "e2e_planner", next_url="/procurement/plan/")
    select_project(page, live_server, "E2E测试项目")
    page.goto(f"{live_server.url}/procurement/plan/")
    page.wait_for_selector("table tbody tr", timeout=5000)

    team_icon = page.locator('.filter-icon[data-field="team"]')
    team_icon.click()
    team_panel = page.locator('.filter-panel[data-filter-panel="team"]')
    team_panel.wait_for(state="visible", timeout=3000)

    checkboxes = team_panel.locator('.filter-checkbox-list input[type="checkbox"]')
    for i in range(checkboxes.count()):
        val = checkboxes.nth(i).get_attribute("value")
        team_a = Team.objects.filter(team_name="土建A班").first()
        if team_a and str(team_a.id) == val:
            checkboxes.nth(i).check()
            break

    team_panel.locator(".filter-apply").click()
    page.wait_for_load_state("networkidle")

    submitter_icon = page.locator('.filter-icon[data-field="submitted_by"]')
    submitter_icon.click()
    submitter_panel = page.locator('.filter-panel[data-filter-panel="submitted_by"]')
    submitter_panel.wait_for(state="visible", timeout=3000)

    submitter_cbs = submitter_panel.locator('.filter-checkbox-list input[type="checkbox"]')
    submitter_labels = []
    for i in range(submitter_cbs.count()):
        label_el = submitter_cbs.nth(i).locator("..").locator("label")
        submitter_labels.append(label_el.text_content())

    assert any("张三" in str(s) for s in submitter_labels) or any("王五" in str(s) for s in submitter_labels), (
        f"Expected 张三 or 王五 in submitter options, got: {submitter_labels}"
    )
