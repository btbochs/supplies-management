"""T5a: 采购计划视图。"""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET

from apps.core.services.access import (
    can_create,
    can_edit,
    can_view,
    delegation_choices,
    has_role,
    is_department_manager,
    resolve_responsible_planner,
    user_roles,
    visible_queryset,
)
from apps.core.services.roles import KEEPER
from apps.core.utils.project import get_current_project
from apps.procurement.models import (
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanItemDemandLink,
    ProcurementPlanStatus,
    ProcurementSource,
)


def _can_view_module(user) -> bool:
    """页面入口：四类业务角色和超级用户可以进入；具体可见范围由 visible_queryset 过滤。"""
    from apps.core.services.roles import ROLE_NAMES

    if user.is_superuser:
        return True
    return bool(user_roles(user) & set(ROLE_NAMES))


def _is_keeper(user) -> bool:
    return has_role(user, KEEPER)


def _is_manager(user) -> bool:
    return is_department_manager(user)


def _sees_all_projects(user) -> bool:
    return user.is_superuser or is_department_manager(user)


def _plan_write_gate(user):
    """采购计划写操作仅计划员和超级用户（T5e：信息管理员对采购计划完全只读）。

    在查找单据之前先按角色拒绝，避免向无权者泄露单据是否存在。
    """
    from apps.core.services.roles import PLANNER

    if user.is_superuser or has_role(user, PLANNER):
        return None
    return HttpResponseForbidden("无权操作采购计划（仅计划员）")


def _get_plan_for_request(request: HttpRequest, pk: int) -> ProcurementPlan:
    """按当前项目取采购计划；部门主管和超级用户不限项目（写权限随后由 can_edit 拒绝）。"""
    if _sees_all_projects(request.user):
        return get_object_or_404(ProcurementPlan, id=pk)
    return get_object_or_404(ProcurementPlan, id=pk, project=get_current_project(request))


def _parse_date(value: str):
    """解析日期字符串，返回 date 对象或 None。"""
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _filter_pending_items(pending_items: list[dict], request: HttpRequest) -> list[dict]:
    """按 GET 参数筛选待汇总需求列表。"""
    team_filter = request.GET.get("team", "").strip()
    if team_filter:
        pending_items = [item for item in pending_items if item["team"].team_name == team_filter]

    discipline_filter = request.GET.get("discipline", "").strip()
    if discipline_filter:
        pending_items = [item for item in pending_items if item["discipline"] == discipline_filter]

    drawing_filter = request.GET.get("drawing", "").strip()
    if drawing_filter:
        from apps.core.utils import format_drawing_display

        pending_items = [
            item
            for item in pending_items
            if drawing_filter in format_drawing_display(item["drawing"], item["plan"].usage_location)
        ]

    material_filter = request.GET.get("material", "").strip()
    if material_filter:
        pending_items = [
            item
            for item in pending_items
            if material_filter in item["demand_item"].material.variety.name
            or material_filter in item["demand_item"].material.variety.spec_model
            or material_filter in item["demand_item"].material.material_code
        ]

    plan_no_filters = [v.strip() for v in request.GET.getlist("demand_plan_no") if v.strip()]
    if plan_no_filters:
        pending_items = [item for item in pending_items if item["plan"].plan_no in plan_no_filters]

    date_from = _parse_date(request.GET.get("date_from", "").strip())
    if date_from:
        pending_items = [item for item in pending_items if item["demand_item"].need_date >= date_from]

    date_to = _parse_date(request.GET.get("date_to", "").strip())
    if date_to:
        pending_items = [item for item in pending_items if item["demand_item"].need_date <= date_to]

    return pending_items


SELECT_DEMANDS_LIMIT = 2000


def _get_select_demands_context(
    pending_items: list[dict],
    is_add_mode: bool,
    plan,
    request: HttpRequest,
    project,
    error: str = "",
    responsible=None,
) -> dict:
    """构建选择需求页/追加来源页的上下文。"""
    total_count = len(pending_items)
    is_truncated = total_count > SELECT_DEMANDS_LIMIT
    displayed_items = pending_items[:SELECT_DEMANDS_LIMIT] if is_truncated else pending_items

    not_discipline_count = sum(1 for row in displayed_items if not row.get("discipline"))

    return {
        "pending_items": displayed_items,
        "is_add_mode": is_add_mode,
        "plan": plan,
        "total_pending_count": total_count,
        "is_truncated": is_truncated,
        "not_discipline_items": not_discipline_count,
        "error": error,
        "responsible_choices": [] if is_add_mode else delegation_choices(request.user),
        "current_responsible": responsible,
    }


def _build_items_with_allocations(plan, include_max: bool = False) -> list[dict]:
    """构建编辑页/详情页的明细+来源数据结构。"""
    from apps.procurement.services.procurement_plan import get_allocated_qty_for_demand_item

    plan_items = plan.items.select_related(
        "material", "material__variety", "material__material_texture", "material__standard_reference"
    ).order_by("line_no")
    result = []
    for item in plan_items:
        allocations = ProcurementPlanItemDemandLink.objects.filter(procurement_plan_item=item).select_related(
            "demand_plan_item",
            "demand_plan_item__demand_plan",
            "demand_plan_item__demand_plan__team",
            "demand_plan_item__demand_plan__drawing",
        )
        entry = {"item": item, "allocations": allocations}
        if include_max:
            alloc_max_list = []
            for link in allocations:
                demand_item = link.demand_plan_item
                allocated = get_allocated_qty_for_demand_item(demand_item, exclude_plan=plan)
                alloc_max_list.append(demand_item.qty - allocated)
            entry["alloc_max_list"] = alloc_max_list
            entry["allocations_with_max"] = list(zip(allocations, alloc_max_list, strict=True))
        result.append(entry)
    return result


def _parse_edit_items_json(plan, request: HttpRequest) -> tuple[list[dict], str]:
    """解析编辑页 JSON 格式的 POST 数据。"""
    items_data_json = request.POST.get("items_data")
    if not items_data_json:
        return [], ""
    items_data = json.loads(items_data_json)
    remark = request.POST.get("remark", "")
    if remark:
        plan.remark = remark
        plan.save(update_fields=["remark"])
    return items_data, remark


def _parse_edit_items_form(plan, request: HttpRequest) -> list[dict]:
    """解析编辑页表单格式的 POST 数据。"""
    from apps.procurement.models import ProcurementPlanItem

    items_data = []
    item_ids = request.POST.getlist("item_id")
    for item_id in item_ids:
        if not item_id:
            continue
        plan_item = ProcurementPlanItem.objects.get(id=item_id, procurement_plan=plan)
        allocations = _parse_form_allocations(plan_item, item_id, request)
        items_data.append(
            {
                "material_id": plan_item.material_id,
                "discipline": plan_item.discipline,
                "unit": plan_item.unit,
                "remark": request.POST.get(f"item_remark_{item_id}", ""),
                "allocations": allocations,
            }
        )
    return items_data


