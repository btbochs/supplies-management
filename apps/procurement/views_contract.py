"""T5b: 采购合同视图（列表、录入、详情）。"""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET

from apps.core.models import MaterialMaster, Supplier
from apps.core.services.tax_rate import get_active_tax_rates
from apps.core.utils.project import get_current_project
from apps.procurement.models import (
    ContractStatus,
    ContractType,
    PricingMethod,
    ProcurementContract,
    ProcurementPlanItem,
    ProcurementPlanStatus,
    ProcurementSource,
)
from apps.procurement.services.contract import (
    ContractError,
    create_contract,
    get_item_procurement_source,
    get_pending_purchase_qty,
    get_purchased_qty,
)


def _get_tax_rate_choices():
    return [(str(r.rate), f"{r.rate}%") for r in get_active_tax_rates()]


def _user_can_edit(user) -> bool:
    from apps.core.services.roles import INFO_ADMIN, PLANNER

    return user.groups.filter(name__in=[PLANNER, INFO_ADMIN]).exists() or user.is_superuser


def _user_can_view(user) -> bool:
    from apps.core.services.roles import INFO_ADMIN, KEEPER, PLANNER

    return user.groups.filter(name__in=[PLANNER, INFO_ADMIN, KEEPER]).exists() or user.is_superuser


def _is_keeper(user) -> bool:
    from apps.core.services.roles import KEEPER

    return user.groups.filter(name=KEEPER).exists()


@login_required
def contract_list(request: HttpRequest) -> HttpResponse:
    if not _user_can_view(request.user):
        return HttpResponseForbidden("无权访问采购合同")

    project = get_current_project(request)
    if not project:
        return render(
            request,
            "procurement/contract_list.html",
            {"contracts": [], "page_obj": None, "can_edit": _user_can_edit(request.user)},
        )

    base_qs = (
        ProcurementContract.objects.filter(project=project)
        .select_related("supplier", "created_by")
        .order_by("-system_no")
    )

    filter_system_nos = [v for v in request.GET.getlist("system_no") if v]
    filter_contract_nos = [v for v in request.GET.getlist("contract_no") if v]
    filter_suppliers = [v for v in request.GET.getlist("supplier") if v]
    filter_sources = [v for v in request.GET.getlist("procurement_source") if v]
    filter_statuses = [v for v in request.GET.getlist("status") if v]

    qs = base_qs
    if filter_system_nos:
        qs = qs.filter(system_no__in=filter_system_nos)
    if filter_contract_nos:
        qs = qs.filter(contract_no__in=filter_contract_nos)
    if filter_suppliers:
        qs = qs.filter(supplier_id__in=filter_suppliers)
    if filter_sources:
        qs = qs.filter(procurement_source__in=filter_sources)
    if filter_statuses:
        qs = qs.filter(status__in=filter_statuses)

    paginator = Paginator(qs, 50)
    page_obj = paginator.get_page(request.GET.get("page"))

    system_no_options = list(base_qs.values_list("system_no", flat=True).distinct().order_by("-system_no"))
    contract_no_options = list(
        base_qs.exclude(contract_no__isnull=True)
        .exclude(contract_no="")
        .values_list("contract_no", flat=True)
        .distinct()
        .order_by("contract_no")
    )
    supplier_options = list(
        Supplier.objects.filter(procurement_contracts__project=project).distinct().order_by("supplier_name")
    )

    context = {
        "contracts": page_obj,
        "page_obj": page_obj,
        "can_edit": _user_can_edit(request.user),
        "is_keeper": _is_keeper(request.user),
        "source_choices": ProcurementSource.choices,
        "status_choices": ContractStatus.choices,
        "options": {
            "system_nos": system_no_options,
            "contract_nos": contract_no_options,
            "suppliers": supplier_options,
        },
        "filters": {
            "system_nos": filter_system_nos,
            "contract_nos": filter_contract_nos,
            "suppliers": filter_suppliers,
            "sources": filter_sources,
            "statuses": filter_statuses,
        },
    }
    return render(request, "procurement/contract_list.html", context)


