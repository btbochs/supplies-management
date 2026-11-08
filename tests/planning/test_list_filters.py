"""T3b: 需求计划列表高级筛选测试"""

import pytest
from django.test import Client
from django.urls import reverse

from apps.planning.models import DemandPlan, DemandPlanStatus


@pytest.mark.django_db
class TestAdvancedFilters:
    """测试高级筛选功能"""

    def test_filter_by_team(self, planner_user, project, team, drawing, material):
        """测试按班组筛选"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 创建两个不同班组的需求计划
        from apps.core.models import Team

        team2 = Team.objects.create(project=project, team_name="测试班组2", leader="李四")

        plan1 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )
        plan2 = DemandPlan.objects.create(
            project=project,
            team=team2,
            drawing=drawing,
            submitted_by="赵六",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )

        # 按 team 筛选
        url = reverse("planning:demand_plan_list") + f"?team_id={team.id}"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert plan1.plan_no in content
        assert plan2.plan_no not in content

    def test_filter_by_drawing(self, planner_user, project, team, drawing, material):
        """测试按图号筛选"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        from apps.core.models import DrawingInfo

        drawing2 = DrawingInfo.objects.create(
            project=project, drawing_no="DWG-002", drawing_version="v1", purpose="辅助结构"
        )

        plan1 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )
        plan2 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing2,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )

        url = reverse("planning:demand_plan_list") + f"?drawing_id={drawing.id}"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert plan1.plan_no in content
        assert plan2.plan_no not in content

    def test_filter_by_submitted_by(self, planner_user, project, team, drawing, material):
        """测试按申报人筛选"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan1 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )
        plan2 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="赵六",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )

        url = reverse("planning:demand_plan_list") + "?submitted_by=王五"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert plan1.plan_no in content
        assert plan2.plan_no not in content

    def test_filter_by_entered_by(self, planner_user, info_admin_user, project, team, drawing, material):
        """测试按录入人筛选"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan1 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )
        plan2 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=info_admin_user,
            status=DemandPlanStatus.SUBMITTED,
        )

        url = reverse("planning:demand_plan_list") + f"?entered_by={planner_user.id}"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert plan1.plan_no in content
        assert plan2.plan_no not in content

    def test_filter_by_plan_no(self, planner_user, project, team, drawing, material):
        """测试按计划编号筛选"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan1 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )
        plan2 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )

        url = reverse("planning:demand_plan_list") + f"?plan_no={plan1.plan_no}"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert plan1.plan_no in content
        assert plan2.plan_no not in content

    def test_filter_by_group_no(self, planner_user, project, team, drawing, material):
        """测试按集团系统编号筛选"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan1 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            group_system_demand_no="GROUP001",
            status=DemandPlanStatus.SUBMITTED,
        )
        plan2 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            group_system_demand_no="GROUP002",
            status=DemandPlanStatus.SUBMITTED,
        )

        url = reverse("planning:demand_plan_list") + "?group_no=GROUP001"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert plan1.plan_no in content
        assert plan2.plan_no not in content

    def test_filter_by_material(self, planner_user, project, team, drawing, material, material2):
        """测试按物资筛选"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        from apps.planning.models import DemandPlanItem

        plan1 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan1,
            line_no=1,
            material=material,
            qty=10,
            unit="米",
        )

        plan2 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan2,
            line_no=1,
            material=material2,
            qty=20,
            unit="吨",
        )

        url = reverse("planning:demand_plan_list") + f"?material_id={material.id}"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert plan1.plan_no in content
        assert plan2.plan_no not in content

    def test_multiple_filters(self, planner_user, project, team, drawing, material):
        """测试多条件组合筛选"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan1 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )
        plan2 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.DRAFT,
        )
        plan3 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="赵六",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )

        # 同时按状态和申报人筛选
        url = reverse("planning:demand_plan_list") + f"?status={DemandPlanStatus.SUBMITTED}&submitted_by=王五"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert plan1.plan_no in content
        assert plan2.plan_no not in content  # 草稿状态
        assert plan3.plan_no not in content  # 不同申报人

    def test_filter_options_available(self, planner_user, project, team, drawing, material):
        """测试筛选选项是否正确传递到模板"""
        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
        )

        url = reverse("planning:demand_plan_list")
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")

        # 检查筛选面板是否存在
        assert 'data-filter-panel="status"' in content
        assert 'data-filter-panel="team_id"' in content
        assert 'data-filter-panel="drawing_id"' in content
        assert 'data-filter-panel="submitted_by"' in content
        assert 'data-filter-panel="entered_by"' in content
        assert 'data-filter-panel="material_id"' in content
