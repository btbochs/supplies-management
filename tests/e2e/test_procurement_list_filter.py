"""T5a Task H e2e: 采购计划列表 Excel 式筛选交互测试。"""

from datetime import date
from decimal import Decimal

import pytest

from apps.core.models import (
    DrawingInfo,
    MaterialMaster,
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


def _setup_data(e2e_project, e2e_planner):
    std = StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_name="无缝钢管",
        status="active",
        standard_family_code="GB 8163",
    )
    from apps.core.models import DictMaterialTexture, MaterialVariety

    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster(variety=variety, material_texture=texture, standard_reference=std)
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
    dwg1 = DrawingInfo.objects.create(project=e2e_project, drawing_no="DWG-E2E-001", purpose="主体")
    dwg2 = DrawingInfo.objects.create(project=e2e_project, drawing_no="DWG-E2E-002", purpose="管道")
    dwg3 = DrawingInfo.objects.create(project=e2e_project, drawing_no="DWG-E2E-003", purpose="电气")

    plans = []
    for _i, (team, dwg, submitter) in enumerate(
        [
            (team_a, dwg1, "张三"),
            (team_b, dwg2, "李四"),
            (team_a, dwg3, "王五"),
        ]
    ):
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

    return plans, [dwg1, dwg2, dwg3], [team_a, team_b]


@pytest.mark.e2e
@pytest.mark.django_db(transaction=True)
def test_procurement_list_filter_interaction(page, live_server, e2e_project, e2e_planner):
    plans, drawings, teams = _setup_data(e2e_project, e2e_planner)

    login(page, live_server, "e2e_planner", next_url="/procurement/plan/")
    select_project(page, live_server, "E2E测试项目")

    page.goto(f"{live_server.url}/procurement/plan/")
    page.wait_for_selector("table tbody tr", timeout=5000)

    rows = page.locator("table tbody tr")
    initial_count = rows.count()
    assert initial_count == 3

    drawing_filter_icon = page.locator('.filter-icon[data-field="drawing"]')
    drawing_filter_icon.click()

    drawing_panel = page.locator('.filter-panel[data-filter-panel="drawing"]')
    drawing_panel.wait_for(state="visible", timeout=2000)

    checkboxes = drawing_panel.locator('.filter-checkbox-list input[type="checkbox"]')
    checkboxes.nth(0).check()
    checkboxes.nth(1).check()

    drawing_panel.locator(".filter-apply").click()
    page.wait_for_load_state("networkidle")

    rows_after_drawing = page.locator("table tbody tr")
    assert rows_after_drawing.count() == 2

    clear_btn = page.locator(".clear-all-filters")
    if clear_btn.count() > 0:
        clear_btn.click()
        page.wait_for_load_state("networkidle")

        rows_final = page.locator("table tbody tr")
        assert rows_final.count() == 3
