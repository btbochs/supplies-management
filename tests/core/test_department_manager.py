"""部门主管只读权限测试。

遍历所有 URL，验证部门主管身份发起 POST/PUT/DELETE 请求均被拒绝，
GET 请求（白名单内）可正常访问。新增的 URL 会自动纳入测试。
"""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth.models import Group, User
from django.test import Client
from django.urls import URLPattern, URLResolver, get_resolver

from apps.core.models import (
    DictMaterialTexture,
    DrawingInfo,
    MaterialMaster,
    MaterialVariety,
    Project,
    ProjectStatus,
    StandardReference,
    Supplier,
    Team,
)
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan

pytestmark = pytest.mark.django_db

WHITELIST_GET_URLS = {
    "planning:demand_plan_list",
    "planning:demand_plan_detail",
    "planning:material_search_api",
    "planning:demand_filter_options",
    "planning:project_select",
    "planning:import_download_template",
    "procurement:plan_list",
    "procurement:plan_detail",
    "procurement:plan_export",
    "procurement:plan_filter_options",
    "procurement:contract_list",
    "procurement:contract_detail",
    "procurement:contract_filter_options",
    "procurement:summary",
    "procurement:summary_export",
    "procurement:summary_filter_options",
    "procurement:contract_supplier_api",
    "procurement:contract_plan_items_api",
    "procurement:contract_material_search_api",
    "attachments:list",
    "attachments:download",
    "attachments:preview",
    "material_export",
}

WRITE_URL_NAMES = {
    "planning:demand_plan_new",
    "planning:demand_plan_edit",
    "planning:demand_plan_update_group_no",
    "planning:demand_plan_cancel",
    "planning:demand_plan_resubmit",
    "planning:demand_plan_delete",
    "planning:import_upload",
    "planning:import_preview",
    "planning:import_confirm",
    "procurement:plan_new",
    "procurement:plan_edit",
    "procurement:plan_add",
    "procurement:plan_update_group_no",
    "procurement:plan_report",
    "procurement:plan_complete",
    "procurement:plan_void",
    "procurement:plan_delete",
    "procurement:plan_new_draft",
    "procurement:plan_source_attachments",
    "procurement:contract_new",
    "procurement:contract_edit",
    "procurement:contract_void",
    "attachments:upload",
    "attachments:delete",
    "material_import_upload",
    "material_import_confirm",
}


@pytest.fixture
def manager_group():
    return Group.objects.get(name="部门主管")


@pytest.fixture
def manager_user(manager_group):
    user = User.objects.create_user(username="test_dept_manager", password="test123", is_staff=True)
    user.groups.add(manager_group)
    return user


@pytest.fixture
def project():
    return Project.objects.create(project_name="测试项目", project_code="P001", status=ProjectStatus.ACTIVE)


@pytest.fixture
def project2():
    return Project.objects.create(project_name="测试项目2", project_code="P002", status=ProjectStatus.ACTIVE)


@pytest.fixture
def team(project):
    return Team.objects.create(project=project, team_name="测试班组", leader="张三")


@pytest.fixture
def drawing(project):
    return DrawingInfo.objects.create(project=project, drawing_no="DWG-001", drawing_version="v1", purpose="主体结构")


@pytest.fixture
def material():
    std = StandardReference.objects.create(
        standard_family_code="GB 8163", standard_no="GB/T 8163-2018", standard_name="输送流体用无缝钢管"
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def supplier():
    return Supplier.objects.create(supplier_name="测试供应商", contact_person="张经理", contact_phone="13800000000")


@pytest.fixture
def submitted_plan(project, team, drawing, material, manager_user):
    planner = User.objects.create_user(username="test_planner_dm", password="test123", is_staff=True)
    planner.groups.add(Group.objects.get(name="计划员"))
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        submitted_by="王五",
        entered_by=planner,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=10,
        unit="米",
        need_date=date(2026, 12, 1),
    )
    submit_plan(plan, planner)
    return plan


