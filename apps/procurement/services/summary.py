"""采购汇总查询服务。"""

from __future__ import annotations

from decimal import Decimal

from django.db.models import Q

from apps.core.money import round2, round6
from apps.core.utils import format_material_display
from apps.procurement.models import (
    ContractStatus,
    PricingMethod,
    ProcurementContract,
    ProcurementContractItem,
    ProcurementSource,
)


def _calc_item_amounts(item: ProcurementContractItem) -> dict:
    price_incl = item.unit_price_incl_tax or Decimal("0")
    qty = item.contracted_qty or Decimal("0")
    tax_rate = item.tax_rate or Decimal("0")
    amt_incl = round2(qty * price_incl)
    amt_excl = round2(amt_incl / (1 + tax_rate / Decimal("100")))
    tax_amt = round2(amt_incl - amt_excl)
    price_excl = round6(price_incl / (1 + tax_rate / Decimal("100")))
    return {
        "amount_incl_tax": amt_incl,
        "amount_excl_tax": amt_excl,
        "tax_amount": tax_amt,
        "unit_price_incl_tax": price_incl,
        "unit_price_excl_tax": price_excl,
    }


def _split_fixed_total(contract: ProcurementContract, items: list) -> list[dict]:
    contract_amount = contract.contract_amount or Decimal("0")
    rows = []
    for item in items:
        calc = _calc_item_amounts(item)
        rows.append({"item": item, "calc": calc, "split_incl": calc["amount_incl_tax"]})
    total_incl = sum(r["split_incl"] for r in rows)
    if total_incl == 0:
        per = round2(contract_amount / len(rows)) if rows else Decimal("0")
        for r in rows:
            r["split_incl"] = per
    else:
        for r in rows:
            r["split_incl"] = round2(contract_amount * r["split_incl"] / total_incl)
    allocated = sum(r["split_incl"] for r in rows[:-1]) if len(rows) > 1 else Decimal("0")
    if rows:
        rows[-1]["split_incl"] = contract_amount - allocated
    result = []
    for r in rows:
        split_incl = r["split_incl"]
        item = r["item"]
        tax_rate = item.tax_rate or Decimal("0")
        split_excl = round2(split_incl / (1 + tax_rate / Decimal("100")))
        split_tax = round2(split_incl - split_excl)
        result.append(
            {
                "item": item,
                "amount_incl_tax": split_incl,
                "amount_excl_tax": split_excl,
                "tax_amount": split_tax,
                "unit_price_incl_tax": r["calc"]["unit_price_incl_tax"],
                "unit_price_excl_tax": r["calc"]["unit_price_excl_tax"],
                "alloc_note": "按合同金额分摊",
            }
        )
    return result


