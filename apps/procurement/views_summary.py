"""T5b: 采购汇总查询视图。"""

from __future__ import annotations

from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import render

from apps.core.utils.project import get_current_project
from apps.procurement.models import ProcurementSource, TeamDiscipline
from apps.procurement.services.summary import build_summary


def _user_can_view(user) -> bool:
    from apps.core.services.roles import INFO_ADMIN, KEEPER, PLANNER

    return user.groups.filter(name__in=[PLANNER, INFO_ADMIN, KEEPER]).exists() or user.is_superuser


def _is_keeper(user) -> bool:
    from apps.core.services.roles import KEEPER

    return user.groups.filter(name=KEEPER).exists()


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
        "date_mode": request.GET.get("date_mode", "default"),
        "date_from": _parse_date(request.GET.get("date_from")),
        "date_to": _parse_date(request.GET.get("date_to")),
        "suppliers": [v for v in request.GET.getlist("supplier") if v],
        "material_keyword": request.GET.get("material_keyword", "").strip() or None,
        "disciplines": [v for v in request.GET.getlist("discipline") if v],
        "plan_nos": [v for v in request.GET.getlist("plan_no") if v],
        "group_nos": [v for v in request.GET.getlist("group_system_no") if v],
        "contract_nos": [v for v in request.GET.getlist("contract_no") if v],
    }


@login_required
def procurement_summary_view(request: HttpRequest) -> HttpResponse:
    if not _user_can_view(request.user):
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
            date_mode=filters["date_mode"],
            date_from=filters["date_from"],
            date_to=filters["date_to"],
            suppliers=filters["suppliers"] or None,
            material_keyword=filters["material_keyword"],
            disciplines=filters["disciplines"] or None,
            plan_nos=filters["plan_nos"] or None,
            group_nos=filters["group_nos"] or None,
            contract_nos=filters["contract_nos"] or None,
        )
        rows = result["table_rows"]
        totals = result["totals"]
        source_totals = result["source_totals"]
        unsplit_contracts = result["unsplit_contracts"]

    from apps.core.models import Supplier

    supplier_options = (
        list(Supplier.objects.filter(procurement_contracts__project=project).distinct().order_by("supplier_name"))
        if project
        else []
    )

    from apps.procurement.models import ProcurementPlan

    plan_no_options = (
        sorted(ProcurementPlan.objects.filter(project=project).values_list("plan_no", flat=True).distinct())
        if project
        else []
    )
    group_no_options = (
        sorted(
            ProcurementPlan.objects.filter(project=project)
            .exclude(group_system_no="")
            .values_list("group_system_no", flat=True)
            .distinct()
        )
        if project
        else []
    )

    context = {
        "rows": rows,
        "totals": totals,
        "source_totals": source_totals,
        "unsplit_contracts": unsplit_contracts,
        "filters": filters,
        "filters_raw": {
            "procurement_sources": request.GET.getlist("procurement_source"),
            "date_mode": request.GET.get("date_mode", "default"),
            "date_from": request.GET.get("date_from", ""),
            "date_to": request.GET.get("date_to", ""),
            "suppliers": request.GET.getlist("supplier"),
            "material_keyword": request.GET.get("material_keyword", ""),
            "disciplines": request.GET.getlist("discipline"),
            "plan_nos": request.GET.getlist("plan_no"),
            "group_nos": request.GET.getlist("group_system_no"),
            "contract_nos": request.GET.getlist("contract_no"),
        },
        "supplier_options": supplier_options,
        "plan_no_options": plan_no_options,
        "group_no_options": group_no_options,
        "source_choices": ProcurementSource.choices,
        "discipline_choices": TeamDiscipline.choices,
        "is_keeper": _is_keeper(request.user),
        "can_export": True,
    }
    return render(request, "procurement/summary.html", context)


@login_required
def procurement_summary_export(request: HttpRequest) -> HttpResponse:
    if not _user_can_view(request.user):
        return HttpResponseForbidden("无权导出采购汇总")

    project = get_current_project(request)
    if not project:
        return HttpResponseForbidden("请先选择项目")

    filters = _parse_filters(request)
    result = build_summary(
        project=project,
        procurement_sources=filters["procurement_sources"] or None,
        date_mode=filters["date_mode"],
        date_from=filters["date_from"],
        date_to=filters["date_to"],
        suppliers=filters["suppliers"] or None,
        material_keyword=filters["material_keyword"],
        disciplines=filters["disciplines"] or None,
        plan_nos=filters["plan_nos"] or None,
        group_nos=filters["group_nos"] or None,
        contract_nos=filters["contract_nos"] or None,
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
        "采购来源",
        "供方",
        "物资",
        "专业",
        "单位",
        "数量",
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
                safe(row["procurement_source_label"]),
                safe(row["supplier_name"]),
                safe(row["material_display"]),
                safe(row["discipline"]),
                safe(row["unit"]),
                float(row["quantity"]) if row["quantity"] else 0,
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
