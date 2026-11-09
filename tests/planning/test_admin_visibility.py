"""T3b 收尾:后台权限测试 - 需求计划对非超级用户隐藏"""

import pytest
from django.contrib.auth.models import Group, User
from django.test import Client
from django.urls import reverse


@pytest.mark.django_db
class TestAdminVisibility:
    """测试需求计划在后台的可见性"""

    def setup_method(self):
        """创建测试用户"""
        # 创建用户组
        self.planner_group, _ = Group.objects.get_or_create(name="计划员")
        self.info_admin_group, _ = Group.objects.get_or_create(name="信息管理员")
        self.keeper_group, _ = Group.objects.get_or_create(name="仓库管理员")

        # 创建测试用户
        self.planner_user = User.objects.create_user(username="test_planner", password="testpass", is_staff=True)
        self.planner_user.groups.add(self.planner_group)

        self.info_admin_user = User.objects.create_user(username="test_info_admin", password="testpass", is_staff=True)
        self.info_admin_user.groups.add(self.info_admin_group)

        self.keeper_user = User.objects.create_user(username="test_keeper", password="testpass", is_staff=True)
        self.keeper_user.groups.add(self.keeper_group)

        self.superuser = User.objects.create_superuser(username="test_superuser", password="testpass")

    def test_planner_cannot_see_planning_in_admin(self):
        """测试计划员在后台看不到需求计划应用菜单"""
        client = Client()
        client.login(username="test_planner", password="testpass")

        response = client.get(reverse("admin:index"))
        content = response.content.decode()

        # 检查是否包含 planning 应用的管理链接（不是跳转链接）
        # 跳转链接会出现在特殊的提示框中，而应用菜单会在 app-list 中
        assert "/admin/planning/" not in content
        # 检查应用列表中不包含 planning
        assert 'class="app-planning"' not in content

    def test_info_admin_cannot_see_planning_in_admin(self):
        """测试信息管理员在后台看不到需求计划应用菜单"""
        client = Client()
        client.login(username="test_info_admin", password="testpass")

        response = client.get(reverse("admin:index"))
        content = response.content.decode()

        # 检查是否包含 planning 应用的管理链接
        assert "/admin/planning/" not in content
        assert 'class="app-planning"' not in content

    def test_keeper_cannot_see_planning_in_admin(self):
        """测试仓库管理员在后台看不到需求计划应用菜单"""
        client = Client()
        client.login(username="test_keeper", password="testpass")

        response = client.get(reverse("admin:index"))
        content = response.content.decode()

        # 检查是否包含 planning 应用的管理链接
        assert "/admin/planning/" not in content
        assert 'class="app-planning"' not in content

    def test_superuser_can_see_planning_in_admin(self):
        """测试超级用户在后台可以看到需求计划菜单"""
        client = Client()
        client.login(username="test_superuser", password="testpass")

        response = client.get(reverse("admin:index"))
        content = response.content.decode()

        # 检查是否包含 planning 应用
        assert "需求计划" in content or "/admin/planning/" in content

    def test_planner_cannot_access_planning_admin_directly(self):
        """测试计划员无法直接访问需求计划后台页面"""
        client = Client()
        client.login(username="test_planner", password="testpass")

        response = client.get(reverse("admin:planning_demandplan_changelist"))
        # 应该返回 403 Forbidden 或重定向到登录页
        assert response.status_code in [403, 302]

    def test_info_admin_cannot_access_planning_admin_directly(self):
        """测试信息管理员无法直接访问需求计划后台页面"""
        client = Client()
        client.login(username="test_info_admin", password="testpass")

        response = client.get(reverse("admin:planning_demandplan_changelist"))
        # 应该返回 403 Forbidden 或重定向到登录页
        assert response.status_code in [403, 302]

    def test_keeper_cannot_access_planning_admin_directly(self):
        """测试仓库管理员无法直接访问需求计划后台页面"""
        client = Client()
        client.login(username="test_keeper", password="testpass")

        response = client.get(reverse("admin:planning_demandplan_changelist"))
        # 应该返回 403 Forbidden 或重定向到登录页
        assert response.status_code in [403, 302]

    def test_superuser_can_access_planning_admin_directly(self):
        """测试超级用户可以直接访问需求计划后台页面"""
        client = Client()
        client.login(username="test_superuser", password="testpass")

        response = client.get(reverse("admin:planning_demandplan_changelist"))
        # 应该返回 200 OK
        assert response.status_code == 200
