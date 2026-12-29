"""T10b: 统一删除服务与权限配置。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.apps import apps
from django.db import transaction

from apps.core.models import DeletionLog
from apps.core.services.roles import INFO_ADMIN, PLANNER

if TYPE_CHECKING:
    from django.contrib.auth.models import User
    from django.db.models import Model

DELETE_PERMISSIONS: dict[str, list[str]] = {
    "MaterialMaster": [PLANNER],
    "MaterialVariety": [PLANNER],
    "MaterialAlias": [PLANNER],
    "MaterialVarietyAlias": [PLANNER],
    "MaterialUnitConversion": [PLANNER],
    "DictMaterialTexture": [PLANNER],
    "DictPressureGrade": [PLANNER],
    "Supplier": [PLANNER],
    "DictWarehouse": [PLANNER],
    "Team": [PLANNER],
    "Project": [PLANNER],
    "DrawingInfo": [PLANNER],
    "DictCategory": [PLANNER],
    "StandardReference": [PLANNER],
    "DictPressurePipeGrade": [PLANNER],
    "DemandPlan": [PLANNER, INFO_ADMIN],
    "ProcurementPlan": [PLANNER, INFO_ADMIN],
}

UNDELETABLE_MODELS = {
    "DeletionLog",
    "SystemSetting",
    "DemandPlanCancellation",
}

REFERENCE_CHECKS: dict[str, list[tuple[str, str, str]]] = {
    "MaterialMaster": [
        ("planning", "DemandPlanItem", "material"),
    ],
    "MaterialVariety": [
        ("core", "MaterialMaster", "variety"),
        ("core", "MaterialAlias", "variety"),
        ("core", "MaterialUnitConversion", "variety"),
    ],
    "DictMaterialTexture": [
        ("core", "MaterialMaster", "material_texture"),
    ],
    "DictPressureGrade": [
        ("core", "MaterialMaster", "pressure_grade"),
    ],
    "MaterialVarietyAlias": [],
    "Team": [
        ("planning", "DemandPlan", "team"),
    ],
    "DrawingInfo": [
        ("planning", "DemandPlan", "drawing"),
    ],
    "DictWarehouse": [],
    "Project": [
        ("core", "Team", "project"),
        ("core", "DictWarehouse", "project"),
        ("core", "DrawingInfo", "project"),
        ("core", "MaterialVariety", "source_project"),
        ("planning", "DemandPlan", "project"),
    ],
    "DictCategory": [
        ("core", "MaterialVariety", "category"),
        ("core", "DictCategory", "parent"),
    ],
    "StandardReference": [
        ("core", "MaterialMaster", "standard_reference"),
    ],
    "Supplier": [],
    "DictPressurePipeGrade": [
        ("planning", "DemandPlanItem", "pressure_pipe_grade"),
    ],
    "MaterialAlias": [],
    "MaterialUnitConversion": [],
}


def _get_user_roles(user: User) -> set[str]:
    return set(user.groups.values_list("name", flat=True))


def _validate_reason(reason: str) -> None:
    if not reason or not reason.strip():
        raise ValueError("删除原因不能为空")
    if len(reason.strip()) < 2:
        raise ValueError("删除原因至少需要 2 个字")


def _check_permission(obj: Model, user: User) -> None:
    if user.is_superuser:
        return
    model_name = obj.__class__.__name__
    allowed_roles = DELETE_PERMISSIONS.get(model_name, [])
    if not allowed_roles:
        raise PermissionError(f"无权删除 {model_name}")
    user_roles = _get_user_roles(user)
    if not user_roles.intersection(allowed_roles):
        raise PermissionError(f"无权删除 {model_name}")


def _check_undeletable(obj: Model) -> None:
    model_name = obj.__class__.__name__
    if model_name in UNDELETABLE_MODELS:
        raise ValueError(f"{model_name} 不可删除")


def _check_business_status(obj: Model) -> None:
    model_name = obj.__class__.__name__
    if model_name == "DemandPlan":
        status = getattr(obj, "status", None)
        if status and status != "draft":
            raise ValueError("已提交或已作废的需求计划不可删除")
    if model_name == "ProcurementPlan":
        status = getattr(obj, "status", None)
        if status and status != "draft":
            raise ValueError("已上报、已完成或已作废的采购计划不可删除")


def _check_references(obj: Model) -> None:
    model_name = obj.__class__.__name__
    refs = REFERENCE_CHECKS.get(model_name, [])
    if not refs:
        return

    ref_messages = []
    for app_label, ref_model_name, field_name in refs:
        try:
            ref_model = apps.get_model(app_label, ref_model_name)
        except LookupError:
            continue
        filter_kwargs = {field_name: obj}
        count = ref_model.objects.filter(**filter_kwargs).count()
        if count > 0:
            verbose_name = ref_model._meta.verbose_name
            ref_messages.append(f"{verbose_name} {count} 条")

    if ref_messages:
        refs_str = "、".join(ref_messages)
        raise ValueError(f"该对象被引用，无法删除。被引用情况：{refs_str}。建议改为停用。")


def _build_snapshot(obj: Model) -> dict:
    model_name = obj.__class__.__name__
    snapshot = {}

    if model_name == "MaterialMaster":
        snapshot = {
            "material_code": obj.material_code,
            "name": obj.variety.name,
            "spec_model": obj.variety.spec_model,
            "material_texture": obj.material_texture.texture_name if obj.material_texture else "",
        }
    elif model_name == "Supplier":
        snapshot = {
            "supplier_name": obj.supplier_name,
            "credit_code": obj.credit_code,
        }
    elif model_name == "Team":
        snapshot = {
            "team_name": obj.team_name,
            "leader": obj.leader,
            "project": str(obj.project),
        }
    elif model_name == "DemandPlan":
        items_data = []
        for item in obj.items.all():
            items_data.append(
                {
                    "material_code": item.material.material_code if item.material else None,
                    "qty": str(item.qty),
                }
            )
        snapshot = {
            "plan_no": obj.plan_no,
            "team": str(obj.team),
            "drawing": str(obj.drawing),
            "item_count": obj.items.count(),
            "items": items_data,
        }
    elif model_name == "DrawingInfo":
        snapshot = {
            "drawing_no": obj.drawing_no,
            "drawing_version": obj.drawing_version,
            "purpose": obj.purpose,
        }
    elif model_name == "DictWarehouse":
        snapshot = {"warehouse_name": obj.warehouse_name, "project": str(obj.project)}
    elif model_name == "DictCategory":
        snapshot = {"category_code": obj.category_code, "category_name": obj.category_name}
    elif model_name == "StandardReference":
        snapshot = {"standard_no": obj.standard_no, "standard_name": obj.standard_name}
    elif model_name == "MaterialAlias":
        snapshot = {"alias_name": obj.alias_name, "variety": str(obj.variety)}
    elif model_name == "MaterialUnitConversion":
        snapshot = {
            "site_unit": obj.site_unit,
            "base_unit": obj.base_unit,
            "variety": str(obj.variety),
        }
    elif model_name == "MaterialVariety":
        snapshot = {
            "variety_code": obj.variety_code,
            "name": obj.name,
            "spec_model": obj.spec_model,
        }
    elif model_name == "MaterialVarietyAlias":
        snapshot = {"name": obj.name, "alias_name": obj.alias_name}
    elif model_name == "DictMaterialTexture":
        snapshot = {"texture_name": obj.texture_name}
    elif model_name == "DictPressureGrade":
        snapshot = {"system": obj.system, "grade": obj.grade}
    elif model_name == "DictPressurePipeGrade":
        snapshot = {"grade_code": obj.grade_code, "grade_name": obj.grade_name}
    elif model_name == "Project":
        snapshot = {"project_name": obj.project_name, "project_code": obj.project_code}
    elif model_name == "ProcurementPlan":
        items_data = []
        for item in obj.items.all():
            items_data.append(
                {
                    "material_code": item.material.material_code if item.material else None,
                    "qty_needed_total": str(item.qty_needed_total),
                    "discipline": item.get_discipline_display(),
                }
            )
        snapshot = {
            "plan_no": obj.plan_no,
            "status": obj.get_status_display(),
            "item_count": obj.items.count(),
            "items": items_data,
        }
    return snapshot


def _get_object_name(obj: Model) -> str:
    model_name = obj.__class__.__name__
    verbose = obj.__class__._meta.verbose_name
    obj_id = obj.pk

    if model_name == "MaterialMaster":
        return f"{verbose} {obj.material_code} {obj.variety.name}"
    if model_name == "DemandPlan":
        return f"{verbose} {obj.plan_no}"
    if model_name == "ProcurementPlan":
        return f"{verbose} {obj.plan_no}"
    if model_name == "Supplier":
        return f"{verbose} {obj.supplier_name}"
    if model_name == "Team":
        return f"{verbose} {obj.team_name}"
    return f"{verbose} #{obj_id}"


def _get_project(obj: Model):
    model_name = obj.__class__.__name__
    if hasattr(obj, "project") and obj.project_id:
        return obj.project
    if model_name == "MaterialMaster" and obj.variety.source_project_id:
        return obj.variety.source_project
    if model_name == "Team" and obj.project_id:
        return obj.project
    return None


@transaction.atomic
def delete_with_reason(obj: Model, user: User, reason: str) -> DeletionLog:
    """
    统一删除服务：校验原因、权限、引用检查，写日志后删除。

    所有删除入口（后台、页面、API）都必须调用此函数。
    """
    _validate_reason(reason)
    _check_undeletable(obj)
    _check_permission(obj, user)
    _check_business_status(obj)
    _check_references(obj)

    model_name = obj.__class__.__name__
    object_name = _get_object_name(obj)
    snapshot = _build_snapshot(obj)
    project = _get_project(obj)

    log = DeletionLog.objects.create(
        object_type=model_name,
        object_id=obj.pk,
        object_name=object_name,
        snapshot=snapshot,
        project=project,
        reason=reason.strip(),
        deleted_by=user,
    )

    if model_name == "DemandPlan":
        obj.items.all().delete()

    obj.delete()
    return log
