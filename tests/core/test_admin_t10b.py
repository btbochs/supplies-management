"""T10b 第二步：后台删除与停用功能测试。"""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth.models import Group, User
from django.urls import reverse

from apps.core.models import (
    DeletionLog,
    DictMaterialTexture,
    DictWarehouse,
    DrawingInfo,
    MaterialMaster,
    MaterialVariety,
    Project,
    ProjectStatus,
    StandardReference,
    Supplier,
    Team,
)


@pytest.fixture
def project(db):
    return Project.objects.create(project_name="测试项目", project_code="P001", status=ProjectStatus.ACTIVE)


@pytest.fixture
def std(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )


@pytest.fixture
def material(std):
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def team(project):
    return Team.objects.create(project=project, team_name="班组A")


@pytest.fixture
def drawing(project):
    return DrawingInfo.objects.create(project=project, drawing_no="DWG-001", drawing_version="v1")


@pytest.fixture
def planner(db):
    user = User.objects.create_user(username="admin_planner", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def info_admin(db):
    user = User.objects.create_user(username="admin_info", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="信息管理员"))
    return user


@pytest.fixture
def keeper(db):
    user = User.objects.create_user(username="admin_keeper", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="仓库管理员"))
    return user


@pytest.fixture
def superuser(db):
    return User.objects.create_superuser(username="admin_super", password="test123", email="s@b.com")


def _get_action_names(model_class):
    """获取某个模型在后台注册的所有 action 名称（超级用户视角）。"""
    from django.contrib.admin.sites import site
    from django.test import RequestFactory

    model_admin = site._registry[model_class]
    rf = RequestFactory()
    request = rf.get("/")
    request.user = type("User", (), {"has_perm": lambda s, x: True, "is_superuser": True})()
    actions = model_admin.get_actions(request)
    return set(actions.keys())


def _get_action_names_for_user(model_class, user):
    """获取某个模型在后台对指定用户可见的 action 名称。"""
    from django.contrib.admin.sites import site
    from django.test import RequestFactory

    model_admin = site._registry[model_class]
    rf = RequestFactory()
    request = rf.get("/")
    request.user = user
    actions = model_admin.get_actions(request)
    return set(actions.keys())


@pytest.mark.django_db
class TestDeleteSelectedRemoved:
    def test_no_delete_selected_in_supplier_admin(self):
        assert "delete_selected" not in _get_action_names(Supplier)

    def test_no_delete_selected_in_team_admin(self):
        assert "delete_selected" not in _get_action_names(Team)

    def test_no_delete_selected_in_material_admin(self):
        assert "delete_selected" not in _get_action_names(MaterialMaster)


@pytest.mark.django_db
class TestActionVisibilityByRole:
    def test_keeper_sees_no_actions_on_supplier(self, keeper):
        actions = _get_action_names_for_user(Supplier, keeper)
        assert "delete_with_reason_action" not in actions
        assert "deactivate_selected" not in actions

    def test_keeper_sees_no_actions_on_team(self, keeper):
        actions = _get_action_names_for_user(Team, keeper)
        assert "delete_with_reason_action" not in actions
        assert "deactivate_selected" not in actions

    def test_keeper_sees_no_actions_on_material(self, keeper):
        actions = _get_action_names_for_user(MaterialMaster, keeper)
        assert "delete_with_reason_action" not in actions

    def test_planner_sees_both_actions_on_team(self, planner):
        actions = _get_action_names_for_user(Team, planner)
        assert "delete_with_reason_action" in actions
        assert "deactivate_selected" in actions

    def test_planner_sees_delete_action_on_supplier(self, planner):
        actions = _get_action_names_for_user(Supplier, planner)
        assert "delete_with_reason_action" in actions
        assert "deactivate_selected" in actions

    def test_info_admin_sees_deactivate_but_not_delete_on_team(self, info_admin):
        actions = _get_action_names_for_user(Team, info_admin)
        assert "delete_with_reason_action" not in actions
        assert "deactivate_selected" in actions

    def test_info_admin_cannot_delete_supplier(self, info_admin):
        actions = _get_action_names_for_user(Supplier, info_admin)
        assert "delete_with_reason_action" not in actions


