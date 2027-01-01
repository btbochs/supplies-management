"""T3a: 需求计划服务函数。

包含：
- submit_plan: 提交需求计划
- cancel_plan: 作废需求计划（整份或部分明细）
- resubmit_plan: 重报（提交新计划同时作废原计划）
- update_group_system_demand_no: 修改集团系统需求编号
- update_approval_status: 修改到货报审状态
- update_current_submission_no: 修改报审表编号
"""

from __future__ import annotations

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.planning.models import (
    ApprovalStatus,
    CancellationReasonType,
    DemandPlan,
    DemandPlanCancellation,
    DemandPlanItem,
    DemandPlanStatus,
)


def submit_plan(plan: DemandPlan, user) -> None:
    """
    提交需求计划。

    校验：
    - 状态必须是草稿
    - 至少一条明细
    - 每条明细数量 > 0
    - 每条明细必须已关联物资编码
    - 班组和图号必须属于当前项目

    提交时：
    - 自动生成每条明细的 spec_text_snapshot（用共用显示函数 format_material_display，
      含编码、名称、规格型号、材质、压力等级、标准号，为空的项省略）
    """
    if plan.status != DemandPlanStatus.DRAFT:
        raise ValidationError("只有草稿状态的需求计划才能提交")

    items = list(
        plan.items.select_related(
            "material__variety",
            "material__material_texture",
            "material__pressure_grade",
            "material__standard_reference",
        ).all()
    )
    if not items:
        raise ValidationError("需求计划至少需要一条明细")

    errors = []
    for i, item in enumerate(items, 1):
        if item.qty <= Decimal("0"):
            errors.append(f"第 {i} 条明细数量必须大于 0")
        if item.material_id is None:
            errors.append(f"第 {i} 条明细必须关联物资编码")

    if plan.team.project_id != plan.project_id:
        errors.append("班组必须属于当前项目")

    if plan.drawing_id and plan.drawing.project_id != plan.project_id:
        errors.append("图号必须属于当前项目")

    if not plan.drawing_id and not plan.usage_location:
        errors.append("无图号时必须填写使用部位")

    if errors:
        raise ValidationError(errors)

    with transaction.atomic():
        from apps.core.utils import format_material_display

        for item in items:
            item.spec_text_snapshot = format_material_display(item.material)
            item.save(update_fields=["spec_text_snapshot"])

        if plan.origin_plan_id and plan.origin_plan.status == DemandPlanStatus.SUBMITTED:
            cancel_plan(
                plan.origin_plan,
                user,
                CancellationReasonType.DESIGN_CHANGE,
                f"被重报计划 {plan.plan_no} 替代",
            )

        plan.status = DemandPlanStatus.SUBMITTED
        plan.submit_date = timezone.now()
        plan.save(update_fields=["status", "submit_date", "updated_at"])

        from apps.core.services.staff import record_operation

        record_operation(plan, user, "submit")


def cancel_plan(
    plan: DemandPlan,
    user,
    reason_type: str,
    reason_desc: str,
    item_ids: list[int] | None = None,
    group_id=None,
) -> None:
    """
    作废需求计划。

    - item_ids 为空：整份作废，plan.status 变为"已作废"
    - item_ids 不为空：部分作废指定明细，plan.status 保持"已提交"
    - 当所有明细都被作废后，plan.status 自动变为"已作废"
    - 同一条明细不能重复作废
    - group_id: 可选，用于关联作废记录和附件
    """
    if plan.status not in (DemandPlanStatus.SUBMITTED, DemandPlanStatus.DRAFT):
        raise ValidationError("只有已提交或草稿状态的需求计划才能作废")

    if not reason_desc:
        raise ValidationError("作废原因说明不能为空")

    with transaction.atomic():
        if item_ids is None:
            DemandPlanCancellation.objects.create(
                demand_plan=plan,
                demand_plan_item=None,
                reason_type=reason_type,
                reason_desc=reason_desc,
                recorded_by=user,
                group_id=group_id,
            )
            if plan.status == DemandPlanStatus.SUBMITTED:
                plan.status = DemandPlanStatus.CANCELLED
                plan.save(update_fields=["status", "updated_at"])
        else:
            cancelled_item_ids = set(
                DemandPlanCancellation.objects.filter(demand_plan=plan).values_list("demand_plan_item_id", flat=True)
            )

            for item_id in item_ids:
                if item_id in cancelled_item_ids:
                    raise ValidationError(f"明细 {item_id} 已被作废，不能重复作废")

                DemandPlanCancellation.objects.create(
                    demand_plan=plan,
                    demand_plan_item_id=item_id,
                    reason_type=reason_type,
                    reason_desc=reason_desc,
                    recorded_by=user,
                    group_id=group_id,
                )

            if plan.status == DemandPlanStatus.SUBMITTED:
                total_items = plan.items.count()
                cancelled_count = DemandPlanCancellation.objects.filter(
                    demand_plan=plan,
                    demand_plan_item__isnull=False,
                ).count()
                if cancelled_count >= total_items:
                    plan.status = DemandPlanStatus.CANCELLED
                    plan.save(update_fields=["status", "updated_at"])

        from apps.core.services.staff import record_operation

        record_operation(plan, user, "cancel")


