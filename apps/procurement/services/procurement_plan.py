"""T5a: 采购计划服务层。"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import TYPE_CHECKING

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.models import MaterialMaster
from apps.planning.models import DemandPlanCancellation, DemandPlanItem
from apps.planning.services.demand_plan import get_valid_items
from apps.procurement.models import (
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanItemDemandLink,
    ProcurementPlanStatus,
)

if TYPE_CHECKING:
    from django.contrib.auth.models import User


class ProcurementPlanError(Exception):
    pass


def get_allocated_qty_for_demand_item(
    demand_item: DemandPlanItem,
    exclude_plan: ProcurementPlan | None = None,
) -> Decimal:
    """计算某条需求明细已被占用的纳入数量（排除已作废计划，可排除指定计划）。"""
    qs = ProcurementPlanItemDemandLink.objects.filter(
        demand_plan_item=demand_item,
        procurement_plan_item__procurement_plan__status__in=[
            ProcurementPlanStatus.DRAFT,
            ProcurementPlanStatus.REPORTED,
            ProcurementPlanStatus.COMPLETED,
        ],
    )
    if exclude_plan is not None:
        qs = qs.exclude(procurement_plan_item__procurement_plan=exclude_plan)
    total = qs.aggregate(total=Sum("allocated_qty"))["total"]
    return total or Decimal("0")


def get_pending_demand_items(project) -> list[dict]:
    """
    返回当前项目所有待汇总的需求明细及其待汇总数量。

    每条返回: demand_item, qty_allocated, qty_pending, team, discipline, drawing, plan
    只返回 qty_pending > 0 的明细。
    """
    valid_items = get_valid_items(project=project).select_related(
        "demand_plan",
        "demand_plan__team",
        "demand_plan__drawing",
        "material",
    )

    result = []
    for item in valid_items:
        allocated = get_allocated_qty_for_demand_item(item)
        pending = item.qty - allocated
        if pending <= 0:
            continue
        team = item.demand_plan.team
        result.append(
            {
                "demand_item": item,
                "qty_allocated": allocated,
                "qty_pending": pending,
                "team": team,
                "discipline": team.discipline,
                "drawing": item.demand_plan.drawing,
                "plan": item.demand_plan,
            }
        )
    return result


@transaction.atomic
def create_procurement_plan_from_demands(
    project,
    user: User,
    demand_item_ids: list[int],
    remark: str = "",
) -> ProcurementPlan:
    """
    从选定的需求明细创建采购计划草稿。

    按（物资、专业）分组汇总，默认全额分摊。
    班组没有专业时拒绝并指出具体班组和需求明细。
    """
    if not demand_item_ids:
        raise ProcurementPlanError("请至少选择一条需求明细")

    demand_items = (
        DemandPlanItem.objects.select_for_update()
        .filter(
            pk__in=demand_item_ids,
            demand_plan__project=project,
        )
        .select_related("demand_plan", "demand_plan__team", "material")
    )

    if demand_items.count() != len(demand_item_ids):
        raise ProcurementPlanError("部分需求明细不存在或不属于当前项目")

    valid_pks = set(get_valid_items(project=project).values_list("pk", flat=True))
    for item in demand_items:
        if item.pk not in valid_pks:
            raise ProcurementPlanError(f"需求明细 {item} 不是有效明细（所属计划已作废或本条已被作废）")

    team_discipline_map: dict[int, str] = {}
    teams_without_discipline = []

    for item in demand_items:
        team = item.demand_plan.team
        if team.pk not in team_discipline_map:
            if not team.discipline:
                teams_without_discipline.append(
                    f"班组「{team.team_name}」（需求计划 {item.demand_plan.plan_no} 第 {item.line_no} 行）"
                )
            else:
                team_discipline_map[team.pk] = team.discipline

    if teams_without_discipline:
        details = "；".join(teams_without_discipline)
        raise ProcurementPlanError(f"以下来源班组未设置专业，请先在班组资料里补充专业：{details}")

    groups: dict[tuple[int, str], list[dict]] = defaultdict(list)
    for item in demand_items:
        team = item.demand_plan.team
        discipline = team_discipline_map[team.pk]
        allocated = get_allocated_qty_for_demand_item(item)
        pending = item.qty - allocated
        if pending <= 0:
            continue
        key = (item.material_id, discipline)
        groups[key].append(
            {
                "demand_item": item,
                "pending": pending,
            }
        )

    if not groups:
        raise ProcurementPlanError("所选需求明细均无可汇总数量（已全部被其他采购计划纳入）")

    unit_check: dict[int, str] = {}
    for (material_id, _), entries in groups.items():
        unit = entries[0]["demand_item"].unit
        for entry in entries[1:]:
            if entry["demand_item"].unit != unit:
                mat = MaterialMaster.objects.get(pk=material_id)
                raise ProcurementPlanError(
                    f"物资 {mat.material_code} {mat.name} 单位不一致：{unit} 与 {entry['demand_item'].unit}"
                )
        unit_check[material_id] = unit

    plan = ProcurementPlan(project=project, created_by=user, remark=remark)
    plan.save()

    line_no = 1
    for (material_id, discipline), entries in groups.items():
        material = MaterialMaster.objects.get(pk=material_id)
        unit = unit_check[material_id]
        qty_needed_total = sum((e["pending"] for e in entries), Decimal("0"))
        qty_to_purchase = qty_needed_total

        plan_item = ProcurementPlanItem(
            procurement_plan=plan,
            line_no=line_no,
            material=material,
            discipline=discipline,
            qty_needed_total=qty_needed_total,
            qty_from_stock=Decimal("0"),
            qty_to_purchase=qty_to_purchase,
            unit=unit,
        )
        plan_item.save()
        line_no += 1

        for entry in entries:
            demand_item = entry["demand_item"]
            pending = entry["pending"]
            ProcurementPlanItemDemandLink.objects.create(
                procurement_plan_item=plan_item,
                demand_plan_item=demand_item,
                allocated_qty=pending,
            )

    return plan


@transaction.atomic
def save_plan_allocations(
    plan: ProcurementPlan,
    items_data: list[dict],
    user: User,
) -> ProcurementPlan:
    """
    保存采购计划草稿的明细和分摊数据。

    items_data 格式:
    [
        {
            "material_id": int,
            "discipline": str,
            "unit": str,
            "remark": str,
            "allocations": [
                {"demand_plan_item_id": int, "allocated_qty": Decimal},
                ...
            ],
        },
        ...
    ]
    """
    if plan.status != ProcurementPlanStatus.DRAFT:
        raise ProcurementPlanError("只有草稿状态的采购计划可以修改")

    plan.items.all().delete()

    if not items_data:
        raise ProcurementPlanError("采购计划至少需要一条明细")

    for line_no_0, item_data in enumerate(items_data):
        material = MaterialMaster.objects.get(pk=item_data["material_id"])
        discipline = item_data["discipline"]
        unit = item_data["unit"]
        remark = item_data.get("remark", "")
        allocations = item_data["allocations"]

        if not allocations:
            continue

        for alloc in allocations:
            alloc_qty = Decimal(str(alloc["allocated_qty"]))
            if alloc_qty <= 0:
                raise ProcurementPlanError(f"第 {line_no_0 + 1} 行纳入数量必须大于 0")

        qty_needed_total = Decimal("0")
        for alloc in allocations:
            qty_needed_total += Decimal(str(alloc["allocated_qty"]))

        if qty_needed_total <= 0:
            raise ProcurementPlanError(f"第 {line_no_0 + 1} 行需求汇总数量必须大于 0")

        plan_item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=line_no_0 + 1,
            material=material,
            discipline=discipline,
            qty_needed_total=qty_needed_total,
            qty_from_stock=Decimal("0"),
            qty_to_purchase=qty_needed_total,
            unit=unit,
            remark=remark,
        )

        for alloc in allocations:
            demand_item_id = alloc["demand_plan_item_id"]
            alloc_qty = Decimal(str(alloc["allocated_qty"]))

            try:
                demand_item = DemandPlanItem.objects.select_for_update().get(pk=demand_item_id)
            except DemandPlanItem.DoesNotExist:
                raise ProcurementPlanError(f"第 {line_no_0 + 1} 行来源需求明细不存在") from None

            valid_pks = set(get_valid_items(project=plan.project).values_list("pk", flat=True))
            if demand_item.pk not in valid_pks:
                raise ProcurementPlanError(f"第 {line_no_0 + 1} 行来源需求明细已失效")

            if demand_item.material_id != material.pk:
                raise ProcurementPlanError(f"第 {line_no_0 + 1} 行来源物资与明细物资不一致")

            team = demand_item.demand_plan.team
            if team.discipline != discipline:
                raise ProcurementPlanError(f"第 {line_no_0 + 1} 行来源专业与明细专业不一致")

            existing_allocated = get_allocated_qty_for_demand_item(demand_item, exclude_plan=plan)
            max_available = demand_item.qty - existing_allocated
            if alloc_qty > max_available:
                raise ProcurementPlanError(
                    f"第 {line_no_0 + 1} 行来源 {demand_item.demand_plan.plan_no} "
                    f"第 {demand_item.line_no} 行纳入数量 {alloc_qty} 超过可用数量 {max_available}"
                )

            ProcurementPlanItemDemandLink.objects.create(
                procurement_plan_item=plan_item,
                demand_plan_item=demand_item,
                allocated_qty=alloc_qty,
            )

    plan.save()
    return plan


@transaction.atomic
def mark_reported(plan: ProcurementPlan, group_system_no: str = "", user: User | None = None) -> ProcurementPlan:
    """标记已上报集团。"""
    if plan.status != ProcurementPlanStatus.DRAFT:
        raise ProcurementPlanError("只有草稿状态的采购计划可以标记为已上报")

    if not plan.items.exists():
        raise ProcurementPlanError("采购计划至少需要一条明细")

    for item in plan.items.all():
        if item.qty_to_purchase <= 0:
            raise ProcurementPlanError(
                f"明细 {item.material.name}（{item.get_discipline_display()}）需采购数量必须大于 0"
            )

    plan.status = ProcurementPlanStatus.REPORTED
    if group_system_no:
        plan.group_system_no = group_system_no
    if user:
        plan.group_system_no_updated_by = user
        plan.group_system_no_updated_at = timezone.now()
    plan.save()
    return plan


@transaction.atomic
def mark_completed(plan: ProcurementPlan) -> ProcurementPlan:
    """标记已完成采购。"""
    if plan.status != ProcurementPlanStatus.REPORTED:
        raise ProcurementPlanError("只有已上报状态的采购计划可以标记为已完成")
    plan.status = ProcurementPlanStatus.COMPLETED
    plan.save()
    return plan


@transaction.atomic
def void_plan(plan: ProcurementPlan, reason: str, user: User) -> ProcurementPlan:
    """作废采购计划：状态改为已作废，释放分摊数量。"""
    if plan.status == ProcurementPlanStatus.VOIDED:
        raise ProcurementPlanError("采购计划已作废，不能重复作废")
    if plan.status == ProcurementPlanStatus.DRAFT:
        raise ProcurementPlanError("草稿状态的采购计划请删除，不作废")
    if not reason or not reason.strip():
        raise ProcurementPlanError("作废原因不能为空")

    plan.status = ProcurementPlanStatus.VOIDED
    plan.void_reason = reason.strip()
    plan.voided_by = user
    plan.voided_at = timezone.now()
    plan.save()
    return plan


@transaction.atomic
def update_group_system_no(plan: ProcurementPlan, group_system_no: str, user: User) -> ProcurementPlan:
    """修改集团系统采购计划编号（已上报及以后可改）。"""
    if plan.status == ProcurementPlanStatus.DRAFT:
        plan.group_system_no = group_system_no
    elif plan.status in (ProcurementPlanStatus.REPORTED, ProcurementPlanStatus.COMPLETED):
        plan.group_system_no = group_system_no
        plan.group_system_no_updated_by = user
        plan.group_system_no_updated_at = timezone.now()
    else:
        raise ProcurementPlanError("已作废的采购计划不能修改任何字段")
    plan.save()
    return plan


def get_cancelled_source_warnings(plan: ProcurementPlan) -> list[dict]:
    """
    检查采购计划的来源需求明细是否有被作废的情况。

    返回: [{"demand_item": ..., "plan_no": ..., "line_no": ..., "allocated_qty": ...}, ...]
    """
    if plan.status == ProcurementPlanStatus.DRAFT:
        return []

    links = ProcurementPlanItemDemandLink.objects.filter(
        procurement_plan_item__procurement_plan=plan,
    ).select_related("demand_plan_item", "demand_plan_item__demand_plan")

    warnings = []
    cancelled_plan_ids = set(
        DemandPlanCancellation.objects.filter(
            demand_plan_item__isnull=True,
        ).values_list("demand_plan_id", flat=True)
    )

    cancelled_item_ids = set(
        DemandPlanCancellation.objects.filter(
            demand_plan_item__isnull=False,
        ).values_list("demand_plan_item_id", flat=True)
    )

    for link in links:
        demand_item = link.demand_plan_item
        demand_plan = demand_item.demand_plan

        is_cancelled = False
        if demand_plan.pk in cancelled_plan_ids or demand_item.pk in cancelled_item_ids:
            is_cancelled = True

        if is_cancelled:
            warnings.append(
                {
                    "demand_item": demand_item,
                    "plan_no": demand_plan.plan_no,
                    "line_no": demand_item.line_no,
                    "allocated_qty": link.allocated_qty,
                    "material_name": demand_item.material.name,
                }
            )

    return warnings


def get_demand_item_procurement_summary(demand_item: DemandPlanItem) -> dict:
    """
    给需求计划展开区用的汇总数据。

    返回: {"total_allocated": Decimal, "qty": Decimal, "plan_numbers": [str, ...]}
    """
    links = ProcurementPlanItemDemandLink.objects.filter(
        demand_plan_item=demand_item,
        procurement_plan_item__procurement_plan__status__in=[
            ProcurementPlanStatus.DRAFT,
            ProcurementPlanStatus.REPORTED,
            ProcurementPlanStatus.COMPLETED,
        ],
    ).select_related("procurement_plan_item__procurement_plan")

    total_allocated = Decimal("0")
    plan_numbers = set()
    for link in links:
        total_allocated += link.allocated_qty
        plan_numbers.add(link.procurement_plan_item.procurement_plan.plan_no)

    return {
        "total_allocated": total_allocated,
        "qty": demand_item.qty,
        "plan_numbers": sorted(plan_numbers),
    }
