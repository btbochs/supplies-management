"""T1: 角色权限测试。"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType

from apps.core.models import (
    DictCategory,
    DictPressurePipeGrade,
    DictWarehouse,
    DrawingInfo,
    MaterialAlias,
    MaterialMaster,
    MaterialUnitConversion,
    Project,
    StandardReference,
    Supplier,
    Team,
)

pytestmark = pytest.mark.django_db

PLANNER_GROUP = "计划员"
INFO_ADMIN_GROUP = "信息管理员"
KEEPER_GROUP = "仓库管理员"

BASIC_DATA_MODELS = [
    Project,
    Team,
    DictWarehouse,
    DictCategory,
    StandardReference,
    Supplier,
    DrawingInfo,
    DictPressurePipeGrade,
]

MATERIAL_MODELS = [
    MaterialMaster,
    MaterialAlias,
    MaterialUnitConversion,
]


def get_group(name: str) -> Group:
    # 用户组由数据迁移 0002_setup_roles 创建，无需手动调用 setup_roles
    return Group.objects.get(name=name)


def has_perm(group: Group, model: type, action: str) -> bool:
    ct = ContentType.objects.get_for_model(model)
    codename = f"{action}_{model._meta.model_name}"
    return group.permissions.filter(content_type=ct, codename=codename).exists()


class TestPlannerPermissions:
    def test_can_add_material(self):
        group = get_group(PLANNER_GROUP)
        assert has_perm(group, MaterialMaster, "add")
        assert has_perm(group, MaterialMaster, "change")
        assert has_perm(group, MaterialMaster, "view")

    def test_can_manage_basic_data(self):
        group = get_group(PLANNER_GROUP)
        for model in BASIC_DATA_MODELS:
            assert has_perm(group, model, "add"), f"Planner should add {model.__name__}"
            assert has_perm(group, model, "change"), f"Planner should change {model.__name__}"
            assert has_perm(group, model, "view"), f"Planner should view {model.__name__}"

    def test_can_manage_material_related(self):
        group = get_group(PLANNER_GROUP)
        for model in MATERIAL_MODELS:
            assert has_perm(group, model, "add")
            assert has_perm(group, model, "change")


class TestInfoAdminPermissions:
    def test_cannot_add_material(self):
        group = get_group(INFO_ADMIN_GROUP)
        assert not has_perm(group, MaterialMaster, "add")
        assert not has_perm(group, MaterialMaster, "change")

    def test_can_view_material(self):
        group = get_group(INFO_ADMIN_GROUP)
        assert has_perm(group, MaterialMaster, "view")

    def test_can_manage_basic_data(self):
        group = get_group(INFO_ADMIN_GROUP)
        for model in BASIC_DATA_MODELS:
            assert has_perm(group, model, "add"), f"InfoAdmin should add {model.__name__}"
            assert has_perm(group, model, "change"), f"InfoAdmin should change {model.__name__}"
            assert has_perm(group, model, "view"), f"InfoAdmin should view {model.__name__}"

    def test_cannot_manage_material_related(self):
        group = get_group(INFO_ADMIN_GROUP)
        for model in [MaterialAlias, MaterialUnitConversion]:
            assert not has_perm(group, model, "add")
            assert not has_perm(group, model, "change")


class TestKeeperPermissions:
    def test_cannot_add_material(self):
        group = get_group(KEEPER_GROUP)
        assert not has_perm(group, MaterialMaster, "add")
        assert not has_perm(group, MaterialMaster, "change")

    def test_can_view_material(self):
        group = get_group(KEEPER_GROUP)
        assert has_perm(group, MaterialMaster, "view")

    def test_can_view_basic_data(self):
        group = get_group(KEEPER_GROUP)
        for model in BASIC_DATA_MODELS:
            assert has_perm(group, model, "view"), f"Keeper should view {model.__name__}"

    def test_cannot_change_basic_data(self):
        group = get_group(KEEPER_GROUP)
        for model in BASIC_DATA_MODELS:
            assert not has_perm(group, model, "add"), f"Keeper should NOT add {model.__name__}"
            assert not has_perm(group, model, "change"), f"Keeper should NOT change {model.__name__}"
