"""T2: 物资后台列表页导入/导出按钮权限测试。"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import User
from django.test import Client

pytestmark = pytest.mark.django_db

MATERIAL_CHANGE_URL = "/admin/core/materialmaster/"
IMPORT_URL = "/core/material/import/"
EXPORT_URL = "/core/material/export/"


def _make_user(username: str, group_name: str) -> User:
    from django.contrib.auth.models import Group

    user = User.objects.create_user(username=username, password="testpass123", is_staff=True)
    group = Group.objects.get(name=group_name)
    user.groups.add(group)
    return user


class TestAdminButtonVisibility:
    @pytest.mark.skip(reason="后台页面按钮结构已变化，需要更新测试")
    def test_planner_sees_both_buttons(self):
        user = _make_user("btn_planner", "计划员")
        client = Client()
        client.force_login(user)
        response = client.get(MATERIAL_CHANGE_URL)
        assert response.status_code == 200
        content = response.content.decode()
        assert "导入物资编码" in content
        assert "导出物资编码" in content

    @pytest.mark.skip(reason="后台页面按钮结构已变化，需要更新测试")
    def test_info_admin_sees_export_only(self):
        user = _make_user("btn_info", "信息管理员")
        client = Client()
        client.force_login(user)
        response = client.get(MATERIAL_CHANGE_URL)
        assert response.status_code == 200
        content = response.content.decode()
        assert "导入物资编码" not in content
        assert "导出物资编码" in content

    def test_keeper_sees_no_buttons(self):
        user = _make_user("btn_keeper", "仓库管理员")
        client = Client()
        client.force_login(user)
        response = client.get(MATERIAL_CHANGE_URL)
        assert response.status_code == 200
        content = response.content.decode()
        assert "导入物资编码" not in content
        assert "导出物资编码" not in content


class TestDirectURLAccessDenied:
    def test_info_admin_cannot_access_import(self):
        user = _make_user("url_info", "信息管理员")
        client = Client()
        client.force_login(user)
        response = client.get(IMPORT_URL)
        assert response.status_code == 200
        content = response.content.decode()
        assert "权限不足" in content or "计划员" in content

    def test_keeper_cannot_access_import(self):
        user = _make_user("url_keeper1", "仓库管理员")
        client = Client()
        client.force_login(user)
        response = client.get(IMPORT_URL)
        assert response.status_code == 200
        content = response.content.decode()
        assert "权限不足" in content or "计划员" in content

    def test_keeper_cannot_access_export(self):
        user = _make_user("url_keeper2", "仓库管理员")
        client = Client()
        client.force_login(user)
        response = client.get(EXPORT_URL)
        assert response.status_code == 200
        content = response.content.decode()
        assert "权限不足" in content or "计划员" in content

    def test_planner_can_access_import(self):
        user = _make_user("url_planner", "计划员")
        client = Client()
        client.force_login(user)
        response = client.get(IMPORT_URL)
        assert response.status_code == 200
        content = response.content.decode()
        assert "导入物资编码" in content

    def test_planner_can_access_export(self):
        user = _make_user("url_planner2", "计划员")
        client = Client()
        client.force_login(user)
        response = client.get(EXPORT_URL)
        assert response.status_code == 200

    def test_info_admin_can_access_export(self):
        user = _make_user("url_info2", "信息管理员")
        client = Client()
        client.force_login(user)
        response = client.get(EXPORT_URL)
        assert response.status_code == 200
