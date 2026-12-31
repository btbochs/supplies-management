"""T3b: 需求计划编辑页保存和提交测试。"""

from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

from apps.planning.models import DemandPlan, DemandPlanStatus

pytestmark = pytest.mark.django_db


class TestSaveDraft:
    """测试保存草稿功能。"""

    def test_save_new_draft(self, planner_user, project, team, drawing, material):
        """新建并保存草稿。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_new"),
            {
                "action": "save_draft",
                "team_id": team.pk,
                "drawing_id": drawing.pk,
                "submitted_by": "王五",
                "group_system_demand_no": "",
                "remark": "",
                "material_id": [str(material.pk)],
                "item_qty": ["10"],
                "item_unit": ["米"],
                "item_need_date": ["2026-12-01"],
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_remark": [""],
                "item_required_documents_note": [""],
            },
        )
        assert response.status_code == 302

        plan = DemandPlan.objects.filter(entered_by=planner_user).latest("created_at")
        assert plan.status == DemandPlanStatus.DRAFT
        assert plan.team == team
        assert plan.drawing == drawing
        assert plan.submitted_by == "王五"
        assert plan.items.count() == 1
        item = plan.items.first()
        assert item.material == material
        assert item.line_no == 1

    def test_save_existing_draft(self, planner_user, project, draft_plan, material2):
        """编辑并保存已有草稿。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_edit", args=[draft_plan.pk]),
            {
                "action": "save_draft",
                "team_id": draft_plan.team.pk,
                "drawing_id": draft_plan.drawing.pk,
                "submitted_by": "王五",
                "group_system_demand_no": "GS-001",
                "remark": "测试备注",
                "material_id": [str(draft_plan.items.first().material.pk), str(material2.pk)],
                "item_qty": ["10", "20"],
                "item_unit": ["米", "kg"],
                "item_need_date": ["2026-12-01", "2026-12-15"],
                "item_is_pressure_pipe": ["false", "false"],
                "item_pressure_pipe_grade_id": ["", ""],
                "item_approval_status": ["pending", "pending"],
                "item_current_submission_no": ["", ""],
                "item_brand_or_special_requirement": ["", ""],
                "item_remark": ["", ""],
                "item_required_documents_note": ["", ""],
            },
        )
        assert response.status_code == 302
        draft_plan.refresh_from_db()
        assert draft_plan.group_system_demand_no == "GS-001"
        assert draft_plan.remark == "测试备注"
        assert draft_plan.items.count() == 2
        items = list(draft_plan.items.order_by("line_no"))
        assert items[0].line_no == 1
        assert items[1].line_no == 2

    def test_submit_draft(self, planner_user, project, draft_plan):
        """提交草稿。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        item = draft_plan.items.first()
        response = client.post(
            reverse("planning:demand_plan_edit", args=[draft_plan.pk]),
            {
                "action": "submit",
                "team_id": draft_plan.team.pk,
                "drawing_id": draft_plan.drawing.pk,
                "submitted_by": "王五",
                "group_system_demand_no": "",
                "remark": "",
                "material_id": [str(item.material.pk)],
                "item_qty": ["10"],
                "item_unit": ["米"],
                "item_need_date": ["2026-12-01"],
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_remark": [""],
                "item_required_documents_note": [""],
            },
        )
        assert response.status_code == 302
        draft_plan.refresh_from_db()
        assert draft_plan.status == DemandPlanStatus.SUBMITTED
        assert draft_plan.submit_date is not None

    def test_reject_negative_qty(self, planner_user, project, team, drawing, material):
        """拒绝负数数量。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_new"),
            {
                "action": "save_draft",
                "team_id": team.pk,
                "drawing_id": drawing.pk,
                "submitted_by": "王五",
                "material_id": [str(material.pk)],
                "item_qty": ["-5"],
                "item_unit": ["米"],
                "item_need_date": [""],
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_remark": [""],
                "item_required_documents_note": [""],
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "数量必须大于 0" in content

    def test_reject_zero_qty(self, planner_user, project, team, drawing, material):
        """拒绝零数量。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_new"),
            {
                "action": "save_draft",
                "team_id": team.pk,
                "drawing_id": drawing.pk,
                "submitted_by": "王五",
                "material_id": [str(material.pk)],
                "item_qty": ["0"],
                "item_unit": ["米"],
                "item_need_date": [""],
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_remark": [""],
                "item_required_documents_note": [""],
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "数量必须大于 0" in content

    def test_reject_pressure_pipe_without_grade(self, planner_user, project, team, drawing, material):
        """压力管道选「是」但没选等级时拒绝保存。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_new"),
            {
                "action": "save_draft",
                "team_id": team.pk,
                "drawing_id": drawing.pk,
                "submitted_by": "王五",
                "material_id": [str(material.pk)],
                "item_qty": ["10"],
                "item_unit": ["米"],
                "item_need_date": [""],
                "item_is_pressure_pipe": ["true"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_remark": [""],
                "item_required_documents_note": [""],
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "必须选择等级" in content

    def test_reject_empty_items(self, planner_user, project, team, drawing):
        """没有明细时拒绝保存。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_new"),
            {
                "action": "save_draft",
                "team_id": team.pk,
                "drawing_id": drawing.pk,
                "submitted_by": "王五",
                "material_id": [],
                "item_qty": [],
                "item_unit": [],
                "item_need_date": [],
                "item_is_pressure_pipe": [],
                "item_pressure_pipe_grade_id": [],
                "item_approval_status": [],
                "item_current_submission_no": [],
                "item_brand_or_special_requirement": [],
                "item_remark": [],
                "item_required_documents_note": [],
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "至少需要一条明细" in content

    def test_reject_missing_team(self, planner_user, project, drawing, material):
        """不选班组时拒绝保存。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_new"),
            {
                "action": "save_draft",
                "team_id": "",
                "drawing_id": drawing.pk,
                "submitted_by": "王五",
                "material_id": [str(material.pk)],
                "item_qty": ["10"],
                "item_unit": ["米"],
                "item_need_date": [""],
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_remark": [""],
                "item_required_documents_note": [""],
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "申报班组" in content

    def test_submit_redirects_to_detail(self, planner_user, project, draft_plan):
        """提交成功后重定向到详情页。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        item = draft_plan.items.first()
        response = client.post(
            reverse("planning:demand_plan_edit", args=[draft_plan.pk]),
            {
                "action": "submit",
                "team_id": draft_plan.team.pk,
                "drawing_id": draft_plan.drawing.pk,
                "submitted_by": "王五",
                "group_system_demand_no": "",
                "remark": "",
                "material_id": [str(item.material.pk)],
                "item_qty": ["10"],
                "item_unit": ["米"],
                "item_need_date": ["2026-12-01"],
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_remark": [""],
                "item_required_documents_note": [""],
            },
        )
        assert response.status_code == 302
        assert reverse("planning:demand_plan_detail", args=[draft_plan.pk]) in response.url

    def test_line_no_assigned_on_save(self, planner_user, project, team, drawing, material, material2):
        """保存时按顺序编号 line_no。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        client.post(
            reverse("planning:demand_plan_new"),
            {
                "action": "save_draft",
                "team_id": team.pk,
                "drawing_id": drawing.pk,
                "submitted_by": "王五",
                "material_id": [str(material.pk), str(material2.pk)],
                "item_qty": ["10", "20"],
                "item_unit": ["米", "kg"],
                "item_need_date": ["2026-12-01", "2026-12-15"],
                "item_is_pressure_pipe": ["false", "false"],
                "item_pressure_pipe_grade_id": ["", ""],
                "item_approval_status": ["pending", "pending"],
                "item_current_submission_no": ["", ""],
                "item_brand_or_special_requirement": ["", ""],
                "item_remark": ["", ""],
                "item_required_documents_note": ["", ""],
            },
        )
        plan = DemandPlan.objects.filter(entered_by=planner_user).latest("created_at")
        items = list(plan.items.order_by("line_no"))
        assert len(items) == 2
        assert items[0].line_no == 1
        assert items[1].line_no == 2

    def test_validation_error_preserves_form_data(self, planner_user, project, team, drawing, material):
        """验证失败时保留用户已输入的数据。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_new"),
            {
                "action": "save_draft",
                "team_id": team.pk,
                "drawing_id": drawing.pk,
                "submitted_by": "王五",
                "group_system_demand_no": "GS-TEST",
                "remark": "测试备注",
                "material_id": [str(material.pk)],
                "item_qty": ["-5"],
                "item_unit": ["米"],
                "item_need_date": ["2026-12-01"],
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": ["品牌A"],
                "item_remark": [""],
                "item_required_documents_note": [""],
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "数量必须大于 0" in content
        assert "王五" in content
        assert "GS-TEST" in content
        assert "测试备注" in content
        assert "品牌A" in content

    def test_detail_shows_cancel_resubmit_after_submit(self, planner_user, project, draft_plan):
        """提交后详情页显示作废和重报按钮。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        item = draft_plan.items.first()
        client.post(
            reverse("planning:demand_plan_edit", args=[draft_plan.pk]),
            {
                "action": "submit",
                "team_id": draft_plan.team.pk,
                "drawing_id": draft_plan.drawing.pk,
                "submitted_by": "王五",
                "group_system_demand_no": "",
                "remark": "",
                "material_id": [str(item.material.pk)],
                "item_qty": ["10"],
                "item_unit": ["米"],
                "item_need_date": ["2026-12-01"],
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_remark": [""],
                "item_required_documents_note": [""],
            },
        )

        response = client.get(reverse("planning:demand_plan_detail", args=[draft_plan.pk]))
        content = response.content.decode()
        assert "作废" in content
        assert "重报" in content
