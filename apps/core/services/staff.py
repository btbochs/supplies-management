"""T5e: 人员关系服务（直属关系、库别分管、分类→库别解析、代办授权、经手记录）。

本模块是这些关系的唯一实现处；可见范围与可改权限在 apps/core/services/access.py。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.core.services.roles import INFO_ADMIN, KEEPER, PLANNER

if TYPE_CHECKING:
    pass

DELEGATION_ROLE_GROUP_NAMES = {
    "planner": PLANNER,
    "keeper": KEEPER,
    "info_admin": INFO_ADMIN,
}


def in_group(user, group_name: str) -> bool:
    return user.groups.filter(name=group_name).exists()


def user_display(user) -> str:
    """界面上显示用户名：优先姓名，没有姓名用登录名。"""
    if user is None:
        return ""
    name = (user.get_full_name() or "").strip()
    return name or user.get_username()


def validate_planner(user) -> None:
    if not in_group(user, PLANNER):
        raise ValidationError(f"用户 {user.get_username()} 不属于{PLANNER}用户组")


def validate_keeper(user) -> None:
    if not in_group(user, KEEPER):
        raise ValidationError(f"用户 {user.get_username()} 不属于{KEEPER}用户组")


def validate_role_group(user, delegation_role: str, label: str = "用户") -> None:
    group_name = DELEGATION_ROLE_GROUP_NAMES.get(delegation_role)
    if group_name is None:
        raise ValidationError(f"无效的代办角色：{delegation_role}")
    if not in_group(user, group_name):
        raise ValidationError(f"{label} {user.get_username()} 不属于{group_name}用户组")


def linked_keeper_ids(planner) -> set[int]:
    """计划员直属的仓库管理员用户 id 集合。"""
    from apps.core.models import PlannerKeeperLink

    return set(PlannerKeeperLink.objects.filter(planner=planner).values_list("keeper_id", flat=True))


def linked_planner_ids(keeper) -> set[int]:
    """仓库管理员直属的计划员用户 id 集合。"""
    from apps.core.models import PlannerKeeperLink

    return set(PlannerKeeperLink.objects.filter(keeper=keeper).values_list("planner_id", flat=True))


def assigned_warehouse_ids(keeper) -> set[int]:
    """仓库管理员分管的库别 id 集合。"""
    from apps.core.models import KeeperWarehouseAssignment

    return set(KeeperWarehouseAssignment.objects.filter(keeper=keeper).values_list("warehouse_id", flat=True))


def category_ids_with_descendants(category_ids) -> set[int]:
    """给定分类 id 集合，返回含全部后代分类的 id 集合。"""
    from apps.core.models import DictCategory

    ids = set(category_ids)
    if not ids:
        return ids
    parent_to_children: dict[int | None, list[int]] = {}
    for cid, pid in DictCategory.objects.values_list("id", "parent_id"):
        parent_to_children.setdefault(pid, []).append(cid)

    result: set[int] = set()
    stack = list(ids)
    while stack:
        cid = stack.pop()
        if cid in result:
            continue
        result.add(cid)
        stack.extend(parent_to_children.get(cid, []))
    return result


def resolve_warehouse_for_category(category, project):
    """分类 → 库别：沿分类树从本节点向上找最近的映射，找不到返回 None。"""
    from apps.core.models import CategoryWarehouseMap

    if category is None or project is None:
        return None
    maps = dict(CategoryWarehouseMap.objects.filter(project=project).values_list("category_id", "warehouse_id"))
    if not maps:
        return None
    node = category
    seen: set[int] = set()
    while node is not None and node.pk not in seen:
        seen.add(node.pk)
        if node.pk in maps:
            from apps.core.models import DictWarehouse

            return DictWarehouse.objects.get(pk=maps[node.pk])
        node = node.parent
    return None


def resolve_warehouse_for_material(material, project):
    """物资 → 库别：经 variety.category 解析。无分类或未映射返回 None。"""
    if material is None:
        return None
    category = material.variety.category if material.variety_id else None
    return resolve_warehouse_for_category(category, project)


def mapped_category_ids_for_keeper(keeper) -> set[int]:
    """仓库管理员分管库别映射到的分类 id 集合（含后代分类）。"""
    from apps.core.models import CategoryWarehouseMap

    warehouse_ids = assigned_warehouse_ids(keeper)
    if not warehouse_ids:
        return set()
    category_ids = CategoryWarehouseMap.objects.filter(warehouse_id__in=warehouse_ids).values_list(
        "category_id", flat=True
    )
    return category_ids_with_descendants(category_ids)


def active_delegation_principal_ids(user, on_date=None) -> set[int]:
    """当前（或指定日期）生效的代办授权里，user 作为代办人的被代办人 id 集合。"""
    from apps.core.models import DelegationGrant

    on_date = on_date or timezone.localdate()
    grants = DelegationGrant.objects.filter(delegate=user)
    return {g.delegator_id for g in grants if g.is_active_on(on_date)}


def active_delegations_for_delegator(user, on_date=None) -> list:
    """当前（或指定日期）生效的、被代办人为 user 的授权列表。"""
    from apps.core.models import DelegationGrant

    on_date = on_date or timezone.localdate()
    return [g for g in DelegationGrant.objects.filter(delegator=user) if g.is_active_on(on_date)]


def model_key(obj_or_model) -> str:
    """统一的单据类型标识：app_label.ClassName。"""
    meta = obj_or_model._meta
    return f"{meta.app_label}.{meta.object_name}"


def record_operation(obj, user, action: str):
    """T5e 调整 B：记录一次单据写操作（"经手过"的依据）。"""
    from apps.core.models import DocumentOperationRecord

    return DocumentOperationRecord.objects.create(
        model_name=model_key(obj),
        object_id=obj.pk,
        user=user,
        action=action,
    )


def touched_object_ids(user, model_name: str) -> set[int]:
    """user 经手过的某类单据 id 集合。"""
    from apps.core.models import DocumentOperationRecord

    return set(
        DocumentOperationRecord.objects.filter(user=user, model_name=model_name).values_list("object_id", flat=True)
    )


def unmapped_category_report(projects=None) -> dict:
    """有物资但未映射库别的分类报告（分类-库别映射后台页展示用）。

    返回 {project_id: {"project": Project, "rows": [{"category": DictCategory, "material_count": int}],
                       "no_category_count": int}}
    只统计进行中（或指定）的项目；分类沿树向上能解析到库别的不列入。
    """
    from django.db.models import Count

    from apps.core.models import (
        CategoryWarehouseMap,
        DictCategory,
        MaterialVariety,
        Project,
        ProjectStatus,
    )

    if projects is None:
        projects = list(Project.objects.filter(status=ProjectStatus.ACTIVE))

    parents = dict(DictCategory.objects.values_list("id", "parent_id"))
    categories = {c.pk: c for c in DictCategory.objects.all()}

    material_counts = dict(
        MaterialVariety.objects.filter(category__isnull=False)
        .annotate(n=Count("concrete_materials"))
        .values_list("category_id", "n")
    )
    no_category_count = (
        MaterialVariety.objects.filter(category__isnull=True).aggregate(n=Count("concrete_materials"))["n"] or 0
    )

    report: dict[int, dict] = {}
    for project in projects:
        maps = dict(CategoryWarehouseMap.objects.filter(project=project).values_list("category_id", "warehouse_id"))
        rows = []
        for category_id, count in sorted(material_counts.items()):
            if count <= 0:
                continue
            node_id: int | None = category_id
            seen: set[int] = set()
            resolved = False
            while node_id is not None and node_id not in seen:
                seen.add(node_id)
                if node_id in maps:
                    resolved = True
                    break
                node_id = parents.get(node_id)
            if not resolved and category_id in categories:
                rows.append({"category": categories[category_id], "material_count": count})
        report[project.pk] = {"project": project, "rows": rows, "no_category_count": no_category_count}
    return report
