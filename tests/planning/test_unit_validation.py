"""T4c: 录入页单位校验测试 - 服务端拒绝单位不等于物资登记单位的提交。"""

from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

from apps.planning.models import DemandPlan

pytestmark = pytest.mark.django_db


class TestUnitMustMatchMaterialBaseUnit:
    """服务端校验：明细的单位必须等于物资登记单位（base_unit）。"""

    def test_reject_unit_not_equal_base_unit(self, planner_user, project, team, drawing, material):
        """提交单位不等于物资登记单位时应被拒绝。

        material fixture 的 base_unit 是"米"，这里提交"kg"，应该被拒绝。
        """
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
                "item_unit": ["kg"],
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
        assert response.status_code == 200, "服务端应该拒绝单位不匹配的提交并返回 200"
        content = response.content.decode()
        assert "单位" in content and "物资登记单位" in content or "单位必须为" in content
        assert not DemandPlan.objects.filter(entered_by=planner_user).exists()

    def test_accept_unit_equal_base_unit(self, planner_user, project, team, drawing, material):
        """提交单位等于物资登记单位时应被接受。"""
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
        item = plan.items.first()
        assert item.unit == "米"

    def test_unit_auto_filled_from_material_when_empty(self, planner_user, project, team, drawing, material):
        """如果提交时单位为空的，服务端应自动使用物资登记单位。"""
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
                "item_unit": [""],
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
        item = plan.items.first()
        assert item.unit == "米"

    def test_reject_unit_on_edit_existing_draft(self, planner_user, project, draft_plan, material2):
        """编辑已有草稿时，单位不等于物资登记单位也应被拒绝。

        draft_plan 的物资 base_unit="米"，material2 的 base_unit="kg"。
        提交两行：第一行物资 base_unit="米" 但提交单位"kg"，应被拒绝。
        """
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        item = draft_plan.items.first()
        response = client.post(
            reverse("planning:demand_plan_edit", args=[draft_plan.pk]),
            {
                "action": "save_draft",
                "team_id": draft_plan.team.pk,
                "drawing_id": draft_plan.drawing.pk,
                "submitted_by": "王五",
                "group_system_demand_no": "",
                "remark": "",
                "material_id": [str(item.material.pk), str(material2.pk)],
                "item_qty": ["10", "20"],
                "item_unit": ["kg", "kg"],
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
        assert response.status_code == 200
        content = response.content.decode()
        assert "单位" in content
