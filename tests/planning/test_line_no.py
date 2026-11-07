"""T3b: line_no 字段测试。"""

from __future__ import annotations

import pytest

from apps.planning.models import DemandPlan, DemandPlanItem

pytestmark = pytest.mark.django_db


class TestLineNoField:
    """测试 line_no 字段存在和基本行为。"""

    def test_line_no_field_exists(self, draft_plan):
        """line_no 字段存在于 DemandPlanItem 模型。"""
        item = draft_plan.items.first()
        assert hasattr(item, "line_no")

    def test_line_no_can_be_set(self, project, team, drawing, planner_user, material):
        """line_no 可以手动设置。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        item = DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=10,
            unit="米",
        )
        assert item.line_no == 1

    def test_line_no_ordering(self, project, team, drawing, planner_user, material, material2):
        """明细按 line_no 排序。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=3,
            material=material,
            qty=10,
            unit="米",
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material2,
            qty=20,
            unit="吨",
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=2,
            material=material,
            qty=15,
            unit="米",
        )
        items = list(plan.items.all())
        assert items[0].line_no == 1
        assert items[1].line_no == 2
        assert items[2].line_no == 3

    def test_line_no_can_be_null(self, project, team, drawing, planner_user, material):
        """line_no 可以为空（草稿阶段可能还没有编号）。"""
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        item = DemandPlanItem.objects.create(
            demand_plan=plan,
            material=material,
            qty=10,
            unit="米",
        )
        assert item.line_no is None or item.line_no == 0

    def test_line_no_unique_within_plan(self, project, team, drawing, planner_user, material, material2):
        """同一计划内 line_no 唯一。"""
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
        )
        from django.db import IntegrityError

        with pytest.raises(IntegrityError):
            DemandPlanItem.objects.create(
                demand_plan=plan,
                line_no=1,
                material=material2,
                qty=20,
                unit="吨",
            )

    def test_line_no_duplicate_across_plans_allowed(
        self, project, team, drawing, planner_user, material, team2, drawing2
    ):
        """不同计划可以有相同的 line_no。"""
        plan1 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        plan2 = DemandPlan.objects.create(
            project=project,
            team=team2,
            drawing=drawing2,
            submitted_by="赵六",
            entered_by=planner_user,
        )
        item1 = DemandPlanItem.objects.create(
            demand_plan=plan1,
            line_no=1,
            material=material,
            qty=10,
            unit="米",
        )
        item2 = DemandPlanItem.objects.create(
            demand_plan=plan2,
            line_no=1,
            material=material,
            qty=20,
            unit="米",
        )
        assert item1.line_no == item2.line_no == 1
