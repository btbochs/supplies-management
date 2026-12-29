"""T10b 补充：后台需求计划详情页重定向到自定义页面。"""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from apps.core.models import (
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
def superuser(db):
    return User.objects.create_superuser(username="admin_redirect", password="test123", email="s@b.com")


@pytest.fixture
def draft_plan(project, team, drawing, superuser, material):
    plan = DemandPlan.objects.create(
        project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=superuser
    )
    DemandPlanItem.objects.create(
        demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
    )
    return plan


@pytest.fixture
def submitted_plan(project, team, drawing, superuser, material):
    plan = DemandPlan.objects.create(
        project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=superuser
    )
    DemandPlanItem.objects.create(
        demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
    )
    from apps.planning.services.demand_plan import submit_plan

    submit_plan(plan, superuser)
    return plan


@pytest.mark.django_db
class TestAdminChangeViewRedirect:
    def test_draft_redirects_to_edit_page(self, client, superuser, draft_plan, project):
        client.force_login(superuser)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        url = reverse("admin:planning_demandplan_change", args=[draft_plan.pk])
        resp = client.get(url)
        assert resp.status_code == 302
        assert f"/planning/demand-plan/{draft_plan.pk}/edit/" in resp["Location"]

    def test_submitted_redirects_to_detail_page(self, client, superuser, submitted_plan, project):
        client.force_login(superuser)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        url = reverse("admin:planning_demandplan_change", args=[submitted_plan.pk])
        resp = client.get(url)
        assert resp.status_code == 302
        assert resp["Location"].endswith(f"/planning/demand-plan/{submitted_plan.pk}/")
        assert "/edit/" not in resp["Location"]

    def test_cancelled_redirects_to_detail_page(self, client, superuser, submitted_plan, project):
        from apps.planning.services.demand_plan import cancel_plan

        cancel_plan(submitted_plan, superuser, "plan_error", "测试作废")
        client.force_login(superuser)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        url = reverse("admin:planning_demandplan_change", args=[submitted_plan.pk])
        resp = client.get(url)
        assert resp.status_code == 302
        assert resp["Location"].endswith(f"/planning/demand-plan/{submitted_plan.pk}/")
