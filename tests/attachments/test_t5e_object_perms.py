"""T5e 步骤7：附件权限跟随父单据可见/可改范围。"""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

from apps.attachments.models import AttachmentType
from apps.attachments.services.attachment import upload_attachment
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan

pytestmark = pytest.mark.django_db


def _make_user(username, group_name):
    user = User.objects.create_user(username=username, password="x", is_staff=True)
    user.groups.add(Group.objects.get(name=group_name))
    return user


@pytest.fixture
def att_project(db):
    from apps.core.models import Project, ProjectStatus

    return Project.objects.create(project_name="附件项目", project_code="ATT5E", status=ProjectStatus.ACTIVE)


@pytest.fixture
def att_plan(att_project, attachment_root, db):
    from apps.core.models import DrawingInfo, MaterialVariety, Team

    team = Team.objects.create(project=att_project, team_name="附件班组", leader="张三")
    drawing = DrawingInfo.objects.create(project=att_project, drawing_no="DWG-ATT", purpose="主体")
    variety = MaterialVariety.objects.create(name="附件钢管", spec_model="Φ100", base_unit="米")
    material = variety.concrete_materials.create()

    planner_a = _make_user("att_planner_a", "计划员")
    planner_b = _make_user("att_planner_b", "计划员")

    plan = DemandPlan.objects.create(
        project=att_project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner_a
    )
    DemandPlanItem.objects.create(
        demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
    )
    submit_plan(plan, planner_a)

    att = upload_attachment(
        obj=plan,
        user=planner_a,
        file_content=b"%PDF-1.4 fake",
        filename="a.pdf",
        attachment_type=AttachmentType.OTHER,
        project=att_project,
    )
    return {"plan": plan, "att": att, "planner_a": planner_a, "planner_b": planner_b}


def _login(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()


class TestAttachmentObjectPerms:
    def test_other_planner_denied(self, client, att_project, att_plan):
        plan, att, _a, planner_b = att_plan["plan"], att_plan["att"], att_plan["planner_a"], att_plan["planner_b"]
        _login(client, planner_b, att_project)

        resp = client.get(
            reverse("attachments:list")
            + f"?content_type_id={ContentType.objects.get_for_model(plan).pk}&object_id={plan.pk}"
        )
        assert resp.status_code == 403

        resp = client.get(reverse("attachments:download", args=[att.pk]))
        assert resp.status_code == 403

        from django.core.files.uploadedfile import SimpleUploadedFile

        resp = client.post(
            reverse("attachments:upload"),
            {
                "content_type_id": ContentType.objects.get_for_model(plan).pk,
                "object_id": plan.pk,
                "attachment_type": AttachmentType.OTHER,
                "files": [SimpleUploadedFile("x.pdf", b"%PDF-1.4 fake", content_type="application/pdf")],
            },
        )
        assert resp.status_code == 403

    def test_responsible_planner_allowed(self, client, att_project, att_plan):
        att, planner_a = att_plan["att"], att_plan["planner_a"]
        _login(client, planner_a, att_project)
        resp = client.get(reverse("attachments:download", args=[att.pk]))
        assert resp.status_code == 200

    def test_info_admin_view_but_not_delete_others(self, client, att_project, att_plan):
        plan, att = att_plan["plan"], att_plan["att"]
        info = _make_user("att_info_x", "信息管理员")
        _login(client, info, att_project)
        # 可见（信息管理员看全部）
        resp = client.get(reverse("attachments:download", args=[att.pk]))
        assert resp.status_code == 200
        # 不能删他人上传的
        resp = client.post(reverse("attachments:delete", args=[att.pk]), {"reason": "清理"})
        assert resp.status_code == 403
        # 不能往他人单据上传
        from django.core.files.uploadedfile import SimpleUploadedFile

        resp = client.post(
            reverse("attachments:upload"),
            {
                "content_type_id": ContentType.objects.get_for_model(plan).pk,
                "object_id": plan.pk,
                "attachment_type": AttachmentType.OTHER,
                "files": [SimpleUploadedFile("x.pdf", b"%PDF-1.4 fake", content_type="application/pdf")],
            },
        )
        assert resp.status_code == 403

    def test_uploader_can_delete_own(self, client, att_project, att_plan, attachment_root):
        """信息管理员代录的单据上，自己上传的附件自己可以删。"""
        plan, planner_a = att_plan["plan"], att_plan["planner_a"]
        info = _make_user("att_info_y", "信息管理员")
        # info 代录一份计划（责任=planner_a）
        p2 = DemandPlan.objects.create(
            project=att_project,
            team=plan.team,
            drawing=plan.drawing,
            submitted_by="王五",
            entered_by=info,
            responsible_planner=planner_a,
        )
        att2 = upload_attachment(
            obj=p2,
            user=info,
            file_content=b"%PDF-1.4 fake2",
            filename="b.pdf",
            attachment_type=AttachmentType.OTHER,
            project=att_project,
        )
        _login(client, info, att_project)
        resp = client.post(reverse("attachments:delete", args=[att2.pk]), {"reason": "传错了"})
        assert resp.status_code == 200
        # 责任计划员也可以删（可改单据）
        _login(client, planner_a, att_project)
        att3 = upload_attachment(
            obj=p2,
            user=info,
            file_content=b"%PDF-1.4 fake3",
            filename="c.pdf",
            attachment_type=AttachmentType.OTHER,
            project=att_project,
        )
        resp = client.post(reverse("attachments:delete", args=[att3.pk]), {"reason": "清理"})
        assert resp.status_code == 200
