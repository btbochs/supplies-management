"""测试选择需求明细页面的 Excel 风格列筛选功能"""

from datetime import date
from decimal import Decimal

import pytest
from django.test import Client
from django.urls import reverse

from apps.core.models import DrawingInfo, MaterialMaster, Project, StandardReference, Team
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan
from apps.procurement.models import ProcurementPlanStatus


@pytest.mark.django_db
class TestSelectDemandsExcelFilter:
    """测试选择需求明细页面的 Excel 风格列筛选"""

    @pytest.fixture
    def setup_test_data(self, db):
        """创建测试数据"""
        # 创建项目
        project = Project.objects.create(name="测试项目", code="TEST001")

        # 创建两个班组
        team_a = Team.objects.create(name="班组 A", project=project)
        team_b = Team.objects.create(name="班组 B", project=project)

        # 创建两个图号
        drawing_1 = DrawingInfo.objects.create(drawing_no="图号 1", project=project)
        drawing_2 = DrawingInfo.objects.create(drawing_no="图号 2", project=project)

        # 创建物资
        standard = StandardReference.objects.create(
            standard_no="GB/T 700-2006", standard_name="碳素结构钢"
        )
        material_a = MaterialMaster.objects.create(
            material_code="MAT001",
            name="物资 A",
            spec_model="规格 A",
            material_texture="Q235",
            standard_reference=standard,
            base_unit="吨",
        )
        material_b = MaterialMaster.objects.create(
            material_code="MAT002",
            name="物资 B",
            spec_model="规格 B",
            material_texture="Q235",
            standard_reference=standard,
            base_unit="吨",
        )

        # 创建测试用户
        from django.contrib.auth.models import User
        from apps.core.services.roles import create_user_with_role

        planner_user = create_user_with_role("planner", "计划员")
        info_user = create_user_with_role("info", "信息管理员")
        warehouse_user = create_user_with_role("warehouse", "仓库管理员")

        # 创建已提交的需求计划 1
        plan_1 = DemandPlan.objects.create(
            plan_no="XQ2026001",
            project=project,
            team=team_a,
            drawing=drawing_1,
            submitted_by="申报人 A",
            entered_by=planner_user,
            status="submitted",
            submit_date=date(2026, 1, 10),
        )
        item_1 = DemandPlanItem.objects.create(
            demand_plan=plan_1,
            material=material_a,
            unit="吨",
            qty=Decimal("100.00"),
            need_date=date(2026, 2, 1),
            line_no=1,
        )
        submit_plan(plan_1, planner_user)

        # 创建已提交的需求计划 2
        plan_2 = DemandPlan.objects.create(
            plan_no="XQ2026002",
            project=project,
            team=team_b,
            drawing=drawing_2,
            submitted_by="申报人 B",
            entered_by=info_user,
            status="submitted",
            submit_date=date(2026, 1, 15),
        )
        item_2 = DemandPlanItem.objects.create(
            demand_plan=plan_2,
            material=material_b,
            unit="吨",
            qty=Decimal("200.00"),
            need_date=date(2026, 2, 15),
            line_no=1,
        )
        submit_plan(plan_2, info_user)

        # 创建草稿需求计划（仓库管理员不应该看到）
        draft_plan = DemandPlan.objects.create(
            plan_no="XQ2026003",
            project=project,
            team=team_a,
            drawing=drawing_1,
            submitted_by="申报人 C",
            entered_by=planner_user,
            status="draft",
        )
        draft_item = DemandPlanItem.objects.create(
            demand_plan=draft_plan,
            material=material_a,
            unit="吨",
            qty=Decimal("50.00"),
            need_date=date(2026, 3, 1),
            line_no=1,
        )

        return {
            "project": project,
            "team_a": team_a,
            "team_b": team_b,
            "drawing_1": drawing_1,
            "drawing_2": drawing_2,
            "material_a": material_a,
            "material_b": material_b,
            "plan_1": plan_1,
            "plan_2": plan_2,
            "draft_plan": draft_plan,
            "item_1": item_1,
            "item_2": item_2,
            "draft_item": draft_item,
            "planner_user": planner_user,
            "info_user": info_user,
            "warehouse_user": warehouse_user,
        }

    def test_submitted_by_column_exists(self, client: Client, setup_test_data):
        """测试申报人列存在"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        url = reverse("procurement:plan_new")
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 检查表头包含申报人列
        assert "申报人" in content

    def test_filter_by_demand_plan_no_single(self, client: Client, setup_test_data):
        """测试按单个需求计划编号筛选"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        plan_1 = setup_test_data["plan_1"]
        plan_2 = setup_test_data["plan_2"]

        url = reverse("procurement:plan_new")
        response = client.get(url, {"demand_plan_no": plan_1.plan_no})

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 应该只显示 plan_1 的明细
        assert plan_1.plan_no in content
        assert plan_2.plan_no not in content

    def test_filter_by_demand_plan_no_multiple(self, client: Client, setup_test_data):
        """测试按多个需求计划编号筛选（OR 逻辑）"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        plan_1 = setup_test_data["plan_1"]
        plan_2 = setup_test_data["plan_2"]

        url = reverse("procurement:plan_new")
        response = client.get(url, {"demand_plan_no": [plan_1.plan_no, plan_2.plan_no]})

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 应该显示两个计划的明细
        assert plan_1.plan_no in content
        assert plan_2.plan_no in content

    def test_filter_by_team(self, client: Client, setup_test_data):
        """测试按班组筛选"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        team_a = setup_test_data["team_a"]
        plan_1 = setup_test_data["plan_1"]
        plan_2 = setup_test_data["plan_2"]

        url = reverse("procurement:plan_new")
        response = client.get(url, {"team": team_a.name})

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 应该只显示 team_a 的明细
        assert plan_1.plan_no in content
        assert plan_2.plan_no not in content

    def test_filter_by_submitted_by(self, client: Client, setup_test_data):
        """测试按申报人筛选"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        plan_1 = setup_test_data["plan_1"]
        plan_2 = setup_test_data["plan_2"]

        url = reverse("procurement:plan_new")
        response = client.get(url, {"submitted_by": "申报人 A"})

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 应该只显示申报人 A 的明细
        assert plan_1.plan_no in content
        assert plan_2.plan_no not in content

    def test_filter_by_discipline(self, client: Client, setup_test_data):
        """测试按专业筛选"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        team_a = setup_test_data["team_a"]
        plan_1 = setup_test_data["plan_1"]
        plan_2 = setup_test_data["plan_2"]

        # 设置班组 A 的专业为 civil
        team_a.discipline = "civil"
        team_a.save()

        url = reverse("procurement:plan_new")
        response = client.get(url, {"discipline": "civil"})

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 应该只显示 civil 专业的明细
        assert plan_1.plan_no in content
        assert plan_2.plan_no not in content

    def test_filter_by_drawing(self, client: Client, setup_test_data):
        """测试按图号筛选"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        drawing_1 = setup_test_data["drawing_1"]
        plan_1 = setup_test_data["plan_1"]
        plan_2 = setup_test_data["plan_2"]

        url = reverse("procurement:plan_new")
        response = client.get(url, {"drawing": drawing_1.drawing_no})

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 应该只显示 drawing_1 的明细
        assert plan_1.plan_no in content
        assert plan_2.plan_no not in content

    def test_filter_by_material(self, client: Client, setup_test_data):
        """测试按物资筛选"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        material_a = setup_test_data["material_a"]
        plan_1 = setup_test_data["plan_1"]
        plan_2 = setup_test_data["plan_2"]

        url = reverse("procurement:plan_new")
        response = client.get(url, {"material": material_a.material_code})

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 应该只显示 material_a 的明细
        assert plan_1.plan_no in content
        assert plan_2.plan_no not in content

    def test_filter_by_date_range(self, client: Client, setup_test_data):
        """测试按日期范围筛选"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        plan_1 = setup_test_data["plan_1"]
        plan_2 = setup_test_data["plan_2"]

        url = reverse("procurement:plan_new")
        response = client.get(
            url,
            {"date_from": "2026-02-01", "date_to": "2026-02-10"},
        )

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 应该只显示日期范围内的明细
        assert plan_1.plan_no in content
        assert plan_2.plan_no not in content

    def test_multiple_filters_and_logic(self, client: Client, setup_test_data):
        """测试多个筛选条件组合（AND 逻辑）"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        plan_1 = setup_test_data["plan_1"]
        plan_2 = setup_test_data["plan_2"]
        team_a = setup_test_data["team_a"]

        url = reverse("procurement:plan_new")
        response = client.get(
            url,
            {
                "team": team_a.name,
                "submitted_by": "申报人 A",
            },
        )

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 应该只显示同时满足两个条件的明细
        assert plan_1.plan_no in content
        assert plan_2.plan_no not in content

    def test_url_params_preserved(self, client: Client, setup_test_data):
        """测试 URL 参数保留"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        plan_1 = setup_test_data["plan_1"]

        url = reverse("procurement:plan_new")
        response = client.get(url, {"demand_plan_no": plan_1.plan_no})

        assert response.status_code == 200
        # 检查响应中的 URL 参数是否保留
        assert plan_1.plan_no in response.content.decode("utf-8")

    def test_warehouse_user_cannot_see_draft(self, client: Client, setup_test_data):
        """测试仓库管理员看不到草稿"""
        warehouse_user = setup_test_data["warehouse_user"]
        client.force_login(warehouse_user)

        draft_plan = setup_test_data["draft_plan"]

        url = reverse("procurement:plan_new")
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode("utf-8")
        # 草稿不应该显示
        assert draft_plan.plan_no not in content

    def test_default_sort_by_plan_no_desc(self, client: Client, setup_test_data):
        """测试默认按需求计划编号倒序排序"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        plan_1 = setup_test_data["plan_1"]
        plan_2 = setup_test_data["plan_2"]

        url = reverse("procurement:plan_new")
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode("utf-8")

        # 检查 plan_2 应该在 plan_1 前面（倒序）
        pos_1 = content.find(plan_1.plan_no)
        pos_2 = content.find(plan_2.plan_no)

        # 两个计划都应该显示
        assert pos_1 != -1
        assert pos_2 != -1
        # plan_2 应该在 plan_1 前面
        assert pos_2 < pos_1

    def test_excel_style_filter_ui(self, client: Client, setup_test_data):
        """测试 Excel 风格筛选 UI 组件存在"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        url = reverse("procurement:plan_new")
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode("utf-8")

        # 检查 Excel 风格筛选组件
        assert "filter-icon" in content  # 筛选图标
        assert "filter-panel" in content  # 筛选面板
        assert "filter-checkbox-list" in content  # 复选框列表

    def test_filter_options_from_actual_data(self, client: Client, setup_test_data):
        """测试筛选选项来自实际数据"""
        user = setup_test_data["planner_user"]
        client.force_login(user)

        plan_1 = setup_test_data["plan_1"]
        plan_2 = setup_test_data["plan_2"]
        team_a = setup_test_data["team_a"]
        team_b = setup_test_data["team_b"]

        url = reverse("procurement:plan_new")
        response = client.get(url)

        assert response.status_code == 200
        content = response.content.decode("utf-8")

        # 筛选选项应该包含实际数据
        assert plan_1.plan_no in content
        assert plan_2.plan_no in content
        assert team_a.name in content
        assert team_b.name in content
