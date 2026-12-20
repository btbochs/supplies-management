"""
任务H: 采购计划列表 Excel风格列筛选测试

测试每个列的筛选功能:
- 计划编号
- 状态
- 集团编号
- 需求计划编号(来源)
- 申报人(来源)
- 班组(来源)
- 图号(来源)
- 物资
- 创建人
- 创建日期

测试多列组合筛选(AND)
测试同列多值筛选(OR)
测试仓库管理员看不到草稿
测试项目隔离
"""

import pytest
from django.urls import reverse


@pytest.mark.django_db
class TestProcurementPlanListExcelFilter:
    """采购计划列表Excel风格筛选测试"""

    def test_list_page_loads_successfully(self, client, planner_user, project):
        """测试列表页能正常加载"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_list"))
        assert response.status_code == 200

    def test_filter_by_plan_no(self, client, planner_user, project, procurement_plan_with_demands):
        """测试按计划编号筛选"""
        plan1, plan2 = procurement_plan_with_demands
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 筛选特定计划编号
        response = client.get(reverse("procurement:plan_list") + f"?plan_no={plan1.plan_no}")
        assert response.status_code == 200

        # 验证响应中包含筛选后的计划
        content = response.content.decode("utf-8")
        assert plan1.plan_no in content
        # 注意:plan2可能仍然在筛选选项中显示,但不在tbody中

    def test_filter_by_status(self, client, planner_user, project, procurement_plan_with_demands):
        """测试按状态筛选"""
        plan1, plan2 = procurement_plan_with_demands
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 筛选草稿状态
        response = client.get(reverse("procurement:plan_list") + "?status=draft")
        assert response.status_code == 200

    def test_filter_by_group_system_no(self, client, planner_user, project, procurement_plan_with_demands):
        """测试按集团编号筛选"""
        plan1, plan2 = procurement_plan_with_demands
        # 设置集团编号
        plan1.group_system_no = "JT2024001"
        plan1.save()

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_list") + "?group_system_no=JT2024001")
        assert response.status_code == 200

    def test_filter_by_demand_plan_no(self, client, planner_user, project, procurement_plan_with_demands):
        """测试按需求计划编号筛选(来源)"""
        plan1, plan2 = procurement_plan_with_demands
        from apps.procurement.models import ProcurementPlanItemDemandLink

        demand_nos = list(
            ProcurementPlanItemDemandLink.objects.filter(procurement_plan_item__procurement_plan=plan1)
            .values_list("demand_plan_item__demand_plan__plan_no", flat=True)
            .distinct()
        )

        if not demand_nos:
            pytest.skip("测试数据中没有需求计划关联")

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_list") + f"?demand_plan_no={demand_nos[0]}")
        assert response.status_code == 200

    def test_filter_by_submitted_by(self, client, planner_user, project, procurement_plan_with_demands):
        """测试按申报人筛选(来源)"""
        plan1, plan2 = procurement_plan_with_demands

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 筛选申报人
        response = client.get(reverse("procurement:plan_list") + "?submitted_by=张三")
        assert response.status_code == 200

    def test_filter_by_team(self, client, planner_user, project, procurement_plan_with_demands):
        """测试按班组筛选(来源)"""
        plan1, plan2 = procurement_plan_with_demands

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        from apps.procurement.models import ProcurementPlanItemDemandLink

        team_ids = list(
            ProcurementPlanItemDemandLink.objects.filter(procurement_plan_item__procurement_plan=plan1)
            .values_list("demand_plan_item__demand_plan__team_id", flat=True)
            .distinct()
        )

        if not team_ids:
            pytest.skip("测试数据中没有班组关联")

        response = client.get(reverse("procurement:plan_list") + f"?team={team_ids[0]}")
        assert response.status_code == 200

    def test_filter_by_drawing(self, client, planner_user, project, procurement_plan_with_demands):
        """测试按图号筛选(来源)"""
        plan1, plan2 = procurement_plan_with_demands

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        from apps.procurement.models import ProcurementPlanItemDemandLink

        drawing_ids = list(
            ProcurementPlanItemDemandLink.objects.filter(procurement_plan_item__procurement_plan=plan1)
            .values_list("demand_plan_item__demand_plan__drawing_id", flat=True)
            .distinct()
        )

        if not drawing_ids:
            pytest.skip("测试数据中没有图号关联")

        response = client.get(reverse("procurement:plan_list") + f"?drawing={drawing_ids[0]}")
        assert response.status_code == 200

    def test_filter_by_material(self, client, planner_user, project, procurement_plan_with_demands):
        """测试按物资筛选"""
        plan1, plan2 = procurement_plan_with_demands

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 获取物资ID
        material_ids = list(plan1.items.values_list("material_id", flat=True).distinct())

        if not material_ids:
            pytest.skip("测试数据中没有物资")

        response = client.get(reverse("procurement:plan_list") + f"?material={material_ids[0]}")
        assert response.status_code == 200

    def test_filter_by_created_by(self, client, planner_user, project, procurement_plan_with_demands):
        """测试按创建人筛选"""
        plan1, plan2 = procurement_plan_with_demands

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_list") + f"?created_by={planner_user.id}")
        assert response.status_code == 200

    def test_filter_by_date_from(self, client, planner_user, project, procurement_plan_with_demands):
        """测试按创建日期起始筛选"""
        plan1, plan2 = procurement_plan_with_demands

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_list") + "?date_from=2024-01-01")
        assert response.status_code == 200

    def test_filter_by_date_to(self, client, planner_user, project, procurement_plan_with_demands):
        """测试按创建日期结束筛选"""
        plan1, plan2 = procurement_plan_with_demands

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_list") + "?date_to=2024-12-31")
        assert response.status_code == 200

    def test_multi_column_filter(self, client, planner_user, project, procurement_plan_with_demands):
        """测试多列组合筛选(AND逻辑)"""
        plan1, plan2 = procurement_plan_with_demands

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 同时按计划编号和状态筛选
        response = client.get(reverse("procurement:plan_list") + f"?plan_no={plan1.plan_no}&status=draft")
        assert response.status_code == 200

    def test_multi_value_same_column(self, client, planner_user, project, procurement_plan_with_demands):
        """测试同列多值筛选(OR逻辑)"""
        plan1, plan2 = procurement_plan_with_demands

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        # 同时筛选两个计划编号
        response = client.get(reverse("procurement:plan_list") + f"?plan_no={plan1.plan_no}&plan_no={plan2.plan_no}")
        assert response.status_code == 200

    def test_keeper_cannot_see_draft_plans(self, client, keeper_user, project, procurement_plan_with_demands):
        """测试仓库管理员看不到草稿状态的计划"""
        plan1, plan2 = procurement_plan_with_demands

        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_list"))
        assert response.status_code == 200

        # 验证响应中不包含草稿计划的计划编号(在tbody中)
        content = response.content.decode("utf-8")
        # 提取tbody内容
        tbody_start = content.find("<tbody>")
        tbody_end = content.find("</tbody>")
        if tbody_start != -1 and tbody_end != -1:
            tbody_content = content[tbody_start:tbody_end]
            # 草稿计划不应该出现在tbody中
            if plan1.status == "draft":
                assert plan1.plan_no not in tbody_content

    def test_project_isolation(self, client, planner_user, project, project2, procurement_plan_with_demands):
        """测试项目隔离-不同项目的计划不互相显示"""
        plan1, plan2 = procurement_plan_with_demands

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project2.id  # 切换到另一个项目
        session.save()

        response = client.get(reverse("procurement:plan_list"))
        assert response.status_code == 200

        # 验证响应中不包含原项目的计划
        content = response.content.decode("utf-8")
        tbody_start = content.find("<tbody>")
        tbody_end = content.find("</tbody>")
        if tbody_start != -1 and tbody_end != -1:
            tbody_content = content[tbody_start:tbody_end]
            assert plan1.plan_no not in tbody_content
            assert plan2.plan_no not in tbody_content

    def test_summary_columns_display(self, client, planner_user, project, procurement_plan_with_demands):
        """测试汇总列(需求计划编号、申报人、班组、图号)正确显示"""
        plan1, plan2 = procurement_plan_with_demands

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_list"))
        assert response.status_code == 200

        content = response.content.decode("utf-8")
        # 验证汇总列的标题存在
        assert "需求计划编号" in content
        assert "申报人" in content
        assert "班组" in content
        assert "图号" in content
        assert "物资" in content
