"""T10: 上传视图页面级测试。"""

from __future__ import annotations

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse

from apps.attachments.models import AttachmentType


def _upload_url():
    return reverse("attachments:upload")


def _login_and_set_project(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()


def _make_file(name, content, content_type="application/octet-stream"):
    return SimpleUploadedFile(name, content, content_type=content_type)


def _post_upload(client, ct, obj, attachment_type, files, remark="", confirm_duplicate=False):
    data = {
        "content_type_id": str(ct.pk),
        "object_id": str(obj.pk),
        "attachment_type": attachment_type,
        "remark": remark,
    }
    if confirm_duplicate:
        data["confirm_duplicate"] = "1"
    if isinstance(files, list) or files is not None:
        data["files"] = files
    return client.post(_upload_url(), data)


@pytest.mark.django_db
class TestUploadAuth:
    def test_unauthenticated_redirects_to_login(self):
        client = Client()
        response = client.post(_upload_url(), {})
        assert response.status_code == 302
        assert "/accounts/login/" in response.url or "login" in response.url

    def test_get_returns_405(self, t10_planner, t10_project):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_project)
        response = client.get(_upload_url())
        assert response.status_code == 405


@pytest.mark.django_db
class TestUploadPermission:
    def test_planner_upload_success(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        f = _make_file("test.pdf", pdf_content, "application/pdf")
        response = _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, f)
        assert response.status_code == 200
        body = response.json()
        assert len(body["saved"]) == 1
        assert len(body["errors"]) == 0

    def test_info_admin_upload_to_others_plan_rejected(
        self, t10_info_admin, t10_demand_plan, attachment_root, pdf_content
    ):
        """T5e：信息管理员只能改自己录入的单据，他人单据的附件不能上传。"""
        client = Client()
        _login_and_set_project(client, t10_info_admin, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        f = _make_file("test.pdf", pdf_content, "application/pdf")
        response = _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, f)
        assert response.status_code == 403

    def test_info_admin_upload_to_own_entry_success(
        self,
        t10_info_admin,
        t10_planner,
        t10_project,
        t10_team,
        t10_drawing,
        t10_material,
        attachment_root,
        pdf_content,
    ):
        """T5e：信息管理员代录（责任计划员=计划员）的单据可以上传附件。"""
        from apps.planning.models import DemandPlan

        plan = DemandPlan.objects.create(
            project=t10_project,
            team=t10_team,
            drawing=t10_drawing,
            submitted_by="王五",
            entered_by=t10_info_admin,
            responsible_planner=t10_planner,
        )
        client = Client()
        _login_and_set_project(client, t10_info_admin, t10_project)
        ct = ContentType.objects.get_for_model(plan)
        f = _make_file("test.pdf", pdf_content, "application/pdf")
        response = _post_upload(client, ct, plan, AttachmentType.OTHER, f)
        assert response.status_code == 200
        body = response.json()
        assert len(body["saved"]) == 1

    def test_keeper_upload_to_demand_plan_rejected(self, t10_keeper, t10_demand_plan, attachment_root, pdf_content):
        client = Client()
        _login_and_set_project(client, t10_keeper, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        f = _make_file("test.pdf", pdf_content, "application/pdf")
        response = _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, f)
        assert response.status_code == 403

    def test_keeper_upload_to_test_object_success(
        self, t10_keeper, registered_test_model, attachment_root, pdf_content
    ):
        client = Client()
        _login_and_set_project(client, t10_keeper, registered_test_model)
        ct = ContentType.objects.get_for_model(registered_test_model)
        f = _make_file("test.pdf", pdf_content, "application/pdf")
        response = _post_upload(client, ct, registered_test_model, AttachmentType.OTHER, f)
        assert response.status_code == 200
        body = response.json()
        assert len(body["saved"]) == 1

    def test_superuser_upload_success(self, t10_superuser, t10_demand_plan, attachment_root, pdf_content):
        client = Client()
        _login_and_set_project(client, t10_superuser, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        f = _make_file("test.pdf", pdf_content, "application/pdf")
        response = _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, f)
        assert response.status_code == 200


