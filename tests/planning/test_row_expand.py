"""T3b: 行展开功能测试。"""

from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

pytestmark = pytest.mark.django_db


class TestRowExpandFeature:
    """测试行展开功能。"""

    def test_expand_button_exists_in_edit_page(self, planner_user, project, draft_plan):
        """编辑页面每行有展开按钮。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan.pk]))
        content = response.content.decode()
        assert 'class="btn-expand"' in content
        assert "toggleRowExpand" in content

    def test_expand_row_hidden_by_default(self, planner_user, project, draft_plan):
        """展开行默认隐藏。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan.pk]))
        content = response.content.decode()
        assert 'class="expand-row" style="display: none;"' in content

    def test_expand_row_has_three_fields(self, planner_user, project, draft_plan):
        """展开行包含所需资料、其他备注、规格快照三个字段。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan.pk]))
        content = response.content.decode()
        assert 'name="item_required_documents_note"' in content
        assert 'name="item_remark"' in content
        assert "规格快照" in content

    def test_save_expand_fields(self, planner_user, project, draft_plan, material):
        """保存时展开区域的字段数据被正确保存。"""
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
                "material_id": [str(item.material.pk)],
                "item_qty": ["10"],
                "item_unit": ["米"],
                "item_need_date": ["2026-12-01"],
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_required_documents_note": ["质量证明书、监检报告"],
                "item_remark": ["要求2026年12月交货"],
            },
        )
        assert response.status_code == 302

        draft_plan.refresh_from_db()
        item = draft_plan.items.first()
        assert item.required_documents_note == "质量证明书、监检报告"
        assert item.remark == "要求2026年12月交货"

    def test_expand_fields_preserved_on_validation_error(self, planner_user, project, draft_plan, material):
        """验证失败时展开区域的字段数据被保留。"""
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
                "material_id": [str(item.material.pk)],
                "item_qty": ["-5"],  # 无效数量
                "item_unit": ["米"],
                "item_need_date": [""],
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_required_documents_note": ["质量证明书"],
                "item_remark": ["特殊要求"],
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "质量证明书" in content
        assert "特殊要求" in content

    def test_new_plan_has_expand_button(self, planner_user, project):
        """新建计划页面也有展开按钮。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_new"))
        content = response.content.decode()
        assert 'class="btn-expand"' in content

    def test_expand_col_in_table_header(self, planner_user, project, draft_plan):
        """表头有展开列。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan.pk]))
        content = response.content.decode()
        assert 'class="col-expand"' in content
