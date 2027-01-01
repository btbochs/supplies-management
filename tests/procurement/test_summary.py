"""T5b: 采购汇总查询服务测试。"""

from __future__ import annotations

from decimal import Decimal

import pytest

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


@pytest.fixture
def supplier(db):
    return Supplier.objects.create(supplier_name="测试供应商")


@pytest.fixture
def supplier2(db):
    return Supplier.objects.create(supplier_name="测试供应商2")


def _make_reported_plan_with_item(
    project, planner_user, material, unit="米", qty=Decimal("100"), discipline=TeamDiscipline.CIVIL
):
    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=planner_user,
        status=ProcurementPlanStatus.REPORTED,
    )
    item = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        line_no=1,
        material=material,
        discipline=discipline,
        qty_needed_total=qty,
        qty_from_stock=Decimal("0"),
        qty_to_purchase=qty,
        unit=unit,
    )
    return plan, item


def _create_contract(
    project,
    user,
    supplier,
    plan_item,
    qty,
    source=ProcurementSource.PROJECT_SELF,
    pricing_method=PricingMethod.FIXED_UNIT,
    contract_amount=None,
    unit_price_incl_tax="10.00",
    tax_rate=13,
    **kwargs,
):
    items_data = [
        {
            "procurement_plan_item": plan_item,
            "contracted_qty": qty,
            "unit_price_incl_tax": unit_price_incl_tax,
            "tax_rate": tax_rate,
        }
    ]
    return create_contract(
        project=project,
        user=user,
        contract_type=ContractType.NORMAL,
        supplier=supplier,
        procurement_source=source,
        contract_subject="测试合同",
        pricing_method=pricing_method,
        contract_amount=contract_amount,
        items_data=items_data,
        **kwargs,
    )


@pytest.mark.django_db
class TestSummaryBasic:
    def test_summary_basic(self, project, planner_user, material, supplier):
        plan, item = _make_reported_plan_with_item(project, planner_user, material)
        _create_contract(project, planner_user, supplier, item, Decimal("100"))

        result = build_summary(project)
        assert len(result["table_rows"]) == 1
        row = result["table_rows"][0]
        assert row["quantity"] == Decimal("100")
        assert result["totals"]["amount_incl_tax"] > 0

    def test_summary_fixed_total_price_all_items_hit(self, project, planner_user, material, material2, supplier):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        item1 = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        item2 = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=2,
            material=material2,
            discipline=TeamDiscipline.INSTALLATION,
            qty_needed_total=Decimal("50"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("50"),
            unit="kg",
        )
        create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="固定总价合同",
            pricing_method=PricingMethod.FIXED_TOTAL,
            contract_amount=Decimal("1000"),
            items_data=[
                {
                    "procurement_plan_item": item1,
                    "contracted_qty": Decimal("100"),
                    "unit_price_incl_tax": "10.00",
                    "tax_rate": 13,
                },
                {
                    "procurement_plan_item": item2,
                    "contracted_qty": Decimal("50"),
                    "unit_price_incl_tax": "20.00",
                    "tax_rate": 13,
                },
            ],
        )

        result = build_summary(project)
        assert len(result["table_rows"]) == 2
        total_incl = sum(r["amount_incl_tax"] for r in result["table_rows"])
        assert total_incl == Decimal("1000")
        assert result["totals"]["amount_incl_tax"] == Decimal("1000")
        assert len(result["unsplit_contracts"]) == 0

    def test_summary_fixed_total_price_partial_hit(self, project, planner_user, material, material2, supplier):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        item1 = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        item2 = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=2,
            material=material2,
            discipline=TeamDiscipline.INSTALLATION,
            qty_needed_total=Decimal("50"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("50"),
            unit="kg",
        )
        create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="固定总价合同",
            pricing_method=PricingMethod.FIXED_TOTAL,
            contract_amount=Decimal("1000"),
            items_data=[
                {
                    "procurement_plan_item": item1,
                    "contracted_qty": Decimal("100"),
                    "unit_price_incl_tax": "10.00",
                    "tax_rate": 13,
                },
                {
                    "procurement_plan_item": item2,
                    "contracted_qty": Decimal("50"),
                    "unit_price_incl_tax": "20.00",
                    "tax_rate": 13,
                },
            ],
        )

        result = build_summary(project, material_keyword="无缝")
        assert len(result["table_rows"]) == 0
        assert len(result["unsplit_contracts"]) == 1
        assert result["totals"]["amount_incl_tax"] == Decimal("0")

    def test_summary_fixed_total_price_tail_diff(self, project, planner_user, material, material2, supplier):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        item1 = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        item2 = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=2,
            material=material2,
            discipline=TeamDiscipline.INSTALLATION,
            qty_needed_total=Decimal("50"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("50"),
            unit="kg",
        )
        create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="固定总价合同",
            pricing_method=PricingMethod.FIXED_TOTAL,
            contract_amount=Decimal("1000.00"),
            items_data=[
                {
                    "procurement_plan_item": item1,
                    "contracted_qty": Decimal("100"),
                    "unit_price_incl_tax": "10.00",
                    "tax_rate": 13,
                },
                {
                    "procurement_plan_item": item2,
                    "contracted_qty": Decimal("50"),
                    "unit_price_incl_tax": "20.00",
                    "tax_rate": 13,
                },
            ],
        )

        result = build_summary(project)
        total = sum(r["amount_incl_tax"] for r in result["table_rows"])
        assert total == Decimal("1000.00")
        assert result["totals"]["amount_incl_tax"] == Decimal("1000.00")

    def test_summary_zero_tax_amount_no_crash(self, project, planner_user, material, supplier):
        from apps.procurement.models import (
            ProcurementContract,
            ProcurementContractItem,
        )

        plan, item = _make_reported_plan_with_item(project, planner_user, material)
        contract = ProcurementContract.objects.create(
            project=project,
            created_by=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="零价格合同",
            pricing_method=PricingMethod.FIXED_UNIT,
        )
        ProcurementContractItem.objects.create(
            contract=contract,
            procurement_plan_item=item,
            line_no=1,
            material=material,
            discipline=item.discipline,
            contracted_qty=Decimal("100"),
            unit=item.unit,
            unit_price_incl_tax=Decimal("0"),
            unit_price_excl_tax=Decimal("0"),
            tax_rate=Decimal("13"),
        )

        result = build_summary(project)
        assert len(result["table_rows"]) == 1
        row = result["table_rows"][0]
        assert row["amount_incl_tax"] == Decimal("0")
        assert row["tax_amount"] == Decimal("0")


