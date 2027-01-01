"""T5e: 可见范围与可改权限的唯一实现（默认拒绝）。

所有页面、接口、导出、附件、后台都必须经过本模块，不允许在视图里自行按角色组判断。
人员关系（直属、库别分管、代办）的解析在 apps/core/services/staff.py。

规则（docs/T5e-人员权限要求.md 及使用者答复）：
- 计划员：可见自己负责的、自己经手的（含实际操作人）、生效代办期内被代办人的；可改自己负责的（含代办）。
- 仓库管理员：可见直属计划员的单据（不含草稿）、含自己分管库别物资的单据（不含草稿）；三种计划/合同不可改。
- 信息管理员：全部可见；仅可改自己录入的（实际操作人=我）；采购计划一律只读、不可新建。
- 部门主管：全部可见（含草稿、已作废），任何写操作禁止。
- 超级用户：全部可见可改（运维）。
- 不在以上任何用户组：一律拒绝。
"""

from __future__ import annotations

from dataclasses import dataclass

from django.db.models import Exists, OuterRef, Q

from apps.core.services.roles import DEPARTMENT_MANAGER, INFO_ADMIN, KEEPER, PLANNER
from apps.core.services.staff import (
    active_delegation_principal_ids,
    linked_planner_ids,
    mapped_category_ids_for_keeper,
    model_key,
    touched_object_ids,
)


@dataclass(frozen=True)
class AccessRule:
    """一种单据的归属规则。新增单据（收料、领料、发票）只需注册一条。"""

    responsible_field: str
    """责任计划员字段（attname，如 responsible_planner_id）。"""
    operator_field: str
    """实际操作人字段（attname，如 entered_by_id）。"""
    items_fk: str | None = None
    """明细表指向本单据的 FK 字段名；仓库管理员按"明细物资属于分管库别"可见。"""
    draft_statuses: frozenset = frozenset()
    """草稿状态值：仓库管理员不可见。"""
    info_admin_create: bool = True
    """信息管理员是否可以新建（采购计划为 False）。"""
    info_admin_editable: bool = True
    """信息管理员对自己录入的单据是否可改（采购计划为 False）。"""


_rules_cache: dict | None = None


def _rules() -> dict:
    global _rules_cache
    if _rules_cache is None:
        from apps.planning.models import DemandPlan
        from apps.procurement.models import ProcurementContract, ProcurementPlan

        _rules_cache = {
            model_key(DemandPlan): AccessRule(
                responsible_field="responsible_planner_id",
                operator_field="entered_by_id",
                items_fk="demand_plan",
                draft_statuses=frozenset({"draft"}),
            ),
            model_key(ProcurementPlan): AccessRule(
                responsible_field="responsible_planner_id",
                operator_field="created_by_id",
                items_fk="procurement_plan",
                draft_statuses=frozenset({"draft"}),
                info_admin_create=False,
                info_admin_editable=False,
            ),
            model_key(ProcurementContract): AccessRule(
                responsible_field="responsible_planner_id",
                operator_field="created_by_id",
                items_fk="contract",
                draft_statuses=frozenset(),
            ),
        }
    return _rules_cache


def _rule_for(model) -> AccessRule:
    key = model_key(model)
    rule = _rules().get(key)
    if rule is None:
        raise ValueError(f"模型 {key} 未接入 T5e 权限规则")
    return rule


def is_registered(model) -> bool:
    return model_key(model) in _rules()


def user_roles(user) -> set[str]:
    return set(user.groups.values_list("name", flat=True))


def has_role(user, role_name: str) -> bool:
    return user.groups.filter(name=role_name).exists()


def has_any_role(user, *role_names: str) -> bool:
    """超级用户或属于任一指定用户组。基础数据导入导出等非单据入口用它。"""
    if user.is_superuser:
        return True
    return bool(user_roles(user) & set(role_names))


def responsible_choice_context(user) -> dict:
    """新建单据/导入页"责任计划员（代某人办理）"下拉数据，各页面共用。

    - 计划员：可不选（默认自己），有生效代办授权时可另选被代办人；
    - 信息管理员、超级用户：必须选择一名计划员。
    """
    if user.is_superuser:
        return {"required": True, "planners": planner_choices(), "delegations": []}
    roles = user_roles(user)
    if PLANNER in roles:
        return {"required": False, "planners": [], "delegations": delegation_choices(user)}
    if INFO_ADMIN in roles:
        return {"required": True, "planners": planner_choices(), "delegations": []}
    return {"required": False, "planners": [], "delegations": []}


def is_department_manager(user) -> bool:
    return has_role(user, DEPARTMENT_MANAGER)


def _item_model(model, rule: AccessRule):
    return model._meta.get_field("items").related_model


