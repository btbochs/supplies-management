"""T10: 下载视图页面级测试。"""

from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

from apps.attachments.models import AttachmentType
from apps.attachments.services.attachment import soft_delete_attachment, upload_attachment
from apps.attachments.services.storage import delete_file


def _download_url(pk):
    return reverse("attachments:download", args=[pk])


def _login_and_set_project(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()


def _create_attachment(obj, user, content, filename="test.pdf", att_type=AttachmentType.OTHER):
    return upload_attachment(
        obj=obj,
        user=user,
        file_content=content,
        filename=filename,
        attachment_type=att_type,
        project=getattr(obj, "project", None),
    )


@pytest.mark.django_db
class TestDownloadAuth:
    def test_unauthenticated_redirects(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        response = client.get(_download_url(att.pk))
        assert response.status_code == 302


@pytest.mark.django_db
class TestDownloadPermission:
    def test_planner_download(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.get(_download_url(att.pk))
        assert response.status_code == 200
        assert response["X-Content-Type-Options"] == "nosniff"
        assert "attachment" in response["Content-Disposition"]

    def test_info_admin_download(self, t10_info_admin, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_info_admin, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_info_admin, t10_demand_plan.project)
        response = client.get(_download_url(att.pk))
        assert response.status_code == 200

    def test_keeper_download(self, t10_planner, t10_keeper, t10_demand_plan, attachment_root, pdf_content):
        from apps.core.models import PlannerKeeperLink
        from apps.planning.services.demand_plan import submit_plan

        PlannerKeeperLink.objects.get_or_create(planner=t10_planner, keeper=t10_keeper)
        submit_plan(t10_demand_plan, t10_planner)  # T5e：仓库管理员看不到草稿的附件
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_keeper, t10_demand_plan.project)
        response = client.get(_download_url(att.pk))
        assert response.status_code == 200

    def test_superuser_download(self, t10_planner, t10_superuser, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        client.force_login(t10_superuser)
        session = client.session
        session["current_project_id"] = t10_demand_plan.project_id
        session.save()
        response = client.get(_download_url(att.pk))
        assert response.status_code == 200


@pytest.mark.django_db
class TestDownloadEdgeCases:
    def test_deleted_attachment_404(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        soft_delete_attachment(att, t10_planner, "测试删除")
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.get(_download_url(att.pk))
        assert response.status_code == 404

    def test_project_mismatch_404(
        self, t10_planner, t10_project, t10_project2, t10_demand_plan, attachment_root, pdf_content
    ):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        client = Client()
        _login_and_set_project(client, t10_planner, t10_project2)
        response = client.get(_download_url(att.pk))
        assert response.status_code == 404

    def test_disk_file_missing_chinese_error(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content)
        delete_file(att.stored_path)
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.get(_download_url(att.pk))
        assert response.status_code == 404
        content = response.content.decode("utf-8")
        assert "找不到" in content or "不存在" in content

    def test_content_disposition_chinese_name(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        att = _create_attachment(t10_demand_plan, t10_planner, pdf_content, filename="设计变更单.pdf")
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        response = client.get(_download_url(att.pk))
        assert response.status_code == 200
        cd = response["Content-Disposition"]
        assert "attachment" in cd
        assert "设计变更单" in cd or "utf-8" in cd.lower()

    def test_nonexistent_attachment_404(self, t10_planner, t10_project, attachment_root):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_project)
        response = client.get(_download_url(99999))
        assert response.status_code == 404

    def test_global_data_no_project_check(
        self, t10_planner, t10_project, registered_test_model, attachment_root, pdf_content
    ):
        """全局数据（project=None）的附件不受项目检查限制。"""
        att = upload_attachment(
            obj=registered_test_model,
            user=t10_planner,
            file_content=pdf_content,
            filename="test.pdf",
            attachment_type=AttachmentType.OTHER,
        )
        client = Client()
        _login_and_set_project(client, t10_planner, t10_project)
        response = client.get(_download_url(att.pk))
        assert response.status_code == 200
