"""T5a 节点4：采购计划附件(n)计数测试。

验证页面渲染时 att_count 的初始值是本采购计划的有效附件数。
n = own + source，其中 own 由服务端渲染，source 由 JS 异步加载。
"""

from __future__ import annotations

import re

import pytest
from django.contrib.auth.models import Group, User
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

from apps.attachments.models import Attachment
from apps.core.models import (
    DrawingInfo,
    MaterialMaster,
    Project,
    ProjectStatus,
    StandardReference,
    Team,
    TeamDiscipline,
)
from apps.core.services.roles import ensure_roles
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan
from apps.procurement.models import (
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanItemDemandLink,
    ProcurementPlanStatus,
)


@pytest.fixture
def ac_project(db):
    return Project.objects.create(project_name="附件计数项目", project_code="AC", status=ProjectStatus.ACTIVE)


@pytest.fixture
def ac_planner(ac_project):
    ensure_roles()
    group = Group.objects.get(name="计划员")
    user = User.objects.create_user(username="ac_planner", password="test123", is_staff=True)
    user.groups.add(group)
    return user


@pytest.fixture
def ac_keeper(ac_project):
    ensure_roles()
    group = Group.objects.get(name="仓库管理员")
    user = User.objects.create_user(username="ac_keeper", password="test123", is_staff=True)
    user.groups.add(group)
    return user


@pytest.fixture
def ac_data(ac_project, ac_planner):
    std = StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )
    from apps.core.models import DictMaterialTexture, MaterialVariety

    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)
    team = Team.objects.create(
        project=ac_project, team_name="安装一班", leader="张三", discipline=TeamDiscipline.INSTALLATION
    )
    drawing = DrawingInfo.objects.create(project=ac_project, drawing_no="DWG-AC-001", purpose="主厂房")

    dp = DemandPlan.objects.create(
        project=ac_project, team=team, drawing=drawing, submitted_by="王五", entered_by=ac_planner
    )
    dpi = DemandPlanItem.objects.create(
        demand_plan=dp, line_no=1, material=mat, qty="100", unit="米", need_date="2027-06-01"
    )
    submit_plan(dp, ac_planner)

    draft_plan = ProcurementPlan.objects.create(
        project=ac_project, created_by=ac_planner, status=ProcurementPlanStatus.DRAFT
    )
    reported_plan = ProcurementPlan.objects.create(
        project=ac_project, created_by=ac_planner, status=ProcurementPlanStatus.REPORTED
    )
    for plan in [draft_plan, reported_plan]:
        item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=mat,
            discipline="installation",
            unit="米",
            qty_needed_total=100,
            qty_to_purchase=100,
        )
        ProcurementPlanItemDemandLink.objects.create(
            procurement_plan_item=item, demand_plan_item=dpi, allocated_qty=100
        )

    return {"dp": dp, "draft_plan": draft_plan, "reported_plan": reported_plan, "mat": mat, "team": team}


def _create_attachment(obj, uploaded_by, filename="test.pdf"):
    ct = ContentType.objects.get_for_model(obj)
    return Attachment.objects.create(
        content_type=ct,
        object_id=obj.pk,
        project=getattr(obj, "project", None),
        attachment_type="other",
        original_name=filename,
        stored_path=f"2026/12/{filename}",
        size=100,
        sha256="abc123",
        mime_type="application/pdf",
        uploaded_by=uploaded_by,
    )


