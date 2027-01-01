"""T5b: 采购汇总查询视图。"""

from __future__ import annotations

from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import render

from apps.core.utils.project import get_current_project
from apps.procurement.models import (
    ContractStatus,
    ProcurementContractItem,
    ProcurementSource,
    TeamDiscipline,
)
from apps.procurement.services.column_filters import option_label
from apps.procurement.services.summary import (
    NO_GROUP_FILTER_LABEL,
    NO_PLAN_FILTER_LABEL,
    build_summary,
    group_no_filter_q,
    group_no_options,
    plan_no_filter_q,
    plan_no_options,
    responsible_options,
)


def _can_view_module(user) -> bool:
    from apps.core.services.access import user_roles
    from apps.core.services.roles import ROLE_NAMES

    if user.is_superuser:
        return True
    return bool(user_roles(user) & set(ROLE_NAMES))


def _is_keeper(user) -> bool:
    from apps.core.services.access import has_role
    from apps.core.services.roles import KEEPER

    return has_role(user, KEEPER)


def _parse_date(s: str | None):
    if not s:
        return None
    from datetime import date

    try:
        parts = s.split("-")
        return date(int(parts[0]), int(parts[1]), int(parts[2]))
    except (ValueError, IndexError):
        return None


def _parse_filters(request: HttpRequest) -> dict:
    return {
        "procurement_sources": [v for v in request.GET.getlist("procurement_source") if v],
        "sign_date_from": _parse_date(request.GET.get("sign_date_from")),
        "sign_date_to": _parse_date(request.GET.get("sign_date_to")),
        "created_date_from": _parse_date(request.GET.get("created_date_from")),
        "created_date_to": _parse_date(request.GET.get("created_date_to")),
        "suppliers": [v for v in request.GET.getlist("supplier") if v],
        "material_keyword": request.GET.get("material_keyword", "").strip() or None,
        "materials": [v for v in request.GET.getlist("material") if v],
        "disciplines": [v for v in request.GET.getlist("discipline") if v],
        "plan_nos": [v for v in request.GET.getlist("plan_no") if v],
        "group_nos": [v for v in request.GET.getlist("group_system_no") if v],
        "contract_nos": [v for v in request.GET.getlist("contract_no") if v],
        "responsibles": [v for v in request.GET.getlist("responsible") if v],
    }


def _compute_initial_options(project, user=None):
    if not project:
        return {
            "contract_nos": [],
            "suppliers": [],
            "materials": [],
            "plan_nos": [],
            "group_nos": [],
            "responsibles": [],
        }
    from apps.core.models import Supplier

    base_qs = ProcurementContractItem.objects.filter(
        contract__status=ContractStatus.ACTIVE,
        contract__project=project,
    )
    if user is not None:
        from apps.core.services.access import visible_queryset
        from apps.procurement.models import ProcurementContract

        visible_ids = list(visible_queryset(user, ProcurementContract).values_list("pk", flat=True))
        base_qs = base_qs.filter(contract_id__in=visible_ids)
    base_qs = base_qs.select_related(
        "contract",
        "contract__supplier",
        "material",
        "material__variety",
        "material__material_texture",
        "material__standard_reference",
    )

    all_contract_nos = sorted(
        {c for c in base_qs.values_list("contract__contract_no", flat=True).distinct() if c}
        | {s for s in base_qs.values_list("contract__system_no", flat=True).distinct() if s}
    )

    supplier_ids = base_qs.values_list("contract__supplier_id", flat=True).distinct()
    suppliers = list(Supplier.objects.filter(pk__in=supplier_ids).order_by("supplier_name"))

    mat_ids = base_qs.values_list("material_id", flat=True).distinct()
    from apps.core.models import MaterialMaster

    materials = list(
        MaterialMaster.objects.filter(pk__in=mat_ids)
        .select_related("standard_reference", "variety", "material_texture")
        .order_by("material_code")
    )

    return {
        "contract_nos": all_contract_nos,
        "suppliers": suppliers,
        "materials": materials,
        "plan_nos": plan_no_options(base_qs),
        "group_nos": group_no_options(base_qs),
        "responsibles": responsible_options(base_qs),
    }