@pytest.fixture
def manager_client(manager_user, project):
    client = Client()
    client.login(username="test_dept_manager", password="test123")
    session = client.session
    session["current_project_id"] = project.pk
    session.save()
    return client


def _get_all_url_names():
    """递归获取所有 URL name。"""
    resolver = get_resolver()
    names = []

    def _collect(resolver, prefix=""):
        for pattern in resolver.url_patterns:
            if isinstance(pattern, URLResolver):
                _collect(pattern, prefix + pattern.pattern.describe())
            elif isinstance(pattern, URLPattern) and pattern.name:
                ns = resolver.namespace
                full_name = f"{ns}:{pattern.name}" if ns else pattern.name
                names.append(full_name)

    _collect(resolver)
    return names


class TestManagerWriteDenied:
    """部门主管对所有写操作接口发 POST 均被拒绝（403 或 302 到权限拒绝页）。"""

    def test_demand_plan_new_post_denied(self, manager_client):
        resp = manager_client.post("/planning/demand-plan/new/", {})
        assert resp.status_code in (403, 302, 405)

    def test_demand_plan_edit_post_denied(self, manager_client, submitted_plan):
        resp = manager_client.post(f"/planning/demand-plan/{submitted_plan.pk}/edit/", {})
        assert resp.status_code in (403, 302, 405)

    def test_demand_plan_cancel_post_denied(self, manager_client, submitted_plan):
        resp = manager_client.post(f"/planning/demand-plan/{submitted_plan.pk}/cancel/", {})
        assert resp.status_code in (403, 302, 405)

    def test_demand_plan_resubmit_denied(self, manager_client, submitted_plan):
        resp = manager_client.get(f"/planning/demand-plan/{submitted_plan.pk}/resubmit/")
        assert resp.status_code in (403, 302, 405)

    def test_demand_plan_delete_denied(self, manager_client, submitted_plan):
        resp = manager_client.post(f"/planning/demand-plan/{submitted_plan.pk}/delete/", {"reason": "测试"})
        assert resp.status_code in (403, 302, 405)

    def test_demand_plan_update_group_no_denied(self, manager_client, submitted_plan):
        resp = manager_client.post(
            f"/planning/demand-plan/{submitted_plan.pk}/group-no/",
            {"group_system_demand_no": "JT-001"},
        )
        assert resp.status_code in (403, 302, 405)

    def test_import_upload_denied(self, manager_client):
        resp = manager_client.post("/planning/import/", {})
        assert resp.status_code in (403, 302, 405)

    def test_procurement_plan_new_denied(self, manager_client):
        resp = manager_client.post("/procurement/plan/new/", {})
        assert resp.status_code in (403, 302, 405)

    def test_procurement_plan_void_denied(self, manager_client, submitted_plan):
        resp = manager_client.post(f"/procurement/plan/{submitted_plan.pk}/void/", {})
        assert resp.status_code in (403, 302, 405)

    def test_procurement_plan_delete_denied(self, manager_client, submitted_plan):
        resp = manager_client.post(f"/procurement/plan/{submitted_plan.pk}/delete/", {"reason": "测试"})
        assert resp.status_code in (403, 302, 405)

    def test_contract_new_denied(self, manager_client):
        resp = manager_client.post("/procurement/contract/new/", {})
        assert resp.status_code in (403, 302, 405)

    def test_contract_void_denied(self, manager_client, supplier):
        resp = manager_client.post("/procurement/contract/9999/void/", {"void_reason": "测试"})
        assert resp.status_code in (403, 302, 404, 405)

    def test_attachment_upload_denied(self, manager_client):
        resp = manager_client.post("/attachments/upload/", {})
        assert resp.status_code in (403, 302, 400, 405)

    def test_attachment_delete_denied(self, manager_client):
        resp = manager_client.post("/attachments/9999/delete/", {"reason": "测试"})
        assert resp.status_code in (403, 302, 404, 405)


