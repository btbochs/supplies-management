"""
任务 B：追加来源数量错误测试

Bug 场景：
1. 一条需求明细数量 3
2. 第一次建采购计划，纳入数量改成 2 并保存（待汇总应该剩 1）
3. 再用"从需求计划添加"追加这条需求剩下的 1
4. 期望：这条需求在本计划里的纳入数量总计 3，需求汇总 3、需采购 3
5. 实际：页面显示 5，而且可以保存
"""
from datetime import date
from decimal import Decimal

import pytest
from django.db.models import Sum
from django.urls import reverse

from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan
from apps.procurement.models import ProcurementPlan, ProcurementPlanItem, ProcurementPlanItemDemandLink


def print_database_state(test_name: str, demand_item_id: int, plan_id: int):
    """打印数据库状态，用于调试"""
    print(f"\n{'='*60}")
    print(f"{test_name} - 数据库状态")
    print(f"{'='*60}")
    
    # 查询所有相关的 ProcurementPlanItemDemandLink
    links = ProcurementPlanItemDemandLink.objects.filter(
        demand_plan_item_id=demand_item_id
    ).select_related('procurement_plan_item', 'procurement_plan_item__procurement_plan')
    
    print(f"\nProcurementPlanItemDemandLink 记录（需求明细 ID={demand_item_id}）：")
    for link in links:
        print(f"  - Link ID={link.id}, "
              f"采购明细 ID={link.procurement_plan_item_id}, "
              f"采购计划 ID={link.procurement_plan_item.procurement_plan.id}, "
              f"纳入数量={link.allocated_qty}")
    
    # 查询本计划的 ProcurementPlanItem
    items = ProcurementPlanItem.objects.filter(
        procurement_plan_id=plan_id,
        demand_links__demand_plan_item_id=demand_item_id
    ).distinct()
    
    print(f"\n本计划（ID={plan_id}）的 ProcurementPlanItem：")
    for item in items:
        print(f"  - Item ID={item.id}, "
              f"需求汇总数量={item.qty_needed_total}, "
              f"需采购数量={item.qty_to_purchase}")
    print(f"{'='*60}\n")


@pytest.fixture
def demand_plan_with_items_3(project, team_civil, drawing, planner_user, material):
    """已提交的需求计划，含一条数量3的明细。"""
    plan = DemandPlan.objects.create(
        project=project,
        team=team_civil,
        drawing=drawing,
        submitted_by="张三",
        entered_by=planner_user,
    )
    # 创建数量为3的明细
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=Decimal("3"),
        unit="米",
        need_date=date(2026, 12, 1),
    )
    submit_plan(plan, planner_user)
    return plan


