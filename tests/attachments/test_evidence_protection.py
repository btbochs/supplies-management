"""T10b 第三步：作废依据附件保护测试。"""

from __future__ import annotations

import uuid
from datetime import date

import pytest
from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.test import Client

from apps.attachments.models import Attachment, AttachmentType
from apps.core.models import DrawingInfo, MaterialMaster, Project, ProjectStatus, StandardReference, Team
from apps.planning.models import DemandPlan, DemandPlanCancellation, DemandPlanItem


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
    return MaterialMaster.objects.create(
        name="无缝钢管",
        spec_model="Φ159×6",
        material_texture="20",
        standard_reference=std,
        base_unit="米",
    )


@pytest.fixture
def team(project):
    return Team.objects.create(project=project, team_name="班组A")


@pytest.fixture
def drawing(project):
    return DrawingInfo.objects.create(project=project, drawing_no="DWG-001", drawing_version="v1")


@pytest.fixture
def planner(db):
    user = User.objects.create_user(username="ev_planner", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def info_admin(db):
    user = User.objects.create_user(username="ev_info", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="信息管理员"))
    return user


@pytest.fixture
def keeper(db):
    user = User.objects.create_user(username="ev_keeper", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="仓库管理员"))
    return user


def _create_cancellation_with_evidence(plan, user, content_type):
    """创建一个带作废依据的作废记录。"""
    group_id = uuid.uuid4()
    cancellation = DemandPlanCancellation.objects.create(
        demand_plan=plan,
        demand_plan_item=None,
        reason_type="plan_error",
        reason_desc="测试作废",
        recorded_by=user,
        group_id=group_id,
    )
    att = Attachment.objects.create(
        content_type=content_type,
        object_id=plan.pk,
        project=plan.project,
        attachment_type=AttachmentType.CHANGE_EVIDENCE,
        original_name="evidence.pdf",
        stored_path="2026/11/test.pdf",
        size=1024,
        sha256="abc123",
        mime_type="application/pdf",
        uploaded_by=user,
        group_id=group_id,
    )
    return cancellation, att, group_id


@pytest.mark.django_db
class TestCancellationEvidenceProtection:
    def test_planner_cannot_delete_evidence(self, planner, project, team, drawing, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        ct = ContentType.objects.get_for_model(DemandPlan)
        _, att, _ = _create_cancellation_with_evidence(plan, planner, ct)

        client = Client()
        client.force_login(planner)
        resp = client.post(f"/attachments/{att.pk}/delete/", {"reason": "测试删除"})
        assert resp.status_code == 403
        data = resp.json()
        assert "不可删除" in data["error"] or "作废依据" in data["error"]

    def test_info_admin_cannot_delete_evidence(self, info_admin, planner, project, team, drawing, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        ct = ContentType.objects.get_for_model(DemandPlan)
        _, att, _ = _create_cancellation_with_evidence(plan, planner, ct)

        client = Client()
        client.force_login(info_admin)
        resp = client.post(f"/attachments/{att.pk}/delete/", {"reason": "测试删除"})
        assert resp.status_code == 403

    def test_keeper_cannot_delete_own_evidence(self, keeper, planner, project, team, drawing, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        ct = ContentType.objects.get_for_model(DemandPlan)
        _, att, _ = _create_cancellation_with_evidence(plan, keeper, ct)

        client = Client()
        client.force_login(keeper)
        resp = client.post(f"/attachments/{att.pk}/delete/", {"reason": "测试删除"})
        assert resp.status_code == 403

    def test_uploader_cannot_delete_own_evidence(self, planner, project, team, drawing, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        ct = ContentType.objects.get_for_model(DemandPlan)
        _, att, _ = _create_cancellation_with_evidence(plan, planner, ct)

        client = Client()
        client.force_login(planner)
        resp = client.post(f"/attachments/{att.pk}/delete/", {"reason": "测试删除"})
        assert resp.status_code == 403
        att.refresh_from_db()
        assert not att.is_deleted

    def test_non_evidence_attachment_can_still_be_deleted(self, planner, project, team, drawing, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        ct = ContentType.objects.get_for_model(DemandPlan)
        att = Attachment.objects.create(
            content_type=ct,
            object_id=plan.pk,
            project=plan.project,
            attachment_type=AttachmentType.OTHER,
            original_name="normal.pdf",
            stored_path="2026/11/normal.pdf",
            size=1024,
            sha256="abc123",
            mime_type="application/pdf",
            uploaded_by=planner,
        )

        client = Client()
        client.force_login(planner)
        resp = client.post(f"/attachments/{att.pk}/delete/", {"reason": "不再需要"})
        assert resp.status_code == 200
        att.refresh_from_db()
        assert att.is_deleted

    def test_list_api_marks_evidence_as_not_deletable(self, planner, project, team, drawing, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        ct = ContentType.objects.get_for_model(DemandPlan)
        _, att, _ = _create_cancellation_with_evidence(plan, planner, ct)

        client = Client()
        client.force_login(planner)
        resp = client.get(f"/attachments/list/?content_type_id={ct.pk}&object_id={plan.pk}")
        assert resp.status_code == 200
        data = resp.json()
        evidence_items = [a for a in data["attachments"] if a["id"] == att.pk]
        assert len(evidence_items) == 1
        assert evidence_items[0]["can_delete"] is False
        assert evidence_items[0]["is_cancellation_evidence"] is True