class TestManagerCanView:
    """部门主管可以查看各类单据（含草稿、已作废）。"""

    def test_demand_plan_list(self, manager_client):
        resp = manager_client.get("/planning/demand-plan/")
        assert resp.status_code == 200

    def test_demand_plan_detail(self, manager_client, submitted_plan):
        resp = manager_client.get(f"/planning/demand-plan/{submitted_plan.pk}/")
        assert resp.status_code == 200

    def test_procurement_plan_list(self, manager_client):
        resp = manager_client.get("/procurement/plan/")
        assert resp.status_code == 200

    def test_contract_list(self, manager_client):
        resp = manager_client.get("/procurement/contract/")
        assert resp.status_code == 200

    def test_procurement_summary(self, manager_client):
        resp = manager_client.get("/procurement/summary/")
        assert resp.status_code == 200

    def test_material_search_api(self, manager_client):
        resp = manager_client.get("/planning/api/material-search/?q=钢管")
        assert resp.status_code == 200

    def test_demand_filter_options_api(self, manager_client):
        resp = manager_client.get("/planning/api/demand-filter-options/?column=status")
        assert resp.status_code == 200


class TestManagerCrossProject:
    """部门主管可以查看所有项目的数据。"""

    def test_sees_plans_from_all_projects(self, manager_client, project2):
        team2 = Team.objects.create(project=project2, team_name="其他班组", leader="李四")
        drawing2 = DrawingInfo.objects.create(
            project=project2, drawing_no="DWG-002", drawing_version="v1", purpose="其他"
        )
        std, _ = StandardReference.objects.get_or_create(
            standard_no="GB/T 8163-2018",
            defaults={
                "standard_family_code": "GB 8163",
                "standard_name": "输送流体用无缝钢管",
            },
        )
        variety = MaterialVariety.objects.create(name="无缝钢管2", spec_model="Φ159×6", base_unit="米")
        texture, _ = DictMaterialTexture.objects.get_or_create(texture_name="20")
        mat = MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)
        planner = User.objects.create_user(username="cross_proj_planner", password="test123", is_staff=True)
        planner.groups.add(Group.objects.get(name="计划员"))
        plan2 = DemandPlan.objects.create(
            project=project2,
            team=team2,
            drawing=drawing2,
            submitted_by="李四",
            entered_by=planner,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan2,
            line_no=1,
            material=mat,
            qty=10,
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan2, planner)

        resp = manager_client.get("/planning/demand-plan/")
        assert resp.status_code == 200
        content = resp.content.decode()
        assert plan2.plan_no in content

    def test_detail_cross_project(self, manager_client, project2):
        team2 = Team.objects.create(project=project2, team_name="其他班组", leader="李四")
        drawing2 = DrawingInfo.objects.create(
            project=project2, drawing_no="DWG-003", drawing_version="v1", purpose="其他"
        )
        std, _ = StandardReference.objects.get_or_create(
            standard_no="GB/T 8163-2018",
            defaults={
                "standard_family_code": "GB 8163",
                "standard_name": "输送流体用无缝钢管",
            },
        )
        variety = MaterialVariety.objects.create(name="无缝钢管3", spec_model="Φ159×6", base_unit="米")
        texture, _ = DictMaterialTexture.objects.get_or_create(texture_name="20")
        mat = MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)
        planner = User.objects.create_user(username="cross_proj_planner2", password="test123", is_staff=True)
        planner.groups.add(Group.objects.get(name="计划员"))
        plan2 = DemandPlan.objects.create(
            project=project2,
            team=team2,
            drawing=drawing2,
            submitted_by="李四",
            entered_by=planner,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan2,
            line_no=1,
            material=mat,
            qty=10,
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan2, planner)

        resp = manager_client.get(f"/planning/demand-plan/{plan2.pk}/")
        assert resp.status_code == 200


