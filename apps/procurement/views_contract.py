"""T5b: 采购合同视图（列表、录入、编辑、详情、作废）。"""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from apps.core.models import MaterialMaster, Supplier
from apps.core.services.access import (
    can_create,
    can_edit,
    can_view,
    delegation_choices,
    has_role,
    is_department_manager,
    planner_choices,
    resolve_responsible_planner,
    user_roles,
    visible_queryset,
)
from apps.core.services.tax_rate import get_active_tax_rates, get_all_tax_rates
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
from apps.procurement.services.column_filters import (
    EMPTY_CONTRACT_NO_LABEL,
    EMPTY_GROUP_NO_LABEL,
    empty_aware_options,
    empty_aware_q,
    option_label,
)
from apps.procurement.services.contract import (
    ContractError,
    create_contract,
    get_item_procurement_source,
    get_pending_purchase_qty,
    get_purchased_qty,
    is_contract_referenced_by_receipt,
    update_contract,
    void_contract,
)


def _get_tax_rate_choices():
    return [(str(r.rate), f"{r.rate}%") for r in get_active_tax_rates()]


def _can_view_module(user) -> bool:
    """页面入口：四类业务角色和超级用户可以进入；具体可见范围由 visible_queryset 过滤。"""
    from apps.core.services.roles import ROLE_NAMES

    if user.is_superuser:
        return True
    return bool(user_roles(user) & set(ROLE_NAMES))


def _contract_write_gate(user):
    """合同写操作仅计划员、信息管理员、超级用户；在查找单据前按角色拒绝。"""
    from apps.core.services.roles import INFO_ADMIN, PLANNER

    if user.is_superuser or has_role(user, PLANNER) or has_role(user, INFO_ADMIN):
        return None
    return HttpResponseForbidden("无权操作采购合同")


def _is_keeper(user) -> bool:
    from apps.core.services.roles import KEEPER

    return has_role(user, KEEPER)


def _is_manager(user) -> bool:
    return is_department_manager(user)


def _sees_all_projects(user) -> bool:
    return user.is_superuser or is_department_manager(user)


def _responsible_choices(user) -> dict:
    """新建合同页"责任计划员"下拉数据（与需求计划一致）。"""
    from apps.core.services.roles import INFO_ADMIN, PLANNER

    if user.is_superuser:
        return {"required": True, "planners": planner_choices(), "delegations": []}
    roles = user_roles(user)
    if PLANNER in roles:
        return {"required": False, "planners": [], "delegations": delegation_choices(user)}
    if INFO_ADMIN in roles:
        return {"required": True, "planners": planner_choices(), "delegations": []}
    return {"required": False, "planners": [], "delegations": []}


