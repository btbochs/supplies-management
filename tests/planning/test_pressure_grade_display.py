"""缺陷修复测试：带压力等级的物资（DictPressureGrade）在各页面和接口的显示。

问题：
1. 搜索接口把 DictPressureGrade（字段 system/grade）当成 DictPressurePipeGrade
   （字段 grade_name）读取，搜"219"或"弯头"等命中带压力等级物资的关键词时返回 500。
2. 导入预览的候选物资 dict 缺少压力等级，显示不完整。

修复后：
- 需求计划搜索接口、合同搜索接口返回 "PN 16" 这样的压力等级文本（HTTP 200）。
- 共用显示函数 format_material_display 支持模型实例和 dict 两种输入的压力等级。
- 需求计划编辑页、详情页、列表筛选值、采购汇总都显示压力等级。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from django.template import Context, Template
from django.test import Client
from django.urls import reverse

from apps.core.models import (
    DictMaterialTexture,
    DictPressureGrade,
    MaterialMaster,
    MaterialVariety,
    StandardReference,
)
from apps.core.services.material import create_concrete_material
from apps.core.utils import format_material_display
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan

pytestmark = pytest.mark.django_db


@pytest.fixture
def elbow_materials(db):
    """两个带不同压力等级的弯头（单位：个）。"""
    std = StandardReference.objects.create(
        standard_family_code="GB 12459",
        standard_no="GB/T 12459-2017",
        standard_name="钢制对焊无缝管件",
    )
    pn16 = DictPressureGrade.objects.create(system="PN", grade="16")
    pn25 = DictPressureGrade.objects.create(system="PN", grade="25")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    variety = MaterialVariety.objects.create(name="弯头", spec_model="Φ219×8", base_unit="个")
    m16 = create_concrete_material(
        variety=variety, material_texture=texture, pressure_grade=pn16, standard_reference=std
    )
    m25 = create_concrete_material(
        variety=variety, material_texture=texture, pressure_grade=pn25, standard_reference=std
    )
    return {"variety": variety, "pn16": pn16, "pn25": pn25, "m16": m16, "m25": m25, "std": std}


def _login_with_project(client, user, project):
    client.force_login(user)
    s = client.session
    s["current_project_id"] = project.id
    s.save()


class TestPlanningSearchAPIPressureGrade:
    """需求计划录入页搜索接口：带压力等级的物资不再 500。"""

    def test_search_219_returns_200_with_pressure(self, planner_user, elbow_materials):
        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api") + "?q=219")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        pressures = {item["pressure"] for item in data}
        assert pressures == {"PN 16", "PN 25"}
        for item in data:
            assert item["name"] == "弯头"
            assert item["unit"] == "个"

    def test_search_by_name_returns_pressure(self, planner_user, elbow_materials):
        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api") + "?q=弯头")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        by_id = {item["id"]: item for item in data}
        assert by_id[elbow_materials["m16"].id]["pressure"] == "PN 16"
        assert by_id[elbow_materials["m25"].id]["pressure"] == "PN 25"

    def test_search_full_display_fields(self, planner_user, elbow_materials):
        """返回结果包含完整显示字段（编码、名称、规格、材质、压力等级、标准号）。"""
        client = Client()
        client.force_login(planner_user)
        response = client.get(reverse("planning:material_search_api") + "?q=弯头 219")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        item = next(d for d in data if d["pressure"] == "PN 16")
        assert item["code"] == elbow_materials["m16"].material_code
        assert item["spec"] == "Φ219×8"
        assert item["texture"] == "20"
        assert item["standard"] == "GB/T 12459-2017"


class TestContractSearchAPIPressureGrade:
    """合同页无计划物资搜索接口。"""

    def test_search_219_returns_200_with_pressure(self, planner_user, project, elbow_materials):
        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("procurement:contract_material_search_api") + "?q=219")
        assert response.status_code == 200
        data = response.json()
        assert len(data["results"]) == 2
        pressures = {item["pressure"] for item in data["results"]}
        assert pressures == {"PN 16", "PN 25"}
        for item in data["results"]:
            assert item["name"] == "弯头"
            assert item["unit"] == "个"


class TestFormatMaterialDisplayPressureGrade:
    """共用显示函数的压力等级输出。"""

    def test_model_instance(self, elbow_materials):
        text = format_material_display(elbow_materials["m16"])
        assert "PN 16" in text
        assert "弯头" in text
        assert "Φ219×8" in text
        assert "20" in text
        assert "GB/T 12459-2017" in text
        # 字段顺序：编码 名称 规格 材质 压力等级 标准号
        assert text.index("20") < text.index("PN 16") < text.index("GB/T 12459-2017")

    def test_model_str(self, elbow_materials):
        assert "PN 25" in str(elbow_materials["m25"])

    def test_dict_with_pressure_key(self):
        d = {
            "material_code": "M00000012-001",
            "name": "弯头",
            "spec_model": "Φ219×8",
            "material_texture": "20",
            "pressure": "PN 16",
            "standard_no": "GB/T 12459-2017",
        }
        text = format_material_display(d)
        assert text == "M00000012-001 弯头 Φ219×8 20 PN 16 GB/T 12459-2017"

    def test_dict_without_pressure_omits_it(self):
        d = {
            "material_code": "M00000012-001",
            "name": "弯头",
            "spec_model": "Φ219×8",
            "material_texture": "",
            "pressure": "",
            "standard_no": "",
        }
        assert format_material_display(d) == "M00000012-001 弯头 Φ219×8"

    def test_template_filter_shows_pressure(self, elbow_materials):
        tpl = Template("{% load material_tags %}{{ mat|material_display }}")
        html = tpl.render(Context({"mat": elbow_materials["m25"]}))
        assert "PN 25" in html


class TestImportPreviewPressureGrade:
    """导入匹配与预览：候选物资和已保存选择都显示压力等级。"""

    def test_material_to_dict_includes_pressure(self, elbow_materials):
        from apps.planning.services.import_demand_plan import _material_to_dict

        d = _material_to_dict(elbow_materials["m16"])
        assert d["pressure"] == "PN 16"

    def test_candidate_dict_renders_pressure_via_filter(self, elbow_materials):
        from apps.planning.services.import_demand_plan import _material_to_dict

        d = _material_to_dict(elbow_materials["m25"])
        tpl = Template("{% load material_tags %}{{ mat|material_display }}")
        html = tpl.render(Context({"mat": d}))
        assert "PN 25" in html
        assert "弯头" in html

    def _stage(self, planner_user, project, team, rows, settings, tmp_path):
        import io

        from openpyxl import Workbook

        from apps.planning.services.import_demand_plan import parse_import_excel, save_staging

        settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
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
        wb = Workbook()
        ws = wb.active
        ws.title = "需求计划"
        ws.append(headers)
        for row in rows:
            ws.append(row)
        buf = io.BytesIO()
        wb.save(buf)
        content = buf.getvalue()
        parse_result = parse_import_excel(content, "test.xlsx", project)
        return save_staging(parse_result, content, planner_user, project, team.pk, "张三")

    def _elbow_row(self, drawing_no, name="弯头"):
        return [drawing_no, "管道", name, "Φ219×8", "20", "GB/T 12459-2017", "个", "100", "2026-12-01", "否", "", ""]

    def test_preview_candidates_show_pressure(
        self, planner_user, project, team, drawing, elbow_materials, settings, tmp_path
    ):
        """同名同规格、不同压力等级的两个弯头 → 需选择，下拉两个选项都带压力等级。"""
        staging_id = self._stage(planner_user, project, team, [self._elbow_row(drawing.drawing_no)], settings, tmp_path)
        client = Client()
        _login_with_project(client, planner_user, project)
        resp = client.get(f"/planning/import/preview/{staging_id}/")
        assert resp.status_code == 200
        html = resp.content.decode()
        assert "PN 16" in html
        assert "PN 25" in html

    def test_preview_saved_selection_shows_pressure(
        self, planner_user, project, team, drawing, elbow_materials, settings, tmp_path
    ):
        """未匹配行由使用者选定弯头后，预览页展示已选物资（含压力等级）。"""
        from apps.planning.services.import_demand_plan import save_user_choices

        staging_id = self._stage(
            planner_user, project, team, [self._elbow_row(drawing.drawing_no, name="异径弯头")], settings, tmp_path
        )
        save_user_choices(staging_id, planner_user, {2: elbow_materials["m16"].pk}, [])
        client = Client()
        _login_with_project(client, planner_user, project)
        resp = client.get(f"/planning/import/preview/{staging_id}/")
        assert resp.status_code == 200
        html = resp.content.decode()
        assert "PN 16" in html
        assert "弯头" in html


class TestDemandPlanPagesShowPressureGrade:
    """需求计划编辑页和详情页显示压力等级。"""

    def _make_draft(self, planner_user, project, team, drawing, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=Decimal("10"),
            unit="个",
            need_date=date(2026, 12, 1),
        )
        return plan

    def test_edit_page_shows_pressure(self, planner_user, project, team, drawing, elbow_materials):
        plan = self._make_draft(planner_user, project, team, drawing, elbow_materials["m16"])
        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("planning:demand_plan_edit", args=[plan.pk]))
        assert response.status_code == 200
        html = response.content.decode()
        assert "PN 16" in html
        assert "弯头" in html

    def test_detail_page_shows_pressure(self, planner_user, project, team, drawing, elbow_materials):
        plan = self._make_draft(planner_user, project, team, drawing, elbow_materials["m25"])
        submit_plan(plan, planner_user)
        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("planning:demand_plan_detail", args=[plan.pk]))
        assert response.status_code == 200
        html = response.content.decode()
        assert "PN 25" in html
        assert "弯头" in html


class TestFilterOptionsShowPressureGrade:
    """列表列筛选的物资值列表带压力等级。"""

    def test_planning_filter_options(self, planner_user, project, team, drawing, elbow_materials):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=elbow_materials["m16"],
            qty=Decimal("10"),
            unit="个",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, planner_user)

        client = Client()
        _login_with_project(client, planner_user, project)
        response = client.get(reverse("planning:demand_filter_options") + "?column=material_id")
        assert response.status_code == 200
        labels = [v["label"] for v in response.json()["values"]]
        assert any("PN 16" in label and "弯头" in label for label in labels)


class TestSummaryShowsPressureGrade:
    """采购汇总的物资显示列带压力等级。"""

    def test_summary_material_display(self, planner_user, project, elbow_materials):
        from apps.core.models import Supplier
        from apps.procurement.models import (
            ContractType,
            PricingMethod,
            ProcurementPlan,
            ProcurementPlanItem,
            ProcurementPlanStatus,
            ProcurementSource,
            TeamDiscipline,
        )
        from apps.procurement.services.contract import create_contract
        from apps.procurement.services.summary import build_summary

        supplier = Supplier.objects.create(supplier_name="管件供应商")
        pp = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        pp_item = ProcurementPlanItem.objects.create(
            procurement_plan=pp,
            line_no=1,
            material=elbow_materials["m16"],
            discipline=TeamDiscipline.INSTALLATION,
            qty_needed_total=Decimal("20"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("20"),
            unit="个",
        )
        create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="管件采购",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[
                {
                    "procurement_plan_item": pp_item,
                    "contracted_qty": Decimal("20"),
                    "unit_price_incl_tax": "35.00",
                    "tax_rate": 13,
                }
            ],
        )

        result = build_summary(project)
        assert len(result["table_rows"]) == 1
        assert "PN 16" in result["table_rows"][0]["material_display"]
        assert "弯头" in result["table_rows"][0]["material_display"]


class TestMaterialMasterWithPressureGradeUniqueness:
    """带压力等级的具体物资：同一品种不同等级是两条物资。"""

    def test_two_grades_two_materials(self, elbow_materials):
        assert elbow_materials["m16"].pk != elbow_materials["m25"].pk
        assert elbow_materials["m16"].material_code != elbow_materials["m25"].material_code
        assert MaterialMaster.objects.filter(variety=elbow_materials["variety"]).count() == 2
