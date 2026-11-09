"""T3b 收尾:需用日期必填测试"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from django.test import Client
from django.urls import reverse

from apps.planning.models import DemandPlan

pytestmark = pytest.mark.django_db


class TestNeedDateRequired:
    """测试需用日期必填功能"""

    def test_need_date_required_on_save_draft(self, planner_user, project, team, drawing, material):
        """测试保存草稿时需用日期必填"""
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
                "item_need_date": [""],  # 空日期
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_remark": [""],
                "item_required_documents_note": [""],
            },
        )

        # 应该返回表单错误(200 表示重新渲染表单)
        assert response.status_code == 200
        content = response.content.decode()
        assert "需用日期不能为空" in content

    def test_need_date_required_on_submit(self, planner_user, project, team, drawing, material):
        """测试提交时需用日期必填"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_new"),
            {
                "action": "submit",
                "team_id": team.pk,
                "drawing_id": drawing.pk,
                "submitted_by": "王五",
                "group_system_demand_no": "",
                "remark": "",
                "material_id": [str(material.pk)],
                "item_qty": ["10"],
                "item_unit": ["米"],
                "item_need_date": [""],  # 空日期
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_remark": [""],
                "item_required_documents_note": [""],
            },
        )

        # 应该返回表单错误
        assert response.status_code == 200
        content = response.content.decode()
        assert "需用日期不能为空" in content

    def test_need_date_allows_past_dates(self, planner_user, project, team, drawing, material):
        """测试需用日期允许早于今天的日期"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 使用过去的日期
        past_date = (date.today() - timedelta(days=30)).isoformat()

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
                "item_need_date": [past_date],  # 过去的日期
                "item_is_pressure_pipe": ["false"],
                "item_pressure_pipe_grade_id": [""],
                "item_approval_status": ["pending"],
                "item_current_submission_no": [""],
                "item_brand_or_special_requirement": [""],
                "item_remark": [""],
                "item_required_documents_note": [""],
            },
        )

        # 应该成功保存(重定向)
        assert response.status_code == 302

        # 验证明细已保存
        plan = DemandPlan.objects.filter(entered_by=planner_user).latest("created_at")
        items = plan.items.all()
        assert items.count() == 1
        assert items[0].need_date.isoformat() == past_date

    def test_need_date_model_field_not_null(self):
        """测试模型字段设置为 NOT NULL"""
        from django.db import connection

        from apps.planning.models import DemandPlanItem

        field = DemandPlanItem._meta.get_field("need_date")

        # 字段不应该允许 null
        assert field.null is False
        assert field.blank is False

        # 检查数据库约束
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT is_nullable 
                FROM information_schema.columns 
                WHERE table_name = 'planning_demandplanitem' 
                AND column_name = 'need_date'
            """)
            result = cursor.fetchone()
            assert result is not None
            assert result[0] == "NO"  # PostgreSQL 中 NOT NULL 显示为 "NO"
