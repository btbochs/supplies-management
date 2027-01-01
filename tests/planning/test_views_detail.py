"""T3b: 需求计划查看页测试。"""

from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

from apps.core.models import PlannerKeeperLink

pytestmark = pytest.mark.django_db


class TestDemandPlanDetailView:
    """测试需求计划查看页。"""

    def test_detail_page_accessible_by_planner(self, planner_user, project, submitted_plan):
        """计划员可以访问查看页。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_detail", args=[submitted_plan.pk]))
        assert response.status_code == 200

    def test_detail_page_accessible_by_info_admin(self, info_admin_user, project, submitted_plan):
        """信息管理员可以访问查看页。"""
        client = Client()
        client.force_login(info_admin_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_detail", args=[submitted_plan.pk]))
        assert response.status_code == 200

    def test_detail_page_accessible_by_keeper(self, keeper_user, planner_user, project, submitted_plan):
        """直属仓库管理员可以访问查看页（只读）。"""
        PlannerKeeperLink.objects.create(planner=planner_user, keeper=keeper_user)
        client = Client()
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_detail", args=[submitted_plan.pk]))
        assert response.status_code == 200

    def test_detail_page_requires_login(self, submitted_plan):
        """未登录用户被重定向到登录页。"""
        client = Client()
        response = client.get(reverse("planning:demand_plan_detail", args=[submitted_plan.pk]))
        assert response.status_code == 302
        assert "/login/" in response.url

    def test_detail_page_shows_header_fields(self, planner_user, project, submitted_plan):
        """查看页显示表头字段。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_detail", args=[submitted_plan.pk]))
        content = response.content.decode()
        assert "计划编号" in content
        assert submitted_plan.plan_no in content
        assert "项目" in content
        assert "申报班组" in content
        assert "图号" in content
        assert "申报人" in content
        assert "实际操作人" in content
        assert "责任计划员" in content
        assert "状态" in content
        assert "已提交" in content

    def test_detail_page_shows_items(self, planner_user, project, submitted_plan, material):
        """查看页显示明细。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_detail", args=[submitted_plan.pk]))
        content = response.content.decode()
        assert material.variety.name in content

    def test_detail_page_shows_cancel_resubmit_buttons(self, planner_user, project, submitted_plan):
        """已提交计划显示作废和重报按钮。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_detail", args=[submitted_plan.pk]))
        content = response.content.decode()
        assert "作废" in content
        assert "重报" in content

    def test_detail_page_no_cancel_resubmit_for_keeper(self, keeper_user, planner_user, project, submitted_plan):
        """仓库管理员看不到作废和重报按钮。"""
        PlannerKeeperLink.objects.create(planner=planner_user, keeper=keeper_user)
        client = Client()
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_detail", args=[submitted_plan.pk]))
        content = response.content.decode()
        # 仓库管理员只能看到"返回列表"按钮
        assert "返回列表" in content
        # 不应该有作废和重报按钮
        assert 'name="cancel"' not in content
        assert 'name="resubmit"' not in content

    def test_detail_page_cancelled_plan(self, planner_user, project, team, drawing, material):
        """已作废的计划显示为只读。"""
        from apps.planning.models import DemandPlan, DemandPlanStatus

        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.CANCELLED,
        )
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_detail", args=[plan.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert "已作废" in content
        # 已作废计划只有"返回列表"按钮
        assert "返回列表" in content