@pytest.mark.django_db
class TestUploadValidation:
    def test_upload_exe_rejected(self, t10_planner, t10_demand_plan, attachment_root, exe_content):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        f = _make_file("virus.exe", exe_content)
        response = _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, f)
        assert response.status_code == 200
        body = response.json()
        assert len(body["errors"]) == 1
        assert "不允许" in body["errors"][0]["error"]

    def test_upload_txt_as_pdf_rejected(self, t10_planner, t10_demand_plan, attachment_root, txt_content):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        f = _make_file("fake.pdf", txt_content, "application/pdf")
        response = _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, f)
        assert response.status_code == 200
        body = response.json()
        assert len(body["errors"]) == 1
        assert "不符" in body["errors"][0]["error"]

    def test_upload_oversize_rejected(self, t10_planner, t10_demand_plan, attachment_root, settings):
        settings.ATTACHMENT_MAX_SIZE = 10
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        f = _make_file("big.pdf", b"%PDF-1.4 this is too large", "application/pdf")
        response = _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, f)
        assert response.status_code == 200
        body = response.json()
        assert len(body["errors"]) == 1
        assert "大小" in body["errors"][0]["error"] or "超过" in body["errors"][0]["error"]

    def test_upload_no_files_rejected(self, t10_planner, t10_demand_plan, attachment_root):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        response = _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, None)
        assert response.status_code == 400
        body = response.json()
        assert "文件" in body["error"]

    def test_upload_total_size_exceeded(
        self, t10_planner, t10_demand_plan, attachment_root, pdf_content, jpg_content, settings
    ):
        settings.ATTACHMENT_MAX_TOTAL_SIZE = len(pdf_content) + 1
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        f1 = _make_file("test1.pdf", pdf_content, "application/pdf")
        f2 = _make_file("test2.jpg", jpg_content, "image/jpeg")
        response = _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, [f1, f2])
        assert response.status_code == 400
        body = response.json()
        assert "总大小" in body["error"] or "总" in body["error"]

    def test_upload_type_not_in_allowed_types(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        f = _make_file("contract.pdf", pdf_content, "application/pdf")
        response = _post_upload(client, ct, t10_demand_plan, AttachmentType.CONTRACT, f)
        assert response.status_code == 400
        body = response.json()
        assert "不允许" in body["error"] or "类型" in body["error"]

    def test_upload_to_other_project_rejected(
        self, t10_planner, t10_project, t10_demand_plan_other_project, attachment_root, pdf_content
    ):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_project)
        ct = ContentType.objects.get_for_model(t10_demand_plan_other_project)
        f = _make_file("test.pdf", pdf_content, "application/pdf")
        response = _post_upload(client, ct, t10_demand_plan_other_project, AttachmentType.OTHER, f)
        assert response.status_code == 404

    def test_upload_unregistered_object_404(self, t10_planner, t10_project, attachment_root, pdf_content):
        """未注册的对象类型返回 404。"""
        from apps.attachments.registry import _ATTACHMENT_REGISTRY

        client = Client()
        _login_and_set_project(client, t10_planner, t10_project)
        ct = ContentType.objects.get_for_model(t10_project)
        key = f"{t10_project._meta.app_label}.{t10_project.__class__.__name__}"
        saved = _ATTACHMENT_REGISTRY.pop(key, None)
        try:
            f = _make_file("test.pdf", pdf_content, "application/pdf")
            response = _post_upload(client, ct, t10_project, AttachmentType.OTHER, f)
            assert response.status_code == 404
        finally:
            if saved is not None:
                _ATTACHMENT_REGISTRY[key] = saved


@pytest.mark.django_db
class TestUploadDuplicate:
    def test_duplicate_prompts_confirm(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        f1 = _make_file("test1.pdf", pdf_content, "application/pdf")
        _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, f1)

        f2 = _make_file("test2.pdf", pdf_content, "application/pdf")
        response = _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, f2)
        assert response.status_code == 200
        body = response.json()
        assert len(body["duplicates"]) == 1
        assert len(body["saved"]) == 0

    def test_duplicate_confirmed_saves(self, t10_planner, t10_demand_plan, attachment_root, pdf_content):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        f1 = _make_file("test1.pdf", pdf_content, "application/pdf")
        _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, f1)

        f2 = _make_file("test2.pdf", pdf_content, "application/pdf")
        response = _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, f2, confirm_duplicate=True)
        assert response.status_code == 200
        body = response.json()
        assert len(body["saved"]) == 1
        assert len(body["duplicates"]) == 0


@pytest.mark.django_db
class TestUploadMultipleFiles:
    def test_mixed_success_and_errors(self, t10_planner, t10_demand_plan, attachment_root, pdf_content, exe_content):
        client = Client()
        _login_and_set_project(client, t10_planner, t10_demand_plan.project)
        ct = ContentType.objects.get_for_model(t10_demand_plan)
        f1 = _make_file("good.pdf", pdf_content, "application/pdf")
        f2 = _make_file("bad.exe", exe_content)
        response = _post_upload(client, ct, t10_demand_plan, AttachmentType.OTHER, [f1, f2])
        assert response.status_code == 200
        body = response.json()
        assert len(body["saved"]) == 1
        assert len(body["errors"]) == 1
