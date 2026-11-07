"""T3a: 需求计划权限测试。"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType

from apps.planning.models import DemandPlan, DemandPlanCancellation, DemandPlanItem

pytestmark = pytest.mark.django_db

PLANNER_GROUP = "计划员"
INFO_ADMIN_GROUP = "信息管理员"
KEEPER_GROUP = "仓库管理员"

PLANNING_MODELS = [DemandPlan, DemandPlanItem, DemandPlanCancellation]


def get_group(name: str) -> Group:
    return Group.objects.get(name=name)


def has_perm(group: Group, model: type, action: str) -> bool:
    ct = ContentType.objects.get_for_model(model)
    codename = f"{action}_{model._meta.model_name}"
    return group.permissions.filter(content_type=ct, codename=codename).exists()


class TestPlannerPermissions:
    def test_can_add_demand_plan(self):
        group = get_group(PLANNER_GROUP)
        assert has_perm(group, DemandPlan, "add")

    def test_can_change_demand_plan(self):
        group = get_group(PLANNER_GROUP)
        assert has_perm(group, DemandPlan, "change")

    def test_can_view_demand_plan(self):
        group = get_group(PLANNER_GROUP)
        assert has_perm(group, DemandPlan, "view")

    def test_can_delete_demand_plan(self):
        group = get_group(PLANNER_GROUP)
        assert has_perm(group, DemandPlan, "delete")

    def test_can_manage_items(self):
        group = get_group(PLANNER_GROUP)
        assert has_perm(group, DemandPlanItem, "add")
        assert has_perm(group, DemandPlanItem, "change")
        assert has_perm(group, DemandPlanItem, "view")

    def test_can_manage_cancellations(self):
        group = get_group(PLANNER_GROUP)
        assert has_perm(group, DemandPlanCancellation, "add")
        assert has_perm(group, DemandPlanCancellation, "change")
        assert has_perm(group, DemandPlanCancellation, "view")


class TestInfoAdminPermissions:
    def test_can_add_demand_plan(self):
        group = get_group(INFO_ADMIN_GROUP)
        assert has_perm(group, DemandPlan, "add")

    def test_can_change_demand_plan(self):
        group = get_group(INFO_ADMIN_GROUP)
        assert has_perm(group, DemandPlan, "change")

    def test_can_view_demand_plan(self):
        group = get_group(INFO_ADMIN_GROUP)
        assert has_perm(group, DemandPlan, "view")

    def test_can_delete_demand_plan(self):
        group = get_group(INFO_ADMIN_GROUP)
        assert has_perm(group, DemandPlan, "delete")

    def test_can_manage_items(self):
        group = get_group(INFO_ADMIN_GROUP)
        assert has_perm(group, DemandPlanItem, "add")
        assert has_perm(group, DemandPlanItem, "change")
        assert has_perm(group, DemandPlanItem, "view")


class TestKeeperPermissions:
    def test_cannot_add_demand_plan(self):
        group = get_group(KEEPER_GROUP)
        assert not has_perm(group, DemandPlan, "add")

    def test_cannot_change_demand_plan(self):
        group = get_group(KEEPER_GROUP)
        assert not has_perm(group, DemandPlan, "change")

    def test_can_view_demand_plan(self):
        group = get_group(KEEPER_GROUP)
        assert has_perm(group, DemandPlan, "view")

    def test_cannot_delete_demand_plan(self):
        group = get_group(KEEPER_GROUP)
        assert not has_perm(group, DemandPlan, "delete")

    def test_cannot_manage_items(self):
        group = get_group(KEEPER_GROUP)
        assert not has_perm(group, DemandPlanItem, "add")
        assert not has_perm(group, DemandPlanItem, "change")

    def test_can_view_items(self):
        group = get_group(KEEPER_GROUP)
        assert has_perm(group, DemandPlanItem, "view")

    def test_cannot_manage_cancellations(self):
        group = get_group(KEEPER_GROUP)
        assert not has_perm(group, DemandPlanCancellation, "add")
        assert not has_perm(group, DemandPlanCancellation, "change")

    def test_can_view_cancellations(self):
        group = get_group(KEEPER_GROUP)
        assert has_perm(group, DemandPlanCancellation, "view")
