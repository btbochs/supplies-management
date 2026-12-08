"""T5a: 采购计划视图"""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden, HttpResponseNotFound
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.services.deletion import delete_with_reason
from apps.core.services.roles import PLANNER, INFO_ADMIN, KEEPER
from apps.planning.models import DemandPlanItem
from apps.procurement.models import ProcurementPlan, ProcurementPlanItem, ProcurementPlanItemDemandLink
from apps.procurement.services.procurement_plan import (
    create_procurement_plan_from_demands,
    get_demand_items_with_allocation,
    mark_completed,
    mark_reported,
    save_plan_allocations,
    void_plan,
)


def user_can_edit(user) -> bool:
    """检查用户是否可以编辑采购计划"""
    return user.groups.filter(name__in=[PLANNER, INFO_ADMIN]).exists()


def user_can_view(user) -> bool:
    """检查用户是否可以查看采购计划"""
    return user.groups.filter(name__in=[PLANNER, INFO_ADMIN, KEEPER]).exists()


@login_required
def procurement_plan_list(request: HttpRequest) -> HttpResponse:
    """采购计划列表页"""
    if not user_can_view(request.user):
        return HttpResponseForbidden("无权访问采购计划")
    
    # 基础查询
    plans = ProcurementPlan.objects.select_related("created_by").order_by("-create_date")
    
    # 筛选
    plan_no = request.GET.get("plan_no", "").strip()
    if plan_no:
        plans = plans.filter(plan_no__icontains=plan_no)
    
    group_system_no = request.GET.get("group_system_no", "").strip()
    if group_system_no:
        plans = plans.filter(group_system_no__icontains=group_system_no)
    
    status = request.GET.get("status", "").strip()
    if status:
        plans = plans.filter(status=status)
    
    created_by = request.GET.get("created_by", "").strip()
    if created_by:
        plans = plans.filter(created_by__username=created_by)
    
    date_from = request.GET.get("date_from", "").strip()
    if date_from:
        try:
            date_from_obj = datetime.strptime(date_from, "%Y-%m-%d").date()
            plans = plans.filter(create_date__gte=date_from_obj)
        except ValueError:
            pass
    
    date_to = request.GET.get("date_to", "").strip()
    if date_to:
        try:
            date_to_obj = datetime.strptime(date_to, "%Y-%m-%d").date()
            plans = plans.filter(create_date__lte=date_to_obj)
        except ValueError:
            pass
    
    # 分页
    paginator = Paginator(plans, 50)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)
    
    # 获取创建人列表用于筛选
    creators = ProcurementPlan.objects.values_list("created_by__username", flat=True).distinct().order_by("created_by__username")
    
    context = {
        "page_obj": page_obj,
        "plan_no": plan_no,
        "group_system_no": group_system_no,
        "status": status,
        "created_by": created_by,
        "date_from": date_from,
        "date_to": date_to,
        "creators": creators,
        "can_edit": user_can_edit(request.user),
    }
    
    return render(request, "procurement/procurement_plan_list.html", context)


