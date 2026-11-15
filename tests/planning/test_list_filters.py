"""T3b: 需求计划列表高级筛选测试"""

from datetime import date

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
        # 检查列表行中是否包含/不包含计划编号（避免筛选下拉选项的干扰）
        assert f"<td>{plan1.plan_no}</td>" in content or f">{plan1.plan_no}</a>" in content
        # plan2 属于另一个班组，不应该出现在结果中
        # 使用更精确的匹配：检查是否在 <tbody> 中
        tbody_start = content.find("<tbody>")
        tbody_end = content.find("</tbody>")
        if tbody_start != -1 and tbody_end != -1:
            tbody_content = content[tbody_start:tbody_end]
            assert plan2.plan_no not in tbody_content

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
        # 检查 tbody 中的内容
        tbody_start = content.find("<tbody>")
        tbody_end = content.find("</tbody>")
        tbody_content = content[tbody_start:tbody_end] if tbody_start != -1 and tbody_end != -1 else ""
        assert plan1.plan_no in tbody_content
        assert plan2.plan_no not in tbody_content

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
        # 检查 tbody 中的内容
        tbody_start = content.find("<tbody>")
        tbody_end = content.find("</tbody>")
        tbody_content = content[tbody_start:tbody_end] if tbody_start != -1 and tbody_end != -1 else ""
        assert plan1.plan_no in tbody_content
        assert plan2.plan_no not in tbody_content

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
        # 检查 tbody 中的内容
        tbody_start = content.find("<tbody>")
        tbody_end = content.find("</tbody>")
        tbody_content = content[tbody_start:tbody_end] if tbody_start != -1 and tbody_end != -1 else ""
        assert plan1.plan_no in tbody_content
        assert plan2.plan_no not in tbody_content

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
        # 检查 tbody 中的内容
        tbody_start = content.find("<tbody>")
        tbody_end = content.find("</tbody>")
        tbody_content = content[tbody_start:tbody_end] if tbody_start != -1 and tbody_end != -1 else ""
        assert plan1.plan_no in tbody_content
        assert plan2.plan_no not in tbody_content

    def test_filter_by_plan_no_dropdown(self, planner_user, project, team, drawing, material):
        """测试计划编号下拉选项包含所有计划"""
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

        url = reverse("planning:demand_plan_list")
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 验证筛选面板中包含两个计划编号
        assert f'value="{plan1.plan_no}"' in content
        assert f'value="{plan2.plan_no}"' in content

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
        # 检查 tbody 中的内容
        tbody_start = content.find("<tbody>")
        tbody_end = content.find("</tbody>")
        tbody_content = content[tbody_start:tbody_end] if tbody_start != -1 and tbody_end != -1 else ""
        assert plan1.plan_no in tbody_content
        assert plan2.plan_no not in tbody_content

    def test_filter_by_group_no_dropdown(self, planner_user, project, team, drawing, material):
        """测试集团系统编号下拉选项只包含非空的编号"""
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
            group_system_demand_no="GROUP001",
            status=DemandPlanStatus.SUBMITTED,
        )
        DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            group_system_demand_no="",  # 空值
            status=DemandPlanStatus.SUBMITTED,
        )

        url = reverse("planning:demand_plan_list")
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 验证筛选面板中包含 GROUP001
        assert 'value="GROUP001"' in content
        # 验证集团系统编号筛选面板只有一个"全部"选项（value=""）
        # 提取 group_no 筛选面板的内容
        group_panel_start = content.find('data-filter-panel="group_no"')
        group_panel_end = content.find("</div>", group_panel_start + 100)
        if group_panel_start != -1 and group_panel_end != -1:
            group_panel_content = content[group_panel_start:group_panel_end]
            assert group_panel_content.count('value=""') == 1  # 只有"全部"选项

    def test_filter_by_submit_date(self, planner_user, project, team, drawing, material):
        """测试按提交日期筛选"""
        from datetime import timedelta

        from django.utils import timezone

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 创建两个不同提交时间的计划
        today = timezone.localdate()
        yesterday = today - timedelta(days=1)

        plan1 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
            submit_date=timezone.make_aware(timezone.datetime.combine(today, timezone.datetime.min.time())),
        )
        plan2 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
            submit_date=timezone.make_aware(timezone.datetime.combine(yesterday, timezone.datetime.min.time())),
        )

        # 按今天的日期筛选
        url = reverse("planning:demand_plan_list") + f"?submit_date={today.isoformat()}"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")

        # 检查 tbody 中的内容
        tbody_start = content.find("<tbody>")
        tbody_end = content.find("</tbody>")
        tbody_content = content[tbody_start:tbody_end] if tbody_start != -1 and tbody_end != -1 else ""
        assert plan1.plan_no in tbody_content
        assert plan2.plan_no not in tbody_content

    def test_filter_by_submit_date_dropdown(self, planner_user, project, team, drawing, material):
        """测试提交日期下拉选项只包含有数据的日期"""
        from datetime import timedelta

        from django.utils import timezone

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        today = timezone.localdate()
        yesterday = today - timedelta(days=1)

        DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
            submit_date=timezone.now(),
        )
        DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
            submit_date=timezone.make_aware(timezone.datetime.combine(yesterday, timezone.datetime.min.time())),
        )
        # 草稿没有提交时间
        DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.DRAFT,
        )

        url = reverse("planning:demand_plan_list")
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 验证筛选面板中包含今天和昨天的日期
        assert f'value="{today.isoformat()}"' in content
        assert f'value="{yesterday.isoformat()}"' in content

    def test_filter_by_submit_month(self, planner_user, project, team, drawing, material):
        """测试按提交月份筛选"""
        from datetime import timedelta

        from django.utils import timezone

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 创建两个不同月份的计划
        today = timezone.localdate()
        last_month = today - timedelta(days=40)  # 确保在上个月

        plan1 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
            submit_date=timezone.make_aware(timezone.datetime.combine(today, timezone.datetime.min.time())),
        )
        plan2 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            status=DemandPlanStatus.SUBMITTED,
            submit_date=timezone.make_aware(timezone.datetime.combine(last_month, timezone.datetime.min.time())),
        )

        # 按当前月份筛选
        current_month = today.strftime("%Y-%m")
        url = reverse("planning:demand_plan_list") + f"?submit_month={current_month}"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 检查 tbody 中的内容
        tbody_start = content.find("<tbody>")
        tbody_end = content.find("</tbody>")
        tbody_content = content[tbody_start:tbody_end] if tbody_start != -1 and tbody_end != -1 else ""
        assert plan1.plan_no in tbody_content
        assert plan2.plan_no not in tbody_content

        # 按上个月份筛选
        last_month_str = last_month.strftime("%Y-%m")
        url = reverse("planning:demand_plan_list") + f"?submit_month={last_month_str}"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 检查 tbody 中的内容
        tbody_start = content.find("<tbody>")
        tbody_end = content.find("</tbody>")
        tbody_content = content[tbody_start:tbody_end] if tbody_start != -1 and tbody_end != -1 else ""
        assert plan1.plan_no not in tbody_content
        assert plan2.plan_no in tbody_content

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
            need_date=date(2026, 12, 1),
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
            need_date=date(2026, 12, 1),
        )

        url = reverse("planning:demand_plan_list") + f"?material_id={material.id}"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 检查 tbody 中的内容
        tbody_start = content.find("<tbody>")
        tbody_end = content.find("</tbody>")
        tbody_content = content[tbody_start:tbody_end] if tbody_start != -1 and tbody_end != -1 else ""
        assert plan1.plan_no in tbody_content
        assert plan2.plan_no not in tbody_content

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
        # 检查 tbody 中的内容
        tbody_start = content.find("<tbody>")
        tbody_end = content.find("</tbody>")
        tbody_content = content[tbody_start:tbody_end] if tbody_start != -1 and tbody_end != -1 else ""
        assert plan1.plan_no in tbody_content
        assert plan2.plan_no not in tbody_content  # 草稿状态
        assert plan3.plan_no not in tbody_content  # 不同申报人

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

    def _assert_submit_date_at_beijing_time(self, planner_user, project, team, drawing, utc_iso, expected_beijing_date):
        """辅助方法：在指定的 UTC 时刻，验证提交日期下拉选项显示正确的北京日期。"""
        from datetime import datetime
        from unittest.mock import patch

        from django.utils import timezone

        mock_now = datetime.fromisoformat(utc_iso)

        client = Client()
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        with patch("django.utils.timezone.now", return_value=mock_now):
            DemandPlan.objects.create(
                project=project,
                team=team,
                drawing=drawing,
                submitted_by="王五",
                entered_by=planner_user,
                status=DemandPlanStatus.SUBMITTED,
                submit_date=timezone.now(),
            )

            url = reverse("planning:demand_plan_list")
            response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert f'value="{expected_beijing_date}"' in content

    def test_submit_date_dropdown_beijing_0030(self, planner_user, project, team, drawing, material):
        """回归：北京 00:30（UTC 16:30 前一天），下拉选项应为北京日期。"""
        self._assert_submit_date_at_beijing_time(
            planner_user, project, team, drawing, "2026-11-10T16:30:00+00:00", "2026-11-11"
        )

    def test_submit_date_dropdown_beijing_0730(self, planner_user, project, team, drawing, material):
        """回归：北京 07:30（UTC 23:30 前一天），下拉选项应为北京日期。"""
        self._assert_submit_date_at_beijing_time(
            planner_user, project, team, drawing, "2026-11-10T23:30:00+00:00", "2026-11-11"
        )

    def test_submit_date_dropdown_beijing_2330(self, planner_user, project, team, drawing, material):
        """回归：北京 23:30（UTC 15:30 当天），下拉选项应为北京日期。"""
        self._assert_submit_date_at_beijing_time(
            planner_user, project, team, drawing, "2026-11-11T15:30:00+00:00", "2026-11-11"
        )
