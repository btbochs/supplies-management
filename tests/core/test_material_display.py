"""物资信息显示规则测试。

验证所有显示物资明细的页面都完整显示 5 个字段：
物资编码、名称、规格型号、材质、标准号。
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
from django.template import Context, Template
from django.test import Client
from django.urls import reverse

from apps.core.models import (
    DictMaterialTexture,
    DrawingInfo,
    MaterialMaster,
    Project,
    ProjectStatus,
    StandardReference,
    Supplier,
    Team,
    TeamDiscipline,
)
from apps.core.services.material import create_concrete_material, create_variety
from apps.core.utils import format_material_display
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan

pytestmark = pytest.mark.django_db


@pytest.fixture
def std_ref(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )


@pytest.fixture
def material(db, std_ref):
    texture = DictMaterialTexture.objects.create(texture_name="20")
    variety = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    return create_concrete_material(
        variety=variety,
        material_texture=texture,
        standard_reference=std_ref,
    )


@pytest.fixture
def material_no_std(db):
    texture = DictMaterialTexture.objects.create(texture_name="Q235")
    variety = create_variety(name="普通物资", spec_model="100×200", base_unit="个")
    return create_concrete_material(
        variety=variety,
        material_texture=texture,
    )


@pytest.fixture
def project(db):
    return Project.objects.create(project_name="显示测试项目", project_code="PD01", status=ProjectStatus.ACTIVE)


@pytest.fixture
def team(project):
    return Team.objects.create(project=project, team_name="测试班组", leader="张三", discipline=TeamDiscipline.CIVIL)


@pytest.fixture
def drawing(project):
    return DrawingInfo.objects.create(
        project=project, drawing_no="DWG-DISP-001", drawing_version="v1", purpose="测试用途"
    )


@pytest.fixture
def planner_user(db):
    user = User.objects.create_user(username="test_planner_disp", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def info_admin_user(db):
    user = User.objects.create_user(username="test_info_disp", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="信息管理员"))
    return user


@pytest.fixture
def keeper_user(db):
    user = User.objects.create_user(username="test_keeper_disp", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="仓库管理员"))
    return user


@pytest.fixture
def supplier(db):
    return Supplier.objects.create(supplier_name="测试供应商", contact_person="张三", contact_phone="13800138000")


@pytest.fixture
def submitted_plan_with_material(project, team, drawing, planner_user, material):
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        submitted_by="王五",
        entered_by=planner_user,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=Decimal("100"),
        unit="米",
        need_date=date(2026, 12, 1),
    )
    submit_plan(plan, planner_user)
    return plan


@pytest.fixture
def draft_plan_with_material(project, team, drawing, planner_user, material):
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        submitted_by="王五",
        entered_by=planner_user,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=Decimal("100"),
        unit="米",
        need_date=date(2026, 12, 1),
    )
    return plan


def _login_with_project(client: Client, user, project: Project) -> None:
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()


def _assert_material_fields_in_content(content: str, material: MaterialMaster) -> None:
    assert material.material_code in content
    assert material.variety.name in content
    assert material.variety.spec_model in content
    if material.material_texture:
        assert material.material_texture.texture_name in content
    if material.standard_reference:
        assert material.standard_reference.standard_no in content


class TestFormatMaterialDisplayFunction:
    """测试 format_material_display 工具函数。"""

    def test_all_fields_present(self, material):
        result = format_material_display(material)
        assert material.material_code in result
        assert "无缝钢管" in result
        assert "Φ159×6" in result
        assert "20" in result
        assert "GB/T 8163-2018" in result

    def test_field_order(self, material):
        result = format_material_display(material)
        code_pos = result.index(material.material_code)
        name_pos = result.index("无缝钢管")
        spec_pos = result.index("Φ159×6")
        texture_pos = result.index("20")
        std_pos = result.index("GB/T 8163-2018")
        assert code_pos < name_pos < spec_pos < texture_pos < std_pos

    def test_no_standard_reference(self, material_no_std):
        result = format_material_display(material_no_std)
        assert material_no_std.material_code in result
        assert "普通物资" in result
        assert "100×200" in result
        assert "Q235" in result

    def test_none_material(self):
        result = format_material_display(None)
        assert result == ""

    def test_dict_input(self):
        d = {
            "material_code": "M000999",
            "variety": {"name": "测试物资", "spec_model": "Φ50"},
            "material_texture": None,
            "pressure_grade": None,
            "standard_no": "GB/T 1234-2020",
        }
        result = format_material_display(d)
        assert "M000999" in result
        assert "测试物资" in result
        assert "Φ50" in result
        assert "GB/T 1234-2020" in result

    def test_dict_with_standard_reference_object(self, material):
        d = {
            "material_code": "M000001",
            "variety": {"name": "钢管", "spec_model": "Φ100"},
            "material_texture": type("T", (), {"texture_name": "20"})(),
            "pressure_grade": None,
            "standard_reference": material.standard_reference,
        }
        result = format_material_display(d)
        assert "GB/T 8163-2018" in result

    def test_empty_fields_omitted(self):
        d = {
            "material_code": "M000001",
            "variety": {"name": "物资A", "spec_model": ""},
            "material_texture": None,
            "pressure_grade": None,
            "standard_reference": None,
        }
        result = format_material_display(d)
        assert result == "M000001 物资A"


class TestMaterialDisplayTemplateFilter:
    """测试 material_display 模板过滤器。"""

    def test_filter_renders_all_fields(self, material):
        tpl = Template("{% load material_tags %}{{ mat|material_display }}")
        rendered = tpl.render(Context({"mat": material}))
        assert material.material_code in rendered
        assert "无缝钢管" in rendered
        assert "Φ159×6" in rendered
        assert "20" in rendered
        assert "GB/T 8163-2018" in rendered

    def test_filter_none_returns_empty(self):
        tpl = Template("{% load material_tags %}{{ mat|material_display }}")
        rendered = tpl.render(Context({"mat": None}))
        assert rendered.strip() == ""

    def test_model_str_uses_format(self, material):
        s = str(material)
        assert material.material_code in s
        assert "无缝钢管" in s
        assert "GB/T 8163-2018" in s


class TestDemandPlanDetailPage:
    """测试需求计划详情页显示物资完整信息。"""

    def test_detail_shows_all_material_fields(self, planner_user, project, submitted_plan_with_material, material):
        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("planning:demand_plan_detail", args=[submitted_plan_with_material.pk]))
        assert response.status_code == 200
        _assert_material_fields_in_content(response.content.decode(), material)

    def test_detail_keeper_sees_material_fields(
        self, keeper_user, planner_user, project, submitted_plan_with_material, material
    ):
        from apps.core.models import PlannerKeeperLink

        PlannerKeeperLink.objects.create(planner=planner_user, keeper=keeper_user)
        client = Client()
        _login_with_project(client, keeper_user, project)
        response = client.get(reverse("planning:demand_plan_detail", args=[submitted_plan_with_material.pk]))
        assert response.status_code == 200
        _assert_material_fields_in_content(response.content.decode(), material)


class TestDemandPlanListPage:
    """测试需求计划列表页显示物资完整信息。"""

    def test_list_filter_shows_all_material_fields(self, planner_user, project, submitted_plan_with_material, material):
        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("planning:demand_plan_list"))
        assert response.status_code == 200
        _assert_material_fields_in_content(response.content.decode(), material)


class TestDemandPlanEditPage:
    """测试需求计划编辑页显示物资完整信息。"""

    def test_edit_shows_all_material_fields(self, planner_user, project, draft_plan_with_material, material):
        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("planning:demand_plan_edit", args=[draft_plan_with_material.pk]))
        assert response.status_code == 200
        _assert_material_fields_in_content(response.content.decode(), material)


class TestDemandPlanCancelPage:
    """测试需求计划作废页显示物资完整信息。"""

    def test_cancel_shows_all_material_fields(self, planner_user, project, submitted_plan_with_material, material):
        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("planning:demand_plan_cancel", args=[submitted_plan_with_material.pk]))
        assert response.status_code == 200
        _assert_material_fields_in_content(response.content.decode(), material)


class TestDemandPlanImportPreviewPage:
    """测试需求计划导入预览页显示物资完整信息。"""

    def test_import_preview_shows_material_fields(self, planner_user, project, drawing, material):
        import io

        from openpyxl import Workbook

        from apps.planning.services.import_demand_plan import parse_import_excel, save_staging

        wb = Workbook()
        ws = wb.active
        ws.title = "需求计划"
        headers = [
            "图号",
            "用途",
            "物资名称",
            "规格型号",
            "材质",
            "标准号",
            "计量单位",
            "数量",
            "需用日期",
            "压力管道",
            "压力管道等级",
            "备注",
        ]
        ws.append(headers)
        ws.append(
            [
                drawing.drawing_no,
                "测试用途",
                "无缝钢管",
                "Φ159×6",
                "20",
                "GB/T 8163-2018",
                "米",
                "50",
                "2026-12-01",
                "否",
                "",
                "",
            ]
        )
        buf = io.BytesIO()
        wb.save(buf)
        file_bytes = buf.getvalue()

        parse_result = parse_import_excel(file_bytes, "test_display.xlsx", project)
        staging_id = save_staging(parse_result, file_bytes, planner_user, project, team_id=None, applicant="测试")

        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("planning:import_preview", args=[staging_id]))
        assert response.status_code == 200
        content = response.content.decode()
        assert material.material_code in content
        assert material.variety.name in content
        assert material.variety.spec_model in content
        if material.material_texture:
            assert material.material_texture.texture_name in content
        if material.standard_reference:
            assert material.standard_reference.standard_no in content


class TestProcurementPlanListPage:
    """测试采购计划列表页显示物资完整信息。"""

    def test_plan_list_shows_material_in_summary(
        self,
        planner_user,
        project,
        team,
        material,
    ):
        from apps.procurement.models import ProcurementPlan, ProcurementPlanItem, ProcurementPlanStatus

        plan = ProcurementPlan.objects.create(
            project=project,
            created_by=planner_user,
            status=ProcurementPlanStatus.REPORTED,
        )
        ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )

        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_list"))
        assert response.status_code == 200
        _assert_material_fields_in_content(response.content.decode(), material)


class TestProcurementPlanDetailPage:
    """测试采购计划详情页显示物资完整信息。"""

    def test_plan_detail_shows_all_material_fields(
        self,
        planner_user,
        project,
        team,
        material,
    ):
        from apps.procurement.models import ProcurementPlan, ProcurementPlanItem, ProcurementPlanStatus

        plan = ProcurementPlan.objects.create(
            project=project,
            created_by=planner_user,
            status=ProcurementPlanStatus.REPORTED,
        )
        ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )

        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_detail", args=[plan.pk]))
        assert response.status_code == 200
        _assert_material_fields_in_content(response.content.decode(), material)


class TestContractDetailPage:
    """测试采购合同详情页显示物资完整信息。"""

    def test_contract_detail_shows_all_material_fields(
        self,
        planner_user,
        project,
        team,
        material,
        supplier,
    ):
        from apps.procurement.models import (
            ContractType,
            PricingMethod,
            ProcurementPlan,
            ProcurementPlanItem,
            ProcurementPlanStatus,
            ProcurementSource,
        )
        from apps.procurement.services.contract import create_contract

        proc_plan = ProcurementPlan.objects.create(
            project=project,
            created_by=planner_user,
            status=ProcurementPlanStatus.REPORTED,
        )
        plan_item = ProcurementPlanItem.objects.create(
            procurement_plan=proc_plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )

        contract = create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[
                {
                    "procurement_plan_item": plan_item,
                    "contracted_qty": Decimal("50"),
                    "unit_price_incl_tax": "10.00",
                    "tax_rate": 13,
                }
            ],
        )

        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("procurement:contract_detail", args=[contract.pk]))
        assert response.status_code == 200
        _assert_material_fields_in_content(response.content.decode(), material)


class TestContractNewPage:
    """测试新建合同页显示物资完整信息。"""

    def test_contract_new_shows_material_fields(
        self,
        planner_user,
        project,
        team,
        material,
    ):
        from apps.procurement.models import ProcurementPlan, ProcurementPlanItem, ProcurementPlanStatus

        proc_plan = ProcurementPlan.objects.create(
            project=project,
            created_by=planner_user,
            status=ProcurementPlanStatus.REPORTED,
        )
        ProcurementPlanItem.objects.create(
            procurement_plan=proc_plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )

        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("procurement:contract_new"))
        assert response.status_code == 200
        _assert_material_fields_in_content(response.content.decode(), material)


class TestPlanSelectDemandsPage:
    """测试采购计划选择需求页显示物资完整信息。"""

    def test_select_demands_shows_material_fields(
        self,
        planner_user,
        project,
        team,
        drawing,
        material,
    ):
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=Decimal("100"),
            unit="米",
            need_date=date.today() + timedelta(days=30),
        )
        submit_plan(plan, planner_user)

        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200
        _assert_material_fields_in_content(response.content.decode(), material)
