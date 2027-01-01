"""T5a: 采购计划服务层。"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import TYPE_CHECKING

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.models import MaterialMaster, TeamDiscipline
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


def validate_group_system_no(group_system_no: str, plan: ProcurementPlan) -> str:
    """校验集团系统采购计划编号：去首尾空格、同一项目内未作废的计划不能重复（忽略大小写）。"""
    cleaned = group_system_no.strip()
    if not cleaned:
        return cleaned

    normalized = cleaned.upper()
    qs = (
        ProcurementPlan.objects.filter(
            project=plan.project,
            status__in=[
                ProcurementPlanStatus.DRAFT,
                ProcurementPlanStatus.REPORTED,
                ProcurementPlanStatus.COMPLETED,
            ],
        )
        .exclude(pk=plan.pk)
        .select_related("responsible_planner")
    )

    for existing in qs:
        if existing.group_system_no.strip().upper() == normalized:
            from apps.core.services.staff import user_display

            raise ProcurementPlanError(
                f"集团系统采购计划编号 {cleaned} 已被采购计划 {existing.plan_no}"
                f"（责任计划员：{user_display(existing.responsible_planner)}）使用，请更换"
            )

    return cleaned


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


def get_pending_demand_items(project, responsible_planner=None) -> list[dict]:
    """
    返回当前项目所有待汇总的需求明细及其待汇总数量。

    responsible_planner 不为空时只返回该责任计划员的需求明细（T5e 调整 A）。
    每条返回: demand_item, qty_allocated, qty_pending, team, discipline, drawing, plan
    只返回 qty_pending > 0 的明细。
    按需求计划编号从小到大排序，同一份计划内按明细序号排序。
    """
    valid_items = get_valid_items(project=project)
    if responsible_planner is not None:
        valid_items = valid_items.filter(demand_plan__responsible_planner=responsible_planner)
    valid_items = valid_items.select_related(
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
    result.sort(key=lambda r: (r["plan"].plan_no, r["demand_item"].line_no))
    return result


def get_pending_plan_nos(project, responsible_planner=None) -> list[str]:
    """返回当前项目中有待汇总明细的需求计划编号列表（已排序、去重）。"""
    pending = get_pending_demand_items(project, responsible_planner=responsible_planner)
    seen: set[str] = set()
    nos: list[str] = []
    for row in pending:
        plan_no = row["plan"].plan_no
        if plan_no not in seen:
            seen.add(plan_no)
            nos.append(plan_no)
    return sorted(nos)


@transaction.atomic
def create_procurement_plan_from_demands(
    project,
    user: User,
    demand_item_ids: list[int],
    remark: str = "",
    responsible_planner=None,
) -> ProcurementPlan:
    """
    从选定的需求明细创建采购计划草稿。

    按（物资、专业）分组汇总，默认全额纳入。
    班组没有专业时拒绝并指出具体班组和需求明细。
    T5e 调整 A：只能汇总同一责任计划员的需求明细；缺省责任计划员为创建人。
    """
    if not demand_item_ids:
        raise ProcurementPlanError("请至少选择一条需求明细")

    if responsible_planner is None:
        responsible_planner = user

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
        if item.demand_plan.responsible_planner_id != responsible_planner.pk:
            raise ProcurementPlanError(
                f"需求计划 {item.demand_plan.plan_no} 的责任计划员不是本采购计划的责任计划员，不能汇总（只能选同一责任计划员的需求明细）"
            )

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
                    f"物资 {mat.material_code} {mat.variety.name} 单位不一致：{unit} 与 {entry['demand_item'].unit}"
                )
        unit_check[material_id] = unit

    plan = ProcurementPlan(project=project, created_by=user, responsible_planner=responsible_planner, remark=remark)
    plan.save()

    from apps.core.services.staff import record_operation

    record_operation(plan, user, "create")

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
    保存采购计划草稿的明细和纳入数据。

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

            if demand_item.demand_plan.responsible_planner_id != plan.responsible_planner_id:
                raise ProcurementPlanError(
                    f"第 {line_no_0 + 1} 行来源需求计划 {demand_item.demand_plan.plan_no} 的责任计划员与本草稿不一致，不能纳入"
                )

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

    from apps.core.services.staff import record_operation

    record_operation(plan, user, "edit")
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
                f"明细 {item.material.variety.name}（{item.get_discipline_display()}）需采购数量必须大于 0"
            )

    cleaned_group_no = validate_group_system_no(group_system_no, plan)

    plan.status = ProcurementPlanStatus.REPORTED
    if cleaned_group_no:
        plan.group_system_no = cleaned_group_no
    if user:
        plan.group_system_no_updated_by = user
        plan.group_system_no_updated_at = timezone.now()
    plan.save()

    if user:
        from apps.core.services.staff import record_operation

        record_operation(plan, user, "report")
    return plan


@transaction.atomic
def mark_completed(plan: ProcurementPlan, user: User | None = None) -> ProcurementPlan:
    """标记已完成采购。"""
    if plan.status != ProcurementPlanStatus.REPORTED:
        raise ProcurementPlanError("只有已上报状态的采购计划可以标记为已完成")
    plan.status = ProcurementPlanStatus.COMPLETED
    plan.save()
    if user:
        from apps.core.services.staff import record_operation

        record_operation(plan, user, "complete")
    return plan


@transaction.atomic
def void_plan(plan: ProcurementPlan, reason: str, user: User) -> ProcurementPlan:
    """作废采购计划：状态改为已作废，释放纳入数量。"""
    if plan.status == ProcurementPlanStatus.VOIDED:
        raise ProcurementPlanError("采购计划已作废，不能重复作废")
    if plan.status == ProcurementPlanStatus.DRAFT:
        raise ProcurementPlanError("草稿状态的采购计划请删除，不作废")
    if not reason or not reason.strip():
        raise ProcurementPlanError("作废原因不能为空")

    from apps.procurement.services.contract import ContractError, validate_plan_can_void

    try:
        validate_plan_can_void(plan)
    except ContractError as e:
        raise ProcurementPlanError(str(e)) from e

    plan.status = ProcurementPlanStatus.VOIDED
    plan.void_reason = reason.strip()
    plan.voided_by = user
    plan.voided_at = timezone.now()
    plan.save()

    from apps.core.services.staff import record_operation

    record_operation(plan, user, "void")
    return plan


@transaction.atomic
def update_group_system_no(plan: ProcurementPlan, group_system_no: str, user: User) -> ProcurementPlan:
    """修改集团系统采购计划编号（已上报及以后可改）。"""
    cleaned = validate_group_system_no(group_system_no, plan)
    if plan.status == ProcurementPlanStatus.DRAFT:
        plan.group_system_no = cleaned
    elif plan.status in (ProcurementPlanStatus.REPORTED, ProcurementPlanStatus.COMPLETED):
        plan.group_system_no = cleaned
        plan.group_system_no_updated_by = user
        plan.group_system_no_updated_at = timezone.now()
    else:
        raise ProcurementPlanError("已作废的采购计划不能修改任何字段")
    plan.save()

    from apps.core.services.staff import record_operation

    record_operation(plan, user, "update_group_no")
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
                    "material_name": demand_item.material.variety.name,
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


def _get_procurement_staging_dir():
    """获取采购计划临时存储目录。"""
    from pathlib import Path

    from django.conf import settings

    return (
        Path(getattr(settings, "IMPORT_STAGING_ROOT", Path(settings.BASE_DIR) / "var" / "import_staging"))
        / "procurement"
    )


def save_procurement_staging(
    user, project, demand_item_ids: list[int], responsible_planner_id: int | None = None
) -> str:
    """
    保存采购计划临时数据（绑定用户和项目，24 小时过期，重新选择覆盖旧的）。

    返回 staging_id。
    """
    import json
    import uuid

    staging_dir = _get_procurement_staging_dir() / str(user.pk)
    staging_dir.mkdir(parents=True, exist_ok=True)

    # 清理该用户旧的临时数据
    for old_dir in staging_dir.iterdir():
        if old_dir.is_dir():
            import shutil

            shutil.rmtree(old_dir, ignore_errors=True)

    staging_id = str(uuid.uuid4())
    staging_path = staging_dir / staging_id
    staging_path.mkdir(parents=True, exist_ok=True)

    data = {
        "user_id": user.pk,
        "project_id": project.pk,
        "demand_item_ids": demand_item_ids,
        "responsible_planner_id": responsible_planner_id,
        "created_at": timezone.now().isoformat(),
    }

    json_path = staging_path / "data.json"
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    return staging_id


def load_procurement_staging(staging_id: str, user, project) -> dict | None:
    """
    加载采购计划临时数据。

    验证用户和项目绑定，检查过期时间（24 小时）。
    返回数据字典或 None。
    """
    import json
    from datetime import datetime

    from django.conf import settings

    staging_path = _get_procurement_staging_dir() / str(user.pk) / staging_id
    json_path = staging_path / "data.json"

    if not json_path.exists():
        return None

    data = json.loads(json_path.read_text(encoding="utf-8"))

    # 验证用户和项目
    if data.get("user_id") != user.pk:
        return None
    if data.get("project_id") != project.pk:
        return None

    # 检查过期
    created_at = datetime.fromisoformat(data["created_at"])
    if timezone.is_naive(created_at):
        created_at = timezone.make_aware(created_at)

    hours = getattr(settings, "IMPORT_STAGING_HOURS", 24)
    if (timezone.now() - created_at).total_seconds() > hours * 3600:
        # 过期，清理
        import shutil

        shutil.rmtree(staging_path, ignore_errors=True)
        return None

    return data


def cleanup_procurement_staging(staging_id: str, user) -> None:
    """清理采购计划临时数据。"""
    import shutil

    staging_path = _get_procurement_staging_dir() / str(user.pk) / staging_id
    if staging_path.exists():
        shutil.rmtree(staging_path, ignore_errors=True)


def prepare_unsaved_plan_context(staging_data: dict, user, project) -> dict:
    """
    为未保存的采购计划编辑页准备上下文数据。

    按物资+专业分组，计算默认纳入数量（全额待汇总）。
    返回与 procurement_plan_edit 相同的上下文结构。
    """
    demand_item_ids = staging_data["demand_item_ids"]

    # 加载需求明细
    demand_items = DemandPlanItem.objects.filter(
        pk__in=demand_item_ids,
        demand_plan__project=project,
    ).select_related("demand_plan", "demand_plan__team", "material", "material__standard_reference")

    # 验证有效性
    valid_pks = set(get_valid_items(project=project).values_list("pk", flat=True))
    errors = []
    for item in demand_items:
        if item.pk not in valid_pks:
            errors.append(f"需求明细 {item} 已失效（所属计划已作废或本条已被作废）")

    if errors:
        return {"error": "；".join(errors), "items_with_allocations": []}

    # 检查班组专业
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
        return {
            "error": f"以下来源班组未设置专业，请先在班组资料里补充专业：{details}",
            "items_with_allocations": [],
        }

    # 按物资+专业分组
    groups: dict[tuple[int, str], list[dict]] = defaultdict(list)
    occupied_items = []
    for item in demand_items:
        team = item.demand_plan.team
        discipline = team_discipline_map[team.pk]
        allocated = get_allocated_qty_for_demand_item(item)
        pending = item.qty - allocated
        if pending <= 0:
            occupied_items.append(item)
            continue

        key = (item.material_id, discipline)
        groups[key].append(
            {
                "demand_item": item,
                "pending": pending,
            }
        )

    if not groups:
        return {
            "error": "所选需求明细均无可汇总数量（已全部被其他采购计划纳入）",
            "items_with_allocations": [],
        }

    # 检查单位一致性
    for (material_id, _), entries in groups.items():
        unit = entries[0]["demand_item"].unit
        for entry in entries[1:]:
            if entry["demand_item"].unit != unit:
                mat = MaterialMaster.objects.get(pk=material_id)
                return {
                    "error": f"物资 {mat.material_code} {mat.variety.name} 单位不一致：{unit} 与 {entry['demand_item'].unit}",
                    "items_with_allocations": [],
                }

    # 构建编辑页数据结构
    items_with_allocations = []
    line_no = 1
    for (material_id, discipline), entries in groups.items():
        material = MaterialMaster.objects.get(pk=material_id)
        unit = entries[0]["demand_item"].unit
        qty_needed_total = sum((e["pending"] for e in entries), Decimal("0"))

        # 构建来源列表
        allocations = []
        for entry in entries:
            demand_item = entry["demand_item"]
            pending = entry["pending"]
            alloc_max = demand_item.qty - get_allocated_qty_for_demand_item(demand_item)
            allocations.append(
                {
                    "demand_plan_item": demand_item,
                    "allocated_qty": pending,
                    "alloc_max": alloc_max,
                }
            )

        # 计算专业的中文显示文本
        discipline_display = dict(TeamDiscipline.choices).get(discipline, discipline)

        # 使用闭包创建 lambda，确保正确捕获 discipline_display 的值
        def make_display_fn(display_text):
            return lambda: display_text

        items_with_allocations.append(
            {
                "item": type(
                    "TempItem",
                    (),
                    {
                        "line_no": line_no,
                        "material": material,
                        "discipline": discipline,
                        "get_discipline_display": make_display_fn(discipline_display),
                        "unit": unit,
                        "qty_needed_total": qty_needed_total,
                        "qty_to_purchase": qty_needed_total,
                        "remark": "",
                        "id": f"temp_{line_no}",
                    },
                )(),
                "allocations": allocations,
                "allocations_with_max": [(a, a["alloc_max"]) for a in allocations],
                "alloc_max_list": [a["alloc_max"] for a in allocations],
            }
        )
        line_no += 1

        result = {"items_with_allocations": items_with_allocations}

    # 如果有被跳过的需求项，生成警告消息
    if occupied_items:
        occupied_details = []
        for item in occupied_items:
            occupied_details.append(f"需求计划 {item.demand_plan.plan_no} 第 {item.line_no} 行")
        result["warning"] = f"以下需求已被其他采购计划占用，无法纳入：{'; '.join(occupied_details)}"

    return result
