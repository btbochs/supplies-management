"""T5b: 采购合同模型测试。"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.db import IntegrityError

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
    ContractStatus,
    ProcurementContract,
    ProcurementContractItem,
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanStatus,
    ProcurementSource,
)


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
def user(db):
    from django.contrib.auth.models import User

    return User.objects.create_user(username="test_user_t5b", password="test123", is_staff=True)


@pytest.fixture
def plan_item(project, material, user):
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


class TestSystemNo:
    def test_system_no_auto_generated(self, project, supplier, user):
        contract = ProcurementContract.objects.create(
            project=project,
            supplier=supplier,
            created_by=user,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
        )
        assert contract.system_no.startswith("HT")
        assert len(contract.system_no) == 8

    def test_system_no_unique(self, project, supplier, user):
        c1 = ProcurementContract.objects.create(
            project=project,
            supplier=supplier,
            created_by=user,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同1",
        )
        c2 = ProcurementContract.objects.create(
            project=project,
            supplier=supplier,
            created_by=user,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同2",
        )
        assert c1.system_no != c2.system_no

    def test_system_no_not_editable(self, project, supplier, user):
        contract = ProcurementContract.objects.create(
            project=project,
            supplier=supplier,
            created_by=user,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
        )
        old_no = contract.system_no
        contract.system_no = "HT999999"
        contract.save()
        contract.refresh_from_db()
        assert contract.system_no == old_no


class TestContractNoConstraint:
    def test_unique_contract_no_per_project(self, project, supplier, user):
        ProcurementContract.objects.create(
            project=project,
            supplier=supplier,
            created_by=user,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            contract_no="HT-001",
            status=ContractStatus.ACTIVE,
        )
        with pytest.raises(IntegrityError):
            ProcurementContract.objects.create(
                project=project,
                supplier=supplier,
                created_by=user,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同2",
                contract_no="HT-001",
                status=ContractStatus.ACTIVE,
            )

    def test_voided_can_reuse_contract_no(self, project, supplier, user):
        ProcurementContract.objects.create(
            project=project,
            supplier=supplier,
            created_by=user,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            contract_no="HT-002",
            status=ContractStatus.VOIDED,
        )
        c2 = ProcurementContract.objects.create(
            project=project,
            supplier=supplier,
            created_by=user,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同2",
            contract_no="HT-002",
            status=ContractStatus.ACTIVE,
        )
        assert c2.contract_no == "HT-002"

    def test_empty_contract_no_allowed(self, project, supplier, user):
        ProcurementContract.objects.create(
            project=project,
            supplier=supplier,
            created_by=user,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            contract_no=None,
        )
        c2 = ProcurementContract.objects.create(
            project=project,
            supplier=supplier,
            created_by=user,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同2",
            contract_no=None,
        )
        assert c2.contract_no is None


class TestContractItemConstraint:
    def test_unique_plan_item_per_contract(self, project, supplier, user, plan_item, material):
        contract = ProcurementContract.objects.create(
            project=project,
            supplier=supplier,
            created_by=user,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
        )
        ProcurementContractItem.objects.create(
            contract=contract,
            procurement_plan_item=plan_item,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            contracted_qty=Decimal("50"),
            unit="米",
        )
        with pytest.raises(IntegrityError):
            ProcurementContractItem.objects.create(
                contract=contract,
                procurement_plan_item=plan_item,
                line_no=2,
                material=material,
                discipline=TeamDiscipline.CIVIL,
                contracted_qty=Decimal("30"),
                unit="米",
            )

    def test_item_protect_on_delete(self, project, supplier, user, plan_item, material):
        contract = ProcurementContract.objects.create(
            project=project,
            supplier=supplier,
            created_by=user,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
        )
        ProcurementContractItem.objects.create(
            contract=contract,
            procurement_plan_item=plan_item,
            line_no=1,
            material=material,
            discipline=TeamDiscipline.CIVIL,
            contracted_qty=Decimal("50"),
            unit="米",
        )
        from django.db.models import ProtectedError

        with pytest.raises(ProtectedError):
            contract.delete()
