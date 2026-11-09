"""T3b: 需求计划列表页测试。"""

from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

pytestmark = pytest.mark.django_db


class TestDemandPlanListView:
    """测试需求计划列表页。"""

    def test_list_page_accessible_by_planner(self, planner_user, project):
        """计划员可以访问列表页。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code == 200

    def test_list_page_accessible_by_info_admin(self, info_admin_user, project):
        """信息管理员可以访问列表页。"""
        client = Client()
        client.force_login(info_admin_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code == 200

    def test_list_page_accessible_by_keeper(self, keeper_user, project):
        """仓库管理员可以访问列表页（只读）。"""
        client = Client()
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code == 200

    def test_list_page_requires_login(self, db):
        """未登录用户被重定向到登录页。"""
        client = Client()
        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code == 302
        assert "/login/" in response.url

    def test_list_shows_plans_for_current_project(self, planner_user, project, draft_plan):
        """列表页只显示当前项目的计划。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code == 200
        assert draft_plan.plan_no in response.content.decode()

    def test_list_shows_status_labels(self, planner_user, project, draft_plan, submitted_plan):
        """列表页显示状态标签。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_list"))
        content = response.content.decode()
        assert "草稿" in content
        assert "已提交" in content

    def test_list_page_has_new_button_for_planner(self, planner_user, project):
        """计划员看到新建需求计划按钮。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code == 200
        assert "新建需求计划" in response.content.decode()

    def test_list_page_has_new_button_for_info_admin(self, info_admin_user, project):
        """信息管理员看到新建需求计划按钮。"""
        client = Client()
        client.force_login(info_admin_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code == 200
        assert "新建需求计划" in response.content.decode()

    def test_list_page_no_new_button_for_keeper(self, keeper_user, project):
        """仓库管理员看不到新建需求计划按钮。"""
        client = Client()
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code == 200
        assert "新建需求计划" not in response.content.decode()

    def test_list_page_pagination(self, planner_user, project, team, drawing, material):
        """列表页支持分页。"""
        from apps.planning.models import DemandPlan

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 创建多个计划
        for i in range(60):
            DemandPlan.objects.create(
                project=project,
                team=team,
                drawing=drawing,
                submitted_by=f"申报人{i}",
                entered_by=planner_user,
            )

        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code == 200
        # 默认每页 50 条
        assert len(response.context["plans"]) <= 50

    def test_list_page_filter_by_status(self, planner_user, project, draft_plan, submitted_plan):
        """列表页支持按状态筛选。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_list") + "?status=draft")
        assert response.status_code == 200
        content = response.content.decode()
        assert draft_plan.plan_no in content
