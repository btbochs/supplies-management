"""T5b: 采购计划来源与采购进度测试。"""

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
from apps.procurement.services.contract import (
    batch_get_source_and_progress,
    create_contract,
    update_contract,
    void_contract,
)


@pytest.fixture
def supplier(db):
    return Supplier.objects.create(supplier_name="测试供应商")


@pytest.fixture
def reported_plan(project, planner_user):
    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=planner_user,
        status=ProcurementPlanStatus.REPORTED,
    )
    item = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        line_no=1,
        material=project.material_set.first() if False else _make_material(),
        discipline=TeamDiscipline.CIVIL,
        qty_needed_total=Decimal("100"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("100"),
        unit="米",
    )
    return plan, item


def _make_material():
    from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialVariety, StandardReference

    std = StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def reported_plan_with_item(project, planner_user, material):
    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=planner_user,
        status=ProcurementPlanStatus.REPORTED,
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
    return plan, item


def _create_simple_contract(project, user, supplier, plan_item, qty, **kwargs):
    defaults = {
        "project": project,
        "user": user,
        "contract_type": ContractType.NORMAL,
        "supplier": supplier,
        "procurement_source": ProcurementSource.PROJECT_SELF,
        "contract_subject": "测试合同",
        "pricing_method": PricingMethod.FIXED_UNIT,
        "items_data": [
            {
                "procurement_plan_item": plan_item,
                "contracted_qty": qty,
                "unit_price_incl_tax": "10.00",
                "tax_rate": 13,
            }
        ],
    }
    defaults.update(kwargs)
    return create_contract(**defaults)


@pytest.mark.django_db
class TestSourceAndProgress:
    def test_no_contracts_shows_not_purchased(self, project, planner_user, material, supplier):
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
        result = batch_get_source_and_progress([item.id])
        data = result[item.id]
        assert data["progress"] == "not_purchased"
        assert data["source"] is None
        assert data["source_label"] == "未采购"

    def test_after_create_contract_shows_partial(self, project, planner_user, material, supplier):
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
        _create_simple_contract(project, planner_user, supplier, item, Decimal("50"))
        result = batch_get_source_and_progress([item.id])
        data = result[item.id]
        assert data["progress"] == "partial"
        assert data["purchased"] == Decimal("50")
        assert data["progress_label"] == "部分采购"

    def test_full_purchase_shows_full(self, project, planner_user, material, supplier):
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
        _create_simple_contract(project, planner_user, supplier, item, Decimal("100"))
        result = batch_get_source_and_progress([item.id])
        data = result[item.id]
        assert data["progress"] == "full"
        assert data["has_excess"] is False

    def test_excess_purchase_shows_excess(self, project, planner_user, material, supplier):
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
        _create_simple_contract(project, planner_user, supplier, item, Decimal("130"), confirmed=True)
        result = batch_get_source_and_progress([item.id])
        data = result[item.id]
        assert data["has_excess"] is True
        assert data["purchased"] == Decimal("130")

    def test_after_void_contract_reverts_to_not_purchased(self, project, planner_user, material, supplier):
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
        contract = _create_simple_contract(project, planner_user, supplier, item, Decimal("100"))
        void_contract(contract, "测试作废", planner_user)
        result = batch_get_source_and_progress([item.id])
        data = result[item.id]
        assert data["progress"] == "not_purchased"
        assert data["source"] is None

    def test_modify_contract_updates_progress(self, project, planner_user, material, supplier):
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
        contract = _create_simple_contract(project, planner_user, supplier, item, Decimal("50"))
        result_before = batch_get_source_and_progress([item.id])
        assert result_before[item.id]["progress"] == "partial"

        contract_item = contract.items.first()
        update_contract(
            contract,
            items_data=[
                {
                    "item_id": contract_item.id,
                    "procurement_plan_item": item,
                    "contracted_qty": Decimal("100"),
                    "unit_price_incl_tax": "10.00",
                    "tax_rate": 13,
                }
            ],
        )
        result_after = batch_get_source_and_progress([item.id])
        assert result_after[item.id]["progress"] == "full"

    def test_multiple_contracts_same_source(self, project, planner_user, material, supplier):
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
        _create_simple_contract(project, planner_user, supplier, item, Decimal("50"))
        _create_simple_contract(
            project,
            planner_user,
            supplier,
            item,
            Decimal("50"),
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
        result = batch_get_source_and_progress([item.id])
        data = result[item.id]
        assert data["source"] == ProcurementSource.PROJECT_SELF
        assert data["source_label"] == "项目自采"
        assert data["progress"] == "full"

    def test_date_口径_sign_date_vs_entry_date(self, project, planner_user, material, supplier):
        from apps.procurement.services.summary import build_summary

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
        contract = _create_simple_contract(
            project,
            planner_user,
            supplier,
            item,
            Decimal("100"),
            sign_date=None,
        )
        assert contract.sign_date is None
        result = build_summary(project)
        assert len(result["table_rows"]) > 0
        row = result["table_rows"][0]
        assert row["entry_date"] is not None

    def test_list_view_shows_source_progress_columns(self, client, planner_user, project, material, supplier):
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
        _create_simple_contract(project, planner_user, supplier, item, Decimal("50"))

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        resp = client.get("/procurement/plan/")
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "采购来源" in content or "procurement_source" in content
        assert "采购进度" in content or "purchase_progress" in content

    def test_detail_view_shows_contract_expand(self, client, planner_user, project, material, supplier):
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
        contract = _create_simple_contract(project, planner_user, supplier, item, Decimal("50"))

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        resp = client.get(f"/procurement/plan/{plan.pk}/")
        assert resp.status_code == 200
        content = resp.content.decode()
        assert contract.system_no in content

    def test_keeper_can_view_but_not_edit(self, client, keeper_user, project, material, supplier):
        plan = ProcurementPlan.objects.create(
            project=project, created_by=keeper_user, status=ProcurementPlanStatus.REPORTED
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

        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()

        resp = client.get("/procurement/summary/")
        assert resp.status_code == 200

        resp = client.get("/procurement/contract/new/")
        assert resp.status_code == 403