def resubmit_plan(
    new_plan: DemandPlan,
    old_plan: DemandPlan,
    user,
    reason_type: str,
    reason_desc: str,
    cancel_item_ids: list[int] | None = None,
) -> None:
    """
    重报：提交新计划同时作废原计划。

    - new_plan.origin_plan 必须指向 old_plan
    - 先作废原计划，再提交新计划
    - 同一事务
    """
    if new_plan.origin_plan_id != old_plan.pk:
        raise ValidationError("重报计划的 origin_plan 必须指向原计划")

    with transaction.atomic():
        cancel_plan(old_plan, user, reason_type, reason_desc, cancel_item_ids)
        submit_plan(new_plan, user)


class DemandPlanError(Exception):
    """需求计划业务错误。"""


def validate_group_system_demand_no(group_system_demand_no: str, plan: DemandPlan) -> str:
    """校验集团系统需求编号：去首尾空格、同一项目内未作废的计划不能重复（忽略大小写）。"""
    cleaned = group_system_demand_no.strip()
    if not cleaned:
        return cleaned

    normalized = cleaned.upper()
    qs = (
        DemandPlan.objects.filter(
            project=plan.project,
            status__in=[
                DemandPlanStatus.DRAFT,
                DemandPlanStatus.SUBMITTED,
            ],
        )
        .exclude(pk=plan.pk)
        .select_related("responsible_planner")
    )

    for existing in qs:
        if existing.group_system_demand_no.strip().upper() == normalized:
            from apps.core.services.staff import user_display

            raise DemandPlanError(
                f"集团系统需求编号 {cleaned} 已被需求计划 {existing.plan_no}"
                f"（责任计划员：{user_display(existing.responsible_planner)}）使用，请更换"
            )

    return cleaned


def update_group_system_demand_no(plan: DemandPlan, value: str, user) -> None:
    """修改集团系统需求编号（状态跟踪字段，提交后仍可改）。"""
    if plan.status != DemandPlanStatus.SUBMITTED:
        raise ValidationError("只有已提交的需求计划才能修改集团系统需求编号")

    cleaned = validate_group_system_demand_no(value, plan)
    plan.group_system_demand_no = cleaned
    plan.save(update_fields=["group_system_demand_no", "updated_at"])

    from apps.core.services.staff import record_operation

    record_operation(plan, user, "update_group_no")


def update_approval_status(item: DemandPlanItem, value: str, user) -> None:
    """修改到货报审状态（状态跟踪字段，提交后仍可改）。"""
    if item.demand_plan.status != DemandPlanStatus.SUBMITTED:
        raise ValidationError("只有已提交的需求计划才能修改报审状态")

    if value not in ApprovalStatus.values:
        raise ValidationError(f"无效的报审状态：{value}")

    item.approval_status = value
    item.approval_status_updated_by = user
    item.approval_status_updated_at = timezone.now()
    item.save(update_fields=["approval_status", "approval_status_updated_by", "approval_status_updated_at"])

    from apps.core.services.staff import record_operation

    record_operation(item.demand_plan, user, "update_approval_status")


def update_current_submission_no(item: DemandPlanItem, value: str, user) -> None:
    """修改报审表编号（状态跟踪字段，提交后仍可改）。"""
    if item.demand_plan.status != DemandPlanStatus.SUBMITTED:
        raise ValidationError("只有已提交的需求计划才能修改报审表编号")

    item.current_submission_no = value
    item.current_submission_no_updated_by = user
    item.current_submission_no_updated_at = timezone.now()
    item.save(
        update_fields=[
            "current_submission_no",
            "current_submission_no_updated_by",
            "current_submission_no_updated_at",
        ]
    )

    from apps.core.services.staff import record_operation

    record_operation(item.demand_plan, user, "update_submission_no")


def get_valid_items(project=None):
    """
    获取有效明细查询集。

    有效明细：所属计划未作废、且本条未被作废。
    """
    qs = DemandPlanItem.objects.filter(
        demand_plan__status__in=[DemandPlanStatus.SUBMITTED],
    ).exclude(
        pk__in=DemandPlanCancellation.objects.filter(
            demand_plan_item__isnull=False,
        ).values_list("demand_plan_item_id", flat=True)
    )

    if project is not None:
        qs = qs.filter(demand_plan__project=project)

    return qs


def create_resubmission_draft(old_plan: DemandPlan, user) -> DemandPlan:
    """
    为重报创建新草稿：复制原计划的表头和所有明细。

    新计划的 origin_plan 指向原计划。
    提交新计划时必须同时作废原计划（由 resubmit_plan 完成）。
    """
    with transaction.atomic():
        new_plan = DemandPlan.objects.create(
            project=old_plan.project,
            team=old_plan.team,
            drawing=old_plan.drawing,
            usage_location=old_plan.usage_location,
            origin_plan=old_plan,
            submitted_by=old_plan.submitted_by,
            entered_by=user,
            responsible_planner=old_plan.responsible_planner,
            remark=old_plan.remark,
        )
        for item in old_plan.items.all():
            DemandPlanItem.objects.create(
                demand_plan=new_plan,
                line_no=item.line_no,
                material=item.material,
                qty=item.qty,
                unit=item.unit,
                need_date=item.need_date,
                is_pressure_pipe=item.is_pressure_pipe,
                pressure_pipe_grade=item.pressure_pipe_grade,
                required_documents_note=item.required_documents_note,
                brand_or_special_requirement=item.brand_or_special_requirement,
                remark=item.remark,
            )
    return new_plan