@pytest.mark.django_db
class TestSummaryFilters:
    def test_summary_source_subtotals(self, project, planner_user, material, supplier):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        _create_contract(project, planner_user, supplier, item, Decimal("50"), source=ProcurementSource.PROJECT_SELF)
        create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同2",
            pricing_method=PricingMethod.FIXED_UNIT,
            contract_no="HT-002",
            items_data=[
                {
                    "procurement_plan_item": item,
                    "contracted_qty": Decimal("50"),
                    "unit_price_incl_tax": "10.00",
                    "tax_rate": 13,
                }
            ],
        )

        result = build_summary(project)
        src = result["source_totals"].get(ProcurementSource.PROJECT_SELF)
        assert src is not None
        assert src["count"] == 2
        assert src["amount_incl_tax"] > 0

    def test_summary_filter_by_source(self, project, planner_user, material, supplier):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        item = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        _create_contract(project, planner_user, supplier, item, Decimal("100"), source=ProcurementSource.PROJECT_SELF)

        result_self = build_summary(project, procurement_sources=[ProcurementSource.PROJECT_SELF])
        assert len(result_self["table_rows"]) == 1

        result_central = build_summary(project, procurement_sources=[ProcurementSource.COMPANY_CENTRALIZED])
        assert len(result_central["table_rows"]) == 0

    def test_summary_filter_by_material_keyword(self, project, planner_user, material, material2, supplier):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        item1 = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        item2 = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=2,
            material=material2,
            discipline=TeamDiscipline.INSTALLATION,
            qty_needed_total=Decimal("50"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("50"),
            unit="kg",
        )
        _create_contract(project, planner_user, supplier, item1, Decimal("100"))
        create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同2",
            pricing_method=PricingMethod.FIXED_UNIT,
            contract_no="HT-KW2",
            items_data=[
                {
                    "procurement_plan_item": item2,
                    "contracted_qty": Decimal("50"),
                    "unit_price_incl_tax": "10.00",
                    "tax_rate": 13,
                }
            ],
        )

        result = build_summary(project, material_keyword="无缝")
        assert len(result["table_rows"]) == 1
        assert "无缝" in result["table_rows"][0]["material_display"]

    def test_summary_no_plan_items_marked(self, project, planner_user, material, supplier):
        from apps.procurement.models import ProcurementContract, ProcurementContractItem

        contract = ProcurementContract.objects.create(
            project=project,
            created_by=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="无计划合同",
            pricing_method=PricingMethod.FIXED_UNIT,
        )
        ProcurementContractItem.objects.create(
            contract=contract,
            procurement_plan_item=None,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            contracted_qty=Decimal("100"),
            unit="米",
            unit_price_incl_tax=Decimal("10.00"),
            tax_rate=Decimal("13"),
        )

        result = build_summary(project)
        assert len(result["table_rows"]) == 1
        row = result["table_rows"][0]
        assert row["plan_no"] == "无采购计划"

    def test_summary_mixed_units(self, project, planner_user, material, material2, supplier):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=planner_user, status=ProcurementPlanStatus.REPORTED
        )
        item_m = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        item_t = ProcurementPlanItem.objects.create(
            procurement_plan=plan,
            line_no=2,
            material=material2,
            discipline=TeamDiscipline.INSTALLATION,
            qty_needed_total=Decimal("50"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("50"),
            unit="kg",
        )
        _create_contract(project, planner_user, supplier, item_m, Decimal("100"))
        create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同2",
            pricing_method=PricingMethod.FIXED_UNIT,
            contract_no="HT-MIX",
            items_data=[
                {
                    "procurement_plan_item": item_t,
                    "contracted_qty": Decimal("50"),
                    "unit_price_incl_tax": "10.00",
                    "tax_rate": 13,
                }
            ],
        )

        result = build_summary(project)
        units = [r["unit"] for r in result["table_rows"]]
        assert "米" in units
        assert "kg" in units