@pytest.mark.django_db
class TestDeleteWithReasonAction:
    def test_action_exists_in_supplier_admin(self):
        assert "delete_with_reason_action" in _get_action_names(Supplier)

    def test_delete_with_reason_confirmation_page(self, client, planner, project):
        s = Supplier.objects.create(supplier_name="测试供应商")
        client.force_login(planner)
        url = reverse("admin:core_supplier_changelist")
        resp = client.post(
            url,
            {"action": "delete_with_reason_action", "_selected_action": [str(s.pk)], "post": ""},
            follow=True,
        )
        assert resp.status_code == 200
        assert "测试供应商" in resp.content.decode()

    def test_delete_with_reason_execute(self, client, planner, project):
        s = Supplier.objects.create(supplier_name="测试供应商")
        pk = s.pk
        client.force_login(planner)
        url = reverse("admin:core_supplier_changelist")
        resp = client.post(
            url,
            {
                "action": "delete_with_reason_action",
                "_selected_action": [str(pk)],
                "post": "yes",
                "reason": "不再合作",
            },
            follow=True,
        )
        assert resp.status_code == 200
        assert not Supplier.objects.filter(pk=pk).exists()
        assert DeletionLog.objects.filter(object_type="Supplier", object_id=pk).exists()

    def test_delete_with_reason_empty_reason_rejected(self, client, planner, project):
        s = Supplier.objects.create(supplier_name="测试供应商")
        pk = s.pk
        client.force_login(planner)
        url = reverse("admin:core_supplier_changelist")
        resp = client.post(
            url,
            {
                "action": "delete_with_reason_action",
                "_selected_action": [str(pk)],
                "post": "yes",
                "reason": "",
            },
            follow=True,
        )
        assert resp.status_code == 200
        assert Supplier.objects.filter(pk=pk).exists()

    def test_delete_with_reason_referenced_rejected(self, client, planner, material, project, team, drawing):
        from apps.planning.models import DemandPlan, DemandPlanItem

        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        pk = material.pk
        client.force_login(planner)
        url = reverse("admin:core_materialmaster_changelist")
        resp = client.post(
            url,
            {
                "action": "delete_with_reason_action",
                "_selected_action": [str(pk)],
                "post": "yes",
                "reason": "不再使用",
            },
            follow=True,
        )
        assert resp.status_code == 200
        assert MaterialMaster.objects.filter(pk=pk).exists()


@pytest.mark.django_db
class TestObjectDeleteView:
    def test_object_delete_requires_reason(self, client, planner):
        s = Supplier.objects.create(supplier_name="测试供应商")
        client.force_login(planner)
        url = reverse("admin:core_supplier_delete", args=[s.pk])
        resp = client.get(url)
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "删除原因" in content or "reason" in content.lower()

    def test_object_delete_with_reason(self, client, planner):
        s = Supplier.objects.create(supplier_name="测试供应商")
        pk = s.pk
        client.force_login(planner)
        url = reverse("admin:core_supplier_delete", args=[pk])
        resp = client.post(url, {"reason": "不再合作"}, follow=True)
        assert resp.status_code == 200
        assert not Supplier.objects.filter(pk=pk).exists()

    def test_object_delete_empty_reason_rejected(self, client, planner):
        s = Supplier.objects.create(supplier_name="测试供应商")
        pk = s.pk
        client.force_login(planner)
        url = reverse("admin:core_supplier_delete", args=[pk])
        client.post(url, {"reason": ""}, follow=True)
        assert Supplier.objects.filter(pk=pk).exists()


@pytest.mark.django_db
class TestHasDeletePermission:
    def test_planner_can_delete_supplier(self, client, planner):
        client.force_login(planner)
        s = Supplier.objects.create(supplier_name="测试")
        url = reverse("admin:core_supplier_change", args=[s.pk])
        resp = client.get(url)
        assert resp.status_code == 200

    def test_info_admin_cannot_delete_basic_data(self, info_admin):
        assert not info_admin.has_perm("core.delete_supplier")
        assert not info_admin.has_perm("core.delete_team")

    def test_keeper_cannot_delete_basic_data(self, keeper):
        assert not keeper.has_perm("core.delete_supplier")
        assert not keeper.has_perm("core.delete_team")