@login_required
def contract_new(request: HttpRequest) -> HttpResponse:
    if not _user_can_edit(request.user):
        return HttpResponseForbidden("无权录入采购合同")

    project = get_current_project(request)
    if not project:
        return HttpResponseForbidden("请先选择项目")

    if request.method == "POST":
        return _handle_contract_save(request, project)

    suppliers = Supplier.objects.filter(status="qualified").order_by("supplier_name")
    plan_items = _get_available_plan_items(project)

    context = {
        "suppliers": suppliers,
        "plan_items": plan_items,
        "source_choices": ProcurementSource.choices,
        "contract_type_choices": ContractType.choices,
        "pricing_method_choices": PricingMethod.choices,
        "tax_rate_choices": _get_tax_rate_choices(),
        "can_edit": True,
    }
    return render(request, "procurement/contract_new.html", context)


def _get_available_plan_items(project):
    """获取当前项目可被采购的计划明细（已上报/已完成，待采购数量 > 0）。"""
    valid_statuses = [ProcurementPlanStatus.REPORTED, ProcurementPlanStatus.COMPLETED]
    plan_items = (
        ProcurementPlanItem.objects.filter(
            procurement_plan__project=project,
            procurement_plan__status__in=valid_statuses,
        )
        .select_related(
            "procurement_plan",
            "material",
            "material__standard_reference",
        )
        .order_by("procurement_plan__plan_no", "line_no")
    )

    result = []
    for item in plan_items:
        pending = get_pending_purchase_qty(item)
        if pending <= 0:
            continue
        purchased = get_purchased_qty(item)
        existing_source = get_item_procurement_source(item)
        demand_plan_nos = list(
            item.demand_links.values_list("demand_plan_item__demand_plan__plan_no", flat=True).distinct()
        )
        result.append(
            {
                "item": item,
                "pending_qty": pending,
                "purchased_qty": purchased,
                "existing_source": existing_source,
                "demand_plan_nos": demand_plan_nos,
                "group_system_no": item.procurement_plan.group_system_no,
            }
        )
    return result


def _handle_contract_save(request: HttpRequest, project) -> HttpResponse:
    """处理合同保存 POST 请求。"""
    from django.db import IntegrityError, transaction

    confirmed = request.POST.get("confirmed") == "1"

    try:
        header = _parse_header(request)
        items_data = _parse_items(request)
    except ValueError as e:
        return _render_error(request, str(e))

    supplier = get_object_or_404(Supplier, pk=header["supplier_id"])

    contract_amount = None
    if header.get("contract_amount"):
        try:
            contract_amount = Decimal(header["contract_amount"])
        except (InvalidOperation, ValueError):
            return _render_error(request, "合同金额格式不正确")

    try:
        with transaction.atomic():
            contract = create_contract(
                project=project,
                user=request.user,
                contract_type=header["contract_type"],
                supplier=supplier,
                procurement_source=header["procurement_source"],
                contract_subject=header["contract_subject"],
                pricing_method=header["pricing_method"],
                items_data=items_data,
                contract_no=header.get("contract_no") or None,
                sign_date=header.get("sign_date") or None,
                entrust_info=header.get("entrust_info") or None,
                contract_amount=contract_amount,
                contact_person=header.get("contact_person") or None,
                contact_phone=header.get("contact_phone") or None,
                payment_method=header.get("payment_method", ""),
                group_system_purchase_no=header.get("group_system_purchase_no") or None,
                remark=header.get("remark", ""),
                confirmed=confirmed,
            )
        return redirect("procurement:contract_detail", pk=contract.pk)
    except ContractError as e:
        return _render_error(request, str(e), header=header, items_data=items_data)
    except IntegrityError as e:
        return _render_error(request, f"数据冲突：{e}", header=header, items_data=items_data)


def _parse_header(request: HttpRequest) -> dict:
    return {
        "procurement_source": request.POST.get("procurement_source", ""),
        "supplier_id": request.POST.get("supplier_id", ""),
        "contract_type": request.POST.get("contract_type", ContractType.NORMAL),
        "pricing_method": request.POST.get("pricing_method", PricingMethod.FIXED_UNIT),
        "contract_subject": request.POST.get("contract_subject", ""),
        "contract_no": request.POST.get("contract_no", ""),
        "sign_date": request.POST.get("sign_date", "") or None,
        "contract_amount": request.POST.get("contract_amount", "") or None,
        "contact_person": request.POST.get("contact_person", ""),
        "contact_phone": request.POST.get("contact_phone", ""),
        "payment_method": request.POST.get("payment_method", ""),
        "entrust_info": request.POST.get("entrust_info", ""),
        "group_system_purchase_no": request.POST.get("group_system_purchase_no", ""),
        "remark": request.POST.get("remark", ""),
    }


