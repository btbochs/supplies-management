"""T5b: 采购合同服务层测试。"""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.core.models import (
    DictMaterialTexture,
    MaterialMaster,
    MaterialVariety,
    Project,
    ProjectStatus,
    StandardReference,
    Supplier,
    TeamDiscipline,
)
from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanStatus,
    ProcurementSource,
)
from apps.procurement.services.contract import (
    ContractError,
    create_contract,
    get_item_procurement_source,
    get_pending_purchase_qty,
    get_purchase_progress,
    get_purchased_qty,
    is_contract_referenced_by_receipt,
    update_contract,
    void_contract,
)
from apps.procurement.services.procurement_plan import void_plan


@pytest.fixture
def project(db):
    return Project.objects.create(project_name="测试项目", project_code="P001", status=ProjectStatus.ACTIVE)


@pytest.fixture
def supplier(db):
    return Supplier.objects.create(supplier_name="测试供应商", contact_person="张三", contact_phone="13800138000")


@pytest.fixture
def material(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )

    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def material2(db):

    std = StandardReference.objects.create(
        standard_family_code="GB 1499.2",
        standard_no="GB 1499.2-2024",
        standard_name="钢筋混凝土用钢",
    )
    variety = MaterialVariety.objects.create(name="螺纹钢", spec_model="HRB400 Φ16", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="HRB400")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def user(db):
    from django.contrib.auth.models import User

    return User.objects.create_user(username="test_user_t5b_svc", password="test123", is_staff=True)


@pytest.fixture
def reported_plan_item(project, material, user):
    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=user,
        status=ProcurementPlanStatus.REPORTED,
    )
    return ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        line_no=1,
        material=material,
        discipline=TeamDiscipline.CIVIL,
        qty_needed_total=Decimal("100"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("100"),
        unit="米",
    )


@pytest.fixture
def completed_plan_item(project, material2, user):
    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=user,
        status=ProcurementPlanStatus.COMPLETED,
    )
    return ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        line_no=1,
        material=material2,
        discipline=TeamDiscipline.CIVIL,
        qty_needed_total=Decimal("200"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("200"),
        unit="kg",
    )


@pytest.fixture
def draft_plan_item(project, material, user):
    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=user,
        status=ProcurementPlanStatus.DRAFT,
    )
    return ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        line_no=1,
        material=material,
        discipline=TeamDiscipline.CIVIL,
        qty_needed_total=Decimal("50"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("50"),
        unit="米",
    )


@pytest.fixture
def voided_plan_item(project, material, user):
    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=user,
        status=ProcurementPlanStatus.VOIDED,
    )
    return ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        line_no=1,
        material=material,
        discipline=TeamDiscipline.CIVIL,
        qty_needed_total=Decimal("30"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("30"),
        unit="米",
    )


def _make_item_data(plan_item, qty=50, price="10.000000", tax_rate=13):
    return {
        "procurement_plan_item": plan_item,
        "contracted_qty": Decimal(str(qty)),
        "unit_price_excl_tax": price,
        "tax_rate": tax_rate,
    }


class TestCreateContract:
    def test_basic_create(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item)],
        )
        assert contract.system_no.startswith("HT")
        assert contract.items.count() == 1
        item = contract.items.first()
        assert item.contracted_qty == Decimal("50")
        assert item.material == reported_plan_item.material
        assert item.discipline == reported_plan_item.discipline
        assert item.unit == reported_plan_item.unit

    def test_no_items_rejected(self, project, supplier, user):
        with pytest.raises(ContractError, match="至少需要一条明细"):
            create_contract(
                project=project,
                user=user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同",
                pricing_method=PricingMethod.FIXED_UNIT,
                items_data=[],
            )

    def test_draft_plan_item_rejected(self, project, supplier, user, draft_plan_item):
        with pytest.raises(ContractError, match="只有已上报或已完成"):
            create_contract(
                project=project,
                user=user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同",
                pricing_method=PricingMethod.FIXED_UNIT,
                items_data=[_make_item_data(draft_plan_item)],
            )

    def test_voided_plan_item_rejected(self, project, supplier, user, voided_plan_item):
        with pytest.raises(ContractError):
            create_contract(
                project=project,
                user=user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同",
                pricing_method=PricingMethod.FIXED_UNIT,
                items_data=[_make_item_data(voided_plan_item)],
            )

    def test_fixed_total_requires_amount(self, project, supplier, user, reported_plan_item):
        with pytest.raises(ContractError, match="合同金额必填"):
            create_contract(
                project=project,
                user=user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同",
                pricing_method=PricingMethod.FIXED_TOTAL,
                items_data=[_make_item_data(reported_plan_item)],
                contract_amount=None,
            )

    def test_contract_no_unique(self, project, supplier, user, reported_plan_item):
        create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同1",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=30)],
            contract_no="HT-001",
        )
        with pytest.raises(ContractError, match="合同号"):
            create_contract(
                project=project,
                user=user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同2",
                pricing_method=PricingMethod.FIXED_UNIT,
                items_data=[_make_item_data(reported_plan_item, qty=30)],
                contract_no="HT-001",
            )

    def test_contract_no_case_insensitive(self, project, supplier, user, reported_plan_item):
        create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同1",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=30)],
            contract_no="HT-001",
        )
        with pytest.raises(ContractError, match="合同号"):
            create_contract(
                project=project,
                user=user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同2",
                pricing_method=PricingMethod.FIXED_UNIT,
                items_data=[_make_item_data(reported_plan_item, qty=30)],
                contract_no="  ht-001  ",
            )


