"""T3a: 用户组与权限管理（共享逻辑）。

权限定义的唯一来源。数据迁移和管理命令都调用本模块的函数。
"""

from __future__ import annotations

import contextlib

from django.apps import apps
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType

PLANNER = "计划员"
INFO_ADMIN = "信息管理员"
KEEPER = "仓库管理员"
DEPARTMENT_MANAGER = "部门主管"

ROLE_NAMES = [PLANNER, INFO_ADMIN, KEEPER, DEPARTMENT_MANAGER]


def can_generate_material(user) -> bool:
    """T5d 第 6 条：只有计划员、信息管理员、超级用户可以从品种生成具体物资。"""
    if getattr(user, "is_superuser", False):
        return True
    return user.groups.filter(name__in=[PLANNER, INFO_ADMIN]).exists()


BASIC_MODEL_NAMES = [
    "Project",
    "Team",
    "DictWarehouse",
    "DictCategory",
    "StandardReference",
    "Supplier",
    "DrawingInfo",
    "DictPressurePipeGrade",
    "DictMaterialTexture",
    "DictPressureGrade",
]

MATERIAL_MODEL_NAMES = [
    "MaterialVariety",
    "MaterialMaster",
    "MaterialAlias",
    "MaterialVarietyAlias",
]

UNIT_CONVERSION_MODEL_NAMES = [
    "UnitConversion",
]

PLANNING_MODEL_NAMES = [
    "DemandPlan",
    "DemandPlanItem",
    "DemandPlanCancellation",
]

PROCUREMENT_PLAN_MODEL_NAMES = [
    "ProcurementPlan",
    "ProcurementPlanItem",
    "ProcurementPlanItemDemandLink",
]

PROCUREMENT_CONTRACT_MODEL_NAMES = [
    "ProcurementContract",
    "ProcurementContractItem",
]

PROCUREMENT_MODEL_NAMES = PROCUREMENT_PLAN_MODEL_NAMES + PROCUREMENT_CONTRACT_MODEL_NAMES


def _get_models(model_names: list[str], app_label: str = "core") -> list:
    models = []
    for name in model_names:
        with contextlib.suppress(LookupError, RuntimeError):
            models.append(apps.get_model(app_label, name))
    return models


def _get_perms(models: list, actions: list[str]) -> list[Permission]:
    perms = []
    for model in models:
        ct = ContentType.objects.get_for_model(model, for_concrete_model=False)
        for action in actions:
            codename = f"{action}_{model._meta.model_name}"
            perm = Permission.objects.get(content_type=ct, codename=codename)
            perms.append(perm)
    return perms


def ensure_roles(sender=None, **kwargs) -> None:
    """
    创建四个用户组（计划员、信息管理员、仓库管理员、部门主管）并分配权限。
    幂等：可重复执行，已存在的组会被更新权限。
    """
    basic_models = _get_models(BASIC_MODEL_NAMES)
    material_models = _get_models(MATERIAL_MODEL_NAMES)
    unit_conversion_models = _get_models(UNIT_CONVERSION_MODEL_NAMES)
    planning_models = _get_models(PLANNING_MODEL_NAMES, "planning")
    procurement_plan_models = _get_models(PROCUREMENT_PLAN_MODEL_NAMES, "procurement")
    procurement_contract_models = _get_models(PROCUREMENT_CONTRACT_MODEL_NAMES, "procurement")

    basic_add_change_view = _get_perms(basic_models, ["add", "change", "view"])
    material_add_change_view = _get_perms(material_models, ["add", "change", "view"])
    basic_view_only = _get_perms(basic_models, ["view"])
    material_view_only = _get_perms(material_models, ["view"])
    unit_conversion_change_view = _get_perms(unit_conversion_models, ["change", "view"])
    unit_conversion_view_only = _get_perms(unit_conversion_models, ["view"])
    planning_add_change_view = _get_perms(planning_models, ["add", "change", "view"])
    planning_view_only = _get_perms(planning_models, ["view"])
    procurement_plan_add_change_view = _get_perms(procurement_plan_models, ["add", "change", "view"])
    procurement_contract_add_change_view = _get_perms(procurement_contract_models, ["add", "change", "view"])
    procurement_view_only = _get_perms(procurement_plan_models + procurement_contract_models, ["view"])

    basic_delete = _get_perms(basic_models, ["delete"])
    material_delete = _get_perms(material_models, ["delete"])
    demand_plan = apps.get_model("planning", "DemandPlan")
    demand_plan_delete = _get_perms([demand_plan], ["delete"])
    procurement_plan = apps.get_model("procurement", "ProcurementPlan")
    procurement_plan_delete = _get_perms([procurement_plan], ["delete"])

    planner, _ = Group.objects.get_or_create(name=PLANNER)
    planner.permissions.set(
        basic_add_change_view
        + material_add_change_view
        + unit_conversion_change_view
        + planning_add_change_view
        + procurement_plan_add_change_view
        + procurement_contract_add_change_view
        + basic_delete
        + material_delete
        + demand_plan_delete
        + procurement_plan_delete
    )

    info_admin, _ = Group.objects.get_or_create(name=INFO_ADMIN)
    # T5e：信息管理员对采购计划只读、不建、不删；合同可以录入（代录），删除仅限自己录入的（服务层校验）
    info_admin.permissions.set(
        basic_add_change_view
        + material_view_only
        + unit_conversion_view_only
        + planning_add_change_view
        + _get_perms(procurement_plan_models, ["view"])
        + procurement_contract_add_change_view
        + demand_plan_delete
    )

    keeper, _ = Group.objects.get_or_create(name=KEEPER)
    keeper.permissions.set(
        basic_view_only + material_view_only + unit_conversion_view_only + planning_view_only + procurement_view_only
    )

    manager, _ = Group.objects.get_or_create(name=DEPARTMENT_MANAGER)
    manager.permissions.set(
        basic_view_only + material_view_only + unit_conversion_view_only + planning_view_only + procurement_view_only
    )


def ensure_roles_if_missing() -> None:
    """如果任意一个用户组不存在，则创建全部。否则不做任何操作。"""
    for name in ROLE_NAMES:
        if not Group.objects.filter(name=name).exists():
            ensure_roles()
            return
