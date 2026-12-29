"""T10b 第三步：草稿删除页面测试。"""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth.models import Group, User
from django.urls import reverse

from apps.core.models import (
    DeletionLog,
    DictMaterialTexture,
    DrawingInfo,
    MaterialMaster,
    MaterialVariety,
    Project,
    ProjectStatus,
    StandardReference,
    Team,
)
from apps.planning.models import DemandPlan, DemandPlanItem


@pytest.fixture
def project(db):
    return Project.objects.create(project_name="测试项目", project_code="P001", status=ProjectStatus.ACTIVE)


@pytest.fixture
def std(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163", standard_no="GB/T 8163-2018", standard_name="输送流体用无缝钢管"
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
    user = User.objects.create_user(username="page_planner", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def info_admin(db):
    user = User.objects.create_user(username="page_info", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="信息管理员"))
    return user


@pytest.fixture
def keeper(db):
    user = User.objects.create_user(username="page_keeper", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="仓库管理员"))
    return user


@pytest.fixture
def draft_plan(project, team, drawing, planner, material):
    plan = DemandPlan.objects.create(
        project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
    )
    DemandPlanItem.objects.create(
        demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
    )
    return plan


@pytest.fixture
def submitted_plan(project, team, drawing, planner, material):
    plan = DemandPlan.objects.create(
        project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
    )
    DemandPlanItem.objects.create(
        demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
    )
    from apps.planning.services.demand_plan import submit_plan

    submit_plan(plan, planner)
    return plan


@pytest.mark.django_db
class TestDraftDeleteButtonVisibility:
    def test_planner_sees_delete_button_on_draft(self, client, planner, draft_plan):
        client.force_login(planner)
        url = reverse("planning:demand_plan_edit", args=[draft_plan.pk])
        resp = client.get(url)
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "删除草稿" in content

    def test_info_admin_sees_delete_button_on_draft(self, client, info_admin, project, team, drawing, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=info_admin
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        client.force_login(info_admin)
        url = reverse("planning:demand_plan_edit", args=[plan.pk])
        resp = client.get(url)
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "删除草稿" in content

    def test_keeper_cannot_access_edit_page(self, client, keeper, draft_plan):
        client.force_login(keeper)
        url = reverse("planning:demand_plan_edit", args=[draft_plan.pk])
        resp = client.get(url)
        assert resp.status_code == 403

    def test_no_delete_button_on_submitted_plan(self, client, planner, submitted_plan):
        client.force_login(planner)
        url = reverse("planning:demand_plan_detail", args=[submitted_plan.pk])
        resp = client.get(url)
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "删除草稿" not in content


@pytest.mark.django_db
class TestDraftDeleteView:
    def test_get_delete_confirmation_page(self, client, planner, draft_plan):
        client.force_login(planner)
        url = reverse("planning:demand_plan_delete", args=[draft_plan.pk])
        resp = client.get(url)
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "删除草稿" in content
        assert "删除原因" in content

    def test_post_delete_with_reason(self, client, planner, draft_plan):
        pk = draft_plan.pk
        client.force_login(planner)
        url = reverse("planning:demand_plan_delete", args=[pk])
        resp = client.post(url, {"reason": "录入错误，删除此草稿"}, follow=True)
        assert resp.status_code == 200
        assert not DemandPlan.objects.filter(pk=pk).exists()
        assert DeletionLog.objects.filter(object_type="DemandPlan", object_id=pk).exists()

    def test_post_delete_empty_reason_rejected(self, client, planner, draft_plan):
        pk = draft_plan.pk
        client.force_login(planner)
        url = reverse("planning:demand_plan_delete", args=[pk])
        resp = client.post(url, {"reason": ""}, follow=True)
        assert resp.status_code == 200
        assert DemandPlan.objects.filter(pk=pk).exists()

    def test_post_delete_short_reason_rejected(self, client, planner, draft_plan):
        pk = draft_plan.pk
        client.force_login(planner)
        url = reverse("planning:demand_plan_delete", args=[pk])
        resp = client.post(url, {"reason": "删"}, follow=True)
        assert resp.status_code == 200
        assert DemandPlan.objects.filter(pk=pk).exists()

    def test_cannot_delete_submitted_plan(self, client, planner, submitted_plan):
        pk = submitted_plan.pk
        client.force_login(planner)
        url = reverse("planning:demand_plan_delete", args=[pk])
        resp = client.post(url, {"reason": "测试删除"}, follow=True)
        assert resp.status_code == 200
        assert DemandPlan.objects.filter(pk=pk).exists()

    def test_keeper_cannot_access_delete_page(self, client, keeper, draft_plan):
        client.force_login(keeper)
        url = reverse("planning:demand_plan_delete", args=[draft_plan.pk])
        resp = client.get(url)
        assert resp.status_code == 403

    def test_unauthenticated_redirected(self, client, draft_plan):
        url = reverse("planning:demand_plan_delete", args=[draft_plan.pk])
        resp = client.get(url)
        assert resp.status_code == 302