class TestSourceConsistency:
    def test_same_source_allowed(self, project, supplier, user, reported_plan_item):
        create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同1",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=30)],
        )
        contract2 = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同2",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=30)],
        )
        assert contract2.items.count() == 1

    def test_different_source_rejected(self, project, supplier, user, reported_plan_item):
        create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同1",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=30)],
        )
        with pytest.raises(ContractError, match="来源不同"):
            create_contract(
                project=project,
                user=user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.COMPANY_CENTRALIZED,
                contract_subject="测试合同2",
                pricing_method=PricingMethod.FIXED_UNIT,
                items_data=[_make_item_data(reported_plan_item, qty=30)],
            )


class TestPendingQuantity:
    def test_no_contract(self, reported_plan_item):
        assert get_pending_purchase_qty(reported_plan_item) == Decimal("100")

    def test_partial_purchase(self, project, supplier, user, reported_plan_item):
        create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=40)],
        )
        assert get_purchased_qty(reported_plan_item) == Decimal("40")
        assert get_pending_purchase_qty(reported_plan_item) == Decimal("60")

    def test_full_purchase(self, project, supplier, user, reported_plan_item):
        create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=100)],
        )
        assert get_pending_purchase_qty(reported_plan_item) == Decimal("0")


class TestExcess20Pct:
    def test_exactly_20pct_allowed(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=120)],
        )
        assert contract.items.first().contracted_qty == Decimal("120")

    def test_over_20pct_rejected_without_confirm(self, project, supplier, user, reported_plan_item):
        with pytest.raises(ContractError, match="超出计划 20%"):
            create_contract(
                project=project,
                user=user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同",
                pricing_method=PricingMethod.FIXED_UNIT,
                items_data=[_make_item_data(reported_plan_item, qty=121)],
                confirmed=False,
            )

    def test_over_20pct_allowed_with_confirm(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=150)],
            confirmed=True,
        )
        assert contract.items.first().contracted_qty == Decimal("150")

    def test_total_adjustable_skips_check(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.FRAMEWORK,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="框架合同",
            pricing_method=PricingMethod.TOTAL_ADJUSTABLE,
            items_data=[_make_item_data(reported_plan_item, qty=500)],
        )
        assert contract.items.first().contracted_qty == Decimal("500")


class TestVoidContract:
    def test_void_releases_plan_item(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=60)],
        )
        assert get_pending_purchase_qty(reported_plan_item) == Decimal("40")

        void_contract(contract, "测试作废", user)
        assert get_pending_purchase_qty(reported_plan_item) == Decimal("100")

    def test_void_requires_reason(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item)],
        )
        with pytest.raises(ContractError, match="作废原因"):
            void_contract(contract, "", user)

    def test_double_void_rejected(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item)],
        )
        void_contract(contract, "第一次作废", user)
        with pytest.raises(ContractError, match="已作废"):
            void_contract(contract, "第二次作废", user)

    def test_void_recalculates_pending(self, project, supplier, user, reported_plan_item):
        c1 = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="合同1",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=40)],
        )
        create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="合同2",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=30)],
        )
        assert get_pending_purchase_qty(reported_plan_item) == Decimal("30")

        void_contract(c1, "作废合同1", user)
        assert get_pending_purchase_qty(reported_plan_item) == Decimal("70")


class TestSourceDerivation:
    def test_no_contract(self, reported_plan_item):
        assert get_item_procurement_source(reported_plan_item) is None

    def test_single_source(self, project, supplier, user, reported_plan_item):
        create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item)],
        )
        assert get_item_procurement_source(reported_plan_item) == ProcurementSource.PROJECT_SELF

    def test_voided_not_counted(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item)],
        )
        void_contract(contract, "作废", user)
        assert get_item_procurement_source(reported_plan_item) is None


class TestPurchaseProgress:
    def test_not_purchased(self, reported_plan_item):
        progress = get_purchase_progress(reported_plan_item)
        assert progress["status"] == "not_purchased"

    def test_partial(self, project, supplier, user, reported_plan_item):
        create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=50)],
        )
        progress = get_purchase_progress(reported_plan_item)
        assert progress["status"] == "partial"

    def test_full(self, project, supplier, user, reported_plan_item):
        create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=100)],
        )
        progress = get_purchase_progress(reported_plan_item)
        assert progress["status"] == "full"

    def test_excess(self, project, supplier, user, reported_plan_item):
        create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=130)],
            confirmed=True,
        )
        progress = get_purchase_progress(reported_plan_item)
        assert progress["status"] == "excess"
        assert progress["excess_pct"] == Decimal("30.00")


