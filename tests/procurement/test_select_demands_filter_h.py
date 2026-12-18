"""选择需求页 Excel 式列筛选测试 - Task H"""
import pytest
from django.urls import reverse


@pytest.mark.django_db
class TestSelectDemandsExcelFilter:
    """选择需求页 Excel 式列筛选功能测试"""

    def test_submitted_by_column_exists(self, client, planner_user, project, submitted_demand_plan):
        """申报人列存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        # 表头应该有申报人列
        assert "申报人" in content
        # 应该显示申报人的值
        assert submitted_demand_plan.submitted_by in content

    def test_filter_by_plan_no(self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation):
        """按计划编号筛选"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new") + f"?plan_no={submitted_demand_plan.plan_no}"
        response = client.get(url)
        content = response.content.decode("utf-8")

        # 只显示匹配的
        assert submitted_demand_plan.plan_no in content
        # 另一个不显示
        assert submitted_demand_plan_installation.plan_no not in content

    def test_filter_by_team(self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation):
        """按班组筛选"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new") + f"?team={submitted_demand_plan.team.team_name}"
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert submitted_demand_plan.team.team_name in content
        assert submitted_demand_plan_installation.team.team_name not in content

    def test_filter_by_submitted_by(self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation):
        """按申报人筛选"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new") + f"?submitted_by={submitted_demand_plan.submitted_by}"
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert submitted_demand_plan.submitted_by in content
        assert submitted_demand_plan_installation.submitted_by not in content

    def test_filter_by_discipline(self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation):
        """按专业筛选"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new") + "?discipline=civil"
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert submitted_demand_plan.plan_no in content
        assert submitted_demand_plan_installation.plan_no not in content

    def test_filter_by_drawing(self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation):
        """按图号筛选"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        drawing_no = submitted_demand_plan.drawing.drawing_no
        url = reverse("procurement:plan_new") + f"?drawing={drawing_no}"
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert submitted_demand_plan.plan_no in content

    def test_filter_by_material(self, client, planner_user, project, material, material2, submitted_demand_plan, team_civil, drawing, planner_user):
        """按物资筛选"""
        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan
        from decimal import Decimal
        from datetime import date

        # 创建第二个需求计划，使用不同物资
        plan2 = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="测试员2",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan2,
            line_no=1,
            material=material2,
            qty=Decimal("100"),
            unit="吨",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan2, planner_user)

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new") + f"?material={material.id}"
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert submitted_demand_plan.plan_no in content
        assert plan2.plan_no not in content

    def test_filter_by_date_range(self, client, planner_user, project, submitted_demand_plan):
        """按需用日期范围筛选"""
        from datetime import date

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new") + "?date_from=2026-12-01&date_to=2026-12-31"
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert submitted_demand_plan.plan_no in content

    def test_multi_column_filter(self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation):
        """多列组合筛选（AND 逻辑）"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 同时按计划编号和班组筛选
        url = (
            reverse("procurement:plan_new")
            + f"?plan_no={submitted_demand_plan.plan_no}&team={submitted_demand_plan.team.team_name}"
        )
        response = client.get(url)
        content = response.content.decode("utf-8")

        assert submitted_demand_plan.plan_no in content
        assert submitted_demand_plan_installation.plan_no not in content

    def test_same_column_multi_value(self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation):
        """同列多值筛选（OR 逻辑）"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 选择两个申报人
        url = (
            reverse("procurement:plan_new")
            + f"?submitted_by={submitted_demand_plan.submitted_by}&submitted_by={submitted_demand_plan_installation.submitted_by}"
        )
        response = client.get(url)
        content = response.content.decode("utf-8")

        # 两个都应该显示
        assert submitted_demand_plan.plan_no in content
        assert submitted_demand_plan_installation.plan_no in content

    def test_url_params_preserved(self, client, planner_user, project, submitted_demand_plan):
        """筛选条件在 URL 中保留"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new") + f"?submitted_by={submitted_demand_plan.submitted_by}"
        response = client.get(url)
        content = response.content.decode("utf-8")

        # 筛选面板中应该保留选中的值
        assert f'value="{submitted_demand_plan.submitted_by}"' in content

    def test_filter_values_from_current_project(self, client, planner_user, project, submitted_demand_plan):
        """筛选值列表来自当前项目"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        # 应该包含当前项目的申报人
        assert submitted_demand_plan.submitted_by in content
        # 应该包含当前项目的班组
        assert submitted_demand_plan.team.team_name in content

    def test_default_sort_by_plan_no_desc(self, client, planner_user, project, submitted_demand_plan, submitted_demand_plan_installation):
        """默认按计划编号倒序"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        # 找到两个计划编号在内容中的位置
        pos1 = content.find(submitted_demand_plan.plan_no)
        pos2 = content.find(submitted_demand_plan_installation.plan_no)

        # 编号大的应该在前（倒序）
        if submitted_demand_plan.plan_no > submitted_demand_plan_installation.plan_no:
            assert pos1 < pos2
        else:
            assert pos1 > pos2

    def test_keeper_cannot_see_drafts(self, client, keeper_user, project, draft_demand_plan, submitted_demand_plan):
        """仓库管理员看不到草稿"""
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        # 草稿不应该显示
        assert draft_demand_plan.plan_no not in content
        # 已提交的应该显示
        assert submitted_demand_plan.plan_no in content

    def test_project_isolation(self, client, planner_user, project, project2, submitted_demand_plan, team_civil, drawing, material):
        """项目隔离"""
        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan
        from decimal import Decimal
        from datetime import date

        # 在项目2中创建需求计划
        plan2 = DemandPlan.objects.create(
            project=project2,
            team=team_civil,
            drawing=drawing,
            submitted_by="测试员3",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan2,
            line_no=1,
            material=material,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan2, planner_user)

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        # 当前项目的应该显示
        assert submitted_demand_plan.plan_no in content
        # 其他项目的不应该显示
        assert plan2.plan_no not in content

    def test_excel_style_filter_icons(self, client, planner_user, project, submitted_demand_plan):
        """Excel 式筛选图标存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new")
        response = client.get(url)
        content = response.content.decode("utf-8")

        # 应该有筛选图标
        assert "filter-icon" in content
        # 应该有筛选面板
        assert "filter-panel" in content

    def test_clear_all_filters_button(self, client, planner_user, project, submitted_demand_plan):
        """清除所有筛选按钮存在"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        url = reverse("procurement:plan_new") + f"?submitted_by={submitted_demand_plan.submitted_by}"
        response = client.get(url)
        content = response.content.decode("utf-8")

        # 应该有清除所有筛选按钮
        assert "清除所有筛选" in content or "clearAllFilters" in content
