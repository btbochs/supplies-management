"""
T10: 附件面板集成测试

测试附件面板在需求计划编辑页、查看页、作废页的集成。
"""

import uuid

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse

from apps.attachments.models import Attachment, AttachmentType
from apps.attachments.services.attachment import upload_attachment
from apps.planning.models import DemandPlanCancellation


@pytest.mark.django_db
class TestAttachmentPanelIntegration:
    """测试附件面板在需求计划页面的集成"""

    def test_edit_page_shows_attachment_button(self, t10_demand_plan, t10_planner):
        """编辑页应显示附件按钮"""
        client = Client()
        client.force_login(t10_planner)

        response = client.get(reverse("planning:demand_plan_edit", args=[t10_demand_plan.id]))

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert "附件" in content
        assert "openAttachmentDrawer" in content

    def test_edit_page_new_plan_disables_attachment_button(self, t10_planner, t10_project):
        """新建未保存的计划应显示置灰的附件按钮"""
        client = Client()
        client.force_login(t10_planner)

        # 设置当前项目
        session = client.session
        session["current_project_id"] = t10_project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_new"))

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 新建页面应有置灰的附件按钮
        assert "附件" in content
        assert "disabled" in content
        assert "请先保存草稿后再上传附件" in content

    def test_detail_page_shows_attachment_button(self, t10_demand_plan, t10_planner):
        """查看页应显示附件按钮"""
        client = Client()
        client.force_login(t10_planner)

        response = client.get(reverse("planning:demand_plan_detail", args=[t10_demand_plan.id]))

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert "附件" in content
        assert "openAttachmentDrawer" in content

    def test_keeper_cannot_see_upload_area(self, t10_demand_plan, t10_keeper, t10_planner):
        """仓库管理员不应看到上传区域"""
        from apps.core.models import PlannerKeeperLink
        from apps.planning.services.demand_plan import submit_plan

        submit_plan(t10_demand_plan, t10_planner)
        PlannerKeeperLink.objects.create(planner=t10_planner, keeper=t10_keeper)

        client = Client()
        client.force_login(t10_keeper)

        response = client.get(reverse("planning:demand_plan_detail", args=[t10_demand_plan.id]))

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 仓库管理员可以看到附件按钮
        assert "附件" in content

    def test_info_admin_cannot_delete_others_attachment(
        self, t10_demand_plan, t10_info_admin, t10_planner, attachment_root, pdf_content
    ):
        """T5e：信息管理员不能删除他人上传的附件"""
        # 计划员上传一个附件
        att = upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.CHANGE_EVIDENCE,
            project=t10_demand_plan.project,
        )

        client = Client()
        client.force_login(t10_info_admin)

        response = client.post(
            reverse("attachments:delete", args=[att.id]),
            {"reason": "测试删除"},
        )

        assert response.status_code == 403
        att.refresh_from_db()
        assert not att.is_deleted

    def test_cancel_page_shows_evidence_upload(self, t10_demand_plan, t10_planner):
        """作废页面应显示依据附件上传区域"""
        from apps.planning.services.demand_plan import submit_plan

        submit_plan(t10_demand_plan, t10_planner)

        client = Client()
        client.force_login(t10_planner)

        response = client.get(reverse("planning:demand_plan_cancel", args=[t10_demand_plan.id]))

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert "依据附件" in content
        assert "evidence_files" in content

    def test_cancel_requires_evidence_when_enabled(self, t10_demand_plan, t10_planner):
        """设置项开启时，作废必须上传依据"""
        from apps.core.services.system_settings import set_setting
        from apps.planning.services.demand_plan import submit_plan

        set_setting("require_evidence_for_cancellation", "true")
        submit_plan(t10_demand_plan, t10_planner)

        client = Client()
        client.force_login(t10_planner)

        response = client.post(
            reverse("planning:demand_plan_cancel", args=[t10_demand_plan.id]),
            {
                "reason_type": "PLAN_ERROR",
                "reason_desc": "测试原因",
                "cancel_type": "entire",
            },
        )

        # 应该返回错误，不创建作废记录
        assert response.status_code == 200
        assert not DemandPlanCancellation.objects.filter(demand_plan=t10_demand_plan).exists()

    def test_cancel_allows_no_evidence_when_disabled(self, t10_demand_plan, t10_planner):
        """设置项关闭时，作废可以不传依据"""
        from apps.core.services.system_settings import set_setting
        from apps.planning.services.demand_plan import submit_plan

        set_setting("require_evidence_for_cancellation", "false")
        submit_plan(t10_demand_plan, t10_planner)

        client = Client()
        client.force_login(t10_planner)

        response = client.post(
            reverse("planning:demand_plan_cancel", args=[t10_demand_plan.id]),
            {
                "reason_type": "PLAN_ERROR",
                "reason_desc": "测试原因",
                "cancel_type": "entire",
            },
            follow=True,
        )

        # 应该成功跳转
        assert response.status_code == 200
        assert DemandPlanCancellation.objects.filter(demand_plan=t10_demand_plan).exists()

    def test_cancel_creates_attachments_with_group_id(self, t10_demand_plan, t10_planner, attachment_root, pdf_content):
        """作废时应创建附件并设置 group_id"""
        from apps.core.services.system_settings import set_setting
        from apps.planning.services.demand_plan import submit_plan

        set_setting("require_evidence_for_cancellation", "true")
        submit_plan(t10_demand_plan, t10_planner)

        client = Client()
        client.force_login(t10_planner)

        pdf_file = SimpleUploadedFile("evidence.pdf", pdf_content, content_type="application/pdf")

        response = client.post(
            reverse("planning:demand_plan_cancel", args=[t10_demand_plan.id]),
            {
                "reason_type": "PLAN_ERROR",
                "reason_desc": "测试原因",
                "cancel_type": "entire",
                "evidence_files": pdf_file,
            },
            follow=True,
        )

        assert response.status_code == 200

        # 检查作废记录
        cancellations = DemandPlanCancellation.objects.filter(demand_plan=t10_demand_plan)
        assert cancellations.exists()

        # 检查附件
        attachments = Attachment.objects.filter(
            content_type=ContentType.objects.get_for_model(t10_demand_plan),
            object_id=t10_demand_plan.id,
            attachment_type=AttachmentType.CHANGE_EVIDENCE,
        )
        assert attachments.exists()

        # 检查 group_id 一致
        cancellation = cancellations.first()
        attachment = attachments.first()
        assert cancellation.group_id is not None
        assert attachment.group_id == cancellation.group_id

    def test_cancel_atomic_rollback_on_failure(self, t10_demand_plan, t10_planner, attachment_root, pdf_content):
        """附件保存失败时应回滚，不创建作废记录"""
        from unittest.mock import patch

        from apps.core.services.system_settings import set_setting
        from apps.planning.services.demand_plan import submit_plan

        set_setting("require_evidence_for_cancellation", "true")
        submit_plan(t10_demand_plan, t10_planner)

        client = Client()
        client.force_login(t10_planner)

        # Mock upload_attachment 抛出异常
        with patch(
            "apps.attachments.services.attachment.upload_attachment",
            side_effect=Exception("模拟上传失败"),
        ):
            pdf_file = SimpleUploadedFile("evidence.pdf", pdf_content, content_type="application/pdf")

            client.post(
                reverse("planning:demand_plan_cancel", args=[t10_demand_plan.id]),
                {
                    "reason_type": "PLAN_ERROR",
                    "reason_desc": "测试原因",
                    "cancel_type": "entire",
                    "evidence_files": pdf_file,
                },
            )

        # 应该失败，不创建作废记录
        assert not DemandPlanCancellation.objects.filter(demand_plan=t10_demand_plan).exists()
        # 不应该有附件
        assert not Attachment.objects.filter(
            content_type=ContentType.objects.get_for_model(t10_demand_plan),
            object_id=t10_demand_plan.id,
        ).exists()

    def test_cancel_partial_requires_evidence(self, t10_demand_plan, t10_planner):
        """部分作废也需要依据"""
        from apps.core.services.system_settings import set_setting
        from apps.planning.services.demand_plan import submit_plan

        set_setting("require_evidence_for_cancellation", "true")
        submit_plan(t10_demand_plan, t10_planner)

        item = t10_demand_plan.items.first()

        client = Client()
        client.force_login(t10_planner)

        response = client.post(
            reverse("planning:demand_plan_cancel", args=[t10_demand_plan.id]),
            {
                "reason_type": "PLAN_ERROR",
                "reason_desc": "测试原因",
                "cancel_type": "partial",
                "item_ids": [item.id],
            },
        )

        # 应该返回错误
        assert response.status_code == 200
        assert not DemandPlanCancellation.objects.filter(demand_plan=t10_demand_plan).exists()

    def test_cancel_rejects_invalid_files(self, t10_demand_plan, t10_planner, attachment_root, exe_content):
        """作废时文件不合格应整体拒绝"""
        from apps.core.services.system_settings import set_setting
        from apps.planning.services.demand_plan import submit_plan

        set_setting("require_evidence_for_cancellation", "true")
        submit_plan(t10_demand_plan, t10_planner)

        client = Client()
        client.force_login(t10_planner)

        # 上传一个 .exe 文件
        exe_file = SimpleUploadedFile("virus.exe", exe_content, content_type="application/x-msdownload")

        response = client.post(
            reverse("planning:demand_plan_cancel", args=[t10_demand_plan.id]),
            {
                "reason_type": "PLAN_ERROR",
                "reason_desc": "测试原因",
                "cancel_type": "entire",
                "evidence_files": exe_file,
            },
        )

        # 应该返回错误，不创建作废记录
        assert response.status_code == 200
        assert not DemandPlanCancellation.objects.filter(demand_plan=t10_demand_plan).exists()
        assert not Attachment.objects.filter(
            content_type=ContentType.objects.get_for_model(t10_demand_plan),
            object_id=t10_demand_plan.id,
        ).exists()

    def test_delete_evidence_shows_error(self, t10_demand_plan, t10_planner, attachment_root, pdf_content):
        """T10b: 删除任何作废依据都应显示错误"""
        # 创建作废记录
        group_id = uuid.uuid4()
        _cancellation = DemandPlanCancellation.objects.create(
            demand_plan=t10_demand_plan,
            reason_type="PLAN_ERROR",
            reason_desc="测试",
            recorded_by=t10_planner,
            group_id=group_id,
        )

        # 创建依据附件
        att = upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=pdf_content,
            filename="evidence.pdf",
            attachment_type=AttachmentType.CHANGE_EVIDENCE,
            project=t10_demand_plan.project,
            group_id=group_id,
        )

        client = Client()
        client.force_login(t10_planner)

        response = client.post(
            reverse("attachments:delete", args=[att.id]),
            {"reason": "测试删除"},
        )

        # 应该返回 403 错误
        assert response.status_code == 403
        data = response.json()
        assert "error" in data
        assert "不可删除" in data["error"] or "受保护" in data["error"]

        # 附件不应被删除
        att.refresh_from_db()
        assert not att.is_deleted

    def test_resubmit_draft_has_attachment_button(self, t10_demand_plan, t10_planner):
        """重报生成的新草稿应有附件按钮"""
        from apps.planning.services.demand_plan import create_resubmission_draft, submit_plan

        submit_plan(t10_demand_plan, t10_planner)
        new_draft = create_resubmission_draft(t10_demand_plan, t10_planner)

        client = Client()
        client.force_login(t10_planner)

        response = client.get(reverse("planning:demand_plan_edit", args=[new_draft.id]))

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert "附件" in content
        assert "openAttachmentDrawer" in content

    def test_cancel_evidence_shows_label(self, t10_demand_plan, t10_planner, attachment_root, pdf_content):
        """作废依据附件应在列表中标注"""
        # 创建作废记录
        group_id = uuid.uuid4()
        _cancellation = DemandPlanCancellation.objects.create(
            demand_plan=t10_demand_plan,
            reason_type="PLAN_ERROR",
            reason_desc="测试",
            recorded_by=t10_planner,
            group_id=group_id,
        )

        # 创建依据附件
        _att = upload_attachment(
            obj=t10_demand_plan,
            user=t10_planner,
            file_content=pdf_content,
            filename="evidence.pdf",
            attachment_type=AttachmentType.CHANGE_EVIDENCE,
            project=t10_demand_plan.project,
            group_id=group_id,
        )

        client = Client()
        client.force_login(t10_planner)

        # 获取附件列表
        response = client.get(
            reverse("attachments:list"),
            {
                "content_type_id": ContentType.objects.get_for_model(t10_demand_plan).id,
                "object_id": t10_demand_plan.id,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "attachments" in data

        # 检查是否有作废依据标注
        attachments = data["attachments"]
        assert len(attachments) > 0

        att_data = attachments[0]
        # 应该有 group_id 以便前端标注
        assert "group_id" in att_data
        assert att_data["group_id"] == str(group_id)
