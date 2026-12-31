"""T5d 第 6 条：录入页/合同页注入"从品种生成"入口配置（页面级）。"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import Group, User
from django.test import Client

from apps.core.models import Project, ProjectStatus


@pytest.fixture
def project(db):
    return Project.objects.create(project_name="入口项目", project_code="EP1", status=ProjectStatus.ACTIVE)


def _user(username, group_name):
    u = User.objects.create_user(username=username, password="x", is_staff=True)
    u.groups.add(Group.objects.get(name=group_name))
    return u


def _login(client, user, project):
    client.force_login(user)
    s = client.session
    s["current_project_id"] = project.pk
    s.save()


@pytest.mark.django_db
class TestInputPageGenerateEntry:
    def test_planner_input_page_has_generate_config(self, project):
        planner = _user("ep_planner", "计划员")
        client = Client()
        _login(client, planner, project)
        resp = client.get("/planning/demand-plan/new/")
        assert resp.status_code == 200
        html = resp.content.decode()
        assert "material_generate.js" in html
        assert "canGenerate: true" in html

    def test_info_admin_input_page_has_generate_config(self, project):
        info = _user("ep_info", "信息管理员")
        client = Client()
        _login(client, info, project)
        resp = client.get("/planning/demand-plan/new/")
        assert resp.status_code == 200
        assert "canGenerate: true" in resp.content.decode()

    def test_keeper_cannot_reach_input_page(self, project):
        keeper = _user("ep_keeper", "仓库管理员")
        client = Client()
        _login(client, keeper, project)
        resp = client.get("/planning/demand-plan/new/")
        # 仓库管理员根本进不了录入页，自然看不到入口
        assert resp.status_code == 403


@pytest.mark.django_db
class TestContractPageGenerateEntry:
    def test_planner_contract_page_has_generate_config(self, project):
        planner = _user("ep_c_planner", "计划员")
        client = Client()
        _login(client, planner, project)
        resp = client.get("/procurement/contract/new/")
        assert resp.status_code == 200
        html = resp.content.decode()
        assert "material_generate.js" in html
        assert "canGenerate: true" in html