def _parse_form_allocations(plan_item, item_id: str, request: HttpRequest) -> list[dict]:
    """解析单条明细的表单来源数据。"""
    allocations = []
    alloc_demand_item_ids = request.POST.getlist(f"alloc_demand_item_{item_id}")
    alloc_quantities = request.POST.getlist(f"alloc_qty_{item_id}")
    alloc_removes = request.POST.getlist(f"alloc_remove_{item_id}")

    for idx, demand_item_id in enumerate(alloc_demand_item_ids):
        if idx >= len(alloc_quantities):
            break
        qty_str = alloc_quantities[idx]
        remove = str(idx) in alloc_removes
        if remove or not qty_str:
            continue
        try:
            qty = Decimal(qty_str)
            if qty > 0:
                allocations.append({"demand_plan_item_id": int(demand_item_id), "allocated_qty": qty})
        except (ValueError, TypeError, InvalidOperation):
            pass
    return allocations


@login_required
def procurement_plan_list(request: HttpRequest) -> HttpResponse:
    """采购计划列表页（Excel 式列筛选 + 汇总列）。"""
    from django.contrib.auth.models import User
    from django.db.models import Q

    from apps.planning.models import DemandPlan

    if not _can_view_module(request.user):
        return HttpResponseForbidden("无权访问采购计划")

    is_manager = _is_manager(request.user)
    project = get_current_project(request)
    if not project and not is_manager:
        return render(
            request,
            "procurement/plan_list.html",
            {
                "plans": [],
                "page_obj": None,
                "statuses": ProcurementPlanStatus.choices,
                "can_create": False,
                "is_keeper": _is_keeper(request.user),
                "is_manager": is_manager,
            },
        )

    is_keeper = _is_keeper(request.user)
    base_qs = visible_queryset(request.user, ProcurementPlan).select_related("created_by", "responsible_planner")
    base_qs = (
        base_qs.select_related("project") if _sees_all_projects(request.user) else base_qs.filter(project=project)
    ).order_by("-plan_no")

    filter_plan_nos = [v for v in request.GET.getlist("plan_no") if v]
    filter_statuses = [v for v in request.GET.getlist("status") if v]
    filter_group_nos = [v for v in request.GET.getlist("group_system_no") if v]
    filter_creators = [v for v in request.GET.getlist("created_by") if v]
    filter_responsibles = [v for v in request.GET.getlist("responsible") if v]
    filter_date_from = _parse_date(request.GET.get("date_from", "").strip())
    filter_date_to = _parse_date(request.GET.get("date_to", "").strip())
    filter_demand_plan_nos = [v for v in request.GET.getlist("demand_plan_no") if v]
    filter_submitters = [v for v in request.GET.getlist("submitted_by") if v]
    filter_teams = [v for v in request.GET.getlist("team") if v]
    filter_drawings = [v for v in request.GET.getlist("drawing") if v]
    filter_materials = [v for v in request.GET.getlist("material") if v]
    filter_procurement_sources = [v for v in request.GET.getlist("procurement_source") if v]
    filter_purchase_progress = [v for v in request.GET.getlist("purchase_progress") if v]

    plans = base_qs
    if filter_plan_nos:
        plans = plans.filter(plan_no__in=filter_plan_nos)
    if filter_statuses:
        plans = plans.filter(status__in=filter_statuses)
    if filter_group_nos:
        plans = plans.filter(group_system_no__in=filter_group_nos)
    if filter_creators:
        plans = plans.filter(created_by_id__in=filter_creators)
    if filter_responsibles:
        plans = plans.filter(responsible_planner_id__in=filter_responsibles)
    if filter_date_from:
        plans = plans.filter(create_date__gte=filter_date_from)
    if filter_date_to:
        plans = plans.filter(create_date__lte=filter_date_to)

    demand_q = Q()
    if filter_demand_plan_nos:
        demand_q |= Q(demand_plan_item__demand_plan__plan_no__in=filter_demand_plan_nos)
    if filter_submitters:
        demand_q |= Q(demand_plan_item__demand_plan__submitted_by__in=filter_submitters)
    if filter_teams:
        demand_q |= Q(demand_plan_item__demand_plan__team_id__in=[int(t) for t in filter_teams])
    if filter_drawings:
        from apps.core.utils import drawing_filter_q

        demand_q |= drawing_filter_q(
            "demand_plan_item__demand_plan__drawing",
            "demand_plan_item__demand_plan__usage_location",
            filter_drawings,
        )
    if demand_q:
        match_ids = set(
            ProcurementPlanItemDemandLink.objects.filter(
                demand_q,
                procurement_plan_item__procurement_plan__in=base_qs,
            ).values_list("procurement_plan_item__procurement_plan_id", flat=True)
        )
        plans = plans.filter(id__in=match_ids)

    if filter_materials:
        mat_ids = set(
            ProcurementPlan.objects.filter(
                items__material_id__in=[int(m) for m in filter_materials],
                id__in=base_qs,
            ).values_list("id", flat=True)
        )
        plans = plans.filter(id__in=mat_ids)

    all_plan_ids = list(plans.values_list("id", flat=True))
    all_item_ids = list(
        ProcurementPlanItem.objects.filter(procurement_plan_id__in=all_plan_ids).values_list("id", flat=True)
    )
    from apps.procurement.services.contract import batch_get_source_and_progress

    all_sp = batch_get_source_and_progress(all_item_ids) if all_item_ids else {}

    plan_items_map: dict[int, list[int]] = {}
    for row in ProcurementPlanItem.objects.filter(procurement_plan_id__in=all_plan_ids).values(
        "procurement_plan_id", "id"
    ):
        plan_items_map.setdefault(row["procurement_plan_id"], []).append(row["id"])

    if filter_procurement_sources or filter_purchase_progress:
        filtered_ids = []
        for pid in all_plan_ids:
            item_ids = plan_items_map.get(pid, [])
            plan_sources = [all_sp[iid]["source"] for iid in item_ids if iid in all_sp]
            if not plan_sources:
                plan_source = "none"
            elif len(set(s for s in plan_sources if s is not None)) <= 1 and None not in plan_sources:
                plan_source = plan_sources[0] if plan_sources else "none"
            else:
                non_none = [s for s in plan_sources if s is not None]
                if len(set(non_none)) == 1:
                    plan_source = non_none[0]
                elif non_none:
                    plan_source = "multiple"
                else:
                    plan_source = "none"
            if (
                filter_procurement_sources
                and plan_source != "multiple"
                and plan_source not in filter_procurement_sources
                and not (plan_source == "none" and "none" in filter_procurement_sources)
            ):
                continue
            if filter_purchase_progress:
                item_progresses = [all_sp[iid]["progress"] for iid in item_ids if iid in all_sp]
                has_any_full = any(p == "full" for p in item_progresses)
                has_any_partial = any(p == "partial" for p in item_progresses)
                has_any_not = any(p == "not_purchased" for p in item_progresses)
                has_any_excess = any(all_sp[iid]["has_excess"] for iid in item_ids if iid in all_sp)
                ok = False
                if (
                    "not_purchased" in filter_purchase_progress
                    and has_any_not
                    and not has_any_full
                    and not has_any_partial
                ):
                    ok = True
                if "partial" in filter_purchase_progress and has_any_partial:
                    ok = True
                if "full" in filter_purchase_progress and has_any_full and not has_any_partial and not has_any_not:
                    ok = True
                if "excess" in filter_purchase_progress and has_any_excess:
                    ok = True
                if not ok:
                    continue
            filtered_ids.append(pid)
        plans = plans.filter(id__in=filtered_ids)

    paginator = Paginator(plans, 50)
    page_obj = paginator.get_page(request.GET.get("page"))
    plan_list = list(page_obj)
    plan_ids = [p.id for p in plan_list]
    summary = _build_plan_summary(plan_ids, all_sp, plan_items_map)
    _annotate_plans_with_summary(plan_list, summary)

    plan_no_options = list(base_qs.values_list("plan_no", flat=True).distinct().order_by("-plan_no"))
    group_no_options = list(
        base_qs.exclude(group_system_no="")
        .values_list("group_system_no", flat=True)
        .distinct()
        .order_by("group_system_no")
    )
    creator_options = list(User.objects.filter(created_procurement_plans__in=base_qs).distinct().order_by("username"))
    responsible_options = list(
        User.objects.filter(pk__in=base_qs.values_list("responsible_planner_id", flat=True).distinct()).order_by(
            "username"
        )
    )

    all_links = ProcurementPlanItemDemandLink.objects.filter(
        procurement_plan_item__procurement_plan_id__in=plan_ids
    ).select_related(
        "procurement_plan_item",
        "demand_plan_item__demand_plan__team",
        "demand_plan_item__demand_plan__drawing",
    )
    dp_id_set: set[int] = set()
    for lk in all_links:
        dp_id_set.add(lk.demand_plan_item.demand_plan_id)
    dp_map = {dp.id: dp for dp in DemandPlan.objects.filter(id__in=dp_id_set).select_related("team", "drawing")}

    demand_plan_no_options = sorted({dp.plan_no for dp in dp_map.values()})
    submitter_options = sorted({dp.submitted_by for dp in dp_map.values() if dp.submitted_by})
    team_options = sorted(
        {dp.team for dp in dp_map.values() if dp.team},
        key=lambda t: t.team_name,
    )
    from apps.core.utils import drawing_options_from_plans

    linked_dp_ids = set(
        ProcurementPlanItemDemandLink.objects.filter(procurement_plan_item__procurement_plan__in=base_qs).values_list(
            "demand_plan_item__demand_plan_id", flat=True
        )
    )
    drawing_options = drawing_options_from_plans(DemandPlan.objects.filter(id__in=linked_dp_ids))

    from apps.core.models import MaterialMaster

    material_options = list(
        MaterialMaster.objects.filter(procurement_plan_items__procurement_plan__in=base_qs)
        .select_related("standard_reference", "variety", "material_texture")
        .distinct()
        .order_by("material_code")
    )

    context = {
        "plans": page_obj,
        "page_obj": page_obj,
        "statuses": ProcurementPlanStatus.choices,
        "is_manager": is_manager,
        "can_create": can_create(request.user, ProcurementPlan),
        "is_keeper": is_keeper,
        "summary": summary,
        "filters": {
            "plan_nos": filter_plan_nos,
            "statuses": filter_statuses,
            "group_nos": filter_group_nos,
            "creators": filter_creators,
            "responsibles": filter_responsibles,
            "date_from": request.GET.get("date_from", ""),
            "date_to": request.GET.get("date_to", ""),
            "demand_plan_nos": filter_demand_plan_nos,
            "submitters": filter_submitters,
            "teams": filter_teams,
            "drawings": filter_drawings,
            "materials": filter_materials,
            "procurement_sources": filter_procurement_sources,
            "purchase_progress": filter_purchase_progress,
        },
        "options": {
            "plan_nos": plan_no_options,
            "group_nos": group_no_options,
            "creators": creator_options,
            "responsibles": responsible_options,
            "demand_plan_nos": demand_plan_no_options,
            "submitters": submitter_options,
            "teams": team_options,
            "drawings": drawing_options,
            "materials": material_options,
        },
        "procurement_source_options": [{"value": val, "label": label} for val, label in ProcurementSource.choices]
        + [{"value": "none", "label": "未采购"}],
        "purchase_progress_options": [
            {"value": "not_purchased", "label": "未采购"},
            {"value": "partial", "label": "部分采购"},
            {"value": "full", "label": "已采购"},
            {"value": "excess", "label": "有超量"},
        ],
    }
    return render(request, "procurement/plan_list.html", context)