@pytest.mark.django_db
class TestSummaryView:
    def _setup_session(self, client, user, project):
        client.force_login(user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()

    def test_summary_view_accessible_by_keeper(self, client, keeper_user, project, material, supplier):
        plan, item = _make_reported_plan_with_item(project, keeper_user, material)
        _create_contract(project, keeper_user, supplier, item, Decimal("100"))

        self._setup_session(client, keeper_user, project)
        resp = client.get("/procurement/summary/")
        assert resp.status_code == 200

    def test_summary_export(self, client, planner_user, project, material, supplier):
        plan, item = _make_reported_plan_with_item(project, planner_user, material)
        _create_contract(project, planner_user, supplier, item, Decimal("100"))

        self._setup_session(client, planner_user, project)
        resp = client.get("/procurement/summary/export/")
        assert resp.status_code == 200
        assert "spreadsheetml" in resp["Content-Type"]

    def test_summary_export_matches_page_totals(self, client, planner_user, project, material, supplier):
        plan, item = _make_reported_plan_with_item(project, planner_user, material)
        _create_contract(project, planner_user, supplier, item, Decimal("100"))

        result = build_summary(project)
        page_total = result["totals"]["amount_incl_tax"]

        self._setup_session(client, planner_user, project)
        resp = client.get("/procurement/summary/export/")
        assert resp.status_code == 200

        import io

        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(resp.content))
        ws = wb.active
        last_data_row = None
        for _row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
            if row and row[0] == "合计":
                last_data_row = row
                break

        assert last_data_row is not None
        xlsx_total = Decimal(str(last_data_row[14]))  # T5e：新增"责任计划员"列后含税金额在第 15 列
        assert xlsx_total == page_total


@pytest.mark.django_db
class TestSummaryPricePrecision:
    def test_unit_price_incl_tax_preserves_4_decimals(self, project, planner_user, material, supplier):
        plan, item = _make_reported_plan_with_item(project, planner_user, material)
        _create_contract(project, planner_user, supplier, item, Decimal("100"), unit_price_incl_tax="3.8565")

        result = build_summary(project)
        assert len(result["table_rows"]) == 1
        row = result["table_rows"][0]
        assert row["unit_price_incl_tax"] == Decimal("3.8565")

    def test_unit_price_incl_tax_in_row_data(self, project, planner_user, material, supplier):
        plan, item = _make_reported_plan_with_item(project, planner_user, material)
        _create_contract(project, planner_user, supplier, item, Decimal("50"), unit_price_incl_tax="10.123456")

        result = build_summary(project)
        row = result["table_rows"][0]
        assert "unit_price_incl_tax" in row
        assert row["unit_price_incl_tax"] == Decimal("10.123456")

    def test_format_price_preserves_precision(self):
        from apps.core.money import format_price

        assert format_price(Decimal("3.8565")) == "3.8565"
        assert format_price(Decimal("10.00")) == "10.00"
        assert format_price(Decimal("5.123456")) == "5.123456"
        assert format_price(Decimal("0.10")) == "0.10"

    def test_summary_export_excel_preserves_price(self, client, planner_user, project, material, supplier):
        plan, item = _make_reported_plan_with_item(project, planner_user, material)
        _create_contract(project, planner_user, supplier, item, Decimal("100"), unit_price_incl_tax="3.8565")

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        resp = client.get("/procurement/summary/export/")
        assert resp.status_code == 200

        import io

        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(resp.content))
        ws = wb.active
        data_row = None
        for row in ws.iter_rows(min_row=2, values_only=True):
            if row and row[0] and row[0] != "合计":
                data_row = row
                break

        assert data_row is not None
        assert abs(float(data_row[10]) - 3.8565) < 0.0001  # T5e：含税单价列后移一位


