"""Task H: 采购计划列表 Excel 风格筛选测试 fixtures"""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from apps.planning.models import DemandPlan, DemandPlanItem
from apps.procurement.models import ProcurementPlan, ProcurementPlanItem, ProcurementPlanItemDemandLink


@pytest.fixture
def procurement_plan_with_demand_links(
    planner_user,
    project,
    team_civil,
    team_installation,
    drawing,
    material,
    material2,
):
    """创建包含来源需求的采购计划测试数据"""
    # 创建两个需求计划
    demand_plan1 = DemandPlan.objects.create(
        plan_no="XQ000001",
        project=project,
        team=team_civil,
        drawing=drawing,
        submitted_by="张三",
        status="approved",
        created_by=planner_user,
    )

    demand_plan2 = DemandPlan.objects.create(
        plan_no="XQ000002",
        project=project,
        team=team_installation,
        drawing=drawing,
        submitted_by="李四",
        status="approved",
        created_by=planner_user,
    )

    # 创建需求明细
    demand_item1 = DemandPlanItem.objects.create(
        demand_plan=demand_plan1,
        material=material,
        qty=Decimal("100"),
        unit="米",
        need_date=date.today() + timedelta(days=30),
        line_no=1,
    )

    demand_item2 = DemandPlanItem.objects.create(
        demand_plan=demand_plan2,
        material=material2,
        qty=Decimal("200"),
        unit="kg",
        need_date=date.today() + timedelta(days=60),
        line_no=1,
    )

    # 创建采购计划
    procurement_plan = ProcurementPlan.objects.create(
        project=project,
        created_by=planner_user,
        status="draft",
        remark="测试采购计划",
    )

    # 创建采购明细
    procurement_item1 = ProcurementPlanItem.objects.create(
        procurement_plan=procurement_plan,
        material=material,
        discipline=team_civil.discipline,
        qty_needed_total=Decimal("100"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("100"),
        unit="米",
        line_no=1,
    )

    procurement_item2 = ProcurementPlanItem.objects.create(
        procurement_plan=procurement_plan,
        material=material2,
        discipline=team_installation.discipline,
        qty_needed_total=Decimal("200"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("200"),
        unit="kg",
        line_no=2,
    )

    # 创建来源需求关联
    ProcurementPlanItemDemandLink.objects.create(
        procurement_plan_item=procurement_item1,
        demand_plan_item=demand_item1,
        allocated_qty=Decimal("100"),
    )

    ProcurementPlanItemDemandLink.objects.create(
        procurement_plan_item=procurement_item2,
        demand_plan_item=demand_item2,
        allocated_qty=Decimal("200"),
    )

    return procurement_plan


@pytest.fixture
def procurement_plan_with_demands(
    planner_user,
    project,
    team_civil,
    team_installation,
    drawing,
    material,
    material2,
):
    """返回 (plan1, plan2) 两个采购计划，各带不同来源需求，用于列表筛选测试。"""
    demand_plan1 = DemandPlan.objects.create(
        plan_no="XQ100001",
        project=project,
        team=team_civil,
        drawing=drawing,
        submitted_by="张三",
        status="submitted",
        entered_by=planner_user,
    )
    demand_plan2 = DemandPlan.objects.create(
        plan_no="XQ100002",
        project=project,
        team=team_installation,
        drawing=drawing,
        submitted_by="李四",
        status="submitted",
        entered_by=planner_user,
    )
    demand_item1 = DemandPlanItem.objects.create(
        demand_plan=demand_plan1,
        material=material,
        qty=Decimal("100"),
        unit="米",
        need_date=date.today() + timedelta(days=30),
        line_no=1,
    )
    demand_item2 = DemandPlanItem.objects.create(
        demand_plan=demand_plan2,
        material=material2,
        qty=Decimal("200"),
        unit="kg",
        need_date=date.today() + timedelta(days=60),
        line_no=1,
    )

    plan1 = ProcurementPlan.objects.create(
        project=project,
        created_by=planner_user,
        status="draft",
        remark="采购计划1",
    )
    plan2 = ProcurementPlan.objects.create(
        project=project,
        created_by=planner_user,
        status="submitted",
        group_system_no="JT-TEST-001",
        remark="采购计划2",
    )

    item1 = ProcurementPlanItem.objects.create(
        procurement_plan=plan1,
        material=material,
        discipline=team_civil.discipline,
        qty_needed_total=Decimal("100"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("100"),
        unit="米",
        line_no=1,
    )
    item2 = ProcurementPlanItem.objects.create(
        procurement_plan=plan2,
        material=material2,
        discipline=team_installation.discipline,
        qty_needed_total=Decimal("200"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("200"),
        unit="kg",
        line_no=1,
    )

    ProcurementPlanItemDemandLink.objects.create(
        procurement_plan_item=item1,
        demand_plan_item=demand_item1,
        allocated_qty=Decimal("100"),
    )
    ProcurementPlanItemDemandLink.objects.create(
        procurement_plan_item=item2,
        demand_plan_item=demand_item2,
        allocated_qty=Decimal("200"),
    )

    return plan1, plan2


@pytest.fixture
def procurement_plan_with_multiple_demands(
    planner_user,
    project,
    team_civil,
    team_installation,
    drawing,
    material,
):
    """创建包含多个来源需求的采购计划"""
    # 创建多个需求计划
    demand_plans = []
    for i in range(5):
        dp = DemandPlan.objects.create(
            plan_no=f"XQ0000{i + 10:02d}",
            project=project,
            team=team_civil if i % 2 == 0 else team_installation,
            drawing=drawing,
            submitted_by=f"申报人{i + 1}",
            status="approved",
            created_by=planner_user,
        )
        demand_plans.append(dp)

    # 创建采购计划
    procurement_plan = ProcurementPlan.objects.create(
        project=project,
        created_by=planner_user,
        status="draft",
        remark="多来源采购计划",
    )

    # 创建采购明细并关联所有需求
    procurement_item = ProcurementPlanItem.objects.create(
        procurement_plan=procurement_plan,
        material=material,
        discipline=team_civil.discipline,
        qty_needed_total=Decimal("500"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("500"),
        unit="米",
        line_no=1,
    )

    for i, dp in enumerate(demand_plans):
        demand_item = DemandPlanItem.objects.create(
            demand_plan=dp,
            material=material,
            qty=Decimal("100"),
            unit="米",
            need_date=date.today() + timedelta(days=30 + i * 10),
            line_no=1,
        )
        ProcurementPlanItemDemandLink.objects.create(
            procurement_plan_item=procurement_item,
            demand_plan_item=demand_item,
            allocated_qty=Decimal("100"),
        )

    return procurement_plan


@pytest.fixture
def multiple_procurement_plans(planner_user, project, team_civil, drawing, material):
    """创建多个采购计划用于筛选测试"""
    plans = []

    for i in range(3):
        plan = ProcurementPlan.objects.create(
            project=project,
            created_by=planner_user,
            status=["draft", "submitted", "approved"][i],
            group_system_no=f"JT00{i + 1}" if i > 0 else "",
            remark=f"采购计划{i + 1}",
        )

        demand_plan = DemandPlan.objects.create(
            plan_no=f"XQ0000{i + 20:02d}",
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by=f"申报人{chr(65 + i)}",  # A, B, C
            status="approved",
            created_by=planner_user,
        )

        demand_item = DemandPlanItem.objects.create(
            demand_plan=demand_plan,
            material=material,
            qty=Decimal("100"),
            unit="米",
            need_date=date.today() + timedelta(days=30),
            line_no=1,
        )

        procurement_item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            material=material,
            discipline=team_civil.discipline,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
            line_no=1,
        )

        ProcurementPlanItemDemandLink.objects.create(
            procurement_plan_item=procurement_item,
            demand_plan_item=demand_item,
            allocated_qty=Decimal("100"),
        )

        plans.append(plan)

    return plans
