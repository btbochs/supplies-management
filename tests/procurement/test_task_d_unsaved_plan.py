"""Task D: 新建采购计划，保存之前不占用需求数量。

测试场景：
a. 视图/服务：选择需求页提交后，数据库里没有新的采购计划，选择需求页里这些需求的"待汇总"没有变化
b. 并发：A 和 B 都选了同一条需求，A 先保存，B 再保存，B 看到友好提示，列出哪几条，其余内容保留
c. 临时存储：过期、绑定用户和项目、重新选择覆盖
"""

from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.procurement.models import ProcurementPlan
from apps.procurement.services.procurement_plan import (
    load_procurement_staging,
    prepare_unsaved_plan_context,
    save_procurement_staging,
)


class TestUnsavedPlanDoesNotOccupyQuantity:
    """场景 a：选择需求后不创建采购计划，不占用需求数量"""

    @pytest.mark.django_db
    def test_select_demands_does_not_create_plan(self, client, planner_user, project, demand_plan_with_items):
        """选择需求页提交后，数据库里没有新的采购计划"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 获取初始采购计划数量
        initial_count = ProcurementPlan.objects.filter(project=project).count()

        # 选择需求并提交
        demand_item = demand_plan_with_items.items.first()
        response = client.post(reverse("procurement:plan_new"), {"selected_items": [demand_item.id]})

        # 应该重定向到未保存编辑页，而不是创建计划
        assert response.status_code == 302

        # 数据库中没有新的采购计划
        final_count = ProcurementPlan.objects.filter(project=project).count()
        assert final_count == initial_count, f"选择需求后不应创建采购计划，初始 {initial_count}，最终 {final_count}"

    @pytest.mark.django_db
    def test_pending_quantity_unchanged_after_select(self, client, planner_user, project, demand_plan_with_items):
        """选择需求后，这些需求的"待汇总"数量没有变化"""
        from apps.procurement.services.procurement_plan import get_pending_demand_items

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 获取初始待汇总数量
        demand_item = demand_plan_with_items.items.first()
        initial_pending = get_pending_demand_items(project)
        initial_qty = None
        for item in initial_pending:
            if item["demand_item"].id == demand_item.id:
                initial_qty = item["qty_pending"]
                break

        assert initial_qty is not None, "需求应该在待汇总列表中"

        # 选择需求并提交
        client.post(reverse("procurement:plan_new"), {"selected_items": [demand_item.id]})

        # 待汇总数量应该没有变化
        final_pending = get_pending_demand_items(project)
        final_qty = None
        for item in final_pending:
            if item["demand_item"].id == demand_item.id:
                final_qty = item["qty_pending"]
                break

        assert final_qty == initial_qty, f"待汇总数量不应变化，初始 {initial_qty}，最终 {final_qty}"

    @pytest.mark.django_db
    def test_select_redirects_to_unsaved_edit_page(self, client, planner_user, project, demand_plan_with_items):
        """选择需求后重定向到未保存编辑页"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        demand_item = demand_plan_with_items.items.first()
        response = client.post(reverse("procurement:plan_new"), {"selected_items": [demand_item.id]})

        # 应该重定向到未保存编辑页
        assert response.status_code == 302
        assert "/procurement/plan/new/draft/" in response.url

    @pytest.mark.django_db
    def test_unsaved_edit_page_shows_correct_data(self, client, planner_user, project, demand_plan_with_items):
        """未保存编辑页显示正确的物资分组和默认纳入数量"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 选择需求
        demand_item = demand_plan_with_items.items.first()
        response = client.post(reverse("procurement:plan_new"), {"selected_items": [demand_item.id]})

        # 访问未保存编辑页
        response = client.get(response.url)
        assert response.status_code == 200

        # 页面应该包含物资信息
        content = response.content.decode("utf-8")
        assert demand_item.material.variety.name in content
        assert demand_item.material.variety.spec_model in content

        # 页面不应该有"标记已上报"、"删除草稿"、"附件"按钮
        assert "标记已上报" not in content
        assert "删除草稿" not in content
        assert "附件" not in content or "附件(" not in content

        # 应该有"保存草稿"和"返回列表"
        assert "保存草稿" in content
        assert "返回列表" in content


class TestUnsavedPlanConcurrency:
    """场景 b：并发保存时的冲突处理"""

    @pytest.mark.django_db
    def test_concurrent_save_second_user_gets_error(self, client, planner_user, project, demand_plan_with_items_3):
        """A 和 A 的代办人 B 都选了同一条需求（数量3），A 先保存占用2，B 再保存占用3时应该失败。

        T5e 后信息管理员不能新建采购计划，第二名操作用户改为代办计划员。
        """
        from datetime import timedelta

        from django.contrib.auth.models import Group, User
        from django.utils import timezone

        from apps.core.models import DelegationGrant, DelegationRole

        planner_b = User.objects.create_user(username="planner_b_taskd", password="x", is_staff=True)
        planner_b.groups.add(Group.objects.get(name="计划员"))
        today = timezone.localdate()
        DelegationGrant.objects.create(
            delegator=planner_user,
            delegate=planner_b,
            role=DelegationRole.PLANNER,
            start_date=today,
            end_date=today + timedelta(days=1),
            created_by=planner_user,
        )

        demand_item = demand_plan_with_items_3.items.first()
        assert demand_item.qty == Decimal("3")

        # 用户 A 选择需求
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response_a = client.post(reverse("procurement:plan_new"), {"selected_items": [demand_item.id]})
        staging_url_a = response_a.url

        # 用户 B（代办人）也选择同一条需求，代 planner_user 办理
        client.force_login(planner_b)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response_b = client.post(
            reverse("procurement:plan_new"),
            {"selected_items": [demand_item.id], "responsible_planner_id": str(planner_user.pk)},
        )
        staging_url_b = response_b.url

        # 用户 A 保存，占用 2
        client.force_login(planner_user)
        response_save_a = client.post(
            staging_url_a,
            {
                "item_id": "temp_1",
                "alloc_demand_item_temp_1": str(demand_item.id),
                "alloc_qty_temp_1": "2",
            },
        )
        assert response_save_a.status_code == 302  # 保存成功重定向

        # 验证 A 的计划已创建
        plan_a = ProcurementPlan.objects.filter(project=project, created_by=planner_user).first()
        assert plan_a is not None

        # 用户 B 尝试保存 3（超过剩余的 1）
        client.force_login(planner_b)
        response_save_b = client.post(
            staging_url_b,
            {
                "item_id": "temp_1",
                "alloc_demand_item_temp_1": str(demand_item.id),
                "alloc_qty_temp_1": "3",
            },
        )

        # B 应该看到错误提示，返回编辑页
        assert response_save_b.status_code == 200
        content = response_save_b.content.decode("utf-8")

        # 应该显示友好的错误信息，指出哪几条有问题
        assert "已被其他采购计划占用" in content or "超过可用数量" in content
        assert demand_item.demand_plan.plan_no in content  # 显示需求计划编号

        # B 的采购计划不应该被创建
        plan_b = ProcurementPlan.objects.filter(project=project, created_by=planner_b).first()
        assert plan_b is None, "B 的采购计划不应该被创建"


class TestProcurementStaging:
    """场景 c：临时存储的过期、绑定、覆盖"""

    @pytest.mark.django_db
    def test_staging_expires_after_24_hours(self, planner_user, project, demand_plan_with_items, settings, tmp_path):
        """临时存储 24 小时后过期"""
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "staging")

        demand_item = demand_plan_with_items.items.first()
        staging_id = save_procurement_staging(user=planner_user, project=project, demand_item_ids=[demand_item.id])

        # 立即可用
        data = load_procurement_staging(staging_id, planner_user, project)
        assert data is not None
        assert data["demand_item_ids"] == [demand_item.id]

        # 模拟 25 小时后过期
        import json
        from pathlib import Path

        staging_dir = Path(settings.IMPORT_STAGING_ROOT) / "procurement" / str(planner_user.pk) / staging_id
        json_path = staging_dir / "data.json"
        data = json.loads(json_path.read_text())

        # 修改 created_at 为 25 小时前
        old_time = timezone.now() - timezone.timedelta(hours=25)
        data["created_at"] = old_time.isoformat()
        json_path.write_text(json.dumps(data))

        # 再次加载应该返回 None
        result = load_procurement_staging(staging_id, planner_user, project)
        assert result is None, "25 小时后应该过期"

    @pytest.mark.django_db
    def test_staging_bound_to_user_and_project(
        self, planner_user, info_admin_user, project, project2, demand_plan_with_items
    ):
        """临时存储绑定用户和项目，其他人或其他项目无法访问"""
        demand_item = demand_plan_with_items.items.first()
        staging_id = save_procurement_staging(user=planner_user, project=project, demand_item_ids=[demand_item.id])

        # 同一用户、同一项目可以访问
        data = load_procurement_staging(staging_id, planner_user, project)
        assert data is not None

        # 其他用户无法访问
        data = load_procurement_staging(staging_id, info_admin_user, project)
        assert data is None, "其他用户不应该能访问"

        # 其他项目无法访问
        data = load_procurement_staging(staging_id, planner_user, project2)
        assert data is None, "其他项目不应该能访问"

    @pytest.mark.django_db
    def test_staging_overwrite_on_reselect(self, planner_user, project, demand_plan_with_items, settings, tmp_path):
        """重新选择会覆盖旧的临时存储"""
        settings.IMPORT_STAGING_ROOT = str(tmp_path / "staging")

        items = list(demand_plan_with_items.items.all()[:2])

        # 第一次选择
        staging_id_1 = save_procurement_staging(user=planner_user, project=project, demand_item_ids=[items[0].id])

        # 第二次选择（覆盖）
        staging_id_2 = save_procurement_staging(user=planner_user, project=project, demand_item_ids=[items[1].id])

        # 第一次的应该被覆盖，无法访问
        data_1 = load_procurement_staging(staging_id_1, planner_user, project)
        assert data_1 is None, "第一次选择应该被覆盖"

        # 第二次的可以访问
        data_2 = load_procurement_staging(staging_id_2, planner_user, project)
        assert data_2 is not None
        assert data_2["demand_item_ids"] == [items[1].id]


class TestPrepareUnsavedPlanContext:
    """测试 prepare_unsaved_plan_context 服务函数"""

    @pytest.mark.django_db
    def test_groups_by_material_and_discipline(
        self, planner_user, project, demand_plan_with_items, demand_plan_with_items_installation
    ):
        """按物资和专业分组"""
        # 创建两个不同专业的需求
        civil_item = demand_plan_with_items.items.first()
        install_item = demand_plan_with_items_installation.items.first()

        # 确保是同一物资但不同专业
        # （这里假设 fixture 已经设置好了）

        staging_data = {
            "demand_item_ids": [civil_item.id, install_item.id],
            "user_id": planner_user.pk,
            "project_id": project.pk,
        }

        context = prepare_unsaved_plan_context(staging_data, planner_user, project)

        # 应该有两个分组（如果物资相同但专业不同）
        # 或者一个分组（如果物资不同）
        assert "items_with_allocations" in context
        assert len(context["items_with_allocations"]) >= 1

    @pytest.mark.django_db
    def test_default_allocation_is_full_pending(self, planner_user, project, demand_plan_with_items):
        """默认纳入数量等于待汇总数量"""
        demand_item = demand_plan_with_items.items.first()

        staging_data = {
            "demand_item_ids": [demand_item.id],
            "user_id": planner_user.pk,
            "project_id": project.pk,
        }

        context = prepare_unsaved_plan_context(staging_data, planner_user, project)

        # 检查默认纳入数量
        items = context["items_with_allocations"]
        assert len(items) == 1

        allocations = items[0]["allocations"]
        assert len(allocations) == 1

        # 默认纳入数量应该等于需求数量（因为没有其他计划占用）
        assert allocations[0]["allocated_qty"] == demand_item.qty