def _build_plan_summary(plan_ids: list[int], all_sp=None, plan_items_map=None) -> dict:
    from apps.planning.models import DemandPlan
    from apps.procurement.models import ProcurementPlanItem

    result: dict[int, dict] = {}
    for pid in plan_ids:
        result[pid] = {
            "materials": [],
            "demand_plan_nos": [],
            "submitters": [],
            "teams": [],
            "drawings": [],
            "source_label": "未采购",
            "progress_label": "未采购",
            "has_excess": False,
            "purchased_count": 0,
            "total_count": 0,
        }

    items = (
        ProcurementPlanItem.objects.filter(procurement_plan_id__in=plan_ids)
        .select_related("material", "material__variety", "material__material_texture", "material__standard_reference")
        .order_by("procurement_plan_id", "line_no")
    )
    page_item_ids_by_plan: dict[int, list[int]] = {}
    for item in items:
        pid = item.procurement_plan_id
        result[pid]["materials"].append(item.material)
        page_item_ids_by_plan.setdefault(pid, []).append(item.id)

    if all_sp is None:
        from apps.procurement.services.contract import batch_get_source_and_progress

        all_item_ids = []
        for ids in page_item_ids_by_plan.values():
            all_item_ids.extend(ids)
        all_sp = batch_get_source_and_progress(all_item_ids) if all_item_ids else {}

    for pid, item_ids in page_item_ids_by_plan.items():
        total = len(item_ids)
        purchased = 0
        has_excess = False
        any_full = False
        any_partial = False
        any_not = False
        sources_seen: set[str | None] = set()
        for iid in item_ids:
            sp = all_sp.get(iid)
            if not sp:
                any_not = True
                continue
            sources_seen.add(sp["source"])
            if sp["progress"] == "full":
                purchased += 1
                any_full = True
                if sp["has_excess"]:
                    has_excess = True
            elif sp["progress"] == "partial":
                any_partial = True
            else:
                any_not = True
        non_none_sources = {s for s in sources_seen if s is not None}
        if not non_none_sources:
            source_label = "未采购"
        elif len(non_none_sources) == 1 and None not in sources_seen:
            from apps.procurement.models import ProcurementSource

            source_label = dict(ProcurementSource.choices).get(non_none_sources.pop(), "未采购")
        else:
            source_label = "多种"
        if any_full and not any_partial and not any_not:
            progress_label = "已采购"
        elif any_not and not any_full and not any_partial:
            progress_label = "未采购"
        else:
            progress_label = "部分采购"
        result[pid]["source_label"] = source_label
        result[pid]["purchased_count"] = purchased
        result[pid]["total_count"] = total
        result[pid]["has_excess"] = has_excess
        result[pid]["progress_label"] = progress_label + ("（有超量）" if has_excess else "")

    links = ProcurementPlanItemDemandLink.objects.filter(
        procurement_plan_item__procurement_plan_id__in=plan_ids
    ).select_related("demand_plan_item", "procurement_plan_item")
    dp_ids: set[int] = set()
    for link in links:
        dp_ids.add(link.demand_plan_item.demand_plan_id)
    dp_map = {dp.id: dp for dp in DemandPlan.objects.filter(id__in=dp_ids).select_related("team", "drawing")}

    seen_per_plan: dict[int, set] = {pid: set() for pid in plan_ids}
    for link in links:
        pid = link.procurement_plan_item.procurement_plan_id
        dp_id = link.demand_plan_item.demand_plan_id
        if dp_id in seen_per_plan[pid]:
            continue
        seen_per_plan[pid].add(dp_id)
        dp = dp_map.get(dp_id)
        if not dp:
            continue
        s = result[pid]
        s["demand_plan_nos"].append(dp.plan_no)
        if dp.submitted_by:
            s["submitters"].append(dp.submitted_by)
        if dp.team:
            s["teams"].append(dp.team.team_name)
        from apps.core.utils import format_drawing_display

        s["drawings"].append(format_drawing_display(dp.drawing, dp.usage_location))

    return result


