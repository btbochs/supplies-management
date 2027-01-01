"""T3b: 需求计划编辑页测试。"""

from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

pytestmark = pytest.mark.django_db


class TestDemandPlanEditView:
    """测试需求计划编辑页。"""

    def test_edit_page_accessible_by_planner(self, planner_user, project, draft_plan):
        """计划员可以访问编辑页。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan.pk]))
        assert response.status_code == 200

    def test_edit_page_denied_for_other_info_admin(self, info_admin_user, project, draft_plan):
        """T5e：信息管理员只能编辑自己录入的需求计划，他人录入的被拒绝。"""
        client = Client()
        client.force_login(info_admin_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan.pk]))
        assert response.status_code == 403

    def test_edit_page_accessible_for_own_entry_info_admin(self, info_admin_user, planner_user, project, team, drawing):
        """T5e：信息管理员可以编辑自己代录（责任计划员=计划员）的草稿。"""
        from apps.planning.models import DemandPlan

        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=info_admin_user,
            responsible_planner=planner_user,
        )
        client = Client()
        client.force_login(info_admin_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_edit", args=[plan.pk]))
        assert response.status_code == 200

    def test_edit_page_denied_for_keeper(self, keeper_user, project, draft_plan):
        """仓库管理员不能访问编辑页。"""
        client = Client()
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan.pk]))
        assert response.status_code == 403

    def test_edit_page_requires_login(self, draft_plan):
        """未登录用户被重定向到登录页。"""
        client = Client()
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan.pk]))
        assert response.status_code == 302
        assert "/login/" in response.url

    def test_edit_page_shows_header_fields(self, planner_user, project, draft_plan):
        """编辑页显示表头字段。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan.pk]))
        content = response.content.decode()
        assert "计划编号" in content
        assert draft_plan.plan_no in content
        assert "项目" in content
        assert "申报班组" in content
        assert "图号" in content
        assert "申报人" in content
        assert "实际操作人" in content
        assert "责任计划员" in content
        assert "状态" in content

    def test_edit_page_shows_items(self, planner_user, project, draft_plan, material):
        """编辑页显示明细。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan.pk]))
        content = response.content.decode()
        assert material.variety.name in content

    def test_edit_page_shows_action_buttons(self, planner_user, project, draft_plan):
        """草稿状态显示保存和提交按钮。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan.pk]))
        content = response.content.decode()
        assert "保存草稿" in content
        assert "提交" in content

    def test_edit_page_no_action_buttons_for_keeper(self, keeper_user, project, draft_plan):
        """仓库管理员看不到操作按钮。"""
        client = Client()
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan.pk]))
        # 仓库管理员被拒绝访问编辑页
        assert response.status_code == 403

    def test_edit_page_submitted_plan_readonly(self, planner_user, project, submitted_plan):
        """已提交的计划显示为只读。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_detail", args=[submitted_plan.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        # 已提交计划不显示保存和提交按钮
        assert 'name="action" value="save_draft"' not in content
        assert 'name="action" value="submit"' not in content

    def test_new_plan_page_accessible(self, planner_user, project):
        """新建需求计划页可以访问。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_new"))
        assert response.status_code == 200

    def test_new_plan_page_denied_for_keeper(self, keeper_user, project):
        """仓库管理员不能访问新建需求计划页。"""
        client = Client()
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_new"))
        assert response.status_code == 403

    def test_edit_page_shows_save_cancel_buttons(self, planner_user, project, draft_plan):
        """编辑页显示保存和取消按钮。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan.pk]))
        content = response.content.decode()
        assert "保存草稿" in content
        assert "返回列表" in content

    def test_save_draft_preserves_pressure_pipe_grade(
        self, planner_user, project, team, drawing, material, pressure_pipe_grade
    ):
        """验证保存草稿时压力管道等级被正确保存。"""
        from apps.planning.models import DemandPlan

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("planning:demand_plan_new")
        data = {
            "team_id": team.id,
            "drawing_id": drawing.id,
            "submitted_by": "张三",
            "material_id": [str(material.id)],
            "item_qty": ["10"],
            "item_unit": ["米"],
            "item_need_date": ["2024-12-01"],
            "item_is_pressure_pipe": ["true"],
            "item_pressure_pipe_grade_id": [str(pressure_pipe_grade.id)],
            "item_required_documents_note": ["资料"],
            "item_remark": ["备注"],
        }

        response = client.post(url, data)
        assert response.status_code == 302  # 重定向到编辑页

        plan = DemandPlan.objects.filter(project=project).order_by("-created_at").first()
        assert plan is not None

        item = plan.items.first()
        assert item.is_pressure_pipe is True
        assert item.pressure_pipe_grade_id == pressure_pipe_grade.id
        assert item.pressure_pipe_grade.grade_code == pressure_pipe_grade.grade_code
