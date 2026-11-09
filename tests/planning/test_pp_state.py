"""T3b第四步补充：验证失败后压力管道状态回显测试。"""

from __future__ import annotations

import pytest
from django.test import Client
from django.urls import reverse

pytestmark = pytest.mark.django_db


class TestPressurePipeStatePreservation:
    """验证失败后压力管道状态回显。"""

    def test_pp_state_preserved_after_validation_error(self, planner_user, project, team, drawing, material):
        """验证失败后，每行的压力管道状态与提交时一致。"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 提交两行：第一行否，第二行是（但没选等级 → 验证失败）
        response = client.post(
            reverse("planning:demand_plan_new"),
            {
                "action": "save_draft",
                "team_id": team.pk,
                "drawing_id": drawing.pk,
                "submitted_by": "王五",
                "material_id": [str(material.pk), str(material.pk)],
                "item_qty": ["10", "0"],  # 第二行数量 0 → 验证失败
                "item_unit": ["米", "米"],
                "item_need_date": ["", ""],
                "item_is_pressure_pipe": ["false", "true"],
                "item_pressure_pipe_grade_id": ["", ""],
                "item_approval_status": ["pending", "pending"],
                "item_current_submission_no": ["", ""],
                "item_brand_or_special_requirement": ["", ""],
                "item_required_documents_note": ["", ""],
                "item_remark": ["", ""],
            },
        )
        assert response.status_code == 200
        content = response.content.decode()

        # 验证错误信息存在
        assert "数量必须大于 0" in content

        # 验证 pp-hidden 字段：第一行 false，第二行 true
        # 用 hidden input 的 value 来检查（空行模板也有一个，所以至少找到3个）
        import re

        pp_values = re.findall(r'name="item_is_pressure_pipe"\s+value="([^"]*)"', content)
        assert len(pp_values) >= 2
        assert pp_values[0] == "false"
        assert pp_values[1] == "true"

    def test_grade_preserved_after_validation_error(self, planner_user, project, team, drawing, material, db):
        """验证失败后，等级选择被正确保留。"""
        from apps.core.models import DictPressurePipeGrade

        grade = DictPressurePipeGrade.objects.create(
            grade_code="GC1", grade_name="GC1级", default_required_documents="质量证明书"
        )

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
                "material_id": [str(material.pk), str(material.pk)],
                "item_qty": ["10", "0"],  # 第二行数量 0 → 验证失败
                "item_unit": ["米", "米"],
                "item_need_date": ["", ""],
                "item_is_pressure_pipe": ["false", "true"],
                "item_pressure_pipe_grade_id": ["", str(grade.pk)],
                "item_approval_status": ["pending", "pending"],
                "item_current_submission_no": ["", ""],
                "item_brand_or_special_requirement": ["", ""],
                "item_required_documents_note": ["", ""],
                "item_remark": ["", ""],
            },
        )
        assert response.status_code == 200
        content = response.content.decode()

        # 检查第二行的等级被选中
        import re

        # 找到所有 grade-select 的 selected option
        selected_grades = re.findall(
            r'class="grade-select[^"]*"[^>]*>.*?value="(\d+)"[^>]*selected', content, re.DOTALL
        )
        assert str(grade.pk) in selected_grades
