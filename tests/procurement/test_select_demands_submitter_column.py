"""测试选择需求明细页面的申报人列和Excel式筛选（客户端筛选）"""

import pytest
from django.urls import reverse


@pytest.mark.django_db
class TestSelectDemandsSubmitterColumn:
    """测试选择需求明细页面的申报人列"""

    def test_submitter_column_exists(self, client, planner_user, project, submitted_demand_plan):
        """测试申报人列存在于表格中"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()

        assert "申报人" in content

        thead_start = content.find("<thead>")
        thead_end = content.find("</thead>")
        assert thead_start > 0 and thead_end > 0
        thead = content[thead_start:thead_end]
        team_pos = thead.find("班组")
        submitter_pos = thead.find("申报人")
        assert team_pos < submitter_pos, "申报人列应该在班组列之后"

    def test_submitter_data_displayed(self, client, planner_user, project, submitted_demand_plan):
        """测试申报人数据显示在表格中"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()

        submitter_name = submitted_demand_plan.submitted_by
        assert submitter_name in content


@pytest.mark.django_db
class TestSelectDemandsExcelFilter:
    """测试选择需求明细页面的Excel式筛选功能（客户端）"""

    def test_excel_filter_ui_exists(self, client, planner_user, project, submitted_demand_plan):
        """测试Excel式筛选UI组件存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()

        assert "filter-icon" in content, "应该有筛选图标"
        assert "filter-panel" in content, "应该有筛选面板"
        assert "filter-checkbox-list" in content, "应该有复选框列表"

    def test_all_items_rendered_for_client_filter(
        self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation
    ):
        """客户端筛选：所有待汇总明细都渲染在页面上"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode()

        assert submitted_demand_plan.plan_no in content
        assert submitted_demand_plan_installation.plan_no in content
        assert submitted_demand_plan.submitted_by in content
        assert submitted_demand_plan_installation.submitted_by in content

    def test_filter_panels_for_each_filterable_column(self, client, planner_user, project, submitted_demand_plan):
        """每个可筛选列都有筛选面板"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode()

        filterable_fields = [
            "demand_plan_no",
            "team",
            "submitted_by",
            "discipline",
            "drawing",
            "purpose",
            "material",
            "date_range",
        ]
        for field in filterable_fields:
            assert f'data-filter-panel="{field}"' in content, f"应有 {field} 的筛选面板"

    def test_selection_counter_and_warning_present(self, client, planner_user, project, submitted_demand_plan):
        """已选计数器和隐藏警告元素存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode()

        assert 'id="selection-counter"' in content
        assert 'id="hidden-checked-warning"' in content