def _parse_items(request: HttpRequest) -> list[dict]:
    items_json = request.POST.get("items_json", "")
    if not items_json:
        raise ValueError("合同至少需要一条明细")

    raw_items = json.loads(items_json)
    if not raw_items:
        raise ValueError("合同至少需要一条明细")

    result = []
    for i, raw in enumerate(raw_items, start=1):
        from apps.core.services.tax_rate import get_default_tax_rate

        item_data = {"line_no": i, "tax_rate": Decimal(str(raw.get("tax_rate", get_default_tax_rate())))}

        qty_str = raw.get("contracted_qty", "")
        if not qty_str:
            raise ValueError(f"第 {i} 行数量不能为空")
        try:
            qty = Decimal(str(qty_str))
        except (InvalidOperation, ValueError) as err:
            raise ValueError(f"第 {i} 行数量格式不正确") from err
        if qty <= 0:
            raise ValueError(f"第 {i} 行合同数量必须大于 0")
        item_data["contracted_qty"] = qty

        price_incl_str = raw.get("unit_price_incl_tax", "")
        if price_incl_str:
            try:
                item_data["unit_price_incl_tax"] = Decimal(str(price_incl_str))
            except (InvalidOperation, ValueError) as err:
                raise ValueError(f"第 {i} 行含税单价格式不正确") from err

        plan_item_id = raw.get("procurement_plan_item_id")
        if plan_item_id:
            try:
                plan_item = ProcurementPlanItem.objects.get(pk=int(plan_item_id))
                item_data["procurement_plan_item"] = plan_item
            except ProcurementPlanItem.DoesNotExist as err:
                raise ValueError(f"第 {i} 行采购计划明细不存在") from err
        else:
            material_id = raw.get("material_id")
            if not material_id:
                raise ValueError(f"第 {i} 行请选择物资")
            try:
                material = MaterialMaster.objects.get(pk=int(material_id))
            except MaterialMaster.DoesNotExist as err:
                raise ValueError(f"第 {i} 行物资不存在") from err
            discipline = raw.get("discipline", "")
            if not discipline:
                raise ValueError(f"第 {i} 行请选择专业")
            item_data["material"] = material
            item_data["discipline"] = discipline
            item_data["unit"] = material.base_unit

        item_data["remark"] = raw.get("remark", "")
        result.append(item_data)

    return result


def _render_error(request: HttpRequest, error: str, header=None, items_data=None) -> HttpResponse:
    suppliers = Supplier.objects.filter(status="qualified").order_by("supplier_name")
    project = get_current_project(request)
    plan_items = _get_available_plan_items(project) if project else []

    context = {
        "suppliers": suppliers,
        "plan_items": plan_items,
        "source_choices": ProcurementSource.choices,
        "contract_type_choices": ContractType.choices,
        "pricing_method_choices": PricingMethod.choices,
        "tax_rate_choices": _get_tax_rate_choices(),
        "can_edit": True,
        "error": error,
        "header": header or {},
        "items_data": items_data or [],
    }
    return render(request, "procurement/contract_new.html", context)