@pytest.mark.django_db
class TestDeactivateAction:
    def test_deactivate_action_exists(self):
        assert "deactivate_selected" in _get_action_names(Team)

    def test_deactivate_teams(self, client, planner, project):
        t1 = Team.objects.create(project=project, team_name="班组1")
        t2 = Team.objects.create(project=project, team_name="班组2")
        client.force_login(planner)
        url = reverse("admin:core_team_changelist")
        resp = client.post(
            url,
            {
                "action": "deactivate_selected",
                "_selected_action": [str(t1.pk), str(t2.pk)],
                "select_across": "0",
                "index": "0",
            },
            follow=True,
        )
        content = resp.content.decode()
        # Debug: print relevant content
        if "deactivate" in content.lower() or "停用" in content:
            pass
        assert resp.status_code == 200
        t1.refresh_from_db()
        t2.refresh_from_db()
        assert t1.is_active is False, f"Response content snippet: {content[:500]}"
        assert t2.is_active is False

    def test_deactivate_warehouses(self, client, planner, project):
        w = DictWarehouse.objects.create(project=project, warehouse_name="仓库A")
        client.force_login(planner)
        url = reverse("admin:core_dictwarehouse_changelist")
        resp = client.post(
            url,
            {"action": "deactivate_selected", "_selected_action": [str(w.pk)]},
            follow=True,
        )
        assert resp.status_code == 200
        w.refresh_from_db()
        assert w.is_active is False

    def test_deactivate_drawings(self, client, planner, project):
        d = DrawingInfo.objects.create(project=project, drawing_no="DWG-X", drawing_version="v1")
        client.force_login(planner)
        url = reverse("admin:core_drawinginfo_changelist")
        resp = client.post(
            url,
            {"action": "deactivate_selected", "_selected_action": [str(d.pk)]},
            follow=True,
        )
        assert resp.status_code == 200
        d.refresh_from_db()
        assert d.is_active is False


@pytest.mark.django_db
class TestDeletionLogAdmin:
    def test_deletion_log_registered(self):
        from django.contrib.admin.sites import site

        assert DeletionLog in site._registry

    def test_deletion_log_readonly(self, client, superuser):
        DeletionLog.objects.create(
            object_type="Test",
            object_id=1,
            object_name="测试",
            reason="测试原因",
            deleted_by=superuser,
        )
        client.force_login(superuser)
        url = reverse("admin:core_deletionlog_changelist")
        resp = client.get(url)
        assert resp.status_code == 200
        assert "delete_selected" not in resp.content.decode()

    def test_deletion_log_no_add(self, client, superuser):
        client.force_login(superuser)
        url = reverse("admin:core_deletionlog_add")
        resp = client.get(url)
        assert resp.status_code == 403

    def test_deletion_log_no_change(self, client, superuser):
        log = DeletionLog.objects.create(
            object_type="Test",
            object_id=1,
            object_name="测试",
            reason="测试原因",
            deleted_by=superuser,
        )
        client.force_login(superuser)
        url = reverse("admin:core_deletionlog_change", args=[log.pk])
        resp = client.get(url)
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "readonly" in content.lower() or "disabled" in content.lower()

    def test_deletion_log_no_delete(self, client, superuser):
        log = DeletionLog.objects.create(
            object_type="Test",
            object_id=1,
            object_name="测试",
            reason="测试原因",
            deleted_by=superuser,
        )
        client.force_login(superuser)
        url = reverse("admin:core_deletionlog_delete", args=[log.pk])
        resp = client.get(url)
        assert resp.status_code == 403 or resp.status_code == 302

    def test_planner_can_view_deletion_log(self, client, planner):
        client.force_login(planner)
        url = reverse("admin:core_deletionlog_changelist")
        resp = client.get(url)
        assert resp.status_code == 200

    def test_info_admin_cannot_view_deletion_log(self, client, info_admin):
        client.force_login(info_admin)
        url = reverse("admin:core_deletionlog_changelist")
        resp = client.get(url)
        assert resp.status_code == 403

    def test_keeper_cannot_view_deletion_log(self, client, keeper):
        client.force_login(keeper)
        url = reverse("admin:core_deletionlog_changelist")
        resp = client.get(url)
        assert resp.status_code == 403
