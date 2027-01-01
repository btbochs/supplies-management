"""T5a: 采购计划视图测试"""

import re

import pytest
from django.urls import reverse

from apps.procurement.models import ProcurementPlan, ProcurementPlanStatus


def _tbody(content: str) -> str:
    """提取 <tbody> 内容，避免匹配到筛选面板的选项值。"""
    m = re.search(r"<tbody>(.*?)</tbody>", content, re.DOTALL)
    return m.group(1) if m else ""


@pytest.mark.django_db
class TestProcurementPlanListView:
    """列表页测试"""

    def test_planner_can_access_list_page(self, client, planner_user, project):
        """计划员可以访问列表页"""
        client.force_login(planner_user)
        # 设置当前项目
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_list"))
        assert response.status_code == 200

    def test_info_admin_can_access_list_page(self, client, info_admin_user, project):
        """信息管理员可以访问列表页"""
        client.force_login(info_admin_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_list"))
        assert response.status_code == 200

    def test_keeper_can_access_list_page(self, client, keeper_user, project):
        """仓库管理员可以访问列表页"""
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_list"))
        assert response.status_code == 200

    def test_unauthenticated_user_redirected_to_login(self, client):
        """未登录用户重定向到登录页"""
        response = client.get(reverse("procurement:plan_list"))
        assert response.status_code == 302
        assert "/login/" in response.url

    def test_list_shows_only_current_project_plans(self, client, planner_user, project, project2, material, user):
        """列表页只显示当前项目的采购计划"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan1 = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED, group_system_no="JT-001"
        )

        plan2 = ProcurementPlan.objects.create(
            project=project2, created_by=planner_user, status=ProcurementPlanStatus.REPORTED, group_system_no="JT-002"
        )

        response = client.get(reverse("procurement:plan_list"))
        body = _tbody(response.content.decode("utf-8"))

        assert plan1.plan_no in body
        assert plan2.plan_no not in body

    def test_list_shows_status_labels(self, client, planner_user, project, user):
        """列表页显示状态标签"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        ProcurementPlan.objects.create(project=project, created_by=planner_user, status=ProcurementPlanStatus.DRAFT)
        ProcurementPlan.objects.create(project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED)
        ProcurementPlan.objects.create(project=project, created_by=planner_user, status=ProcurementPlanStatus.COMPLETED)
        ProcurementPlan.objects.create(project=project, created_by=planner_user, status=ProcurementPlanStatus.VOIDED)

        response = client.get(reverse("procurement:plan_list"))
        content = response.content.decode("utf-8")

        assert "草稿" in content
        assert "已上报集团" in content
        assert "已完成采购" in content
        assert "已作废" in content

    def test_list_filter_by_status(self, client, planner_user, project, user):
        """列表页可以按状态筛选"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        draft = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.DRAFT
        )
        reported = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )

        response = client.get(reverse("procurement:plan_list") + "?status=reported")
        body = _tbody(response.content.decode("utf-8"))

        assert draft.plan_no not in body
        assert reported.plan_no in body

    def test_list_filter_by_creator(self, client, planner_user, project, user, user2):
        """列表页可以按创建人筛选"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan1 = ProcurementPlan.objects.create(
            project=project,
            created_by=user,
            responsible_planner=planner_user,
            status=ProcurementPlanStatus.REPORTED,
        )
        plan2 = ProcurementPlan.objects.create(
            project=project,
            created_by=user2,
            responsible_planner=planner_user,
            status=ProcurementPlanStatus.REPORTED,
        )

        response = client.get(reverse("procurement:plan_list") + f"?created_by={user.id}")
        body = _tbody(response.content.decode("utf-8"))

        assert plan1.plan_no in body
        assert plan2.plan_no not in body

    def test_list_filter_by_plan_no(self, client, planner_user, project, user):
        """列表页可以按计划编号筛选"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan1 = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        plan2 = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )

        response = client.get(reverse("procurement:plan_list") + f"?plan_no={plan1.plan_no}")
        body = _tbody(response.content.decode("utf-8"))

        assert plan1.plan_no in body
        assert plan2.plan_no not in body

    def test_list_filter_by_group_system_no(self, client, planner_user, project, user):
        """列表页可以按集团编号筛选"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan1 = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED, group_system_no="JT-001"
        )
        plan2 = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED, group_system_no="JT-002"
        )

        response = client.get(reverse("procurement:plan_list") + "?group_system_no=JT-001")
        body = _tbody(response.content.decode("utf-8"))

        assert plan1.plan_no in body
        assert plan2.plan_no not in body

    def test_list_filter_by_date_range(self, client, planner_user, project, user):
        """列表页可以按创建日期范围筛选"""
        from datetime import date, timedelta

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        today = date.today()
        yesterday = today - timedelta(days=1)
        two_days_ago = today - timedelta(days=2)

        plan1 = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        plan1.create_date = today
        plan1.save()

        plan2 = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        plan2.create_date = two_days_ago
        plan2.save()

        response = client.get(reverse("procurement:plan_list") + f"?date_from={yesterday.isoformat()}")
        body = _tbody(response.content.decode("utf-8"))

        assert plan1.plan_no in body
        assert plan2.plan_no not in body

    def test_list_pagination(self, client, planner_user, project, user):
        """列表页分页（每页50条）"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 创建 60 个计划
        for _i in range(60):
            ProcurementPlan.objects.create(
                project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
            )

        # 第一页应该有 50 条
        response = client.get(reverse("procurement:plan_list"))
        assert len(response.context["plans"]) == 50
        assert response.context["page_obj"].has_next()

        # 第二页应该有 10 条
        response = client.get(reverse("procurement:plan_list") + "?page=2")
        assert len(response.context["plans"]) == 10
        assert response.context["page_obj"].has_previous()
        assert not response.context["page_obj"].has_next()


@pytest.mark.django_db
class TestProcurementPlanDetailView:
    """详情页测试"""

    def test_planner_can_access_detail_page(self, client, planner_user, project, user):
        """计划员可以访问详情页"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )

        response = client.get(reverse("procurement:plan_detail", args=[plan.id]))
        assert response.status_code == 200

    def test_info_admin_can_access_detail_page(self, client, info_admin_user, planner_user, project, user):
        """信息管理员可以访问详情页"""
        client.force_login(info_admin_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )

        response = client.get(reverse("procurement:plan_detail", args=[plan.id]))
        assert response.status_code == 200

    def test_keeper_can_access_detail_page(self, client, keeper_user, planner_user, project, user):
        """直属仓库管理员可以访问详情页"""
        from apps.core.models import PlannerKeeperLink

        PlannerKeeperLink.objects.create(planner=planner_user, keeper=keeper_user)
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )

        response = client.get(reverse("procurement:plan_detail", args=[plan.id]))
        assert response.status_code == 200

    def test_detail_page_shows_plan_info(self, client, planner_user, project, user):
        """详情页显示计划信息"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan = ProcurementPlan.objects.create(
            project=project,
            created_by=planner_user,
            status=ProcurementPlanStatus.REPORTED,
            group_system_no="JT-001",
            remark="测试备注",
        )

        response = client.get(reverse("procurement:plan_detail", args=[plan.id]))
        content = response.content.decode("utf-8")

        assert plan.plan_no in content
        assert "已上报集团" in content
        assert "JT-001" in content
        assert "测试备注" in content

    def test_detail_page_shows_items(self, client, planner_user, project, user, material):
        """详情页显示采购明细"""
        from apps.procurement.models import ProcurementPlanItem

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )

        ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline="civil",
            unit="kg",
            qty_needed_total=100,
            qty_from_stock=0,
            qty_to_purchase=100,
            remark="测试备注",
        )

        response = client.get(reverse("procurement:plan_detail", args=[plan.id]))
        content = response.content.decode("utf-8")

        assert material.variety.name in content
        assert "100" in content
        assert "kg" in content
        assert "测试备注" in content

    def test_detail_page_shows_demand_links(self, client, planner_user, project, user, material, demand_plan_item):
        """详情页显示来源需求明细"""
        from apps.procurement.models import ProcurementPlanItem, ProcurementPlanItemDemandLink

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )

        item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline="civil",
            unit="kg",
            qty_needed_total=100,
            qty_from_stock=0,
            qty_to_purchase=100,
        )

        ProcurementPlanItemDemandLink.objects.create(
            procurement_plan_item=item, demand_plan_item=demand_plan_item, allocated_qty=100
        )

        response = client.get(reverse("procurement:plan_detail", args=[plan.id]))
        content = response.content.decode("utf-8")

        assert "来源" in content
        assert demand_plan_item.demand_plan.plan_no in content
        assert "100" in content

    def test_detail_page_project_isolation(self, client, planner_user, project, project2, user):
        """详情页项目隔离 - 访问其他项目的计划返回404"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 在其他项目创建计划
        plan = ProcurementPlan.objects.create(
            project=project2, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )

        response = client.get(reverse("procurement:plan_detail", args=[plan.id]))
        assert response.status_code == 404