@login_required
def procurement_plan_select_demand(request: HttpRequest) -> HttpResponse:
    """选择需求计划明细页（新建采购计划）"""
    if not user_can_edit(request.user):
        return HttpResponseForbidden("无权创建采购计划")
    
    # 获取所有已提交的需求计划明细（带待汇总数量）
    demand_items = get_demand_items_with_allocation()
    
    # 筛选
    demand_plan_no = request.GET.get("demand_plan_no", "").strip()
    if demand_plan_no:
        demand_items = demand_items.filter(demand_plan__plan_no__icontains=demand_plan_no)
    
    team_name = request.GET.get("team_name", "").strip()
    if team_name:
        demand_items = demand_items.filter(demand_plan__team__name__icontains=team_name)
    
    discipline = request.GET.get("discipline", "").strip()
    if discipline:
        demand_items = demand_items.filter(demand_plan__team__discipline=discipline)
    
    drawing_no = request.GET.get("drawing_no", "").strip()
    if drawing_no:
        demand_items = demand_items.filter(demand_plan__drawing__drawing_no__icontains=drawing_no)
    
    material_keyword = request.GET.get("material_keyword", "").strip()
    if material_keyword:
        demand_items = demand_items.filter(
            material__name__icontains=material_keyword
        ) | demand_items.filter(
            material__spec__icontains=material_keyword
        ) | demand_items.filter(
            material__material_code__icontains=material_keyword
        )
    
    need_date_from = request.GET.get("need_date_from", "").strip()
    if need_date_from:
        try:
            need_date_from_obj = datetime.strptime(need_date_from, "%Y-%m-%d").date()
            demand_items = demand_items.filter(need_date__gte=need_date_from_obj)
        except ValueError:
            pass
    
    need_date_to = request.GET.get("need_date_to", "").strip()
    if need_date_to:
        try:
            need_date_to_obj = datetime.strptime(need_date_to, "%Y-%m-%d").date()
            demand_items = demand_items.filter(need_date__lte=need_date_to_obj)
        except ValueError:
            pass
    
    # 只保留有未分配数量的明细
    demand_items_with_pending = [
        item for item in demand_items 
        if item.pending_quantity > 0
    ]
    
    if request.method == "POST":
        # 处理表单提交
        selected_item_ids = request.POST.getlist("selected_items")
        
        if not selected_item_ids:
            messages.error(request, "请至少选择一个需求计划明细")
            return redirect("procurement:procurement_plan_select_demand")
        
        # 验证选中的明细
        selected_items = []
        errors = []
        
        for item_id in selected_item_ids:
            try:
                item = DemandPlanItem.objects.select_related(
                    "demand_plan", "demand_plan__team", "material"
                ).get(id=item_id)
                
                # 检查班组是否有专业
                if not item.demand_plan.team.discipline:
                    errors.append(f"{item.demand_plan.plan_no}: 班组未填写专业")
                    continue
                
                selected_items.append(item)
            except DemandPlanItem.DoesNotExist:
                errors.append(f"需求计划明细 ID {item_id} 不存在")
        
        if errors:
            for error in errors:
                messages.error(request, error)
            return redirect("procurement:procurement_plan_select_demand")
        
        # 创建采购计划
        try:
            plan = create_procurement_plan_from_demands(
                selected_items=selected_items,
                created_by=request.user
            )
            messages.success(request, f"采购计划 {plan.plan_no} 创建成功")
            return redirect("procurement:procurement_plan_edit", plan_id=plan.id)
        except Exception as e:
            messages.error(request, f"创建采购计划失败: {str(e)}")
            return redirect("procurement:procurement_plan_select_demand")
    
    context = {
        "demand_items": demand_items_with_pending,
        "demand_plan_no": demand_plan_no,
        "team_name": team_name,
        "discipline": discipline,
        "drawing_no": drawing_no,
        "material_keyword": material_keyword,
        "need_date_from": need_date_from,
        "need_date_to": need_date_to,
    }
    
    return render(request, "procurement/procurement_plan_select_demand.html", context)


@login_required
def procurement_plan_edit(request: HttpRequest, plan_id: int) -> HttpResponse:
    """编辑采购计划（草稿状态）"""
    if not user_can_edit(request.user):
        return HttpResponseForbidden("无权编辑采购计划")
    
    plan = get_object_or_404(ProcurementPlan, id=plan_id)
    
    if plan.status != "draft":
        messages.error(request, "只能编辑草稿状态的采购计划")
        return redirect("procurement:procurement_plan_detail", plan_id=plan.id)
    
    if request.method == "POST":
        action = request.POST.get("action")
        
        if action == "save":
            # 保存分配
            try:
                # 收集表单数据
                item_data = []
                item_ids = request.POST.getlist("item_id")
                
                for item_id in item_ids:
                    if not item_id:
                        continue
                    
                    plan_item = ProcurementPlanItem.objects.get(id=item_id, plan=plan)
                    
                    # 获取该明细的所有分配
                    allocation_data = []
                    demand_item_ids = request.POST.getlist(f"demand_item_id_{item_id}")
                    allocated_quantities = request.POST.getlist(f"allocated_qty_{item_id}")
                    removes = request.POST.getlist(f"remove_{item_id}")
                    
                    for idx, demand_item_id in enumerate(demand_item_ids):
                        if idx < len(allocated_quantities):
                            qty_str = allocated_quantities[idx]
                            remove = str(idx) in removes
                            
                            if not remove:
                                try:
                                    qty = Decimal(qty_str)
                                    if qty > 0:
                                        allocation_data.append({
                                            "demand_item_id": int(demand_item_id),
                                            "allocated_quantity": qty,
                                        })
                                except (ValueError, TypeError):
                                    pass
                    
                    item_data.append({
                        "plan_item_id": plan_item.id,
                        "allocations": allocation_data,
                    })
                
                # 保存分配
                with transaction.atomic():
                    save_plan_allocations(plan, item_data)
                
                messages.success(request, "采购计划保存成功")
                return redirect("procurement:procurement_plan_edit", plan_id=plan.id)
                
            except Exception as e:
                messages.error(request, f"保存失败: {str(e)}")
        
        elif action == "report":
            # 标记已上报
            group_system_no = request.POST.get("group_system_no", "").strip()
            
            try:
                mark_reported(plan, group_system_no)
                messages.success(request, "采购计划已标记为已上报")
                return redirect("procurement:procurement_plan_detail", plan_id=plan.id)
            except Exception as e:
                messages.error(request, f"标记已上报失败: {str(e)}")
    
    # 获取计划明细和分配
    plan_items = plan.items.select_related("material").order_by("line_no")
    
    items_with_allocations = []
    for item in plan_items:
        allocations = ProcurementPlanItemDemandLink.objects.filter(
            procurement_plan_item=item
        ).select_related("demand_plan_item", "demand_plan_item__demand_plan")
        
        items_with_allocations.append({
            "item": item,
            "allocations": allocations,
        })
    
    context = {
        "plan": plan,
        "items_with_allocations": items_with_allocations,
    }
    
    return render(request, "procurement/procurement_plan_edit.html", context)