@pytest.mark.django_db
class TestAppendQuantityBug:
    """测试追加来源时的数量计算错误"""

    def test_append_same_demand_item_accumulates(
        self, client, planner_user, project, demand_plan_with_items_3
    ):
        """
        核心测试：同一条需求明细在同一份采购计划里只能有一条纳入记录
        
        步骤：
        1. 需求明细数量 3
        2. 创建采购计划，默认全额纳入3，然后修改为2并保存
        3. 追加来源，纳入剩余的 1
        4. 验证：本计划的纳入数量总计 3，需求汇总 3，需采购 3
        """
        # 准备数据：需求明细数量 3
        demand_plan = demand_plan_with_items_3
        demand_item = demand_plan.items.first()
        assert demand_item.qty == Decimal('3')
        
        # 第一次：创建采购计划（两阶段流程）
        client.force_login(planner_user)
        session = client.session
        session['current_project_id'] = project.id
        session.save()
        
        # 阶段1：选择需求，重定向到临时编辑页
        response = client.post(
            reverse('procurement:plan_new'),
            {'selected_items': [demand_item.id]}
        )
        assert response.status_code == 302
        staging_url = response.url
        
        # 阶段2：保存计划
        response = client.post(staging_url)
        assert response.status_code == 302
        
        # 获取创建的采购计划
        plan = ProcurementPlan.objects.filter(project=project).first()
        assert plan is not None
        
        # 验证第一次保存后的状态
        links = ProcurementPlanItemDemandLink.objects.filter(
            demand_plan_item=demand_item,
            procurement_plan_item__procurement_plan=plan
        )
        assert links.count() == 1, "应该只有 1 条纳入记录"
        assert links.first().allocated_qty == Decimal('3'), "默认全额纳入，应该是 3"
        
        # 手动修改纳入数量为 2（模拟用户在编辑页修改）
        link = links.first()
        link.allocated_qty = Decimal('2')
        link.save()
        
        # 更新 ProcurementPlanItem
        item = plan.items.first()
        item.qty_needed_total = Decimal('2')
        item.qty_to_purchase = Decimal('2')
        item.save()
        
        # 验证待汇总数量
        # 需求数量 3 - 已纳入 2 = 待汇总 1
        allocated_total = ProcurementPlanItemDemandLink.objects.filter(
            demand_plan_item=demand_item,
            procurement_plan_item__procurement_plan__status__in=['draft', 'submitted']
        ).aggregate(total=Sum('allocated_qty'))['total'] or Decimal('0')
        pending = demand_item.qty - allocated_total
        assert pending == Decimal('1'), f"待汇总应该是 1，实际是 {pending}"
        
        # 第二次：追加来源
        response = client.post(
            reverse('procurement:plan_add', args=[plan.id]),
            {'selected_items': [demand_item.id]}
        )
        assert response.status_code == 302
        
        # 验证：应该仍然只有 1 条纳入记录（不是 2 条）
        links = ProcurementPlanItemDemandLink.objects.filter(
            demand_plan_item=demand_item,
            procurement_plan_item__procurement_plan=plan
        )
        link_count = links.count()
        
        if link_count > 1:
            print(f"\n❌ BUG 复现：纳入了 {link_count} 条记录，应该是 1 条！")
            print("所有纳入记录：")
            for lnk in links:
                print(f"  - Link ID={lnk.id}, allocated_qty={lnk.allocated_qty}")
        
        assert link_count == 1, f"应该只有 1 条纳入记录，实际有 {link_count} 条"
        
        # 验证：纳入数量总计应该是 3（2 + 1）
        total_allocated = sum(link.allocated_qty for link in links)
        assert total_allocated == Decimal('3'), f"纳入数量总计应该是 3，实际是 {total_allocated}"
        
        # 验证：需求汇总数量和需采购数量应该是 3
        item.refresh_from_db()
        assert item.qty_needed_total == Decimal('3'), f"需求汇总数量应该是 3，实际是 {item.qty_needed_total}"
        assert item.qty_to_purchase == Decimal('3'), f"需采购数量应该是 3，实际是 {item.qty_to_purchase}"

    def test_append_page_shows_correct_pending(
        self, client, planner_user, project, demand_plan_with_items_3
    ):
        """
        追加页上，一条需求的"待汇总"应该等于：
        需求数量 − 所有未作废采购计划（包括本计划自己）的纳入数量之和
        """
        demand_plan = demand_plan_with_items_3
        demand_item = demand_plan.items.first()
        assert demand_item.qty == Decimal('3')
        
        # 创建采购计划（两阶段流程）
        client.force_login(planner_user)
        session = client.session
        session['current_project_id'] = project.id
        session.save()
        
        # 阶段1：选择需求
        response = client.post(
            reverse('procurement:plan_new'),
            {'selected_items': [demand_item.id]}
        )
        assert response.status_code == 302
        staging_url = response.url
        
        # 阶段2：保存计划
        response = client.post(staging_url)
        assert response.status_code == 302
        
        plan = ProcurementPlan.objects.filter(project=project).first()
        
        # 修改纳入数量为 2
        link = ProcurementPlanItemDemandLink.objects.filter(
            demand_plan_item=demand_item,
            procurement_plan_item__procurement_plan=plan
        ).first()
        link.allocated_qty = Decimal('2')
        link.save()
        
        # 访问追加页
        response = client.get(reverse('procurement:plan_add', args=[plan.id]))
        assert response.status_code == 200
        
        # 检查上下文中这条需求的待汇总数量
        context = response.context
        pending_items = context.get('pending_items', [])
        
        # 找到这条需求
        target_item = None
        for item in pending_items:
            if item['demand_item'].id == demand_item.id:
                target_item = item
                break
        
        if target_item:
            pending = target_item.get('qty_pending')
            print(f"\n追加页显示的待汇总数量：{pending}")
            assert pending == Decimal('1'), f"待汇总应该是 1（3-2），实际是 {pending}"
        else:
            # 如果没有显示这条需求，可能是因为待汇总为 0 被过滤了
            # 但这里应该是 1，所以应该显示
            print("\n❌ BUG：追加页没有显示这条需求！")
            pytest.fail("追加页应该显示这条待汇总数量为 1 的需求")

    def test_save_rejects_over_allocation(
        self, client, planner_user, project, demand_plan_with_items_3
    ):
        """
        保存时，如果纳入数量之和超过需求数量，服务端必须拒绝
        """
        demand_plan = demand_plan_with_items_3
        demand_item = demand_plan.items.first()
        assert demand_item.qty == Decimal('3')
        
        # 第一步：选择需求，进入未保存草稿页
        client.force_login(planner_user)
        session = client.session
        session['current_project_id'] = project.id
        session.save()
        
        response = client.post(
            reverse('procurement:plan_new'),
            {'selected_items': [demand_item.id]}
        )
        
        # 应该重定向到未保存草稿页
        assert response.status_code == 302
        assert '/plan/new/draft/' in response.url
        
        # 第二步：保存草稿
        response = client.post(response.url)
        
        # 应该重定向到编辑页
        assert response.status_code == 302
        assert '/plan/edit/' in response.url
        
        plan = ProcurementPlan.objects.filter(project=project).first()
        assert plan is not None
        
        # 第三步：尝试保存一个超过需求数量的纳入数量（比如 5）
        # 这应该被拒绝
        response = client.post(
            reverse('procurement:plan_edit', args=[plan.id]),
            {
                'plan_no': plan.plan_no,
                'remark': '',
                f'item_{demand_item.id}_allocated_qty': '5',  # 超过需求数量 3
            }
        )
        
        # 应该显示错误信息，不应该保存成功
        if response.status_code == 302:
            # 如果重定向了，检查数据库
            link = ProcurementPlanItemDemandLink.objects.filter(
                demand_plan_item=demand_item,
                procurement_plan_item__procurement_plan=plan
            ).first()
            
            if link.allocated_qty == Decimal('5'):
                print("\n❌ BUG：服务端允许保存超过需求数量的纳入数量！")
                pytest.fail("服务端应该拒绝超过需求数量的纳入数量")
        else:
            # 应该显示错误信息
            assert '超过' in response.content.decode('utf-8') or 'error' in response.content.decode('utf-8').lower()