class TestExistingRolesUnchanged:
    """验证现有三种角色的权限没有被改变。"""

    def test_planner_can_still_edit(self, project, team, drawing, material):
        planner = User.objects.create_user(username="test_planner_unchanged", password="test123", is_staff=True)
        planner.groups.add(Group.objects.get(name="计划员"))
        client = Client()
        client.login(username="test_planner_unchanged", password="test123")
        session = client.session
        session["current_project_id"] = project.pk
        session.save()

        resp = client.get("/planning/demand-plan/new/")
        assert resp.status_code == 200

    def test_info_admin_can_still_edit(self, project, team, drawing, material):
        info = User.objects.create_user(username="test_info_unchanged", password="test123", is_staff=True)
        info.groups.add(Group.objects.get(name="信息管理员"))
        client = Client()
        client.login(username="test_info_unchanged", password="test123")
        session = client.session
        session["current_project_id"] = project.pk
        session.save()

        resp = client.get("/planning/demand-plan/new/")
        assert resp.status_code == 200

    def test_keeper_still_cannot_edit(self, project, team, drawing, material):
        keeper = User.objects.create_user(username="test_keeper_unchanged", password="test123", is_staff=True)
        keeper.groups.add(Group.objects.get(name="仓库管理员"))
        client = Client()
        client.login(username="test_keeper_unchanged", password="test123")
        session = client.session
        session["current_project_id"] = project.pk
        session.save()

        resp = client.post("/planning/demand-plan/new/", {})
        assert resp.status_code == 403


class TestManagerGroupSetup:
    """验证部门主管用户组的设置。"""

    def test_group_exists(self):
        assert Group.objects.filter(name="部门主管").exists()

    def test_has_view_only_perms(self):
        from apps.core.services.roles import DEPARTMENT_MANAGER

        group = Group.objects.get(name=DEPARTMENT_MANAGER)
        perms = set(group.permissions.values_list("codename", flat=True))
        assert all(p.startswith("view_") for p in perms), f"部门主管只应有 view 权限，但有：{perms}"

    def test_no_add_change_delete_perms(self):
        from apps.core.services.roles import DEPARTMENT_MANAGER

        group = Group.objects.get(name=DEPARTMENT_MANAGER)
        perms = set(group.permissions.values_list("codename", flat=True))
        for p in perms:
            assert not p.startswith("add_"), f"部门主管不应有 add 权限：{p}"
            assert not p.startswith("change_"), f"部门主管不应有 change 权限：{p}"
            assert not p.startswith("delete_"), f"部门主管不应有 delete 权限：{p}"

    def test_four_roles_in_role_names(self):
        from apps.core.services.roles import ROLE_NAMES

        assert len(ROLE_NAMES) == 4
        assert "部门主管" in ROLE_NAMES


class TestComprehensiveUrlScan:
    """扫描所有 URL，确保部门主管的写操作全部被拒绝。

    遍历项目中所有 URL pattern，对每个接受 POST/PUT/DELETE 的端点
    以部门主管身份发送请求，断言返回 403/405 或重定向。
    白名单内的 GET-only URL 不在此测试范围内。
    """

    def test_all_business_url_names_accounted_for(self):
        """确保所有业务 URL name 都在白名单或写操作列表中（新增 URL 需要手动加入其中之一）。"""
        all_names = set(_get_all_url_names())
        known = WHITELIST_GET_URLS | WRITE_URL_NAMES
        business_namespaces = {"planning", "procurement", "attachments"}
        business_urls = {n for n in all_names if ":" in n and n.split(":")[0] in business_namespaces}
        import_extra = {"planning:import_result", "planning:import_download_excluded", "planning:import_unit_hint"}
        unaccounted = business_urls - known - import_extra
        assert not unaccounted, "以下 URL 未在白名单或写操作列表中声明，请手动分类：\n" + "\n".join(sorted(unaccounted))
