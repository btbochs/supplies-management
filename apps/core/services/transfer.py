"""T5e: 移交责任服务（离职交接，调整 C）。

移交时需求计划与由它生成的采购计划、合同必须保持同一责任计划员：
- 计算受影响单据的关联闭包（需求计划 ↔ 采购计划 ↔ 合同）；
- 闭包里存在归属第三方的单据时阻止移交，列出冲突单据；
- 只改 responsible_planner，不动实际操作人；
- 每份单据写一条 ResponsibilityTransferLog（只增不改不删）。
"""

from __future__ import annotations

from django.db import transaction

from apps.core.services.roles import PLANNER
from apps.core.services.staff import model_key


class TransferError(Exception):
    pass


def _closure_documents(from_user) -> tuple[list, list, list]:
    """计算 from_user 名下单据的关联闭包。

    返回 (demand_plans, procurement_plans, contracts)，可能包含归属第三方的单据（由调用方检查）。
    """
    from apps.planning.models import DemandPlan
    from apps.procurement.models import (
        ProcurementContract,
        ProcurementContractItem,
        ProcurementPlan,
        ProcurementPlanItemDemandLink,
    )

    demands = {p.pk: p for p in DemandPlan.objects.filter(responsible_planner=from_user)}
    plans = {p.pk: p for p in ProcurementPlan.objects.filter(responsible_planner=from_user)}
    contracts = {c.pk: c for c in ProcurementContract.objects.filter(responsible_planner=from_user)}

    for _ in range(3):  # 需求→计划→合同 链路最多三层，迭代到闭包稳定
        changed = False

        # 计划引用的需求计划
        demand_ids_from_plans = set(
            ProcurementPlanItemDemandLink.objects.filter(
                procurement_plan_item__procurement_plan_id__in=plans.keys()
            ).values_list("demand_plan_item__demand_plan_id", flat=True)
        )
        # 需求计划带出的采购计划
        plan_ids_from_demands = set(
            ProcurementPlanItemDemandLink.objects.filter(
                demand_plan_item__demand_plan_id__in=demands.keys()
            ).values_list("procurement_plan_item__procurement_plan_id", flat=True)
        )
        # 合同引用的采购计划
        plan_ids_from_contracts = set(
            ProcurementContractItem.objects.filter(contract_id__in=contracts.keys()).values_list(
                "procurement_plan_item__procurement_plan_id", flat=True
            )
        )
        # 采购计划带出的合同
        contract_ids_from_plans = set(
            ProcurementContractItem.objects.filter(
                procurement_plan_item__procurement_plan_id__in=plans.keys()
            ).values_list("contract_id", flat=True)
        )

        for dp in DemandPlan.objects.filter(pk__in=demand_ids_from_plans - demands.keys()):
            demands[dp.pk] = dp
            changed = True
        for pp in ProcurementPlan.objects.filter(
            pk__in=(plan_ids_from_demands | plan_ids_from_contracts) - plans.keys()
        ):
            plans[pp.pk] = pp
            changed = True
        for c in ProcurementContract.objects.filter(pk__in=contract_ids_from_plans - contracts.keys()):
            contracts[c.pk] = c
            changed = True
        if not changed:
            break

    return list(demands.values()), list(plans.values()), list(contracts.values())


def _doc_label(obj) -> str:
    verbose = obj._meta.verbose_name
    no = getattr(obj, "plan_no", None) or getattr(obj, "system_no", None) or f"#{obj.pk}"
    return f"{verbose} {no}"


def compute_transfer(from_user, to_user) -> dict:
    """预览移交：校验并返回受影响单据。

    返回 {"documents": [(model_key, obj, label)], "blockers": [(obj, label)]}
    校验失败抛 TransferError。
    """
    from apps.core.services.staff import in_group

    if from_user.pk == to_user.pk:
        raise TransferError("接收人不能与原责任人相同")
    if not in_group(to_user, PLANNER):
        raise TransferError(f"接收人 {to_user.get_username()} 不属于{PLANNER}用户组")

    demands, plans, contracts = _closure_documents(from_user)

    blockers = []
    documents = []
    for obj in demands + plans + contracts:
        if obj.responsible_planner_id != from_user.pk:
            blockers.append((obj, _doc_label(obj)))
        else:
            documents.append((model_key(obj), obj, _doc_label(obj)))

    if blockers:
        raise TransferError(
            "以下关联单据的责任计划员不是移交对象，为避免需求计划-采购计划-合同责任人混合，不能移交："
            + "；".join(f"{label}（责任计划员：{obj.responsible_planner.get_username()}）" for obj, label in blockers)
        )

    return {"documents": documents, "blockers": blockers}


@transaction.atomic
def execute_transfer(from_user, to_user, operator, reason: str = "") -> int:
    """执行移交：闭包内全部单据改责任计划员，逐份写移交记录。返回移交单据数。"""
    result = compute_transfer(from_user, to_user)
    documents = result["documents"]

    from apps.core.models import ResponsibilityTransferLog
    from apps.planning.models import DemandPlan
    from apps.procurement.models import ProcurementContract, ProcurementPlan

    demand_ids = [o.pk for k, o, _ in documents if k == model_key(DemandPlan)]
    plan_ids = [o.pk for k, o, _ in documents if k == model_key(ProcurementPlan)]
    contract_ids = [o.pk for k, o, _ in documents if k == model_key(ProcurementContract)]

    if demand_ids:
        DemandPlan.objects.filter(pk__in=demand_ids).update(responsible_planner=to_user)
    if plan_ids:
        ProcurementPlan.objects.filter(pk__in=plan_ids).update(responsible_planner=to_user)
    if contract_ids:
        ProcurementContract.objects.filter(pk__in=contract_ids).update(responsible_planner=to_user)

    for key, obj, label in documents:
        ResponsibilityTransferLog.objects.create(
            from_user=from_user,
            to_user=to_user,
            model_name=key,
            object_id=obj.pk,
            object_repr=label,
            reason=reason.strip(),
            transferred_by=operator,
        )
    return len(documents)