@login_required
def procurement_summary_view(request: HttpRequest) -> HttpResponse:
    if not _can_view_module(request.user):
        return HttpResponseForbidden("无权访问采购汇总")

    project = get_current_project(request)
    filters = _parse_filters(request)

    rows = []
    totals = {"amount_excl_tax": Decimal("0"), "tax_amount": Decimal("0"), "amount_incl_tax": Decimal("0")}
    source_totals = {}
    for src_val, src_label in ProcurementSource.choices:
        source_totals[src_val] = {
            "label": src_label,
            "count": 0,
            "amount_excl_tax": Decimal("0"),
            "tax_amount": Decimal("0"),
            "amount_incl_tax": Decimal("0"),
        }
    unsplit_contracts = []

    if project:
        result = build_summary(
            project=project,
            procurement_sources=filters["procurement_sources"] or None,
            sign_date_from=filters["sign_date_from"],
            sign_date_to=filters["sign_date_to"],
            created_date_from=filters["created_date_from"],
            created_date_to=filters["created_date_to"],
            suppliers=filters["suppliers"] or None,
            material_keyword=filters["material_keyword"],
            materials=filters["materials"] or None,
            disciplines=filters["disciplines"] or None,
            plan_nos=filters["plan_nos"] or None,
            group_nos=filters["group_nos"] or None,
            contract_nos=filters["contract_nos"] or None,
            responsibles=filters["responsibles"] or None,
            user=request.user,
        )
        rows = result["table_rows"]
        totals = result["totals"]
        source_totals = result["source_totals"]
        unsplit_contracts = result["unsplit_contracts"]

    options = _compute_initial_options(project, user=request.user)

    active_filters = {
        "contract_nos": filters["contract_nos"],
        "sources": filters["procurement_sources"],
        "suppliers": filters["suppliers"],
        "materials": filters["materials"],
        "disciplines": filters["disciplines"],
        "plan_nos": [option_label(v, NO_PLAN_FILTER_LABEL) for v in filters["plan_nos"]],
        "group_nos": [option_label(v, NO_GROUP_FILTER_LABEL) for v in filters["group_nos"]],
        "responsibles": filters["responsibles"],
        "sign_date_from": str(filters["sign_date_from"]) if filters["sign_date_from"] else "",
        "sign_date_to": str(filters["sign_date_to"]) if filters["sign_date_to"] else "",
        "created_date_from": str(filters["created_date_from"]) if filters["created_date_from"] else "",
        "created_date_to": str(filters["created_date_to"]) if filters["created_date_to"] else "",
        "has_any": False,
    }
    active_filters["has_any"] = any(
        [
            active_filters["contract_nos"],
            active_filters["sources"],
            active_filters["suppliers"],
            active_filters["materials"],
            active_filters["disciplines"],
            active_filters["plan_nos"],
            active_filters["group_nos"],
            active_filters["responsibles"],
            active_filters["sign_date_from"],
            active_filters["sign_date_to"],
            active_filters["created_date_from"],
            active_filters["created_date_to"],
        ]
    )

    context = {
        "rows": rows,
        "totals": totals,
        "source_totals": source_totals,
        "unsplit_contracts": unsplit_contracts,
        "filters": filters,
        "active_filters": active_filters,
        "options": {
            "contract_nos": options["contract_nos"],
            "suppliers": options["suppliers"],
            "materials": options["materials"],
            "plan_nos": options["plan_nos"],
            "group_nos": options["group_nos"],
            "responsibles": options["responsibles"],
        },
        "source_choices": ProcurementSource.choices,
        "discipline_choices": TeamDiscipline.choices,
        "is_keeper": _is_keeper(request.user),
        "can_export": True,
    }
    return render(request, "procurement/summary.html", context)


