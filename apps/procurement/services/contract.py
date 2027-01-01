"""T5b: 采购合同服务层。"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.money import round2, round6
from apps.core.services.tax_rate import get_default_tax_rate, validate_tax_rate
from apps.procurement.models import (
    ContractStatus,
    PricingMethod,
    ProcurementContract,
    ProcurementContractItem,
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanStatus,
    ProcurementSource,
)

if TYPE_CHECKING:
    from django.contrib.auth.models import User


class ContractError(Exception):
    pass


VALID_PLAN_STATUSES = [ProcurementPlanStatus.REPORTED, ProcurementPlanStatus.COMPLETED]


def is_contract_referenced_by_receipt(contract: ProcurementContract) -> bool:
    return False


def get_purchased_qty(plan_item: ProcurementPlanItem, exclude_contract=None) -> Decimal:
    qs = ProcurementContractItem.objects.filter(
        procurement_plan_item=plan_item,
        contract__status=ContractStatus.ACTIVE,
    )
    if exclude_contract is not None:
        qs = qs.exclude(contract=exclude_contract)
    total = qs.aggregate(total=Sum("contracted_qty"))["total"]
    return total or Decimal("0")


def get_pending_purchase_qty(plan_item: ProcurementPlanItem, exclude_contract=None) -> Decimal:
    purchased = get_purchased_qty(plan_item, exclude_contract=exclude_contract)
    pending = plan_item.qty_to_purchase - purchased
    return max(Decimal("0"), pending)


def get_item_procurement_source(plan_item: ProcurementPlanItem) -> str | None:
    sources = (
        ProcurementContractItem.objects.filter(
            procurement_plan_item=plan_item,
            contract__status=ContractStatus.ACTIVE,
        )
        .values_list("contract__procurement_source", flat=True)
        .distinct()
    )
    if not sources:
        return None
    if len(sources) == 1:
        return sources[0]
    return None


def get_plan_procurement_sources(plan: ProcurementPlan) -> dict:
    result = {}
    for item in plan.items.all():
        source = get_item_procurement_source(item)
        result[item.id] = source
    sources = [v for v in result.values() if v]
    if not sources:
        return {"items": result, "plan_source": None, "is_multiple": False}
    unique = set(sources)
    if len(unique) == 1:
        return {"items": result, "plan_source": unique.pop(), "is_multiple": False}
    return {"items": result, "plan_source": None, "is_multiple": True}


def get_purchase_progress(plan_item: ProcurementPlanItem) -> dict:
    purchased = get_purchased_qty(plan_item)
    needed = plan_item.qty_to_purchase
    if needed <= 0:
        return {"purchased": purchased, "needed": needed, "status": "unknown", "excess_pct": None}
    if purchased <= 0:
        return {"purchased": purchased, "needed": needed, "status": "not_purchased", "excess_pct": None}
    if purchased < needed:
        return {"purchased": purchased, "needed": needed, "status": "partial", "excess_pct": None}
    if purchased == needed:
        return {"purchased": purchased, "needed": needed, "status": "full", "excess_pct": None}
    excess_pct = round2((purchased - needed) / needed * 100)
    return {"purchased": purchased, "needed": needed, "status": "excess", "excess_pct": excess_pct}


def _validate_contract_no(contract_no, project, exclude_pk=None):
    if not contract_no:
        return contract_no
    cleaned = contract_no.strip()
    if not cleaned:
        return None
    qs = ProcurementContract.objects.filter(
        project=project,
        status=ContractStatus.ACTIVE,
    ).select_related("responsible_planner")
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    normalized = cleaned.upper()
    for existing in qs:
        existing_no = (existing.contract_no or "").strip().upper()
        if existing_no == normalized:
            from apps.core.services.staff import user_display

            raise ContractError(
                f"合同号 {cleaned} 已被合同 {existing.system_no}"
                f"（责任计划员：{user_display(existing.responsible_planner)}）使用，请更换"
            )
    return cleaned


def _validate_source_consistency(plan_item: ProcurementPlanItem, new_source: str, exclude_contract=None):
    existing_sources = (
        ProcurementContractItem.objects.filter(
            procurement_plan_item=plan_item,
            contract__status=ContractStatus.ACTIVE,
        )
        .exclude(contract=exclude_contract)
        .values_list("contract__procurement_source", flat=True)
        .distinct()
    )
    if existing_sources and existing_sources[0] != new_source:
        existing_label = dict(ProcurementSource.choices).get(existing_sources[0], existing_sources[0])
        raise ContractError(f"该明细已由「{existing_label}」采购，来源不同，不能选择")


def _check_excess_20pct(
    plan_item: ProcurementPlanItem,
    new_qty: Decimal,
    pricing_method: str,
    confirmed: bool,
    exclude_contract=None,
) -> dict | None:
    if pricing_method == PricingMethod.TOTAL_ADJUSTABLE:
        return None
    already_purchased = get_purchased_qty(plan_item, exclude_contract=exclude_contract)
    total = already_purchased + new_qty
    needed = plan_item.qty_to_purchase
    if needed <= 0 or total <= needed:
        return None
    excess_pct = (total - needed) / needed * 100
    if excess_pct > Decimal("20") and not confirmed:
        return {
            "plan_item": plan_item,
            "needed": needed,
            "purchased": already_purchased,
            "new_qty": new_qty,
            "total": total,
            "excess_pct": round2(excess_pct),
        }
    return None


@transaction.atomic
def create_contract(
    project,
    user: User,
    contract_type: str,
    supplier,
    procurement_source: str,
    contract_subject: str,
    pricing_method: str,
    items_data: list[dict],
    contract_no=None,
    sign_date=None,
    entrust_info=None,
    contract_amount=None,
    contact_person=None,
    contact_phone=None,
    payment_method="",
    group_system_purchase_no=None,
    remark="",
    confirmed=False,
    responsible_planner=None,
) -> ProcurementContract:
    if not items_data:
        raise ContractError("合同至少需要一条明细")

    if responsible_planner is None:
        responsible_planner = user

    if pricing_method == PricingMethod.FIXED_TOTAL and contract_amount is None:
        raise ContractError("固定总价合同的合同金额必填")

    for item_data in items_data:
        plan_item = item_data.get("procurement_plan_item")
        if plan_item:
            if plan_item.procurement_plan.project != project:
                raise ContractError("采购计划明细不属于当前项目")
            if plan_item.procurement_plan.status not in VALID_PLAN_STATUSES:
                raise ContractError(
                    f"采购计划 {plan_item.procurement_plan.plan_no} 状态为「{plan_item.procurement_plan.get_status_display()}」，"
                    f"只有已上报或已完成的采购计划才能被采购"
                )
            if plan_item.procurement_plan.responsible_planner_id != responsible_planner.pk:
                raise ContractError(
                    f"采购计划 {plan_item.procurement_plan.plan_no} 的责任计划员与本合同的责任计划员不一致，"
                    f"只能选择同一责任计划员的采购计划"
                )

    for item_data in items_data:
        tax_rate_val = Decimal(str(item_data.get("tax_rate", get_default_tax_rate())))
        try:
            validate_tax_rate(tax_rate_val, allow_inactive=False)
        except ValueError as e:
            raise ContractError(str(e)) from e

    plan_item_ids = []
    for item in items_data:
        plan_item = item.get("procurement_plan_item")
        if plan_item:
            plan_item_ids.append(plan_item.pk)

    if plan_item_ids:
        ProcurementPlanItem.objects.select_for_update().filter(pk__in=sorted(plan_item_ids))

    _validate_contract_no(contract_no, project)

    excess_warnings = []
    for item_data in items_data:
        plan_item = item_data.get("procurement_plan_item")
        if plan_item:
            _validate_source_consistency(plan_item, procurement_source)
            qty = Decimal(str(item_data["contracted_qty"]))
            warning = _check_excess_20pct(plan_item, qty, pricing_method, confirmed)
            if warning:
                excess_warnings.append(warning)

    if excess_warnings and not confirmed:
        raise ContractError(
            "以下明细超出计划 20%，需确认："
            + "；".join(
                f"{w['plan_item'].material.variety.name} 需{w['needed']} 实{w['total']} 超{w['excess_pct']}%"
                for w in excess_warnings
            )
        )

    contract = ProcurementContract(
        project=project,
        created_by=user,
        responsible_planner=responsible_planner,
        contract_type=contract_type,
        supplier=supplier,
        contract_no=contract_no,
        sign_date=sign_date,
        procurement_source=procurement_source,
        entrust_info=entrust_info,
        contract_subject=contract_subject,
        contract_amount=contract_amount,
        contact_person=contact_person,
        contact_phone=contact_phone,
        pricing_method=pricing_method,
        payment_method=payment_method or "",
        group_system_purchase_no=group_system_purchase_no,
        remark=remark or "",
    )
    contract.save()

    for line_no, item_data in enumerate(items_data, start=1):
        plan_item = item_data.get("procurement_plan_item")
        qty = Decimal(str(item_data["contracted_qty"]))
        if qty <= 0:
            raise ContractError(f"第 {line_no} 行合同数量必须大于 0")

        tax_rate = Decimal(str(item_data.get("tax_rate", get_default_tax_rate())))

        price_incl = item_data.get("unit_price_incl_tax")
        price_excl = item_data.get("unit_price_excl_tax")
        if price_incl is not None:
            price_incl = Decimal(str(price_incl))
            price_excl = round6(price_incl / (1 + tax_rate / Decimal("100")))
        elif price_excl is not None:
            price_excl = round6(Decimal(str(price_excl)))
            price_incl = round6(price_excl * (1 + tax_rate / Decimal("100")))

        if plan_item:
            material = plan_item.material
            discipline = plan_item.discipline
            unit = plan_item.unit
        else:
            material = item_data["material"]
            discipline = item_data["discipline"]
            unit = item_data["unit"]

        ProcurementContractItem.objects.create(
            contract=contract,
            procurement_plan_item=plan_item,
            line_no=line_no,
            material=material,
            discipline=discipline,
            contracted_qty=qty,
            unit=unit,
            unit_price_excl_tax=price_excl,
            unit_price_incl_tax=price_incl,
            tax_rate=tax_rate,
            remark=item_data.get("remark", ""),
        )

    from apps.core.services.staff import record_operation

    record_operation(contract, user, "create")

    return contract


@transaction.atomic
def update_contract(
    contract: ProcurementContract,
    items_data: list[dict],
    contract_type=None,
    supplier=None,
    procurement_source=None,
    contract_subject=None,
    pricing_method=None,
    contract_no=None,
    sign_date=None,
    entrust_info=None,
    contract_amount=None,
    contact_person=None,
    contact_phone=None,
    payment_method=None,
    group_system_purchase_no=None,
    remark=None,
    confirmed=False,
    expected_updated_at=None,
    user: User | None = None,
) -> ProcurementContract:
    if contract.is_voided:
        raise ContractError("已作废的合同不能修改")

    fresh = ProcurementContract.objects.select_for_update().get(pk=contract.pk)
    if expected_updated_at is not None and fresh.updated_at != expected_updated_at:
        raise ContractError("该合同已被他人修改，请刷新后重试")

    referenced = is_contract_referenced_by_receipt(fresh)
    if referenced:
        allowed_fields = {"contract_no", "sign_date", "remark"}
        all_params = {
            "contract_type": contract_type,
            "supplier": supplier,
            "procurement_source": procurement_source,
            "contract_subject": contract_subject,
            "pricing_method": pricing_method,
            "entrust_info": entrust_info,
            "contract_amount": contract_amount,
            "contact_person": contact_person,
            "contact_phone": contact_phone,
            "payment_method": payment_method,
            "group_system_purchase_no": group_system_purchase_no,
        }
        for name, val in all_params.items():
            if val is not None and name not in allowed_fields:
                raise ContractError("该合同已被收料引用，只能修改合同号、签订日期、备注")

    if pricing_method == PricingMethod.FIXED_TOTAL and contract_amount is None:
        raise ContractError("固定总价合同的合同金额必填")

    if not items_data:
        raise ContractError("合同至少需要一条明细")

    for item_data in items_data:
        tax_rate_val = Decimal(str(item_data.get("tax_rate", get_default_tax_rate())))
        try:
            validate_tax_rate(tax_rate_val, allow_inactive=True)
        except ValueError as e:
            raise ContractError(str(e)) from e

    for item_data in items_data:
        plan_item = item_data.get("procurement_plan_item")
        if plan_item and plan_item.procurement_plan.responsible_planner_id != contract.responsible_planner_id:
            raise ContractError(
                f"采购计划 {plan_item.procurement_plan.plan_no} 的责任计划员与本合同的责任计划员不一致，"
                f"只能选择同一责任计划员的采购计划"
            )

    plan_item_ids = []
    for item in items_data:
        plan_item = item.get("procurement_plan_item")
        if plan_item:
            plan_item_ids.append(plan_item.pk)

    if plan_item_ids:
        ProcurementPlanItem.objects.select_for_update().filter(pk__in=sorted(plan_item_ids))

    if contract_no is not None:
        _validate_contract_no(contract_no, contract.project, exclude_pk=contract.pk)

    source = procurement_source or contract.procurement_source
    pm = pricing_method or contract.pricing_method

    excess_warnings = []
    for item_data in items_data:
        plan_item = item_data.get("procurement_plan_item")
        if plan_item:
            _validate_source_consistency(plan_item, source, exclude_contract=contract)
            qty = Decimal(str(item_data["contracted_qty"]))
            warning = _check_excess_20pct(plan_item, qty, pm, confirmed, exclude_contract=contract)
            if warning:
                excess_warnings.append(warning)

    if excess_warnings and not confirmed:
        raise ContractError(
            "以下明细超出计划 20%，需确认："
            + "；".join(
                f"{w['plan_item'].material.variety.name} 需{w['needed']} 实{w['total']} 超{w['excess_pct']}%"
                for w in excess_warnings
            )
        )

    if contract_type is not None:
        contract.contract_type = contract_type
    if supplier is not None:
        contract.supplier = supplier
    if procurement_source is not None:
        contract.procurement_source = procurement_source
    if contract_subject is not None:
        contract.contract_subject = contract_subject
    if pricing_method is not None:
        contract.pricing_method = pricing_method
    if contract_no is not None:
        contract.contract_no = contract_no if contract_no else None
    if sign_date is not None:
        contract.sign_date = sign_date
    if entrust_info is not None:
        contract.entrust_info = entrust_info
    if contract_amount is not None:
        contract.contract_amount = contract_amount
    if contact_person is not None:
        contract.contact_person = contact_person
    if contact_phone is not None:
        contract.contact_phone = contact_phone
    if payment_method is not None:
        contract.payment_method = payment_method
    if group_system_purchase_no is not None:
        contract.group_system_purchase_no = group_system_purchase_no
    if remark is not None:
        contract.remark = remark

    existing_map = {item.pk: item for item in contract.items.all()}
    existing_by_plan = {}
    for item in contract.items.all():
        if item.procurement_plan_item_id is not None:
            existing_by_plan[item.procurement_plan_item_id] = item
    keep_ids = set()

    for line_no, item_data in enumerate(items_data, start=1):
        qty = Decimal(str(item_data["contracted_qty"]))
        if qty <= 0:
            raise ContractError(f"第 {line_no} 行合同数量必须大于 0")

        tax_rate = Decimal(str(item_data.get("tax_rate", get_default_tax_rate())))

        price_incl = item_data.get("unit_price_incl_tax")
        price_excl = item_data.get("unit_price_excl_tax")
        if price_incl is not None:
            price_incl = Decimal(str(price_incl))
            price_excl = round6(price_incl / (1 + tax_rate / Decimal("100")))
        elif price_excl is not None:
            price_excl = round6(Decimal(str(price_excl)))
            price_incl = round6(price_excl * (1 + tax_rate / Decimal("100")))

        plan_item = item_data.get("procurement_plan_item")
        if plan_item:
            material = plan_item.material
            discipline = plan_item.discipline
            unit = plan_item.unit
        else:
            material = item_data["material"]
            discipline = item_data["discipline"]
            unit = item_data["unit"]

        ci = None
        item_id = item_data.get("item_id")
        if item_id and item_id in existing_map:
            ci = existing_map[item_id]
        elif plan_item and plan_item.pk in existing_by_plan:
            ci = existing_by_plan[plan_item.pk]

        if ci is not None:
            ci.procurement_plan_item = plan_item
            ci.line_no = line_no
            ci.material = material
            ci.discipline = discipline
            ci.contracted_qty = qty
            ci.unit = unit
            ci.unit_price_excl_tax = price_excl
            ci.unit_price_incl_tax = price_incl
            ci.tax_rate = tax_rate
            ci.remark = item_data.get("remark", "")
            ci.save()
            keep_ids.add(ci.pk)
        else:
            new_item = ProcurementContractItem.objects.create(
                contract=contract,
                procurement_plan_item=plan_item,
                line_no=line_no,
                material=material,
                discipline=discipline,
                contracted_qty=qty,
                unit=unit,
                unit_price_excl_tax=price_excl,
                unit_price_incl_tax=price_incl,
                tax_rate=tax_rate,
                remark=item_data.get("remark", ""),
            )
            keep_ids.add(new_item.pk)

    to_delete = [item for item in existing_map.values() if item.pk not in keep_ids]
    for item in to_delete:
        item.delete()

    contract.save()

    if user:
        from apps.core.services.staff import record_operation

        record_operation(contract, user, "edit")
    return contract


@transaction.atomic
def void_contract(contract: ProcurementContract, reason: str, user: User) -> ProcurementContract:
    if contract.is_voided:
        raise ContractError("合同已作废，不能重复作废")
    if not reason or not reason.strip():
        raise ContractError("作废原因不能为空")

    if is_contract_referenced_by_receipt(contract):
        raise ContractError("该合同已被收料引用，不能作废")

    contract.status = ContractStatus.VOIDED
    contract.void_reason = reason.strip()
    contract.voided_by = user
    contract.voided_at = timezone.now()
    contract.save()

    from apps.core.services.staff import record_operation

    record_operation(contract, user, "void")
    return contract


def get_plan_contracts(plan: ProcurementPlan) -> list[ProcurementContract]:
    item_ids = plan.items.values_list("id", flat=True)
    contract_ids = (
        ProcurementContractItem.objects.filter(procurement_plan_item_id__in=item_ids)
        .values_list("contract_id", flat=True)
        .distinct()
    )
    return list(ProcurementContract.objects.filter(id__in=contract_ids))


def validate_plan_can_void(plan: ProcurementPlan) -> None:
    contracts = get_plan_contracts(plan)
    active = [c for c in contracts if c.is_active]
    if active:
        nos = "、".join(c.system_no for c in active)
        raise ContractError(f"该采购计划被有效合同引用，请先作废相关合同：{nos}")


def batch_get_source_and_progress(plan_item_ids: list[int]) -> dict[int, dict]:
    if not plan_item_ids:
        return {}
    rows = ProcurementContractItem.objects.filter(
        procurement_plan_item_id__in=plan_item_ids,
        contract__status=ContractStatus.ACTIVE,
    ).values("procurement_plan_item_id", "contract__procurement_source", "contracted_qty")
    item_data: dict[int, dict] = {}
    for row in rows:
        pid = row["procurement_plan_item_id"]
        if pid not in item_data:
            item_data[pid] = {"sources": set(), "purchased": Decimal("0")}
        item_data[pid]["sources"].add(row["contract__procurement_source"])
        item_data[pid]["purchased"] += row["contracted_qty"] or Decimal("0")

    items = ProcurementPlanItem.objects.filter(pk__in=plan_item_ids)
    result = {}
    for item in items:
        data = item_data.get(item.id, {"sources": set(), "purchased": Decimal("0")})
        sources = data["sources"]
        purchased = data["purchased"]
        needed = item.qty_to_purchase
        if len(sources) == 1:
            source = next(iter(sources))
            source_label = dict(ProcurementSource.choices).get(source, source)
        elif len(sources) > 1:
            source = "multiple"
            source_label = "多种"
        else:
            source = None
            source_label = "未采购"
        has_excess = False
        if needed <= 0 or purchased <= 0:
            progress = "not_purchased"
            progress_label = "未采购"
        elif purchased >= needed:
            progress = "full"
            progress_label = "已采购"
            if purchased > needed:
                has_excess = True
        else:
            progress = "partial"
            progress_label = "部分采购"
        result[item.id] = {
            "source": source,
            "source_label": source_label,
            "sources_list": list(sources),
            "purchased": purchased,
            "needed": needed,
            "progress": progress,
            "progress_label": progress_label,
            "has_excess": has_excess,
        }
    for pid in plan_item_ids:
        if pid not in result:
            result[pid] = {
                "source": None,
                "source_label": "未采购",
                "sources_list": [],
                "purchased": Decimal("0"),
                "needed": Decimal("0"),
                "progress": "not_purchased",
                "progress_label": "未采购",
                "has_excess": False,
            }
    return result


def batch_get_contract_items_for_plans(plan_item_ids: list[int]) -> dict[int, list]:
    if not plan_item_ids:
        return {}
    items = (
        ProcurementContractItem.objects.filter(
            procurement_plan_item_id__in=plan_item_ids,
            contract__status=ContractStatus.ACTIVE,
        )
        .select_related("contract", "contract__supplier")
        .order_by("contract__system_no", "line_no")
    )
    result: dict[int, list] = {pid: [] for pid in plan_item_ids}
    for ci in items:
        pid = ci.procurement_plan_item_id
        if pid in result:
            result[pid].append(ci)
    return result