def build_summary(
    project,
    procurement_sources=None,
    sign_date_from=None,
    sign_date_to=None,
    created_date_from=None,
    created_date_to=None,
    suppliers=None,
    material_keyword=None,
    materials=None,
    disciplines=None,
    plan_nos=None,
    group_nos=None,
    contract_nos=None,
) -> dict:
    qs = (
        ProcurementContractItem.objects.filter(
            contract__status=ContractStatus.ACTIVE,
            contract__project=project,
        )
        .select_related(
            "contract",
            "contract__supplier",
            "material",
            "material__variety",
            "material__material_texture",
            "material__standard_reference",
            "procurement_plan_item",
            "procurement_plan_item__procurement_plan",
        )
        .order_by("contract__system_no", "line_no")
    )

    if procurement_sources:
        qs = qs.filter(contract__procurement_source__in=procurement_sources)
    if suppliers:
        qs = qs.filter(contract__supplier_id__in=suppliers)
    if material_keyword:
        qs = qs.filter(
            Q(material__variety__name__icontains=material_keyword)
            | Q(material__variety__spec_model__icontains=material_keyword)
            | Q(material__material_code__icontains=material_keyword)
        )
    if materials:
        qs = qs.filter(material_id__in=materials)
    if disciplines:
        qs = qs.filter(discipline__in=disciplines)
    if contract_nos:
        qs = qs.filter(Q(contract__contract_no__in=contract_nos) | Q(contract__system_no__in=contract_nos))

    if plan_nos or group_nos:
        plan_filter = Q()
        if plan_nos:
            plan_filter &= Q(procurement_plan_item__procurement_plan__plan_no__in=plan_nos)
        if group_nos:
            plan_filter &= Q(procurement_plan_item__procurement_plan__group_system_no__in=group_nos)
        qs = qs.filter(plan_filter)

    if sign_date_from:
        qs = qs.filter(contract__sign_date__gte=sign_date_from)
    if sign_date_to:
        qs = qs.filter(contract__sign_date__lte=sign_date_to)
    if created_date_from:
        qs = qs.filter(contract__created_at__date__gte=created_date_from)
    if created_date_to:
        qs = qs.filter(contract__created_at__date__lte=created_date_to)

    items = list(qs)
    contract_ids = {item.contract_id for item in items}
    all_contracts = {
        c.id: c for c in ProcurementContract.objects.filter(id__in=contract_ids).select_related("supplier")
    }

    contract_items_map: dict[int, list] = {}
    for item in items:
        contract_items_map.setdefault(item.contract_id, []).append(item)

    from apps.procurement.models import ProcurementPlanItemDemandLink

    plan_item_ids = {item.procurement_plan_item_id for item in items if item.procurement_plan_item_id}
    usage_location_map: dict[int, str] = {}
    if plan_item_ids:
        links = (
            ProcurementPlanItemDemandLink.objects.filter(procurement_plan_item_id__in=plan_item_ids)
            .select_related("demand_plan_item__demand_plan__drawing")
            .order_by("procurement_plan_item_id", "id")
        )
        for link in links:
            pi_id = link.procurement_plan_item_id
            if pi_id not in usage_location_map:
                dp = link.demand_plan_item.demand_plan
                if dp.drawing:
                    usage_location_map[pi_id] = dp.drawing.drawing_no
                elif dp.usage_location:
                    usage_location_map[pi_id] = f"无图号({dp.usage_location})"
                else:
                    usage_location_map[pi_id] = ""

    table_rows = []
    totals = {"amount_excl_tax": Decimal("0"), "tax_amount": Decimal("0"), "amount_incl_tax": Decimal("0")}
    source_totals: dict[str, dict] = {}
    for src_val, src_label in ProcurementSource.choices:
        source_totals[src_val] = {
            "label": src_label,
            "count": 0,
            "amount_excl_tax": Decimal("0"),
            "tax_amount": Decimal("0"),
            "amount_incl_tax": Decimal("0"),
        }
    unsplit_contracts = []

    for contract_id, c_items in contract_items_map.items():
        contract = all_contracts[contract_id]
        is_fixed_total = contract.pricing_method == PricingMethod.FIXED_TOTAL
        if is_fixed_total:
            all_contract_items = list(
                ProcurementContractItem.objects.filter(contract=contract).values_list("id", flat=True)
            )
            matched_ids = {item.id for item in c_items}
            if set(all_contract_items) == matched_ids:
                split_rows = _split_fixed_total(contract, c_items)
                for sr in split_rows:
                    item = sr["item"]
                    plan = item.procurement_plan_item
                    ul = usage_location_map.get(plan.id, "") if plan else ""
                    table_rows.append(_build_row(item, contract, sr, plan, ul))
                    totals["amount_excl_tax"] += sr["amount_excl_tax"]
                    totals["tax_amount"] += sr["tax_amount"]
                    totals["amount_incl_tax"] += sr["amount_incl_tax"]
                    _add_source_total(source_totals, contract.procurement_source, sr)
            else:
                unsplit_contracts.append(
                    {
                        "contract": contract,
                        "matched_count": len(c_items),
                        "total_count": len(all_contract_items),
                    }
                )
        else:
            for item in c_items:
                calc = _calc_item_amounts(item)
                plan = item.procurement_plan_item
                ul = usage_location_map.get(plan.id, "") if plan else ""
                table_rows.append(_build_row(item, contract, calc, plan, ul))
                totals["amount_excl_tax"] += calc["amount_excl_tax"]
                totals["tax_amount"] += calc["tax_amount"]
                totals["amount_incl_tax"] += calc["amount_incl_tax"]
                _add_source_total(source_totals, contract.procurement_source, calc)

    return {
        "table_rows": table_rows,
        "totals": totals,
        "source_totals": source_totals,
        "unsplit_contracts": unsplit_contracts,
    }


def _build_row(
    item: ProcurementContractItem,
    contract: ProcurementContract,
    calc: dict,
    plan_item,
    usage_location: str = "",
) -> dict:
    plan_no = ""
    group_no = ""
    if plan_item and plan_item.procurement_plan:
        plan_no = plan_item.procurement_plan.plan_no
        group_no = plan_item.procurement_plan.group_system_no or ""
    entry_date = contract.created_at.date() if contract.created_at else None
    return {
        "contract_no": contract.contract_no or contract.system_no,
        "sign_date": contract.sign_date,
        "entry_date": entry_date,
        "procurement_source": contract.procurement_source,
        "procurement_source_label": contract.get_procurement_source_display(),
        "supplier_name": contract.supplier.supplier_name,
        "material_display": format_material_display(item.material),
        "discipline": item.get_discipline_display(),
        "unit": item.unit,
        "quantity": item.contracted_qty,
        "unit_price_incl_tax": calc["unit_price_incl_tax"],
        "unit_price_excl_tax": calc["unit_price_excl_tax"],
        "amount_excl_tax": calc["amount_excl_tax"],
        "tax_amount": calc["tax_amount"],
        "amount_incl_tax": calc["amount_incl_tax"],
        "plan_no": plan_no or "无采购计划",
        "group_no": group_no,
        "alloc_note": calc.get("alloc_note", ""),
        "usage_location": usage_location,
    }


def _add_source_total(source_totals: dict, source: str, calc: dict):
    if source in source_totals:
        source_totals[source]["count"] += 1
        source_totals[source]["amount_excl_tax"] += calc["amount_excl_tax"]
        source_totals[source]["tax_amount"] += calc["tax_amount"]
        source_totals[source]["amount_incl_tax"] += calc["amount_incl_tax"]
