"""选择需求页 Excel 式列筛选测试 - Task H → I（客户端筛选）"""

import pytest
from django.urls import reverse


@pytest.mark.django_db
class TestSelectDemandsExcelFilter:
    """选择需求页 Excel 式列筛选功能测试（客户端）"""

    def test_submitted_by_column_exists(self, client, planner_user, project, submitted_demand_plan):
        """申报人列存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert "申报人" in content
        assert submitted_demand_plan.submitted_by in content

    def test_filter_panels_present(self, client, planner_user, project, submitted_demand_plan):
        """筛选面板存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert "filter-icon" in content
        assert "filter-panel" in content
        assert "filter-checkbox-list" in content

    def test_data_attributes_on_rows(self, client, planner_user, project, submitted_demand_plan):
        """行上有筛选所需的 data 属性"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert "data-demand_plan_no=" in content
        assert "data-team=" in content
        assert "data-submitted_by=" in content
        assert "data-discipline=" in content
        assert "data-date_range=" in content

    def test_all_items_rendered(
        self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation
    ):
        """所有待汇总明细都渲染在页面上"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert submitted_demand_plan.plan_no in content
        assert submitted_demand_plan_installation.plan_no in content

    def test_selection_counter_present(self, client, planner_user, project, submitted_demand_plan):
        """已选计数器和隐藏警告存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert 'id="selection-counter"' in content
        assert 'id="hidden-checked-warning"' in content

    def test_clear_all_filters_button(self, client, planner_user, project, submitted_demand_plan):
        """清除全部筛选按钮存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert "清除全部筛选" in content

    def test_no_server_side_filter_form(self, client, planner_user, project, submitted_demand_plan):
        """没有服务端筛选表单"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert 'class="filter-form"' not in content

    def test_submitted_by_column_after_team(self, client, planner_user, project, submitted_demand_plan):
        """申报人列在班组列之后"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        thead_start = content.find("<thead>")
        thead_end = content.find("</thead>")
        assert thead_start > 0 and thead_end > 0
        thead = content[thead_start:thead_end]
        team_pos = thead.find("班组")
        submitter_pos = thead.find("申报人")
        assert team_pos < submitter_pos

    def test_column_filter_js_included(self, client, planner_user, project, submitted_demand_plan):
        """column_filter.js 和 select_demands_filter.js 被引入"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert "column_filter.js" in content
        assert "select_demands_filter.js" in content

    def test_default_sort_by_plan_no_asc(
        self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation
    ):
        """默认按计划编号从小到大排序"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        items = response.context["pending_items"]
        assert len(items) >= 2

        plan_nos = [item["plan"].plan_no for item in items]
        assert plan_nos == sorted(plan_nos)