def _annotate_plans_with_summary(plan_list: list, summary: dict) -> None:
    for plan in plan_list:
        data = summary.get(
            plan.id,
            {
                "materials": [],
                "demand_plan_nos": [],
                "submitters": [],
                "teams": [],
                "drawings": [],
                "source_label": "未采购",
                "progress_label": "未采购",
                "purchased_count": 0,
                "total_count": 0,
                "has_excess": False,
            },
        )

        dp_nos = data["demand_plan_nos"]
        plan.display_plan_nos_text = "、".join(dp_nos[:3]) + (f" 等 {len(dp_nos)} 个" if len(dp_nos) > 3 else "")
        plan.display_plan_nos_title = "、".join(dp_nos) if dp_nos else ""

        subs = data["submitters"]
        plan.display_submitters_text = "、".join(subs[:3]) + (f" 等 {len(subs)} 个" if len(subs) > 3 else "")
        plan.display_submitters_title = "、".join(subs) if subs else ""

        teams = data["teams"]
        plan.display_teams_text = "、".join(teams[:3]) + (f" 等 {len(teams)} 个" if len(teams) > 3 else "")
        plan.display_teams_title = "、".join(teams) if teams else ""

        drawings = data["drawings"]
        plan.display_drawings_text = "、".join(drawings[:3]) + (f" 等 {len(drawings)} 个" if len(drawings) > 3 else "")
        plan.display_drawings_title = "、".join(drawings) if drawings else ""

        from apps.core.utils import format_material_display

        mats = data["materials"]
        if mats:
            first = mats[0]
            mat_str = format_material_display(first)
            plan.display_materials_text = mat_str + (f" 等 {len(mats)} 项" if len(mats) > 1 else "")
            title_parts = [format_material_display(m) for m in mats]
            plan.display_materials_title = "、".join(title_parts)
        else:
            plan.display_materials_text = ""
            plan.display_materials_title = ""

        plan.display_source_label = data.get("source_label", "未采购")
        pc = data.get("purchased_count", 0)
        tc = data.get("total_count", 0)
        pl = data.get("progress_label", "未采购")
        plan.display_progress_text = f"{pl}（{pc}/{tc} 条）"


@login_required
def procurement_plan_detail(request: HttpRequest, pk: int) -> HttpResponse:
    """采购计划详情页（只读）。"""
    if not _can_view_module(request.user):
        return HttpResponseForbidden("无权查看采购计划")

    is_manager = _is_manager(request.user)
    project = get_current_project(request)
    if _sees_all_projects(request.user):
        plan = get_object_or_404(ProcurementPlan, id=pk)
    else:
        plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    if not can_view(request.user, plan):
        raise Http404("无权查看该采购计划")

    keeper = _is_keeper(request.user)

    items_with_allocations = _build_items_with_allocations(plan)

    item_ids = [iw["item"].id for iw in items_with_allocations]
    from apps.procurement.services.contract import batch_get_contract_items_for_plans, batch_get_source_and_progress

    sp_data = batch_get_source_and_progress(item_ids) if item_ids else {}
    contract_items_map = batch_get_contract_items_for_plans(item_ids) if item_ids else {}
    for iw in items_with_allocations:
        iid = iw["item"].id
        iw["sp"] = sp_data.get(
            iid, {"source_label": "未采购", "purchased": Decimal("0"), "needed": iw["item"].qty_to_purchase}
        )
        iw["contracts"] = contract_items_map.get(iid, [])

    from django.contrib.contenttypes.models import ContentType

    ct = ContentType.objects.get_for_model(ProcurementPlan)

    can_edit_flag = can_edit(request.user, plan)

    context = {
        "plan": plan,
        "items_with_allocations": items_with_allocations,
        "can_edit": can_edit_flag,
        "is_keeper": keeper,
        "is_manager": is_manager,
        "content_type_id": ct.id,
        "can_upload_attachment": can_edit_flag,
    }
    return render(request, "procurement/plan_detail.html", context)


@login_required
def procurement_plan_new(request: HttpRequest) -> HttpResponse:
    """新建采购计划（选择需求页）。"""
    from apps.procurement.services.procurement_plan import get_pending_demand_items

    if not can_create(request.user, ProcurementPlan):
        return HttpResponseForbidden("无权新建采购计划（仅计划员可以新建）")

    project = get_current_project(request)
    if not project:
        return render(
            request, "procurement/plan_select_demands.html", {"pending_items": [], "is_add_mode": False, "plan": None}
        )

    from django.core.exceptions import ValidationError as DjangoValidationError

    try:
        responsible = resolve_responsible_planner(
            request.user, request.POST.get("responsible_planner_id") or request.GET.get("responsible_id") or None
        )
    except DjangoValidationError as e:
        responsible = None
        resolve_error = e.messages[0] if hasattr(e, "messages") else str(e)
    else:
        resolve_error = ""

    if responsible is None:
        return render(
            request,
            "procurement/plan_select_demands.html",
            _get_select_demands_context([], False, None, request, project, error=resolve_error),
        )

    pending_items = get_pending_demand_items(project, responsible_planner=responsible)
    pending_items = _filter_pending_items(pending_items, request)

    if request.method == "POST":
        return _handle_new_post(request, project, pending_items, responsible)

    return render(
        request,
        "procurement/plan_select_demands.html",
        _get_select_demands_context(pending_items, False, None, request, project, responsible=responsible),
    )


def _handle_new_post(request: HttpRequest, project, pending_items, responsible):
    """处理选择需求页的 POST 请求（保存临时数据，不创建计划）。"""
    from apps.procurement.services.procurement_plan import save_procurement_staging

    selected_ids = request.POST.getlist("selected_items") or request.POST.getlist("demand_item_ids")
    if not selected_ids:
        return render(
            request,
            "procurement/plan_select_demands.html",
            _get_select_demands_context(
                pending_items, False, None, request, project, error="请至少选择一条需求明细", responsible=responsible
            ),
        )

    try:
        demand_item_ids = [int(did) for did in selected_ids]
        staging_id = save_procurement_staging(
            user=request.user,
            project=project,
            demand_item_ids=demand_item_ids,
            responsible_planner_id=responsible.pk,
        )
        return redirect("procurement:plan_new_draft", staging_id=staging_id)
    except (ValueError, TypeError) as e:
        return render(
            request,
            "procurement/plan_select_demands.html",
            _get_select_demands_context(
                pending_items,
                False,
                None,
                request,
                project,
                error=f"选择的需求明细格式错误：{e}",
                responsible=responsible,
            ),
        )