@login_required
def procurement_summary_export(request: HttpRequest) -> HttpResponse:
    if not _can_view_module(request.user):
        return HttpResponseForbidden("无权导出采购汇总")

    project = get_current_project(request)
    if not project:
        return HttpResponseForbidden("请先选择项目")

    filters = _parse_filters(request)
    result = build_summary(
        project=project,
        procurement_sources=filters["procurement_sources"] or None,
        sign_date_from=filters["sign_date_from"],
        sign_date_to=filters["sign_date_to"],
        created_date_from=filters["created_date_from"],
        created_date_to=filters["created_date_to"],
        suppliers=filters["suppliers"] or None,
        material_keyword=filters["material_keyword"],
        materials=filters["materials"] or None,
        disciplines=filters["disciplines"] or None,
        plan_nos=filters["plan_nos"] or None,
        group_nos=filters["group_nos"] or None,
        contract_nos=filters["contract_nos"] or None,
        responsibles=filters["responsibles"] or None,
        user=request.user,
    )

    from openpyxl import Workbook
    from openpyxl.styles import Font

    FORMULA_PREFIX = ("=", "+", "-", "@")
    wb = Workbook()
    ws = wb.active
    ws.title = "采购汇总"

    headers = [
        "合同号",
        "签订日期",
        "录入日期",
        "责任计划员",
        "采购来源",
        "供方",
        "物资",
        "专业",
        "单位",
        "数量",
        "含税单价",
        "不含税单价",
        "不含税金额",
        "税额",
        "含税金额",
        "采购计划编号",
        "集团编号",
        "分摊说明",
    ]
    ws.append(headers)
    bold = Font(bold=True)
    for cell in ws[1]:
        cell.font = bold

    def safe(val):
        if isinstance(val, str) and val.startswith(FORMULA_PREFIX):
            return f"'{val}"
        return val

    for row in result["table_rows"]:
        ws.append(
            [
                safe(row["contract_no"]),
                str(row["sign_date"]) if row["sign_date"] else "",
                str(row["entry_date"]) if row["entry_date"] else "",
                safe(row["responsible_planner"]),
                safe(row["procurement_source_label"]),
                safe(row["supplier_name"]),
                safe(row["material_display"]),
                safe(row["discipline"]),
                safe(row["unit"]),
                float(row["quantity"]) if row["quantity"] else 0,
                float(row["unit_price_incl_tax"]) if row["unit_price_incl_tax"] else 0,
                float(row["unit_price_excl_tax"]) if row["unit_price_excl_tax"] else 0,
                float(row["amount_excl_tax"]),
                float(row["tax_amount"]),
                float(row["amount_incl_tax"]),
                safe(row["plan_no"]),
                safe(row["group_no"]),
                safe(row["alloc_note"]),
            ]
        )

    t = result["totals"]
    ws.append(
        [
            "合计",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            float(t["amount_excl_tax"]),
            float(t["tax_amount"]),
            float(t["amount_incl_tax"]),
            "",
            "",
            "",
        ]
    )
    for cell in ws[ws.max_row]:
        cell.font = bold

    ws.append([])
    ws.append(["按采购来源小计"])
    for cell in ws[ws.max_row]:
        cell.font = bold
    ws.append(["采购来源", "笔数", "不含税金额", "税额", "含税金额"])
    for cell in ws[ws.max_row]:
        cell.font = bold
    for src_val in [v for v, _ in ProcurementSource.choices]:
        st = result["source_totals"].get(src_val, {})
        if st.get("count", 0) > 0:
            ws.append(
                [
                    st["label"],
                    st["count"],
                    float(st["amount_excl_tax"]),
                    float(st["tax_amount"]),
                    float(st["amount_incl_tax"]),
                ]
            )

    if result["unsplit_contracts"]:
        ws.append([])
        ws.append(["无法拆分的固定总价合同（部分明细命中筛选，合同金额不计入合计）"])
        for cell in ws[ws.max_row]:
            cell.font = bold
        ws.append(["合同号", "采购来源", "合同金额", "命中明细数", "总明细数"])
        for cell in ws[ws.max_row]:
            cell.font = bold
        for uc in result["unsplit_contracts"]:
            contract = uc["contract"]
            ws.append(
                [
                    safe(contract.contract_no or contract.system_no),
                    safe(contract.get_procurement_source_display()),
                    float(contract.contract_amount) if contract.contract_amount else 0,
                    uc["matched_count"],
                    uc["total_count"],
                ]
            )

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="procurement_summary.xlsx"'
    wb.save(response)
    return response