@login_required
def contract_list(request: HttpRequest) -> HttpResponse:
    if not _can_view_module(request.user):
        return HttpResponseForbidden("无权访问采购合同")

    is_manager = _is_manager(request.user)
    project = get_current_project(request)
    if not project and not is_manager:
        return render(
            request,
            "procurement/contract_list.html",
            {
                "contracts": [],
                "page_obj": None,
                "can_create": False,
                "is_manager": is_manager,
                "options": {"responsibles": []},
                "filters": {"responsibles": []},
            },
        )

    base_qs = visible_queryset(request.user, ProcurementContract).select_related(
        "supplier", "created_by", "responsible_planner"
    )
    base_qs = base_qs.select_related("project") if _sees_all_projects(request.user) else base_qs.filter(project=project)
    base_qs = base_qs.prefetch_related(
        "items__material",
        "items__material__variety",
        "items__material__material_texture",
        "items__material__standard_reference",
    ).order_by("-system_no")

    filter_system_nos = [v for v in request.GET.getlist("system_no") if v]
    filter_contract_nos = [v for v in request.GET.getlist("contract_no") if v]
    filter_suppliers = [v for v in request.GET.getlist("supplier") if v]
    filter_sources = [v for v in request.GET.getlist("procurement_source") if v]
    filter_contract_types = [v for v in request.GET.getlist("contract_type") if v]
    filter_pricing_methods = [v for v in request.GET.getlist("pricing_method") if v]
    filter_statuses = [v for v in request.GET.getlist("status") if v]
    filter_group_nos = [v for v in request.GET.getlist("group_system_purchase_no") if v]
    filter_materials = [v for v in request.GET.getlist("material") if v]
    filter_responsibles = [v for v in request.GET.getlist("responsible") if v]
    filter_sign_date_from = request.GET.get("sign_date_from") or ""
    filter_sign_date_to = request.GET.get("sign_date_to") or ""
    filter_created_date_from = request.GET.get("created_date_from") or ""
    filter_created_date_to = request.GET.get("created_date_to") or ""

    qs = base_qs
    if filter_system_nos:
        qs = qs.filter(system_no__in=filter_system_nos)
    if filter_contract_nos:
        qs = qs.filter(empty_aware_q("contract_no", filter_contract_nos))
    if filter_suppliers:
        qs = qs.filter(supplier_id__in=filter_suppliers)
    if filter_sources:
        qs = qs.filter(procurement_source__in=filter_sources)
    if filter_contract_types:
        qs = qs.filter(contract_type__in=filter_contract_types)
    if filter_pricing_methods:
        qs = qs.filter(pricing_method__in=filter_pricing_methods)
    if filter_statuses:
        qs = qs.filter(status__in=filter_statuses)
    if filter_group_nos:
        qs = qs.filter(empty_aware_q("group_system_purchase_no", filter_group_nos))
    if filter_materials:
        qs = qs.filter(items__material_id__in=filter_materials).distinct()
    if filter_responsibles:
        qs = qs.filter(responsible_planner_id__in=filter_responsibles)
    if filter_sign_date_from:
        qs = qs.filter(sign_date__gte=filter_sign_date_from)
    if filter_sign_date_to:
        qs = qs.filter(sign_date__lte=filter_sign_date_to)
    if filter_created_date_from:
        qs = qs.filter(created_at__date__gte=filter_created_date_from)
    if filter_created_date_to:
        qs = qs.filter(created_at__date__lte=filter_created_date_to)

    paginator = Paginator(qs, 50)
    page_obj = paginator.get_page(request.GET.get("page"))

    system_no_options = list(base_qs.values_list("system_no", flat=True).distinct().order_by("-system_no"))
    contract_no_options = empty_aware_options(base_qs, "contract_no", EMPTY_CONTRACT_NO_LABEL)
    supplier_options = list(
        Supplier.objects.filter(procurement_contracts__project=project).distinct().order_by("supplier_name")
    )
    group_no_options = empty_aware_options(base_qs, "group_system_purchase_no", EMPTY_GROUP_NO_LABEL)
    from django.contrib.auth.models import User

    responsible_options = list(
        User.objects.filter(pk__in=base_qs.values_list("responsible_planner_id", flat=True).distinct()).order_by(
            "username"
        )
    )
    mat_ids = base_qs.values_list("items__material_id", flat=True).distinct()
    material_options = list(
        MaterialMaster.objects.filter(pk__in=mat_ids)
        .select_related("standard_reference", "variety", "material_texture")
        .order_by("material_code")
    )

    context = {
        "contracts": page_obj,
        "page_obj": page_obj,
        "can_create": can_create(request.user, ProcurementContract),
        "is_keeper": _is_keeper(request.user),
        "is_manager": is_manager,
        "source_choices": ProcurementSource.choices,
        "contract_type_choices": ContractType.choices,
        "pricing_method_choices": PricingMethod.choices,
        "status_choices": ContractStatus.choices,
        "options": {
            "system_nos": system_no_options,
            "contract_nos": contract_no_options,
            "suppliers": supplier_options,
            "sources": [{"value": val, "label": label} for val, label in ProcurementSource.choices],
            "contract_types": [{"value": val, "label": label} for val, label in ContractType.choices],
            "pricing_methods": [{"value": val, "label": label} for val, label in PricingMethod.choices],
            "statuses": [{"value": val, "label": label} for val, label in ContractStatus.choices],
            "group_nos": group_no_options,
            "materials": material_options,
            "responsibles": responsible_options,
        },
        "filters": {
            "system_nos": filter_system_nos,
            "contract_nos": filter_contract_nos,
            "suppliers": filter_suppliers,
            "sources": filter_sources,
            "contract_types": filter_contract_types,
            "pricing_methods": filter_pricing_methods,
            "statuses": filter_statuses,
            "group_nos": filter_group_nos,
            "materials": filter_materials,
            "responsibles": filter_responsibles,
            "sign_date_from": filter_sign_date_from,
            "sign_date_to": filter_sign_date_to,
            "created_date_from": filter_created_date_from,
            "created_date_to": filter_created_date_to,
        },
        "active_contract_nos": [option_label(v, EMPTY_CONTRACT_NO_LABEL) for v in filter_contract_nos],
        "active_group_nos": [option_label(v, EMPTY_GROUP_NO_LABEL) for v in filter_group_nos],
    }
    return render(request, "procurement/contract_list.html", context)


