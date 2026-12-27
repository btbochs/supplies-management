"""T3b: line_no 字段测试。"""

from __future__ import annotations

from datetime import date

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
            need_date=date(2026, 12, 1),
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
            need_date=date(2026, 12, 1),
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material2,
            qty=20,
            unit="kg",
            need_date=date(2026, 12, 1),
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=2,
            material=material,
            qty=15,
            unit="米",
            need_date=date(2026, 12, 1),
        )
        items = list(plan.items.all())
        assert items[0].line_no == 1
        assert items[1].line_no == 2
        assert items[2].line_no == 3

    def test_line_no_cannot_be_null(self, project, team, drawing, planner_user, material):
        """line_no 不能为空（NOT NULL 约束）。"""
        from django.db import IntegrityError

        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        # 尝试创建没有 line_no 的明细，应该失败
        with pytest.raises(IntegrityError):
            DemandPlanItem.objects.create(
                demand_plan=plan,
                material=material,
                qty=10,
                unit="米",
                need_date=date(2026, 12, 1),
            )

    def test_line_no_must_be_positive(self, project, team, drawing, planner_user, material):
        """line_no 必须大于等于 1（MinValueValidator）。"""
        from django.core.exceptions import ValidationError

        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        # 尝试创建 line_no=0 的明细，应该失败
        item = DemandPlanItem(
            demand_plan=plan,
            line_no=0,
            material=material,
            qty=10,
            unit="米",
            need_date=date(2026, 12, 1),
        )
        with pytest.raises(ValidationError):
            item.full_clean()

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
            need_date=date(2026, 12, 1),
        )
        from django.db import IntegrityError

        with pytest.raises(IntegrityError):
            DemandPlanItem.objects.create(
                demand_plan=plan,
                line_no=1,
                material=material2,
                qty=20,
                unit="kg",
                need_date=date(2026, 12, 1),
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
            need_date=date(2026, 12, 1),
        )
        item2 = DemandPlanItem.objects.create(
            demand_plan=plan2,
            line_no=1,
            material=material,
            qty=20,
            unit="米",
            need_date=date(2026, 12, 1),
        )
        assert item1.line_no == item2.line_no == 1