@login_required
def procurement_plan_edit(request: HttpRequest, pk: int) -> HttpResponse:
    """编辑采购计划。"""

    denied = _plan_write_gate(request.user)
    if denied is not None:
        return denied

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    if not can_edit(request.user, plan):
        return HttpResponseForbidden("无权编辑该采购计划（只能编辑自己负责的）")

    if not plan.is_draft:
        return redirect("procurement:plan_detail", pk=pk)

    if request.method == "POST":
        return _handle_edit_post(request, plan)

    items_with_allocations = _build_items_with_allocations(plan, include_max=True)

    from django.contrib.contenttypes.models import ContentType

    ct = ContentType.objects.get_for_model(ProcurementPlan)

    return render(
        request,
        "procurement/plan_edit.html",
        {
            "plan": plan,
            "items_with_allocations": items_with_allocations,
            "content_type_id": ct.id,
            "can_upload_attachment": True,
        },
    )


def _handle_edit_post(request: HttpRequest, plan):
    """处理编辑页的 POST 请求。"""
    from django.db import IntegrityError

    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        save_plan_allocations,
        update_group_system_no,
    )

    group_system_no_raw = request.POST.get("group_system_no")

    try:
        items_data_json = request.POST.get("items_data")
        has_items_data = items_data_json is not None or request.POST.getlist("item_id")

        if has_items_data:
            if items_data_json:
                items_data, _remark = _parse_edit_items_json(plan, request)
            else:
                items_data = _parse_edit_items_form(plan, request)

            plan = save_plan_allocations(plan, items_data, request.user)

        if group_system_no_raw is not None:
            try:
                update_group_system_no(plan, group_system_no_raw, request.user)
            except ProcurementPlanError as e:
                items_with_allocations = _build_items_with_allocations(plan, include_max=True)
                return render(
                    request,
                    "procurement/plan_edit.html",
                    {"plan": plan, "items_with_allocations": items_with_allocations, "error": str(e)},
                )

        return redirect("procurement:plan_edit", pk=plan.id)
    except ProcurementPlanError as e:
        items_with_allocations = _build_items_with_allocations(plan, include_max=True)
        return render(
            request,
            "procurement/plan_edit.html",
            {"plan": plan, "items_with_allocations": items_with_allocations, "error": str(e)},
        )
    except IntegrityError:
        items_with_allocations = _build_items_with_allocations(plan, include_max=True)
        return render(
            request,
            "procurement/plan_edit.html",
            {
                "plan": plan,
                "items_with_allocations": items_with_allocations,
                "error": "集团系统采购计划编号已被其他计划使用，请更换",
            },
        )


@login_required
def procurement_plan_add(request: HttpRequest, pk: int) -> HttpResponse:
    """追加来源（向已有采购计划添加需求明细）。"""
    from apps.procurement.services.procurement_plan import (
        get_pending_demand_items,
    )

    denied = _plan_write_gate(request.user)
    if denied is not None:
        return denied

    project = get_current_project(request)
    plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    if not can_edit(request.user, plan):
        return HttpResponseForbidden("无权编辑该采购计划（只能编辑自己负责的）")

    if not plan.is_draft:
        return redirect("procurement:plan_detail", pk=pk)

    pending_items = get_pending_demand_items(project, responsible_planner=plan.responsible_planner)
    pending_items = _filter_pending_items(pending_items, request)

    if request.method == "POST":
        return _handle_add_post(request, plan, pending_items, project)

    return render(
        request,
        "procurement/plan_select_demands.html",
        _get_select_demands_context(pending_items, True, plan, request, project),
    )


def _handle_add_post(request: HttpRequest, plan, pending_items, project):
    """处理追加来源页的 POST 请求。"""

    from django.db import transaction

    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
    )

    selected_ids = request.POST.getlist("selected_items") or request.POST.getlist("demand_item_ids")
    if not selected_ids:
        return render(
            request,
            "procurement/plan_select_demands.html",
            _get_select_demands_context(pending_items, True, plan, request, project, error="请至少选择一条需求明细"),
        )

    try:
        with transaction.atomic():
            for demand_item_id in selected_ids:
                _append_single_demand(plan, int(demand_item_id))
            from apps.core.services.staff import record_operation

            record_operation(plan, request.user, "append")
        return redirect("procurement:plan_edit", pk=plan.id)
    except ProcurementPlanError as e:
        return render(
            request,
            "procurement/plan_select_demands.html",
            _get_select_demands_context(pending_items, True, plan, request, project, error=str(e)),
        )


def _append_single_demand(plan, demand_item_id: int):
    """追加单条需求来源到采购计划。"""
    from decimal import Decimal

    from apps.planning.models import DemandPlanItem
    from apps.procurement.models import ProcurementPlanItem
    from apps.procurement.services.procurement_plan import ProcurementPlanError, get_allocated_qty_for_demand_item

    demand_item = DemandPlanItem.objects.select_related("demand_plan").get(id=demand_item_id)
    if demand_item.demand_plan.responsible_planner_id != plan.responsible_planner_id:
        raise ProcurementPlanError(
            f"需求计划 {demand_item.demand_plan.plan_no} 的责任计划员与本草稿不一致，不能追加（只能选同一责任计划员的需求明细）"
        )
    material = demand_item.material
    discipline = demand_item.demand_plan.team.discipline
    unit = demand_item.unit

    existing_item = ProcurementPlanItem.objects.filter(
        procurement_plan=plan, material=material, discipline=discipline
    ).first()

    # 计算待汇总数量（包括本计划自己已占用的部分）
    allocated = get_allocated_qty_for_demand_item(demand_item)
    pending = demand_item.qty - allocated
    if pending <= 0:
        return

    if existing_item:
        # 检查该需求明细是否已经在当前采购计划中有纳入记录
        existing_link = ProcurementPlanItemDemandLink.objects.filter(
            procurement_plan_item=existing_item, demand_plan_item=demand_item
        ).first()

        if existing_link:
            # 如果已存在，则更新纳入数量（累加待汇总数量）
            existing_link.allocated_qty += pending
            existing_link.save()

            # 更新采购明细的需求汇总数量和需采购数量
            existing_item.qty_needed_total += pending
            existing_item.qty_to_purchase += pending
            existing_item.save()
        else:
            # 如果不存在，则创建新的纳入记录
            ProcurementPlanItemDemandLink.objects.create(
                procurement_plan_item=existing_item,
                demand_plan_item=demand_item,
                allocated_qty=pending,
            )
            # 更新采购明细的需求汇总数量和需采购数量
            existing_item.qty_needed_total += pending
            existing_item.qty_to_purchase += pending
            existing_item.save()
    else:
        max_line_no = plan.items.order_by("-line_no").values_list("line_no", flat=True).first() or 0
        new_item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=max_line_no + 1,
            material=material,
            discipline=discipline,
            qty_needed_total=pending,
            qty_from_stock=Decimal("0"),
            qty_to_purchase=pending,
            unit=unit,
        )
        ProcurementPlanItemDemandLink.objects.create(
            procurement_plan_item=new_item,
            demand_plan_item=demand_item,
            allocated_qty=pending,
        )