@pytest.mark.django_db
class TestT5eSummaryPermissions:
    """T5e：采购汇总按可见范围过滤，责任计划员可筛选。"""

    def _login(self, client, user, project):
        client.force_login(user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

    def _make_planner2(self):
        from django.contrib.auth.models import Group, User

        user = User.objects.create_user(username="sum_planner2_t5e", password="x", is_staff=True)
        user.groups.add(Group.objects.get(name="计划员"))
        return user

    def test_rows_scoped_by_responsible(self, client, project, planner_user, material, supplier):
        planner2 = self._make_planner2()
        _plan_a, item_a = _make_reported_plan_with_item(project, planner_user, material)
        c_a = _create_contract(project, planner_user, supplier, item_a, Decimal("10"))
        _plan_b, item_b = _make_reported_plan_with_item(project, planner2, material)
        c_b = _create_contract(project, planner2, supplier, item_b, Decimal("20"))

        result = build_summary(project, user=planner_user)
        nos = {r["contract_no"] for r in result["table_rows"]}
        assert c_a.system_no in nos
        assert c_b.system_no not in nos
        for row in result["table_rows"]:
            assert row["responsible_planner"] == planner_user.username

        self._login(client, planner_user, project)
        content = client.get("/procurement/summary/").content.decode()
        assert c_a.system_no in content
        assert c_b.system_no not in content

    def test_info_admin_sees_all_and_responsible_filter(
        self, client, project, planner_user, material, supplier, info_admin_user
    ):
        planner2 = self._make_planner2()
        _plan_a, item_a = _make_reported_plan_with_item(project, planner_user, material)
        c_a = _create_contract(project, planner_user, supplier, item_a, Decimal("10"))
        _plan_b, item_b = _make_reported_plan_with_item(project, planner2, material)
        c_b = _create_contract(project, planner2, supplier, item_b, Decimal("20"))

        self._login(client, info_admin_user, project)
        content = client.get("/procurement/summary/").content.decode()
        assert c_a.system_no in content
        assert c_b.system_no in content

        content = client.get(f"/procurement/summary/?responsible={planner2.pk}").content.decode()
        assert c_b.system_no in content
        # c_a 只在筛选面板出现，不在数据行：用行链接判断
        assert content.count(c_a.system_no) < content.count(c_b.system_no)

        resp = client.get("/procurement/api/summary-filter-options/?column=responsible")
        values = {v["value"] for v in resp.json()["values"]}
        assert values == {str(planner_user.pk), str(planner2.pk)}

    def test_keeper_rows_limited_to_mapped_category(self, client, project, planner_user, keeper_user, supplier):
        from apps.core.models import (
            CategoryWarehouseMap,
            DictCategory,
            DictWarehouse,
            KeeperWarehouseAssignment,
            MaterialVariety,
        )

        cat = DictCategory.objects.create(category_code="SUM01", category_name="汇总钢材")
        wh = DictWarehouse.objects.create(project=project, warehouse_name="汇总库")
        CategoryWarehouseMap.objects.create(project=project, category=cat, warehouse=wh)
        KeeperWarehouseAssignment.objects.create(keeper=keeper_user, warehouse=wh)

        variety_in = MaterialVariety.objects.create(name="汇总角钢", spec_model="L63", base_unit="kg", category=cat)
        mat_in = variety_in.concrete_materials.create()
        variety_out = MaterialVariety.objects.create(name="汇总水泥", spec_model="P.O42.5", base_unit="吨")
        mat_out = variety_out.concrete_materials.create()

        _p1, item_in = _make_reported_plan_with_item(project, planner_user, mat_in, unit="kg")
        c_in = _create_contract(project, planner_user, supplier, item_in, Decimal("5"))
        _p2, item_out = _make_reported_plan_with_item(project, planner_user, mat_out, unit="吨")
        c_out = _create_contract(project, planner_user, supplier, item_out, Decimal("6"))

        self._login(client, keeper_user, project)
        content = client.get("/procurement/summary/").content.decode()
        assert c_in.system_no in content
        assert c_out.system_no not in content

        resp = client.get("/procurement/summary/export/")
        assert resp.status_code == 200
        import io

        from openpyxl import load_workbook

        ws = load_workbook(io.BytesIO(resp.content)).active
        contract_nos = {row[0] for row in ws.iter_rows(min_row=2, values_only=True) if row and row[0]}
        assert c_in.contract_no or c_in.system_no in contract_nos
        assert c_out.system_no not in contract_nos