@login_required
def summary_filter_options_api(request: HttpRequest) -> HttpResponse:
    project = get_current_project(request)
    if not project:
        return JsonResponse({"values": []})

    column = request.GET.get("column", "")
    from apps.core.services.access import visible_queryset
    from apps.procurement.models import ProcurementContract

    visible_ids = list(visible_queryset(request.user, ProcurementContract).values_list("pk", flat=True))
    base_qs = ProcurementContractItem.objects.filter(
        contract__status=ContractStatus.ACTIVE,
        contract__project=project,
        contract_id__in=visible_ids,
    ).select_related(
        "contract",
        "contract__supplier",
        "material",
        "material__variety",
        "material__material_texture",
        "material__standard_reference",
    )

    filter_contract_nos = [v for v in request.GET.getlist("contract_no") if v]
    filter_sources = [v for v in request.GET.getlist("procurement_source") if v]
    filter_suppliers = [v for v in request.GET.getlist("supplier") if v]
    filter_materials = [v for v in request.GET.getlist("material") if v]
    filter_disciplines = [v for v in request.GET.getlist("discipline") if v]
    filter_plan_nos = [v for v in request.GET.getlist("plan_no") if v]
    filter_group_nos = [v for v in request.GET.getlist("group_system_no") if v]
    filter_responsibles = [v for v in request.GET.getlist("responsible") if v]

    qs = base_qs
    if filter_contract_nos and column != "contract_no":
        qs = qs.filter(
            Q(contract__contract_no__in=filter_contract_nos) | Q(contract__system_no__in=filter_contract_nos)
        )
    if filter_sources and column != "procurement_source":
        qs = qs.filter(contract__procurement_source__in=filter_sources)
    if filter_suppliers and column != "supplier":
        qs = qs.filter(contract__supplier_id__in=filter_suppliers)
    if filter_materials and column != "material":
        qs = qs.filter(material_id__in=filter_materials)
    if filter_disciplines and column != "discipline":
        qs = qs.filter(discipline__in=filter_disciplines)
    if filter_plan_nos and column != "plan_no":
        qs = qs.filter(plan_no_filter_q(filter_plan_nos))
    if filter_group_nos and column != "group_system_no":
        qs = qs.filter(group_no_filter_q(filter_group_nos))
    if filter_responsibles and column != "responsible":
        qs = qs.filter(contract__responsible_planner_id__in=filter_responsibles)

    from apps.core.utils import format_material_display

    values = []
    if column == "contract_no":
        nos = sorted(
            {c for c in qs.values_list("contract__contract_no", flat=True).distinct() if c}
            | {s for s in qs.values_list("contract__system_no", flat=True).distinct() if s}
        )
        values = [{"value": n, "label": n} for n in nos]
    elif column == "procurement_source":
        present = set(qs.values_list("contract__procurement_source", flat=True).distinct())
        values = [{"value": v, "label": label} for v, label in ProcurementSource.choices if v in present]
    elif column == "supplier":
        ids = qs.values_list("contract__supplier_id", flat=True).distinct()
        from apps.core.models import Supplier

        values = [
            {"value": str(s.pk), "label": s.supplier_name}
            for s in Supplier.objects.filter(pk__in=ids).order_by("supplier_name")
        ]
    elif column == "material":
        mat_ids = qs.values_list("material_id", flat=True).distinct()
        from apps.core.models import MaterialMaster

        mats = (
            MaterialMaster.objects.filter(pk__in=mat_ids)
            .select_related("standard_reference", "variety", "material_texture")
            .order_by("material_code")
        )
        values = [{"value": str(m.pk), "label": format_material_display(m)} for m in mats]
    elif column == "discipline":
        present = set(qs.values_list("discipline", flat=True).distinct())
        values = [{"value": v, "label": label} for v, label in TeamDiscipline.choices if v in present]
    elif column == "plan_no":
        values = plan_no_options(qs)
    elif column == "group_system_no":
        values = group_no_options(qs)
    elif column == "responsible":
        values = responsible_options(qs)

    return JsonResponse({"values": values})