def visibility_q(user, model) -> Q | None:
    """可见范围条件；返回 None 表示全部可见（超级用户、信息管理员、部门主管）。"""
    if user.is_superuser:
        return None
    roles = user_roles(user)
    if not roles:
        return Q(pk__in=[])
    if INFO_ADMIN in roles or DEPARTMENT_MANAGER in roles:
        return None

    rule = _rule_for(model)
    q: Q | None = None

    def _or(current: Q | None, add: Q) -> Q:
        return add if current is None else (current | add)

    if PLANNER in roles:
        q = _or(q, Q(**{rule.responsible_field: user.pk}))
        q = _or(q, Q(**{rule.operator_field: user.pk}))
        touched = touched_object_ids(user, model_key(model))
        if touched:
            q = _or(q, Q(pk__in=sorted(touched)))
        principals = active_delegation_principal_ids(user)
        if principals:
            q = _or(q, Q(**{f"{rule.responsible_field}__in": sorted(principals)}))

    if KEEPER in roles:
        keeper_q: Q | None = None
        planners = linked_planner_ids(user)
        if planners:
            keeper_q = _or(keeper_q, Q(**{f"{rule.responsible_field}__in": sorted(planners)}))
        if rule.items_fk:
            cat_ids = mapped_category_ids_for_keeper(user)
            if cat_ids:
                item_model = _item_model(model, rule)
                sub = item_model.objects.filter(
                    **{
                        rule.items_fk: OuterRef("pk"),
                        "material__variety__category_id__in": sorted(cat_ids),
                    }
                )
                keeper_q = _or(keeper_q, Q(Exists(sub)))
        if keeper_q is not None:
            if rule.draft_statuses:
                keeper_q &= ~Q(status__in=sorted(rule.draft_statuses))
            q = _or(q, keeper_q)

    if q is None:
        return Q(pk__in=[])
    return q


def visible_queryset(user, model, queryset=None):
    """按可见范围过滤查询集。列表、筛选取值、搜索、导出、汇总、附件、后台全部经过这里。"""
    qs = model._default_manager.all() if queryset is None else queryset
    q = visibility_q(user, model)
    if q is None:
        return qs
    return qs.filter(q)


def can_view(user, obj) -> bool:
    """详情页、附件查看等单对象可见判断。"""
    model = type(obj)
    if not is_registered(model):
        return user.is_superuser
    q = visibility_q(user, model)
    if q is None:
        return True
    return model._default_manager.filter(q).filter(pk=obj.pk).exists()


def can_edit(user, obj) -> bool:
    """归属层面的可改判断（编辑、作废、重报、状态跟踪字段、附件上传/删除共用）。

    业务状态限制（已提交锁定等）是另一层，仍在各 service 里。
    """
    if user.is_superuser:
        return True
    model = type(obj)
    if not is_registered(model):
        return False
    rule = _rule_for(model)
    roles = user_roles(user)

    if PLANNER in roles:
        responsible = getattr(obj, rule.responsible_field)
        if responsible == user.pk:
            return True
        if responsible is not None and responsible in active_delegation_principal_ids(user):
            return True

    return bool(INFO_ADMIN in roles and rule.info_admin_editable and getattr(obj, rule.operator_field) == user.pk)


def can_create(user, model) -> bool:
    """能否新建该类单据（含 Excel 导入生成）。"""
    if user.is_superuser:
        return True
    if not is_registered(model):
        return False
    rule = _rule_for(model)
    roles = user_roles(user)
    if PLANNER in roles:
        return True
    if INFO_ADMIN in roles:
        return rule.info_admin_create
    return False


def resolve_responsible_planner(user, selected_id):
    """新建单据时确定责任计划员（表单和导入的唯一入口）。

    - 计划员：不选 = 自己；选了必须是当前生效代办授权的被代办人。
    - 信息管理员：必须选择一名计划员。
    - 其他角色：拒绝。
    """
    from django.contrib.auth.models import User
    from django.core.exceptions import ValidationError

    def _get_planner(pk) -> User:
        try:
            candidate = User.objects.get(pk=pk)
        except (User.DoesNotExist, ValueError, TypeError):
            raise ValidationError("责任计划员不存在") from None
        if not has_role(candidate, PLANNER):
            raise ValidationError("责任计划员必须属于计划员用户组")
        return candidate

    if user.is_superuser:
        if not selected_id:
            raise ValidationError("请选择责任计划员")
        return _get_planner(selected_id)

    roles = user_roles(user)
    if PLANNER in roles:
        if not selected_id:
            return user
        if str(selected_id) == str(user.pk):
            return user
        try:
            selected_pk = int(selected_id)
        except (ValueError, TypeError):
            raise ValidationError("责任计划员无效") from None
        if selected_pk in active_delegation_principal_ids(user):
            return _get_planner(selected_pk)
        raise ValidationError("只能选择自己，或当前生效代办授权中的被代办人")

    if INFO_ADMIN in roles:
        if not selected_id:
            raise ValidationError("信息管理员代录必须选择责任计划员")
        return _get_planner(selected_id)

    raise ValidationError("无权指定责任计划员")


def delegation_choices(user) -> list:
    """当前生效的、user 作为代办人的授权列表（"代某人办理"下拉用）。"""
    from django.utils import timezone

    from apps.core.models import DelegationGrant

    today = timezone.localdate()
    grants = DelegationGrant.objects.filter(delegate=user).select_related("delegator")
    return [g for g in grants if g.is_active_on(today)]


def planner_choices() -> list:
    """全部启用的计划员（信息管理员代录时的"责任计划员"下拉用）。"""
    from django.contrib.auth.models import User

    return list(User.objects.filter(groups__name=PLANNER, is_active=True).distinct().order_by("username"))
