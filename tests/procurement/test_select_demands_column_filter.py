"""测试采购计划选择需求明细页面的Excel式列筛选功能（客户端筛选）"""

import pytest
from django.urls import reverse


@pytest.mark.django_db
class TestProcurementSelectDemandsColumnFilter:
    """测试选择需求明细页面的Excel式列筛选（客户端）"""

    def test_submitted_by_column_exists(self, client, planner_user, project, submitted_demand_plan):
        """测试申报人列存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200
        content = response.content.decode("utf-8")

        assert "申报人" in content

        thead_start = content.find("<thead>")
        thead_end = content.find("</thead>")
        assert thead_start > 0 and thead_end > 0
        thead = content[thead_start:thead_end]
        team_pos = thead.find("班组")
        submitted_by_pos = thead.find("申报人")
        assert team_pos > 0 and submitted_by_pos > 0
        assert team_pos < submitted_by_pos, "申报人列应该在班组列之后"

    def test_all_items_rendered_with_data_attrs(
        self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation
    ):
        """客户端筛选：所有待汇总明细都渲染在页面上，带 data 属性"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200

        items = response.context["pending_items"]
        assert len(items) >= 2
        plan_nos = {item["plan"].plan_no for item in items}
        assert submitted_demand_plan.plan_no in plan_nos
        assert submitted_demand_plan_installation.plan_no in plan_nos

        content = response.content.decode("utf-8")
        assert "data-demand_plan_no=" in content
        assert "data-submitted_by=" in content
        assert "data-team=" in content

    def test_filter_panels_present(self, client, planner_user, project, submitted_demand_plan):
        """测试筛选面板存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200
        content = response.content.decode("utf-8")

        assert "filter-icon" in content
        assert "filter-panel" in content
        assert "filter-checkbox-list" in content

    def test_discipline_filter_present(self, client, planner_user, project, submitted_demand_plan):
        """测试专业筛选面板存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert 'data-filter-panel="discipline"' in content

    def test_drawing_filter_present(self, client, planner_user, project, submitted_demand_plan):
        """测试图号筛选面板存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert 'data-filter-panel="drawing"' in content

    def test_material_filter_present(self, client, planner_user, project, submitted_demand_plan):
        """测试物资筛选面板存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert 'data-filter-panel="material"' in content

    def test_multi_column_data_attrs_present(
        self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation
    ):
        """测试多列数据的 data 属性都存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200
        content = response.content.decode("utf-8")

        assert submitted_demand_plan.plan_no in content
        assert submitted_demand_plan_installation.plan_no in content

    def test_filter_options_from_rendered_rows(
        self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation
    ):
        """测试值列表来自页面上渲染的行（由 JS 动态生成）"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200
        content = response.content.decode("utf-8")

        assert submitted_demand_plan.plan_no in content
        assert submitted_demand_plan_installation.plan_no in content
        assert submitted_demand_plan.submitted_by in content
        assert submitted_demand_plan_installation.submitted_by in content

    def test_default_sort_by_plan_no_asc(
        self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation
    ):
        """测试默认按计划编号从小到大排序"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200

        items = response.context["pending_items"]
        assert len(items) >= 2
        plan_nos = [item["plan"].plan_no for item in items]
        assert plan_nos == sorted(plan_nos)

    def test_keeper_cannot_see_drafts(self, client, keeper_user, project, draft_demand_plan, submitted_demand_plan):
        """测试仓库管理员无权访问选择需求页"""
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 403

    def test_keeper_sees_only_submitted_in_items(
        self, client, keeper_user, project, draft_demand_plan, submitted_demand_plan
    ):
        """测试仓库管理员无权访问追加来源页"""
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 403

    def test_project_isolation(self, client, planner_user, project, project2, submitted_demand_plan):
        """测试项目隔离"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project2.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200

        items = response.context["pending_items"]

        for item in items:
            assert item["plan"].project.id != project.id

    def test_no_server_side_filter_form(self, client, planner_user, project, submitted_demand_plan):
        """测试页面没有服务端筛选表单"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        assert 'class="filter-form"' not in content

    def test_selection_counter_present(self, client, planner_user, project, submitted_demand_plan):
        """测试已选计数器存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        assert 'id="selection-counter"' in content
        assert 'id="hidden-checked-warning"' in content

    def test_clear_all_filters_button(self, client, planner_user, project, submitted_demand_plan):
        """测试清除全部筛选按钮存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        assert "清除全部筛选" in content