@login_required
def contract_new(request: HttpRequest) -> HttpResponse:
    if not can_create(request.user, ProcurementContract):
        return HttpResponseForbidden("无权录入采购合同")

    project = get_current_project(request)
    if not project:
        return HttpResponseForbidden("请先选择项目")

    if request.method == "POST":
        return _handle_contract_save(request, project)

    from django.core.exceptions import ValidationError as DjangoValidationError

    raw = request.GET.get("responsible_id") or None
    try:
        responsible = resolve_responsible_planner(request.user, raw)
        resolve_error = ""
    except DjangoValidationError as e:
        responsible = None
        resolve_error = e.messages[0] if hasattr(e, "messages") else str(e)

    suppliers = Supplier.objects.filter(status="qualified").order_by("supplier_name")
    plan_items = _get_available_plan_items(project, responsible_planner=responsible) if responsible else []

    context = {
        "suppliers": suppliers,
        "plan_items": plan_items,
        "source_choices": ProcurementSource.choices,
        "contract_type_choices": ContractType.choices,
        "pricing_method_choices": PricingMethod.choices,
        "tax_rate_choices": _get_tax_rate_choices(),
        "can_edit": True,
        "responsible_choices": _responsible_choices(request.user),
        "current_responsible": responsible,
        "error": resolve_error,
    }
    return render(request, "procurement/contract_new.html", context)


def _get_available_plan_items(project, exclude_contract=None, responsible_planner=None):
    """获取当前项目可被采购的计划明细（已上报/已完成，待采购数量 > 0）。

    exclude_contract: 编辑时传入当前合同，排除本合同已采购数量。
    responsible_planner: T5e 调整 A，只列同一责任计划员的采购计划明细。
    """
    valid_statuses = [ProcurementPlanStatus.REPORTED, ProcurementPlanStatus.COMPLETED]
    plan_items = ProcurementPlanItem.objects.filter(
        procurement_plan__project=project,
        procurement_plan__status__in=valid_statuses,
    )
    if responsible_planner is not None:
        plan_items = plan_items.filter(procurement_plan__responsible_planner=responsible_planner)
    plan_items = plan_items.select_related(
        "procurement_plan",
        "material",
        "material__variety",
        "material__material_texture",
        "material__standard_reference",
    ).order_by("procurement_plan__plan_no", "line_no")

    result = []
    for item in plan_items:
        pending = get_pending_purchase_qty(item, exclude_contract=exclude_contract)
        if pending <= 0:
            continue
        purchased = get_purchased_qty(item, exclude_contract=exclude_contract)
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
    from django.core.exceptions import ValidationError as DjangoValidationError
    from django.db import IntegrityError, transaction

    confirmed = request.POST.get("confirmed") == "1"

    try:
        responsible = resolve_responsible_planner(request.user, request.POST.get("responsible_planner_id"))
    except DjangoValidationError as e:
        return _render_error(request, e.messages[0] if hasattr(e, "messages") else str(e))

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
                responsible_planner=responsible,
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

        item_id = raw.get("item_id")
        if item_id:
            import contextlib

            with contextlib.suppress(ValueError, TypeError):
                item_data["item_id"] = int(item_id)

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
            item_data["unit"] = material.variety.base_unit

        item_data["remark"] = raw.get("remark", "")
        result.append(item_data)

    return result