@login_required
def procurement_plan_update_group_no(request: HttpRequest, pk: int) -> HttpResponse:
    """修改集团系统采购计划编号（POST）。"""
    if request.method != "POST":
        return HttpResponseForbidden("仅支持 POST 请求")

    denied = _plan_write_gate(request.user)
    if denied is not None:
        return denied

    plan = _get_plan_for_request(request, pk)

    if not can_edit(request.user, plan):
        return HttpResponseForbidden("无权操作该采购计划（只能操作自己负责的）")

    from django.db import IntegrityError

    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        update_group_system_no,
    )

    group_no = request.POST.get("group_system_no", "").strip()
    try:
        update_group_system_no(plan, group_no, request.user)
    except ProcurementPlanError as e:
        return render(
            request,
            "procurement/plan_detail.html",
            {
                "plan": plan,
                "items_with_allocations": _build_items_with_allocations(plan),
                "can_edit": can_edit(request.user, plan),
                "is_keeper": _is_keeper(request.user),
                "error": str(e),
            },
        )
    except IntegrityError:
        return render(
            request,
            "procurement/plan_detail.html",
            {
                "plan": plan,
                "items_with_allocations": _build_items_with_allocations(plan),
                "can_edit": can_edit(request.user, plan),
                "is_keeper": _is_keeper(request.user),
                "error": "集团系统采购计划编号已被其他计划使用，请更换",
            },
        )

    if plan.is_draft:
        return redirect("procurement:plan_edit", pk=plan.id)
    return redirect("procurement:plan_detail", pk=plan.id)


@login_required
def procurement_plan_report(request: HttpRequest, pk: int) -> HttpResponse:
    """标记已上报（POST）。"""
    from django.db import IntegrityError

    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        mark_reported,
    )

    if request.method != "POST":
        return HttpResponseForbidden("仅支持 POST 请求")

    denied = _plan_write_gate(request.user)
    if denied is not None:
        return denied

    plan = _get_plan_for_request(request, pk)

    if not can_edit(request.user, plan):
        return HttpResponseForbidden("无权操作该采购计划（只能操作自己负责的）")

    if plan.status != ProcurementPlanStatus.DRAFT:
        items_with_allocations = _build_items_with_allocations(plan, include_max=True)
        return render(
            request,
            "procurement/plan_edit.html",
            {
                "plan": plan,
                "items_with_allocations": items_with_allocations,
                "error": "只有草稿状态的采购计划可以标记为已上报",
            },
        )

    group_system_no = request.POST.get("group_system_no", "").strip()
    try:
        mark_reported(plan, group_system_no=group_system_no, user=request.user)
    except ProcurementPlanError as e:
        items_with_allocations = _build_items_with_allocations(plan, include_max=True)
        return render(
            request,
            "procurement/plan_edit.html",
            {"plan": plan, "items_with_allocations": items_with_allocations, "error": str(e)},
        )
    except IntegrityError:
        items_with_allocations = _build_items_with_allocations(plan, include_max=True)
        return render(
            request,
            "procurement/plan_edit.html",
            {
                "plan": plan,
                "items_with_allocations": items_with_allocations,
                "error": "集团系统采购计划编号已被其他计划使用，请更换",
            },
        )

    return redirect("procurement:plan_detail", pk=plan.id)


@login_required
def procurement_plan_complete(request: HttpRequest, pk: int) -> HttpResponse:
    """标记已完成（POST）。"""
    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        mark_completed,
    )

    if request.method != "POST":
        return HttpResponseForbidden("仅支持 POST 请求")

    denied = _plan_write_gate(request.user)
    if denied is not None:
        return denied

    plan = _get_plan_for_request(request, pk)

    if not can_edit(request.user, plan):
        return HttpResponseForbidden("无权操作该采购计划（只能操作自己负责的）")

    try:
        mark_completed(plan, user=request.user)
    except ProcurementPlanError as e:
        items_with_allocations = _build_items_with_allocations(plan)
        return render(
            request,
            "procurement/plan_detail.html",
            {
                "plan": plan,
                "items_with_allocations": items_with_allocations,
                "can_edit": can_edit(request.user, plan),
                "is_keeper": _is_keeper(request.user),
                "error": str(e),
            },
        )

    return redirect("procurement:plan_detail", pk=plan.id)


@login_required
def procurement_plan_void(request: HttpRequest, pk: int) -> HttpResponse:
    """作废采购计划（POST）。"""
    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        void_plan,
    )

    if request.method != "POST":
        return HttpResponseForbidden("仅支持 POST 请求")

    denied = _plan_write_gate(request.user)
    if denied is not None:
        return denied

    plan = _get_plan_for_request(request, pk)

    if not can_edit(request.user, plan):
        return HttpResponseForbidden("无权操作该采购计划（只能操作自己负责的）")

    reason = request.POST.get("reason", "").strip()
    try:
        void_plan(plan, reason, request.user)
    except ProcurementPlanError as e:
        items_with_allocations = _build_items_with_allocations(plan)
        return render(
            request,
            "procurement/plan_detail.html",
            {
                "plan": plan,
                "items_with_allocations": items_with_allocations,
                "can_edit": can_edit(request.user, plan),
                "is_keeper": _is_keeper(request.user),
                "error": str(e),
            },
        )

    return redirect("procurement:plan_detail", pk=plan.id)


@login_required
def procurement_plan_delete(request: HttpRequest, pk: int) -> HttpResponse:
    """删除草稿（POST，调用 T10b delete_with_reason）。"""
    from apps.core.services.deletion import delete_with_reason

    if request.method != "POST":
        return HttpResponseForbidden("仅支持 POST 请求")

    denied = _plan_write_gate(request.user)
    if denied is not None:
        return denied

    plan = _get_plan_for_request(request, pk)

    if not can_edit(request.user, plan):
        return HttpResponseForbidden("无权操作该采购计划（只能操作自己负责的）")

    if plan.status != ProcurementPlanStatus.DRAFT:
        return HttpResponseForbidden("已上报、已完成或已作废的采购计划不可删除")

    reason = request.POST.get("reason", "").strip()
    try:
        delete_with_reason(plan, request.user, reason)
    except (ValueError, PermissionError) as e:
        items_with_allocations = _build_items_with_allocations(plan, include_max=True)
        return render(
            request,
            "procurement/plan_edit.html",
            {"plan": plan, "items_with_allocations": items_with_allocations, "error": str(e)},
        )

    return redirect("procurement:plan_list")