@login_required
def contract_detail(request: HttpRequest, pk: int) -> HttpResponse:
    if not _user_can_view(request.user):
        return HttpResponseForbidden("无权查看采购合同")

    project = get_current_project(request)
    contract = get_object_or_404(
        ProcurementContract.objects.select_related("supplier", "created_by"),
        pk=pk,
        project=project,
    )

    items = contract.items.select_related(
        "material",
        "material__standard_reference",
        "procurement_plan_item",
        "procurement_plan_item__procurement_plan",
    ).order_by("line_no")

    from apps.core.money import round2

    items_with_calc = []
    total_excl = Decimal("0")
    total_tax = Decimal("0")
    total_incl = Decimal("0")
    for item in items:
        if item.unit_price_excl_tax is not None and item.contracted_qty:
            amt_excl = round2(item.contracted_qty * item.unit_price_excl_tax)
            tax_amt = round2(amt_excl * item.tax_rate / Decimal("100"))
            amt_incl = amt_excl + tax_amt
        else:
            amt_excl = Decimal("0")
            tax_amt = Decimal("0")
            amt_incl = Decimal("0")
        total_excl += amt_excl
        total_tax += tax_amt
        total_incl += amt_incl

        plan_no = ""
        group_system_no = ""
        if item.procurement_plan_item:
            plan_no = item.procurement_plan_item.procurement_plan.plan_no
            group_system_no = item.procurement_plan_item.procurement_plan.group_system_no

        items_with_calc.append(
            {
                "item": item,
                "amount_excl_tax": amt_excl,
                "tax_amount": tax_amt,
                "amount_incl_tax": amt_incl,
                "plan_no": plan_no,
                "group_system_no": group_system_no,
            }
        )

    diff = None
    if contract.contract_amount is not None:
        diff = contract.contract_amount - total_incl

    context = {
        "contract": contract,
        "items_with_calc": items_with_calc,
        "total_excl_tax": total_excl,
        "total_tax": total_tax,
        "total_incl_tax": total_incl,
        "amount_diff": diff,
        "can_edit": _user_can_edit(request.user),
        "is_keeper": _is_keeper(request.user),
    }
    return render(request, "procurement/contract_detail.html", context)


@login_required
@require_GET
def contract_supplier_api(request: HttpRequest) -> HttpResponse:
    supplier_id = request.GET.get("id")
    if not supplier_id:
        return JsonResponse({"error": "missing id"}, status=400)
    try:
        supplier = Supplier.objects.get(pk=int(supplier_id))
    except Supplier.DoesNotExist:
        return JsonResponse({"error": "not found"}, status=404)
    return JsonResponse(
        {
            "contact_person": supplier.contact_person,
            "contact_phone": supplier.contact_phone,
        }
    )


@login_required
@require_GET
def contract_plan_items_api(request: HttpRequest) -> HttpResponse:
    """返回可被采购的采购计划明细（JSON）。"""
    project = get_current_project(request)
    if not project:
        return JsonResponse({"items": []})

    plan_items = _get_available_plan_items(project)

    procurement_source = request.GET.get("procurement_source", "")

    result = []
    for entry in plan_items:
        item = entry["item"]
        disabled = False
        disabled_reason = ""
        if procurement_source and entry["existing_source"] and entry["existing_source"] != procurement_source:
            disabled = True
            source_label = dict(ProcurementSource.choices).get(entry["existing_source"], entry["existing_source"])
            disabled_reason = f"该明细已由「{source_label}」采购，来源不同，不能选择"

        std_text = ""
        if item.material.standard_reference:
            std_text = item.material.standard_reference.standard_no

        result.append(
            {
                "id": item.pk,
                "plan_no": item.procurement_plan.plan_no,
                "material_code": item.material.material_code,
                "material_name": item.material.name,
                "spec_model": item.material.spec_model,
                "material_texture": item.material.material_texture,
                "standard_no": std_text,
                "discipline": item.get_discipline_display(),
                "unit": item.unit,
                "qty_to_purchase": str(item.qty_to_purchase),
                "purchased_qty": str(entry["purchased_qty"]),
                "pending_qty": str(entry["pending_qty"]),
                "demand_plan_nos": entry["demand_plan_nos"],
                "disabled": disabled,
                "disabled_reason": disabled_reason,
                "existing_source": entry["existing_source"],
            }
        )
    return JsonResponse({"items": result})


@login_required
@require_GET
def contract_material_search_api(request: HttpRequest) -> HttpResponse:
    """物资搜索 API（用于无采购计划的物资行）。"""
    q = request.GET.get("q", "").strip()
    if not q:
        return JsonResponse({"results": []})

    from django.db.models import Q

    keywords = q.split()
    query = Q()
    for kw in keywords:
        query &= Q(name__icontains=kw) | Q(spec_model__icontains=kw) | Q(material_code__icontains=kw)

    materials = (
        MaterialMaster.objects.filter(query, is_active=True)
        .select_related("standard_reference")
        .order_by("material_code")[:50]
    )

    results = []
    for m in materials:
        std_text = f" {m.standard_reference.standard_no}" if m.standard_reference else ""
        results.append(
            {
                "id": m.pk,
                "material_code": m.material_code,
                "name": m.name,
                "spec_model": m.spec_model,
                "material_texture": m.material_texture,
                "standard_no": std_text,
                "unit": m.base_unit,
            }
        )
    return JsonResponse({"results": results})