@login_required
def procurement_plan_detail(request: HttpRequest, plan_id: int) -> HttpResponse:
    """采购计划详情页（只读）"""
    if not user_can_view(request.user):
        return HttpResponseForbidden("无权查看采购计划")
    
    plan = get_object_or_404(ProcurementPlan, id=plan_id)
    
    # 获取计划明细和分配
    plan_items = plan.items.select_related("material").order_by("line_no")
    
    items_with_allocations = []
    for item in plan_items:
        allocations = ProcurementPlanItemDemandLink.objects.filter(
            procurement_plan_item=item
        ).select_related("demand_plan_item", "demand_plan_item__demand_plan")
        
        items_with_allocations.append({
            "item": item,
            "allocations": allocations,
        })
    
    context = {
        "plan": plan,
        "items_with_allocations": items_with_allocations,
        "can_edit": user_can_edit(request.user),
    }
    
    return render(request, "procurement/procurement_plan_detail.html", context)


@login_required
def procurement_plan_add_demand(request: HttpRequest, plan_id: int) -> HttpResponse:
    """添加更多需求计划明细到现有采购计划"""
    if not user_can_edit(request.user):
        return HttpResponseForbidden("无权编辑采购计划")
    
    plan = get_object_or_404(ProcurementPlan, id=plan_id)
    
    if plan.status != "draft":
        messages.error(request, "只能编辑草稿状态的采购计划")
        return redirect("procurement:procurement_plan_detail", plan_id=plan.id)
    
    # 获取所有已提交的需求计划明细（带待汇总数量）
    demand_items = get_demand_items_with_allocation()
    
    # 筛选（与 select_demand 相同）
    demand_plan_no = request.GET.get("demand_plan_no", "").strip()
    if demand_plan_no:
        demand_items = demand_items.filter(demand_plan__plan_no__icontains=demand_plan_no)
    
    team_name = request.GET.get("team_name", "").strip()
    if team_name:
        demand_items = demand_items.filter(demand_plan__team__name__icontains=team_name)
    
    discipline = request.GET.get("discipline", "").strip()
    if discipline:
        demand_items = demand_items.filter(demand_plan__team__discipline=discipline)
    
    drawing_no = request.GET.get("drawing_no", "").strip()
    if drawing_no:
        demand_items = demand_items.filter(demand_plan__drawing__drawing_no__icontains=drawing_no)
    
    material_keyword = request.GET.get("material_keyword", "").strip()
    if material_keyword:
        demand_items = demand_items.filter(
            material__name__icontains=material_keyword
        ) | demand_items.filter(
            material__spec__icontains=material_keyword
        ) | demand_items.filter(
            material__material_code__icontains=material_keyword
        )
    
    need_date_from = request.GET.get("need_date_from", "").strip()
    if need_date_from:
        try:
            need_date_from_obj = datetime.strptime(need_date_from, "%Y-%m-%d").date()
            demand_items = demand_items.filter(need_date__gte=need_date_from_obj)
        except ValueError:
            pass
    
    need_date_to = request.GET.get("need_date_to", "").strip()
    if need_date_to:
        try:
            need_date_to_obj = datetime.strptime(need_date_to, "%Y-%m-%d").date()
            demand_items = demand_items.filter(need_date__lte=need_date_to_obj)
        except ValueError:
            pass
    
    # 只保留有未分配数量的明细
    demand_items_with_pending = [
        item for item in demand_items 
        if item.pending_quantity > 0
    ]
    
    if request.method == "POST":
        # 处理表单提交
        selected_item_ids = request.POST.getlist("selected_items")
        
        if not selected_item_ids:
            messages.error(request, "请至少选择一个需求计划明细")
            return redirect("procurement:procurement_plan_add_demand", plan_id=plan.id)
        
        # 验证选中的明细
        selected_items = []
        errors = []
        
        for item_id in selected_item_ids:
            try:
                item = DemandPlanItem.objects.select_related(
                    "demand_plan", "demand_plan__team", "material"
                ).get(id=item_id)
                
                # 检查班组是否有专业
                if not item.demand_plan.team.discipline:
                    errors.append(f"{item.demand_plan.plan_no}: 班组未填写专业")
                    continue
                
                selected_items.append(item)
            except DemandPlanItem.DoesNotExist:
                errors.append(f"需求计划明细 ID {item_id} 不存在")
        
        if errors:
            for error in errors:
                messages.error(request, error)
            return redirect("procurement:procurement_plan_add_demand", plan_id=plan.id)
        
        # 添加到现有采购计划
        try:
            # 这里需要实现添加到现有计划的逻辑
            # 暂时使用创建新计划的逻辑，后续需要修改
            from apps.procurement.services.procurement_plan import add_demand_items_to_plan
            add_demand_items_to_plan(plan, selected_items)
            
            messages.success(request, f"已添加 {len(selected_items)} 个需求计划明细")
            return redirect("procurement:procurement_plan_edit", plan_id=plan.id)
        except Exception as e:
            messages.error(request, f"添加失败: {str(e)}")
            return redirect("procurement:procurement_plan_add_demand", plan_id=plan.id)
    
    context = {
        "plan": plan,
        "demand_items": demand_items_with_pending,
        "demand_plan_no": demand_plan_no,
        "team_name": team_name,
        "discipline": discipline,
        "drawing_no": drawing_no,
        "material_keyword": material_keyword,
        "need_date_from": need_date_from,
        "need_date_to": need_date_to,
    }
    
    return render(request, "procurement/procurement_plan_add_demand.html", context)


