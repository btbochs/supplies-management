"""T5b: 采购合同并发测试。"""

from __future__ import annotations

import threading
from decimal import Decimal

import pytest
from django.db import connection

from apps.core.models import (
    MaterialMaster,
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
from apps.procurement.services.contract import ContractError, create_contract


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
    return MaterialMaster.objects.create(
        name="无缝钢管",
        spec_model="Φ159×6",
        material_texture="20",
        standard_reference=std,
        base_unit="米",
    )


@pytest.fixture
def user(db):
    from django.contrib.auth.models import User

    return User.objects.create_user(username="test_user_t5b_conc", password="test123", is_staff=True)


@pytest.fixture
def plan_item_100(project, material, user):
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


@pytest.mark.django_db(transaction=True)
class TestConcurrency:
    @pytest.fixture(autouse=True)
    def _ensure_tax_rates(self, db):
        from apps.core.models import DictTaxRate

        for rate in [Decimal("13"), Decimal("10"), Decimal("9"), Decimal("3")]:
            DictTaxRate.objects.get_or_create(
                rate=rate,
                defaults={"is_active": True, "is_default": rate == Decimal("13")},
            )
        DictTaxRate.objects.filter(rate__in=[Decimal("13"), Decimal("10"), Decimal("9"), Decimal("3")]).update(
            is_active=True
        )

    def test_concurrent_purchase_same_item(self, project, supplier, user, plan_item_100):
        errors = []
        results = []

        def create_contract_in_thread(qty, contract_no):
            try:
                contract = create_contract(
                    project=project,
                    user=user,
                    contract_type=ContractType.NORMAL,
                    supplier=supplier,
                    procurement_source=ProcurementSource.PROJECT_SELF,
                    contract_subject=f"并发测试合同 {contract_no}",
                    pricing_method=PricingMethod.FIXED_UNIT,
                    items_data=[
                        {
                            "procurement_plan_item": ProcurementPlanItem.objects.get(pk=plan_item_100.pk),
                            "contracted_qty": Decimal(str(qty)),
                            "unit_price_excl_tax": "10.000000",
                            "tax_rate": 13,
                        }
                    ],
                    contract_no=contract_no,
                    confirmed=True,
                )
                results.append(contract)
            except (ContractError, Exception) as e:
                errors.append(str(e))
            finally:
                connection.close()

        t1 = threading.Thread(target=create_contract_in_thread, args=(80, "HT-CONC-001"))
        t2 = threading.Thread(target=create_contract_in_thread, args=(80, "HT-CONC-002"))

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert len(results) + len(errors) == 2
        assert len(results) >= 1

    def test_concurrent_same_contract_no(self, project, supplier, user, plan_item_100):
        errors = []
        results = []

        def create_contract_in_thread():
            try:
                contract = create_contract(
                    project=project,
                    user=user,
                    contract_type=ContractType.NORMAL,
                    supplier=supplier,
                    procurement_source=ProcurementSource.PROJECT_SELF,
                    contract_subject="并发合同号测试",
                    pricing_method=PricingMethod.FIXED_UNIT,
                    items_data=[
                        {
                            "procurement_plan_item": ProcurementPlanItem.objects.get(pk=plan_item_100.pk),
                            "contracted_qty": Decimal("30"),
                            "unit_price_excl_tax": "10.000000",
                            "tax_rate": 13,
                        }
                    ],
                    contract_no="HT-DUPLICATE",
                )
                results.append(contract)
            except Exception as e:
                errors.append(str(e))
            finally:
                connection.close()

        t1 = threading.Thread(target=create_contract_in_thread)
        t2 = threading.Thread(target=create_contract_in_thread)

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert len(results) == 1
        assert len(errors) == 1