@login_required
def procurement_plan_export(request: HttpRequest, pk: int) -> HttpResponse:
    """导出采购计划 Excel。"""
    if not _can_view_module(request.user):
        return HttpResponseForbidden("无权查看采购计划")

    project = get_current_project(request)
    if _sees_all_projects(request.user):
        plan = get_object_or_404(ProcurementPlan, id=pk)
    else:
        plan = get_object_or_404(ProcurementPlan, id=pk, project=project)

    if not can_view(request.user, plan):
        raise Http404("无权导出该采购计划")

    from apps.procurement.services.excel_export import export_procurement_plan

    wb = export_procurement_plan(plan)

    import io

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    from urllib.parse import quote

    filename = f"采购计划_{plan.plan_no}.xlsx"
    response = HttpResponse(
        buffer.read(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(filename)}"
    return response


@login_required
def procurement_plan_new_draft(request: HttpRequest, staging_id: str) -> HttpResponse:
    """新建采购计划（未保存）编辑页。"""
    from apps.procurement.services.procurement_plan import (
        load_procurement_staging,
        prepare_unsaved_plan_context,
    )

    if not can_create(request.user, ProcurementPlan):
        return HttpResponseForbidden("无权新建采购计划（仅计划员可以新建）")

    project = get_current_project(request)
    if not project:
        return redirect("procurement:plan_new")

    staging_data = load_procurement_staging(staging_id, request.user, project)
    if staging_data is None:
        return redirect("procurement:plan_new")

    if request.method == "POST":
        return _handle_draft_save_post(request, staging_id, staging_data, project)

    context = prepare_unsaved_plan_context(staging_data, request.user, project)
    if context.get("error"):
        return render(
            request,
            "procurement/plan_select_demands.html",
            _get_select_demands_context([], False, None, request, project, error=context["error"]),
        )

    context.update(
        {
            "plan": None,
            "is_unsaved": True,
            "staging_id": staging_id,
            "can_edit": True,
            "is_keeper": _is_keeper(request.user),
        }
    )
    return render(request, "procurement/plan_edit.html", context)


def _handle_draft_save_post(request: HttpRequest, staging_id: str, staging_data: dict, project) -> HttpResponse:
    """保存未保存的采购计划草稿。"""
    from django.db import transaction

    from apps.procurement.services.procurement_plan import (
        ProcurementPlanError,
        cleanup_procurement_staging,
        create_procurement_plan_from_demands,
        save_plan_allocations,
    )

    demand_item_ids = staging_data["demand_item_ids"]
    remark = request.POST.get("plan_remark", "").strip()

    responsible = None
    responsible_id = staging_data.get("responsible_planner_id")
    if responsible_id:
        from django.contrib.auth.models import User

        responsible = User.objects.filter(pk=responsible_id).first()

    try:
        with transaction.atomic():
            plan = create_procurement_plan_from_demands(
                project=project,
                user=request.user,
                demand_item_ids=demand_item_ids,
                remark=remark,
                responsible_planner=responsible,
            )

            items_data = _parse_draft_form_to_items_data(request, plan)
            if items_data:
                save_plan_allocations(plan, items_data, request.user)

        cleanup_procurement_staging(staging_id, request.user)
        return redirect("procurement:plan_edit", pk=plan.id)

    except ProcurementPlanError as e:
        context = _rebuild_draft_context_with_error(request, staging_id, staging_data, project, str(e))
        return render(request, "procurement/plan_edit.html", context)


def _parse_draft_form_to_items_data(request: HttpRequest, plan) -> list[dict]:
    """解析未保存编辑页的表单数据为 items_data 格式。"""
    item_ids = request.POST.getlist("item_id")
    items_data = []

    for temp_id in item_ids:
        alloc_demand_item_ids = request.POST.getlist(f"alloc_demand_item_{temp_id}")
        alloc_qtys = request.POST.getlist(f"alloc_qty_{temp_id}")
        alloc_removes = request.POST.getlist(f"alloc_remove_{temp_id}")

        allocations = []
        for i, demand_item_id in enumerate(alloc_demand_item_ids):
            if str(i) in alloc_removes:
                continue
            if i < len(alloc_qtys) and alloc_qtys[i]:
                try:
                    qty = Decimal(alloc_qtys[i])
                    if qty > 0:
                        allocations.append(
                            {
                                "demand_plan_item_id": int(demand_item_id),
                                "allocated_qty": qty,
                            }
                        )
                except (InvalidOperation, ValueError):
                    continue

        if not allocations:
            continue

        from apps.planning.models import DemandPlanItem

        first_demand = DemandPlanItem.objects.get(pk=allocations[0]["demand_plan_item_id"])
        material = first_demand.material
        discipline = first_demand.demand_plan.team.discipline
        unit = first_demand.unit
        remark = request.POST.get(f"item_remark_{temp_id}", "").strip()

        items_data.append(
            {
                "material_id": material.pk,
                "discipline": discipline,
                "unit": unit,
                "remark": remark,
                "allocations": allocations,
            }
        )

    return items_data


def _rebuild_draft_context_with_error(
    request: HttpRequest, staging_id: str, staging_data: dict, project, error: str
) -> dict:
    """保存失败时重建编辑页上下文（保留用户修改）。"""
    from apps.procurement.services.procurement_plan import prepare_unsaved_plan_context

    context = prepare_unsaved_plan_context(staging_data, request.user, project)
    context.update(
        {
            "plan": None,
            "is_unsaved": True,
            "staging_id": staging_id,
            "can_edit": True,
            "is_keeper": _is_keeper(request.user),
            "error": error,
        }
    )
    return context


@login_required
def procurement_plan_filter_options_api(request):
    """采购计划列表 - 列筛选联动值列表 API。

    GET /procurement/api/plan-filter-options/?column=team&status=reported&...
    返回指定列的去重值列表，排除该列自身的筛选条件。
    """
    from django.db.models import Q
    from django.http import JsonResponse

    column = request.GET.get("column")
    valid_columns = {
        "plan_no",
        "status",
        "group_system_no",
        "demand_plan_no",
        "submitted_by",
        "team",
        "drawing",
        "material",
        "created_by",
        "responsible",
    }
    if not column or column not in valid_columns:
        return JsonResponse({"error": "invalid column"}, status=400)

    is_manager = _is_manager(request.user)
    project = get_current_project(request)
    if not project and not is_manager:
        return JsonResponse({"values": []})

    if _sees_all_projects(request.user):
        base_qs = visible_queryset(request.user, ProcurementPlan)
    else:
        base_qs = visible_queryset(request.user, ProcurementPlan).filter(project=project)

    filter_plan_nos = [v for v in request.GET.getlist("plan_no") if v]
    filter_statuses = [v for v in request.GET.getlist("status") if v]
    filter_group_nos = [v for v in request.GET.getlist("group_system_no") if v]
    filter_creators = [v for v in request.GET.getlist("created_by") if v]
    filter_responsibles = [v for v in request.GET.getlist("responsible") if v]
    filter_demand_plan_nos = [v for v in request.GET.getlist("demand_plan_no") if v]
    filter_submitters = [v for v in request.GET.getlist("submitted_by") if v]
    filter_teams = [v for v in request.GET.getlist("team") if v]
    filter_drawings = [v for v in request.GET.getlist("drawing") if v]
    filter_materials = [v for v in request.GET.getlist("material") if v]

    qs = base_qs
    if filter_plan_nos and column != "plan_no":
        qs = qs.filter(plan_no__in=filter_plan_nos)
    if filter_statuses and column != "status":
        qs = qs.filter(status__in=filter_statuses)
    if filter_group_nos and column != "group_system_no":
        qs = qs.filter(group_system_no__in=filter_group_nos)
    if filter_creators and column != "created_by":
        qs = qs.filter(created_by_id__in=filter_creators)
    if filter_responsibles and column != "responsible":
        qs = qs.filter(responsible_planner_id__in=filter_responsibles)

    demand_q = Q()
    if filter_demand_plan_nos and column != "demand_plan_no":
        demand_q |= Q(demand_plan_item__demand_plan__plan_no__in=filter_demand_plan_nos)
    if filter_submitters and column != "submitted_by":
        demand_q |= Q(demand_plan_item__demand_plan__submitted_by__in=filter_submitters)
    if filter_teams and column != "team":
        demand_q |= Q(demand_plan_item__demand_plan__team_id__in=[int(t) for t in filter_teams])
    if filter_drawings and column != "drawing":
        from apps.core.utils import drawing_filter_q

        demand_q |= drawing_filter_q(
            "demand_plan_item__demand_plan__drawing",
            "demand_plan_item__demand_plan__usage_location",
            filter_drawings,
        )
    if demand_q:
        from apps.procurement.models import ProcurementPlanItemDemandLink

        match_ids = set(
            ProcurementPlanItemDemandLink.objects.filter(
                demand_q,
                procurement_plan_item__procurement_plan__in=base_qs,
            ).values_list("procurement_plan_item__procurement_plan_id", flat=True)
        )
        qs = qs.filter(id__in=match_ids)

    if filter_materials and column != "material":
        mat_ids = set(
            ProcurementPlan.objects.filter(
                items__material_id__in=[int(m) for m in filter_materials],
                id__in=base_qs,
            ).values_list("id", flat=True)
        )
        qs = qs.filter(id__in=mat_ids)

    values = _extract_procurement_filter_values(qs, column, base_qs)
    return JsonResponse({"values": values})


def _extract_procurement_filter_values(qs, column, base_qs):
    from django.contrib.auth.models import User

    from apps.core.models import MaterialMaster
    from apps.planning.models import DemandPlan
    from apps.procurement.models import ProcurementPlanItemDemandLink

    if column == "plan_no":
        return [{"value": v, "label": v} for v in qs.values_list("plan_no", flat=True).distinct().order_by("-plan_no")]

    if column == "status":
        present_statuses = set(qs.values_list("status", flat=True).distinct())
        return [{"value": v, "label": label} for v, label in ProcurementPlanStatus.choices if v in present_statuses]

    if column == "group_system_no":
        nos = (
            qs.exclude(group_system_no="")
            .values_list("group_system_no", flat=True)
            .distinct()
            .order_by("group_system_no")
        )
        return [{"value": n, "label": n} for n in nos]

    if column == "created_by":
        user_ids = qs.values_list("created_by_id", flat=True).distinct()
        users = User.objects.filter(id__in=user_ids).order_by("username")
        return [{"value": str(u.id), "label": u.username} for u in users]

    if column == "responsible":
        user_ids = qs.values_list("responsible_planner_id", flat=True).distinct()
        users = User.objects.filter(id__in=user_ids).order_by("username")
        return [{"value": str(u.id), "label": u.username} for u in users]

    if column in ("demand_plan_no", "submitted_by", "team", "drawing"):
        link_dp_ids = (
            ProcurementPlanItemDemandLink.objects.filter(procurement_plan_item__procurement_plan__in=qs)
            .values_list("demand_plan_item__demand_plan_id", flat=True)
            .distinct()
        )
        dps = DemandPlan.objects.filter(id__in=link_dp_ids).select_related("team", "drawing")

        if column == "demand_plan_no":
            return [{"value": dp.plan_no, "label": dp.plan_no} for dp in dps.order_by("plan_no")]

        if column == "submitted_by":
            names = sorted({dp.submitted_by for dp in dps if dp.submitted_by})
            return [{"value": n, "label": n} for n in names]

        if column == "team":
            teams = sorted({dp.team for dp in dps if dp.team}, key=lambda t: t.team_name)
            return [{"value": str(t.id), "label": t.team_name} for t in teams]

        if column == "drawing":
            from apps.core.utils import drawing_options_from_plans

            return drawing_options_from_plans(dps)

    if column == "material":
        from apps.core.utils import format_material_display

        mat_ids = qs.values_list("items__material_id", flat=True).distinct()
        materials = (
            MaterialMaster.objects.filter(id__in=mat_ids).select_related("standard_reference").order_by("material_code")
        )
        result = []
        for m in materials:
            result.append({"value": str(m.id), "label": format_material_display(m)})
        return result

    return []


@login_required
@require_GET
def procurement_plan_source_attachments(request, pk):
    """采购计划来源需求计划的附件列表（只读，按需求计划编号分组）。"""
    from django.http import JsonResponse

    project = get_current_project(request)
    if not project:
        return JsonResponse({"groups": [], "total_count": 0})

    try:
        plan = ProcurementPlan.objects.get(pk=pk, project=project)
    except ProcurementPlan.DoesNotExist:
        raise Http404 from None

    if not can_view(request.user, plan):
        raise Http404

    from apps.attachments.models import Attachment
    from apps.planning.models import DemandPlanCancellation

    demand_item_ids = list(
        ProcurementPlanItemDemandLink.objects.filter(
            procurement_plan_item__procurement_plan=plan,
        ).values_list("demand_plan_item_id", flat=True)
    )

    if not demand_item_ids:
        return JsonResponse({"groups": [], "total_count": 0})

    from django.contrib.contenttypes.models import ContentType

    from apps.planning.models import DemandPlan, DemandPlanItem

    demand_plan_ids = list(
        DemandPlanItem.objects.filter(id__in=demand_item_ids).values_list("demand_plan_id", flat=True).distinct()
    )

    if not demand_plan_ids:
        return JsonResponse({"groups": [], "total_count": 0})

    demand_plans = {dp.id: dp for dp in DemandPlan.objects.filter(id__in=demand_plan_ids).select_related("team")}

    dp_content_type = ContentType.objects.get_for_model(DemandPlan)
    attachments = list(
        Attachment.objects.filter(
            content_type=dp_content_type,
            object_id__in=demand_plan_ids,
            is_deleted=False,
        )
        .select_related("uploaded_by")
        .order_by("object_id", "uploaded_at")
    )

    protected_group_ids = set()
    group_ids = {att.group_id for att in attachments if att.group_id and att.attachment_type == "change_evidence"}
    if group_ids:
        cancellations = DemandPlanCancellation.objects.filter(group_id__in=group_ids).order_by("record_date")
        cancellation_map = {c.group_id: c.record_date.strftime("%Y-%m-%d %H:%M") for c in cancellations}
        protected_group_ids = set(cancellation_map.keys())
    else:
        cancellation_map = {}

    groups_by_dp = {}
    for att in attachments:
        dp_id = att.object_id
        if dp_id not in groups_by_dp:
            dp = demand_plans.get(dp_id)
            if dp:
                groups_by_dp[dp_id] = {
                    "demand_plan_no": dp.plan_no,
                    "attachments": [],
                }

        if dp_id in groups_by_dp:
            is_evidence = att.group_id is not None and att.attachment_type == "change_evidence"
            is_protected = is_evidence and att.group_id in protected_group_ids
            groups_by_dp[dp_id]["attachments"].append(
                {
                    "id": att.pk,
                    "original_name": att.original_name,
                    "attachment_type_display": att.get_attachment_type_display(),
                    "uploaded_by": att.uploaded_by.get_username(),
                    "uploaded_at": att.uploaded_at.isoformat(),
                    "remark": att.remark,
                    "can_preview": att.mime_type in {"application/pdf", "image/jpeg", "image/png", "image/gif"},
                    "is_cancellation_evidence": is_protected,
                    "cancellation_date": cancellation_map.get(att.group_id, "") if is_protected else "",
                }
            )

    groups = sorted(groups_by_dp.values(), key=lambda g: g["demand_plan_no"])
    total_count = sum(len(g["attachments"]) for g in groups)

    return JsonResponse({"groups": groups, "total_count": total_count})