@pytest.mark.django_db
class TestAttachmentCountInitialRender:
    """页面渲染时"附件(n)"的初始值只算本采购计划的有效附件。"""

    def test_edit_page_initial_count_own_only(self, client, ac_planner, ac_project, ac_data):
        """编辑页初始渲染的 att_count 只算本采购计划的有效附件数。"""
        client.force_login(ac_planner)
        session = client.session
        session["current_project_id"] = ac_project.id
        session.save()

        plan = ac_data["draft_plan"]
        _create_attachment(plan, ac_planner, "own1.pdf")
        _create_attachment(plan, ac_planner, "own2.pdf")

        response = client.get(reverse("procurement:plan_edit", args=[plan.pk]))
        assert response.status_code == 200
        content = response.content.decode()

        match = re.search(r"attachment-badge[^>]*>(\d+)</span>", content)
        assert match is not None, "应该有附件数量 badge"
        assert match.group(1) == "2", "初始值应该是本采购计划的 2 个附件"

    def test_edit_page_excludes_deleted_attachments(self, client, ac_planner, ac_project, ac_data):
        """已删除的附件不计入初始值。"""
        client.force_login(ac_planner)
        session = client.session
        session["current_project_id"] = ac_project.id
        session.save()

        plan = ac_data["draft_plan"]
        _create_attachment(plan, ac_planner, "valid.pdf")
        deleted_att = _create_attachment(plan, ac_planner, "deleted.pdf")
        deleted_att.is_deleted = True
        deleted_att.save()

        response = client.get(reverse("procurement:plan_edit", args=[plan.pk]))
        content = response.content.decode()

        match = re.search(r"attachment-badge[^>]*>(\d+)</span>", content)
        assert match is not None
        assert match.group(1) == "1", "已删除的附件不应计入"

    def test_detail_page_initial_count_own_only(self, client, ac_planner, ac_project, ac_data):
        """详情页初始渲染的 att_count 只算本采购计划的有效附件数。"""
        client.force_login(ac_planner)
        session = client.session
        session["current_project_id"] = ac_project.id
        session.save()

        plan = ac_data["reported_plan"]
        _create_attachment(plan, ac_planner, "own1.pdf")

        response = client.get(reverse("procurement:plan_detail", args=[plan.pk]))
        content = response.content.decode()

        match = re.search(r"attachment-badge[^>]*>(\d+)</span>", content)
        assert match is not None
        assert match.group(1) == "1"

    def test_detail_page_keeper_sees_correct_count(self, client, ac_keeper, ac_planner, ac_project, ac_data):
        """仓库管理员看到的数字也正确（本采购计划的有效附件数）。"""
        from apps.core.models import PlannerKeeperLink

        PlannerKeeperLink.objects.create(planner=ac_planner, keeper=ac_keeper)
        client.force_login(ac_keeper)
        session = client.session
        session["current_project_id"] = ac_project.id
        session.save()

        plan = ac_data["reported_plan"]
        _create_attachment(plan, ac_keeper, "keeper_file.pdf")
        _create_attachment(plan, ac_keeper, "another.pdf")

        response = client.get(reverse("procurement:plan_detail", args=[plan.pk]))
        content = response.content.decode()

        match = re.search(r"attachment-badge[^>]*>(\d+)</span>", content)
        assert match is not None
        assert match.group(1) == "2", "仓库管理员应看到 2 个有效附件"


@pytest.mark.django_db
class TestSourceAttachmentsAPI:
    """来源附件 API 返回的 total_count 只计算有效附件。"""

    def test_source_attachments_excludes_deleted(self, client, ac_planner, ac_project, ac_data):
        """来源需求计划的已删除附件不计入 total_count。"""
        client.force_login(ac_planner)
        session = client.session
        session["current_project_id"] = ac_project.id
        session.save()

        dp = ac_data["dp"]
        _create_attachment(dp, ac_planner, "src1.pdf")
        _create_attachment(dp, ac_planner, "src2.pdf")
        deleted_att = _create_attachment(dp, ac_planner, "deleted_src.pdf")
        deleted_att.is_deleted = True
        deleted_att.save()

        plan = ac_data["reported_plan"]
        response = client.get(reverse("procurement:plan_source_attachments", args=[plan.pk]))
        assert response.status_code == 200
        data = response.json()

        assert data["total_count"] == 2, "来源区只应有 2 个有效附件"
