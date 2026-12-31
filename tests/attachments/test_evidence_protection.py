"""T10b 第三步：作废依据附件保护测试。"""

from __future__ import annotations

import uuid
from datetime import date

import pytest
from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.test import Client

from apps.attachments.models import Attachment, AttachmentType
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
        assert "不可删除" in data["error"] or "受保护" in data["error"]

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
        assert evidence_items[0]["is_protected"] is True
        assert evidence_items[0]["is_cancellation_evidence"] is True

    def test_import_source_attachment_is_protected(self, planner, project):
        """导入原始文件类型的附件受保护，不可删除。"""
        from apps.attachments.services.attachment import is_attachment_protected

        ct = ContentType.objects.get_for_model(Project)
        att = Attachment.objects.create(
            content_type=ct,
            object_id=project.pk,
            project=project,
            attachment_type=AttachmentType.IMPORT_SOURCE,
            original_name="import.xlsx",
            stored_path="2026/11/import.xlsx",
            size=1024,
            sha256="abc123",
            mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            uploaded_by=planner,
        )
        assert is_attachment_protected(att) is True

    def test_normal_attachment_not_protected(self, planner, project):
        """普通附件不受保护。"""
        from apps.attachments.services.attachment import is_attachment_protected

        ct = ContentType.objects.get_for_model(Project)
        att = Attachment.objects.create(
            content_type=ct,
            object_id=project.pk,
            project=project,
            attachment_type=AttachmentType.OTHER,
            original_name="normal.pdf",
            stored_path="2026/11/normal.pdf",
            size=1024,
            sha256="abc123",
            mime_type="application/pdf",
            uploaded_by=planner,
        )
        assert is_attachment_protected(att) is False

    def test_n_plus_one_query_fix(self, planner, project, team, drawing, material):
        """批量判断受保护附件时，查询次数不随附件数量增加而增加。"""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from apps.attachments.services.attachment import get_protected_group_ids, is_attachment_protected

        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        ct = ContentType.objects.get_for_model(DemandPlan)

        # 创建 50 个附件（含 10 个作废依据 + 40 个普通附件）
        attachments = []
        for i in range(50):
            if i < 10:
                gid = uuid.uuid4()
                DemandPlanCancellation.objects.create(
                    demand_plan=plan,
                    reason_type="plan_error",
                    reason_desc=f"测试作废{i}",
                    recorded_by=planner,
                    group_id=gid,
                )
                att = Attachment.objects.create(
                    content_type=ct,
                    object_id=plan.pk,
                    project=project,
                    attachment_type=AttachmentType.CHANGE_EVIDENCE,
                    original_name=f"evidence{i}.pdf",
                    stored_path=f"2026/11/e{i}.pdf",
                    size=1024,
                    sha256=f"sha{i}",
                    mime_type="application/pdf",
                    uploaded_by=planner,
                    group_id=gid,
                )
            else:
                att = Attachment.objects.create(
                    content_type=ct,
                    object_id=plan.pk,
                    project=project,
                    attachment_type=AttachmentType.OTHER,
                    original_name=f"other{i}.pdf",
                    stored_path=f"2026/11/o{i}.pdf",
                    size=1024,
                    sha256=f"sha{i}",
                    mime_type="application/pdf",
                    uploaded_by=planner,
                )
            attachments.append(att)

        # 批量查询：只应查一次 DemandPlanCancellation
        with CaptureQueriesContext(connection) as ctx:
            protected_ids = get_protected_group_ids(attachments)
            for att in attachments:
                is_attachment_protected(att, protected_ids)

        cancellation_queries = [
            q for q in ctx.captured_queries if "planning_demandplancancellation" in q["sql"].lower()
        ]
        assert len(cancellation_queries) == 1, f"期望 1 次查询，实际 {len(cancellation_queries)} 次"
        assert len(protected_ids) == 10