def _render_error(request: HttpRequest, error: str, header=None, items_data=None) -> HttpResponse:
    from django.core.exceptions import ValidationError as DjangoValidationError

    suppliers = Supplier.objects.filter(status="qualified").order_by("supplier_name")
    project = get_current_project(request)
    try:
        responsible = resolve_responsible_planner(request.user, request.POST.get("responsible_planner_id"))
    except DjangoValidationError:
        responsible = None
    plan_items = _get_available_plan_items(project, responsible_planner=responsible) if project and responsible else []

    context = {
        "suppliers": suppliers,
        "plan_items": plan_items,
        "source_choices": ProcurementSource.choices,
        "contract_type_choices": ContractType.choices,
        "pricing_method_choices": PricingMethod.choices,
        "tax_rate_choices": _get_tax_rate_choices(),
        "can_edit": True,
        "responsible_choices": _responsible_choices(request.user),
        "current_responsible": responsible,
        "error": error,
        "header": header or {},
        "items_data": items_data or [],
    }
    return render(request, "procurement/contract_new.html", context)


@login_required
def contract_detail(request: HttpRequest, pk: int) -> HttpResponse:
    if not _can_view_module(request.user):
        return HttpResponseForbidden("无权查看采购合同")

    is_manager = _is_manager(request.user)
    project = get_current_project(request)
    if _sees_all_projects(request.user):
        contract = get_object_or_404(
            ProcurementContract.objects.select_related("supplier", "created_by", "responsible_planner"),
            pk=pk,
        )
    else:
        contract = get_object_or_404(
            ProcurementContract.objects.select_related("supplier", "created_by", "responsible_planner"),
            pk=pk,
            project=project,
        )

    if not can_view(request.user, contract):
        from django.http import Http404

        raise Http404("无权查看该采购合同")

    items = contract.items.select_related(
        "material",
        "material__variety",
        "material__material_texture",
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
        "can_edit": can_edit(request.user, contract),
        "is_keeper": _is_keeper(request.user),
        "is_manager": is_manager,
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
    from django.core.exceptions import ValidationError as DjangoValidationError

    project = get_current_project(request)
    if not project:
        return JsonResponse({"items": []})

    try:
        responsible = resolve_responsible_planner(request.user, request.GET.get("responsible_id"))
    except DjangoValidationError:
        return JsonResponse({"items": []})

    plan_items = _get_available_plan_items(project, responsible_planner=responsible)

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
                "material_name": item.material.variety.name,
                "spec_model": item.material.variety.spec_model,
                "material_texture": item.material.material_texture.texture_name
                if item.material.material_texture
                else "",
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
    """物资搜索 API（用于无采购计划的物资行）。

    与需求计划的搜索接口共用 apps.core.services.material_search.search_materials：
    匹配编码、名称、别名、规格、材质、压力等级、标准号，最多 50 条。
    """
    from apps.core.services.material_search import material_search_result_dict, search_materials

    matches = search_materials(request.GET.get("q", ""))
    return JsonResponse({"results": [material_search_result_dict(match) for match in matches]})


@login_required
def contract_edit(request: HttpRequest, pk: int) -> HttpResponse:
    denied = _contract_write_gate(request.user)
    if denied is not None:
        return denied

    project = get_current_project(request)
    contract = get_object_or_404(
        ProcurementContract.objects.select_related("supplier", "created_by", "responsible_planner"),
        pk=pk,
        project=project,
    )

    if not can_edit(request.user, contract):
        return HttpResponseForbidden("无权修改该采购合同（只能修改自己负责或自己录入的）")

    if contract.is_voided:
        return redirect("procurement:contract_detail", pk=contract.pk)

    referenced = is_contract_referenced_by_receipt(contract)

    if request.method == "POST":
        return _handle_contract_edit_save(request, contract, referenced)

    suppliers = Supplier.objects.filter(status="qualified").order_by("supplier_name")
    plan_items = (
        _get_available_plan_items(project, exclude_contract=contract, responsible_planner=contract.responsible_planner)
        if project
        else []
    )

    items = contract.items.select_related(
        "material",
        "material__variety",
        "material__material_texture",
        "material__standard_reference",
        "procurement_plan_item",
        "procurement_plan_item__procurement_plan",
    ).order_by("line_no")

    from apps.core.utils import format_material_display

    existing_items = []
    for item in items:
        plan_item_id = item.procurement_plan_item_id
        group_system_no = ""
        plan_no = ""
        if item.procurement_plan_item and item.procurement_plan_item.procurement_plan:
            group_system_no = item.procurement_plan_item.procurement_plan.group_system_no
            plan_no = item.procurement_plan_item.procurement_plan.plan_no

        material_text = format_material_display(item.material)

        existing_items.append(
            {
                "item_id": item.pk,
                "procurement_plan_item_id": plan_item_id,
                "material_id": item.material_id,
                "material_text": material_text,
                "discipline": item.discipline,
                "unit": item.unit,
                "contracted_qty": str(item.contracted_qty),
                "unit_price_incl_tax": str(item.unit_price_incl_tax) if item.unit_price_incl_tax else "",
                "tax_rate": str(item.tax_rate),
                "remark": item.remark,
                "group_system_no": group_system_no,
                "plan_no": plan_no,
            }
        )

    all_rates = get_all_tax_rates()
    used_rates = set()
    for item in items:
        used_rates.add(str(item.tax_rate))

    tax_rate_choices = _get_tax_rate_choices()
    for rate in all_rates:
        rate_str = str(rate.rate)
        if rate_str not in {v for v, _ in tax_rate_choices} and rate_str in used_rates:
            tax_rate_choices.append((rate_str, f"{rate_str}%"))

    header = {
        "procurement_source": contract.procurement_source,
        "supplier_id": str(contract.supplier_id),
        "contract_type": contract.contract_type,
        "pricing_method": contract.pricing_method,
        "contract_subject": contract.contract_subject,
        "contract_amount": str(contract.contract_amount) if contract.contract_amount else "",
        "contract_no": contract.contract_no or "",
        "sign_date": str(contract.sign_date) if contract.sign_date else "",
        "contact_person": contract.contact_person or "",
        "contact_phone": contract.contact_phone or "",
        "payment_method": contract.payment_method or "",
        "entrust_info": contract.entrust_info or "",
        "group_system_purchase_no": contract.group_system_purchase_no or "",
        "remark": contract.remark or "",
    }

    context = {
        "contract": contract,
        "suppliers": suppliers,
        "plan_items": plan_items,
        "source_choices": ProcurementSource.choices,
        "contract_type_choices": ContractType.choices,
        "pricing_method_choices": PricingMethod.choices,
        "tax_rate_choices": tax_rate_choices,
        "can_edit": True,
        "is_edit": True,
        "referenced": referenced,
        "header": header,
        "existing_items": json.dumps(existing_items),
        "updated_at": str(contract.updated_at),
    }
    return render(request, "procurement/contract_edit.html", context)


def _handle_contract_edit_save(request: HttpRequest, contract, referenced: bool) -> HttpResponse:
    from django.db import IntegrityError, transaction

    confirmed = request.POST.get("confirmed") == "1"
    expected_updated_at = request.POST.get("expected_updated_at") or None
    if expected_updated_at:
        from datetime import datetime

        try:
            expected_updated_at = datetime.fromisoformat(expected_updated_at)
        except (ValueError, TypeError):
            expected_updated_at = None

    try:
        header = _parse_header(request)
        items_data = _parse_items(request)
    except ValueError as e:
        return _render_edit_error(request, contract, str(e))

    supplier = get_object_or_404(Supplier, pk=header["supplier_id"])

    contract_amount = None
    if header.get("contract_amount"):
        try:
            contract_amount = Decimal(header["contract_amount"])
        except (InvalidOperation, ValueError):
            return _render_edit_error(request, contract, "合同金额格式不正确")

    try:
        with transaction.atomic():
            update_contract(
                contract=contract,
                items_data=items_data,
                contract_type=header["contract_type"],
                supplier=supplier,
                procurement_source=header["procurement_source"],
                contract_subject=header["contract_subject"],
                pricing_method=header["pricing_method"],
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
                expected_updated_at=expected_updated_at,
                user=request.user,
            )
        return redirect("procurement:contract_detail", pk=contract.pk)
    except ContractError as e:
        return _render_edit_error(request, contract, str(e), header=header, items_data=items_data)
    except IntegrityError as e:
        return _render_edit_error(request, contract, f"数据冲突：{e}", header=header, items_data=items_data)


def _render_edit_error(request, contract, error, header=None, items_data=None):
    suppliers = Supplier.objects.filter(status="qualified").order_by("supplier_name")
    project = get_current_project(request)
    plan_items = (
        _get_available_plan_items(project, exclude_contract=contract, responsible_planner=contract.responsible_planner)
        if project
        else []
    )

    from apps.core.services.tax_rate import get_all_tax_rates

    all_rates = get_all_tax_rates()
    tax_rate_choices = _get_tax_rate_choices()
    existing_rates = {v for v, _ in tax_rate_choices}
    for rate in all_rates:
        rate_str = str(rate.rate)
        if rate_str not in existing_rates:
            tax_rate_choices.append((rate_str, f"{rate_str}%"))

    existing_items = []
    items = contract.items.select_related(
        "material",
        "material__variety",
        "material__material_texture",
        "material__standard_reference",
        "procurement_plan_item",
        "procurement_plan_item__procurement_plan",
    ).order_by("line_no")
    from apps.core.utils import format_material_display

    for item in items:
        group_system_no = ""
        plan_no = ""
        if item.procurement_plan_item and item.procurement_plan_item.procurement_plan:
            group_system_no = item.procurement_plan_item.procurement_plan.group_system_no
            plan_no = item.procurement_plan_item.procurement_plan.plan_no
        existing_items.append(
            {
                "item_id": item.pk,
                "procurement_plan_item_id": item.procurement_plan_item_id,
                "material_id": item.material_id,
                "material_text": format_material_display(item.material),
                "discipline": item.discipline,
                "unit": item.unit,
                "contracted_qty": str(item.contracted_qty),
                "unit_price_incl_tax": str(item.unit_price_incl_tax) if item.unit_price_incl_tax else "",
                "tax_rate": str(item.tax_rate),
                "remark": item.remark,
                "group_system_no": group_system_no,
                "plan_no": plan_no,
            }
        )

    context = {
        "contract": contract,
        "suppliers": suppliers,
        "plan_items": plan_items,
        "source_choices": ProcurementSource.choices,
        "contract_type_choices": ContractType.choices,
        "pricing_method_choices": PricingMethod.choices,
        "tax_rate_choices": tax_rate_choices,
        "can_edit": True,
        "is_edit": True,
        "referenced": is_contract_referenced_by_receipt(contract),
        "error": error,
        "header": header or {},
        "existing_items": json.dumps(existing_items),
        "updated_at": str(contract.updated_at),
    }
    return render(request, "procurement/contract_edit.html", context)


@login_required
@require_POST
def contract_void(request: HttpRequest, pk: int) -> HttpResponse:
    denied = _contract_write_gate(request.user)
    if denied is not None:
        return denied

    project = get_current_project(request)
    if _sees_all_projects(request.user):
        contract = get_object_or_404(ProcurementContract, pk=pk)
    else:
        contract = get_object_or_404(
            ProcurementContract.objects.select_related("supplier"),
            pk=pk,
            project=project,
        )

    if not can_edit(request.user, contract):
        return HttpResponseForbidden("无权作废该采购合同（只能作废自己负责或自己录入的）")

    reason = request.POST.get("void_reason", "").strip()
    try:
        void_contract(contract, reason, request.user)
    except ContractError as e:
        return JsonResponse({"error": str(e)}, status=400)

    return JsonResponse({"ok": True, "redirect": f"/procurement/contract/{contract.pk}/"})


@login_required
@require_GET
def contract_filter_options_api(request: HttpRequest) -> HttpResponse:
    is_manager = _is_manager(request.user)
    project = get_current_project(request)
    if not project and not is_manager:
        return JsonResponse({"options": []})

    column = request.GET.get("column", "")
    if _sees_all_projects(request.user):
        base_qs = visible_queryset(request.user, ProcurementContract).select_related("supplier")
    else:
        base_qs = visible_queryset(request.user, ProcurementContract).filter(project=project).select_related("supplier")

    filter_system_nos = [v for v in request.GET.getlist("system_no") if v]
    filter_contract_nos = [v for v in request.GET.getlist("contract_no") if v]
    filter_suppliers = [v for v in request.GET.getlist("supplier") if v]
    filter_sources = [v for v in request.GET.getlist("procurement_source") if v]
    filter_contract_types = [v for v in request.GET.getlist("contract_type") if v]
    filter_pricing_methods = [v for v in request.GET.getlist("pricing_method") if v]
    filter_statuses = [v for v in request.GET.getlist("status") if v]
    filter_materials = [v for v in request.GET.getlist("material") if v]
    filter_responsibles = [v for v in request.GET.getlist("responsible") if v]
    filter_group_nos = [v for v in request.GET.getlist("group_system_purchase_no") if v]
    sign_date_from = request.GET.get("sign_date_from") or None
    sign_date_to = request.GET.get("sign_date_to") or None
    created_date_from = request.GET.get("created_date_from") or None
    created_date_to = request.GET.get("created_date_to") or None

    qs = base_qs
    if filter_system_nos and column != "system_no":
        qs = qs.filter(system_no__in=filter_system_nos)
    if filter_contract_nos and column != "contract_no":
        qs = qs.filter(empty_aware_q("contract_no", filter_contract_nos))
    if filter_suppliers and column != "supplier":
        qs = qs.filter(supplier_id__in=filter_suppliers)
    if filter_sources and column != "procurement_source":
        qs = qs.filter(procurement_source__in=filter_sources)
    if filter_contract_types and column != "contract_type":
        qs = qs.filter(contract_type__in=filter_contract_types)
    if filter_pricing_methods and column != "pricing_method":
        qs = qs.filter(pricing_method__in=filter_pricing_methods)
    if filter_statuses and column != "status":
        qs = qs.filter(status__in=filter_statuses)
    if filter_group_nos and column != "group_system_purchase_no":
        qs = qs.filter(empty_aware_q("group_system_purchase_no", filter_group_nos))
    if filter_materials and column != "material":
        qs = qs.filter(items__material_id__in=filter_materials).distinct()
    if filter_responsibles and column != "responsible":
        qs = qs.filter(responsible_planner_id__in=filter_responsibles)
    if sign_date_from and column != "sign_date":
        qs = qs.filter(sign_date__gte=sign_date_from)
    if sign_date_to and column != "sign_date":
        qs = qs.filter(sign_date__lte=sign_date_to)
    if created_date_from and column != "created_date":
        qs = qs.filter(created_at__date__gte=created_date_from)
    if created_date_to and column != "created_date":
        qs = qs.filter(created_at__date__lte=created_date_to)

    values = []
    if column == "system_no":
        values = [
            {"value": v, "label": v} for v in qs.values_list("system_no", flat=True).distinct().order_by("-system_no")
        ]
    elif column == "contract_no":
        values = empty_aware_options(qs, "contract_no", EMPTY_CONTRACT_NO_LABEL)
    elif column == "supplier":
        ids = qs.values_list("supplier_id", flat=True).distinct()
        values = [
            {"value": str(s.pk), "label": s.supplier_name}
            for s in Supplier.objects.filter(pk__in=ids).order_by("supplier_name")
        ]
    elif column == "procurement_source":
        values = [{"value": val, "label": label} for val, label in ProcurementSource.choices]
    elif column == "contract_type":
        values = [{"value": val, "label": label} for val, label in ContractType.choices]
    elif column == "pricing_method":
        values = [{"value": val, "label": label} for val, label in PricingMethod.choices]
    elif column == "status":
        values = [{"value": val, "label": label} for val, label in ContractStatus.choices]
    elif column == "group_system_purchase_no":
        values = empty_aware_options(qs, "group_system_purchase_no", EMPTY_GROUP_NO_LABEL)
    elif column == "material":
        from apps.core.utils import format_material_display

        mat_ids = qs.values_list("items__material_id", flat=True).distinct()
        materials = (
            MaterialMaster.objects.filter(pk__in=mat_ids)
            .select_related("standard_reference", "variety", "material_texture")
            .order_by("material_code")
        )
        values = [{"value": str(m.pk), "label": format_material_display(m)} for m in materials]
    elif column == "responsible":
        from django.contrib.auth.models import User

        user_ids = qs.values_list("responsible_planner_id", flat=True).distinct()
        values = [
            {"value": str(u.pk), "label": u.username} for u in User.objects.filter(pk__in=user_ids).order_by("username")
        ]

    return JsonResponse({"values": values})
