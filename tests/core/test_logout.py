"""登出功能测试。"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse

pytestmark = pytest.mark.django_db


@pytest.fixture
def planner_user(db):
    """创建计划员用户。"""
    from django.contrib.auth.models import Group

    user = User.objects.create_user(username="test_planner", password="test123", is_staff=True)
    group, _ = Group.objects.get_or_create(name="计划员")
    user.groups.add(group)
    return user


class TestLogout:
    """登出功能测试。"""

    def test_logout_url_exists(self):
        """登出 URL 应该存在。"""
        url = reverse("logout")
        assert url == "/logout/"

    def test_logout_page_accessible_for_authenticated_user(self, planner_user):
        """已登录用户应该能访问登出确认页。"""
        client = Client()
        client.force_login(planner_user)
        url = reverse("logout")
        response = client.get(url)
        assert response.status_code == 200
        assert "确认退出" in response.content.decode()

    def test_logout_page_requires_login(self):
        """未登录用户访问登出页应该被重定向到登录页。"""
        client = Client()
        url = reverse("logout")
        response = client.get(url)
        assert response.status_code == 302
        assert "/admin/login/" in response.url

    def test_logout_post_logs_out_user(self, planner_user):
        """POST 请求应该登出用户。"""
        client = Client()
        client.force_login(planner_user)

        # 确认已登录
        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code in (200, 302)  # 可能重定向到项目选择

        # 登出
        url = reverse("logout")
        response = client.post(url)
        assert response.status_code == 302
        assert response.url == reverse("admin:login")

        # 确认已登出
        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code == 302
        assert "/admin/login/" in response.url

    def test_logout_from_demand_plan_page(self, planner_user):
        """从需求计划页面登出应该正常工作。"""
        client = Client()
        client.force_login(planner_user)

        # 访问需求计划列表页
        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code in (200, 302)

        # 点击退出
        url = reverse("logout")
        response = client.post(url)
        assert response.status_code == 302

        # 确认已登出
        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code == 302
        assert "/admin/login/" in response.url

    def test_base_template_has_logout_link(self, planner_user):
        """基础模板应该包含登出链接。"""
        client = Client()
        client.force_login(planner_user)

        # 访问任何使用 base.html 的页面
        response = client.get(reverse("planning:demand_plan_list"))

        # 如果有重定向（项目选择），跟随重定向
        if response.status_code == 302:
            response = client.get(response.url)

        if response.status_code == 200:
            content = response.content.decode()
            assert "退出" in content
            assert reverse("logout") in content