class TestReceiptReference:
    def test_always_false(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item)],
        )
        assert is_contract_referenced_by_receipt(contract) is False


class TestPlanVoidWithContract:
    def test_plan_with_active_contract_cannot_void(self, project, supplier, user, reported_plan_item):
        create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item)],
        )
        from apps.procurement.services.procurement_plan import ProcurementPlanError

        with pytest.raises(ProcurementPlanError, match="被有效合同引用"):
            void_plan(reported_plan_item.procurement_plan, "测试作废", user)

    def test_plan_can_void_after_contract_void(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item)],
        )
        void_contract(contract, "作废合同", user)
        result = void_plan(reported_plan_item.procurement_plan, "测试作废", user)
        assert result.status == ProcurementPlanStatus.VOIDED


class TestUpdateContract:
    def test_update_basic_fields(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="原合同标的",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item)],
            contract_no="HT-001",
        )
        updated = update_contract(
            contract,
            items_data=[_make_item_data(reported_plan_item, qty=80)],
            contract_subject="新合同标的",
            contract_no="HT-002",
        )
        assert updated.contract_subject == "新合同标的"
        assert updated.contract_no == "HT-002"
        assert updated.items.first().contracted_qty == Decimal("80")

    def test_update_excludes_self_from_duplicate_check(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item)],
            contract_no="HT-001",
        )
        updated = update_contract(
            contract,
            items_data=[_make_item_data(reported_plan_item, qty=80)],
            contract_no="HT-001",
        )
        assert updated.contract_no == "HT-001"

    def test_update_excludes_self_from_qty(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item, qty=50)],
        )
        updated = update_contract(
            contract,
            items_data=[_make_item_data(reported_plan_item, qty=120)],
        )
        assert updated.items.first().contracted_qty == Decimal("120")

    def test_update_voided_rejected(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(reported_plan_item)],
        )
        void_contract(contract, "作废", user)
        with pytest.raises(ContractError, match="已作废"):
            update_contract(
                contract,
                items_data=[_make_item_data(reported_plan_item, qty=80)],
            )

    def test_update_fixed_total_requires_amount(self, project, supplier, user, reported_plan_item):
        contract = create_contract(
            project=project,
            user=user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_TOTAL,
            items_data=[_make_item_data(reported_plan_item)],
            contract_amount=Decimal("1000.00"),
        )
        with pytest.raises(ContractError, match="合同金额必填"):
            update_contract(
                contract,
                items_data=[_make_item_data(reported_plan_item, qty=80)],
                contract_amount=None,
                pricing_method=PricingMethod.FIXED_TOTAL,
            )


class TestCrossProjectRejection:
    def test_other_project_plan_item_rejected(self, project, supplier, user, material):
        from apps.core.models import Project, ProjectStatus

        other_project = Project.objects.create(
            project_name="其他项目", project_code="P002", status=ProjectStatus.ACTIVE
        )
        other_plan = ProcurementPlan.objects.create(
            project=other_project,
            created_by=user,
            status=ProcurementPlanStatus.REPORTED,
        )
        other_item = ProcurementPlanItem.objects.create(
            procurement_plan=other_plan,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            qty_needed_total=Decimal("100"),
            qty_from_stock=Decimal("0"),
            qty_to_purchase=Decimal("100"),
            unit="米",
        )
        with pytest.raises(ContractError, match="不属于当前项目"):
            create_contract(
                project=project,
                user=user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同",
                pricing_method=PricingMethod.FIXED_UNIT,
                items_data=[_make_item_data(other_item)],
            )


class TestZeroQuantityRejection:
    def test_zero_qty_rejected(self, project, supplier, user, reported_plan_item):
        with pytest.raises(ContractError, match="大于 0"):
            create_contract(
                project=project,
                user=user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同",
                pricing_method=PricingMethod.FIXED_UNIT,
                items_data=[_make_item_data(reported_plan_item, qty=0)],
            )

    def test_negative_qty_rejected(self, project, supplier, user, reported_plan_item):
        with pytest.raises(ContractError, match="大于 0"):
            create_contract(
                project=project,
                user=user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同",
                pricing_method=PricingMethod.FIXED_UNIT,
                items_data=[_make_item_data(reported_plan_item, qty=-5)],
            )


class TestDuplicateItemInContract:
    def test_same_plan_item_twice_rejected(self, project, supplier, user, reported_plan_item):
        from django.db import IntegrityError

        with pytest.raises(IntegrityError):
            create_contract(
                project=project,
                user=user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同",
                pricing_method=PricingMethod.FIXED_UNIT,
                items_data=[
                    _make_item_data(reported_plan_item, qty=30),
                    _make_item_data(reported_plan_item, qty=40),
                ],
            )
