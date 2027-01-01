"""采购汇总：没有采购计划编号、没有集团编号的行也要能筛选。

现状缺陷：
- 筛选下拉的选项来自 distinct 的编号，空值被丢掉，所以"无采购计划""无集团编号"
  这两种行在下拉里根本没有选项，使用者筛不出来。
- 即使把值传进去，build_summary 也是按 plan_no__in / group_system_no__in 过滤，
  无采购计划的行（procurement_plan_item 为空）永远匹配不上。

修复后用哨兵值 NO_PLAN_FILTER_VALUE / NO_GROUP_FILTER_VALUE 表示这两种情况，
下拉里显示"无采购计划""无集团编号"。
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.core.models import (
    DictMaterialTexture,
    MaterialMaster,
    MaterialVariety,
    Supplier,
)
from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementContract,
    ProcurementContractItem,
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanStatus,
    ProcurementSource,
    TeamDiscipline,
)
from apps.procurement.services.summary import (
    NO_GROUP_FILTER_LABEL,
    NO_GROUP_FILTER_VALUE,
    NO_PLAN_FILTER_LABEL,
    NO_PLAN_FILTER_VALUE,
    build_summary,
)

pytestmark = pytest.mark.django_db


def _make_material(name: str, spec: str, unit: str) -> MaterialMaster:
    variety = MaterialVariety.objects.create(name=name, spec_model=spec, base_unit=unit)
    texture, _ = DictMaterialTexture.objects.get_or_create(texture_name="20")
    material = MaterialMaster(variety=variety, material_texture=texture)
    material.save()
    return material


def _make_contract_item(project, user, supplier, material, plan_item=None, line_no=1):
    contract = ProcurementContract.objects.create(
        project=project,
        created_by=user,
        contract_type=ContractType.NORMAL,
        supplier=supplier,
        procurement_source=ProcurementSource.PROJECT_SELF,
        contract_subject="测试合同",
        pricing_method=PricingMethod.FIXED_UNIT,
    )
    ProcurementContractItem.objects.create(
        contract=contract,
        procurement_plan_item=plan_item,
        line_no=line_no,
        material=material,
        discipline=TeamDiscipline.CIVIL,
        contracted_qty=Decimal("10"),
        unit=material.variety.base_unit,
        unit_price_incl_tax=Decimal("100.00"),
        tax_rate=Decimal("13"),
    )
    return contract


@pytest.fixture
def summary_rows(project, planner_user):
    """三行：有计划有集团编号、有计划无集团编号、无采购计划。"""
    supplier = Supplier.objects.create(supplier_name="汇总筛选供应商")
    mat_pipe = _make_material("无缝钢管", "Φ159×6", "kg")
    mat_elbow = _make_material("弯头", "Φ219×8", "个")
    mat_plate = _make_material("钢板", "δ10", "kg")

    plan_with_group = ProcurementPlan.objects.create(
        project=project,
        created_by=planner_user,
        status=ProcurementPlanStatus.REPORTED,
        group_system_no="JT-001",
    )
    plan_without_group = ProcurementPlan.objects.create(
        project=project,
        created_by=planner_user,
        status=ProcurementPlanStatus.REPORTED,
    )

    item_with_group = ProcurementPlanItem.objects.create(
        procurement_plan=plan_with_group,
        line_no=1,
        material=mat_pipe,
        discipline=TeamDiscipline.CIVIL,
        qty_needed_total=Decimal("10"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("10"),
        unit="kg",
    )
    item_without_group = ProcurementPlanItem.objects.create(
        procurement_plan=plan_without_group,
        line_no=1,
        material=mat_elbow,
        discipline=TeamDiscipline.CIVIL,
        qty_needed_total=Decimal("10"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("10"),
        unit="个",
    )

    _make_contract_item(project, planner_user, supplier, mat_pipe, plan_item=item_with_group)
    _make_contract_item(project, planner_user, supplier, mat_elbow, plan_item=item_without_group)
    _make_contract_item(project, planner_user, supplier, mat_plate, plan_item=None)

    return {
        "plan_with_group": plan_with_group,
        "plan_without_group": plan_without_group,
        "mat_pipe": mat_pipe,
        "mat_elbow": mat_elbow,
        "mat_plate": mat_plate,
    }


def _login(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.pk
    session.save()


def _row_materials(result) -> set[str]:
    return {row["material_display"].split(" ")[1] for row in result["table_rows"]}


class TestBuildSummaryEmptyFilters:
    def test_baseline_three_rows(self, project, summary_rows):
        assert len(build_summary(project)["table_rows"]) == 3

    def test_filter_by_no_plan(self, project, summary_rows):
        result = build_summary(project, plan_nos=[NO_PLAN_FILTER_VALUE])
        assert _row_materials(result) == {"钢板"}

    def test_filter_by_no_plan_and_real_plan_no(self, project, summary_rows):
        result = build_summary(
            project,
            plan_nos=[NO_PLAN_FILTER_VALUE, summary_rows["plan_with_group"].plan_no],
        )
        assert _row_materials(result) == {"钢板", "无缝钢管"}

    def test_filter_by_real_plan_no_still_works(self, project, summary_rows):
        result = build_summary(project, plan_nos=[summary_rows["plan_without_group"].plan_no])
        assert _row_materials(result) == {"弯头"}

    def test_filter_by_no_group(self, project, summary_rows):
        """无集团编号 = 计划没填集团编号 + 根本没有采购计划。"""
        result = build_summary(project, group_nos=[NO_GROUP_FILTER_VALUE])
        assert _row_materials(result) == {"弯头", "钢板"}

    def test_filter_by_real_group_no(self, project, summary_rows):
        result = build_summary(project, group_nos=["JT-001"])
        assert _row_materials(result) == {"无缝钢管"}

    def test_filter_by_no_plan_and_no_group(self, project, summary_rows):
        result = build_summary(
            project,
            plan_nos=[NO_PLAN_FILTER_VALUE],
            group_nos=[NO_GROUP_FILTER_VALUE],
        )
        assert _row_materials(result) == {"钢板"}


class TestFilterOptionsAPI:
    def _options(self, client, column="plan_no", **params):
        resp = client.get("/procurement/api/summary-filter-options/", {"column": column, **params})
        assert resp.status_code == 200
        return resp.json()["values"]

    def test_plan_no_options_include_no_plan(self, client, planner_user, project, summary_rows):
        _login(client, planner_user, project)
        values = self._options(client, "plan_no")
        assert {"value": NO_PLAN_FILTER_VALUE, "label": NO_PLAN_FILTER_LABEL} in values
        plan_no = summary_rows["plan_with_group"].plan_no
        assert {"value": plan_no, "label": plan_no} in values

    def test_plan_no_options_without_no_plan_rows(self, client, planner_user, project, summary_rows):
        """所有行都有采购计划时，不应该出现"无采购计划"选项。"""
        _login(client, planner_user, project)
        ProcurementContractItem.objects.filter(procurement_plan_item__isnull=True).delete()
        values = self._options(client, "plan_no")
        assert all(v["value"] != NO_PLAN_FILTER_VALUE for v in values)

    def test_group_no_options_include_no_group(self, client, planner_user, project, summary_rows):
        _login(client, planner_user, project)
        values = self._options(client, "group_system_no")
        assert {"value": NO_GROUP_FILTER_VALUE, "label": NO_GROUP_FILTER_LABEL} in values
        assert {"value": "JT-001", "label": "JT-001"} in values

    def test_group_no_options_all_have_group(self, client, planner_user, project, summary_rows):
        """每行都有集团编号时不出现"无集团编号"。"""
        _login(client, planner_user, project)
        summary_rows["plan_without_group"].group_system_no = "JT-002"
        summary_rows["plan_without_group"].save()
        ProcurementContractItem.objects.filter(procurement_plan_item__isnull=True).delete()
        values = self._options(client, "group_system_no")
        assert all(v["value"] != NO_GROUP_FILTER_VALUE for v in values)

    def test_other_column_options_respect_no_plan_filter(self, client, planner_user, project, summary_rows):
        """联动筛选：选了"无采购计划"后，物资列只剩这一行的物资。"""
        _login(client, planner_user, project)
        values = self._options(client, "material", plan_no=NO_PLAN_FILTER_VALUE)
        labels = [v["label"] for v in values]
        assert len(labels) == 1
        assert "钢板" in labels[0]

    def test_group_options_respect_no_plan_filter(self, client, planner_user, project, summary_rows):
        _login(client, planner_user, project)
        values = self._options(client, "group_system_no", plan_no=NO_PLAN_FILTER_VALUE)
        assert values == [{"value": NO_GROUP_FILTER_VALUE, "label": NO_GROUP_FILTER_LABEL}]


class TestSummaryPage:
    def test_page_renders_no_plan_option(self, client, planner_user, project, summary_rows):
        _login(client, planner_user, project)
        resp = client.get("/procurement/summary/")
        assert resp.status_code == 200
        plan_nos = resp.context["options"]["plan_nos"]
        assert {"value": NO_PLAN_FILTER_VALUE, "label": NO_PLAN_FILTER_LABEL} in plan_nos
        group_nos = resp.context["options"]["group_nos"]
        assert {"value": NO_GROUP_FILTER_VALUE, "label": NO_GROUP_FILTER_LABEL} in group_nos
        content = resp.content.decode()
        assert NO_PLAN_FILTER_LABEL in content
        assert f'value="{NO_PLAN_FILTER_VALUE}"' in content

    def test_page_filters_by_no_plan(self, client, planner_user, project, summary_rows):
        _login(client, planner_user, project)
        resp = client.get("/procurement/summary/", {"plan_no": NO_PLAN_FILTER_VALUE})
        assert resp.status_code == 200
        rows = resp.context["rows"]
        assert len(rows) == 1
        assert rows[0]["plan_no"] == "无采购计划"

    def test_active_filter_tag_shows_label_not_sentinel(self, client, planner_user, project, summary_rows):
        _login(client, planner_user, project)
        resp = client.get("/procurement/summary/", {"plan_no": NO_PLAN_FILTER_VALUE})
        assert resp.context["active_filters"]["plan_nos"] == [
            {"value": NO_PLAN_FILTER_VALUE, "label": NO_PLAN_FILTER_LABEL}
        ]
        assert f"采购计划编号: {NO_PLAN_FILTER_LABEL}" in resp.content.decode()

    def test_active_filter_tag_for_no_group(self, client, planner_user, project, summary_rows):
        _login(client, planner_user, project)
        resp = client.get("/procurement/summary/", {"group_system_no": NO_GROUP_FILTER_VALUE})
        assert resp.context["active_filters"]["group_nos"] == [
            {"value": NO_GROUP_FILTER_VALUE, "label": NO_GROUP_FILTER_LABEL}
        ]
        assert f"集团编号: {NO_GROUP_FILTER_LABEL}" in resp.content.decode()

    def test_export_filters_by_no_group(self, client, planner_user, project, summary_rows):
        import io

        from openpyxl import load_workbook

        _login(client, planner_user, project)
        resp = client.get("/procurement/summary/export/", {"group_system_no": NO_GROUP_FILTER_VALUE})
        assert resp.status_code == 200

        ws = load_workbook(io.BytesIO(resp.content)).active
        materials = [row[6] for row in ws.iter_rows(min_row=2, values_only=True) if row and row[6]]
        assert len(materials) == 2
        assert any("弯头" in str(m) for m in materials)
        assert any("钢板" in str(m) for m in materials)