@login_required
@require_POST
def procurement_plan_complete(request: HttpRequest, plan_id: int) -> HttpResponse:
    """标记采购计划为已完成"""
    if not user_can_edit(request.user):
        return HttpResponseForbidden("无权操作采购计划")
    
    plan = get_object_or_404(ProcurementPlan, id=plan_id)
    
    try:
        mark_completed(plan)
        messages.success(request, "采购计划已标记为已完成")
    except Exception as e:
        messages.error(request, f"标记已完成失败: {str(e)}")
    
    return redirect("procurement:procurement_plan_detail", plan_id=plan.id)


@login_required
@require_POST
def procurement_plan_void(request: HttpRequest, plan_id: int) -> HttpResponse:
    """作废采购计划"""
    if not user_can_edit(request.user):
        return HttpResponseForbidden("无权操作采购计划")
    
    plan = get_object_or_404(ProcurementPlan, id=plan_id)
    
    void_reason = request.POST.get("void_reason", "").strip()
    
    if not void_reason:
        messages.error(request, "作废原因不能为空")
        return redirect("procurement:procurement_plan_detail", plan_id=plan.id)
    
    try:
        void_plan(plan, void_reason)
        messages.success(request, "采购计划已作废")
    except Exception as e:
        messages.error(request, f"作废失败: {str(e)}")
    
    return redirect("procurement:procurement_plan_detail", plan_id=plan.id)


@login_required
@require_POST
def procurement_plan_delete(request: HttpRequest, plan_id: int) -> HttpResponse:
    """删除采购计划草稿（使用 T10b 删除机制）"""
    if not user_can_edit(request.user):
        return HttpResponseForbidden("无权删除采购计划")
    
    plan = get_object_or_404(ProcurementPlan, id=plan_id)
    
    if plan.status != "draft":
        messages.error(request, "只能删除草稿状态的采购计划")
        return redirect("procurement:procurement_plan_detail", plan_id=plan.id)
    
    delete_reason = request.POST.get("delete_reason", "").strip()
    
    if not delete_reason:
        messages.error(request, "删除原因不能为空")
        return redirect("procurement:procurement_plan_edit", plan_id=plan.id)
    
    try:
        delete_with_reason(plan, request.user, delete_reason)
        messages.success(request, "采购计划已删除")
        return redirect("procurement:procurement_plan_list")
    except Exception as e:
        messages.error(request, f"删除失败: {str(e)}")
        return redirect("procurement:procurement_plan_edit", plan_id=plan.id)


@login_required
def procurement_plan_export(request: HttpRequest, plan_id: int) -> HttpResponse:
    """导出采购计划为 Excel"""
    if not user_can_view(request.user):
        return HttpResponseForbidden("无权导出采购计划")
    
    plan = get_object_or_404(ProcurementPlan, id=plan_id)
    
    try:
        from apps.procurement.services.export_excel import export_procurement_plan_to_excel
        
        excel_file = export_procurement_plan_to_excel(plan)
        
        response = HttpResponse(
            excel_file,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        response["Content-Disposition"] = f'attachment; filename="采购计划_{plan.plan_no}.xlsx"'
        
        return response
    except Exception as e:
        messages.error(request, f"导出失败: {str(e)}")
        return redirect("procurement:procurement_plan_detail", plan_id=plan.id)
