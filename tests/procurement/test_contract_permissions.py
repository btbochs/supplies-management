"""T5b: 采购合同权限测试。"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User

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
    ProcurementContract,
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanStatus,
    ProcurementSource,
)
from apps.procurement.services.contract import (
    create_contract,
    void_contract,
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
def plan_item(project, material, planner_user):
    # T5e：采购计划归属计划员，合同只能引用同一责任计划员的采购计划
    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=planner_user,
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
def planner_user(db):
    user = User.objects.create_user(username="test_planner_t5b_perm", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def info_admin_user(db):
    user = User.objects.create_user(username="test_info_t5b_perm", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="信息管理员"))
    return user


@pytest.fixture
def keeper_user(db):
    user = User.objects.create_user(username="test_keeper_t5b_perm", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="仓库管理员"))
    return user


def _make_item_data(plan_item, qty=50):
    return {
        "procurement_plan_item": plan_item,
        "contracted_qty": Decimal(str(qty)),
        "unit_price_excl_tax": "10.000000",
        "tax_rate": 13,
    }


class TestPermissions:
    def test_planner_can_create(self, project, supplier, planner_user, plan_item):
        contract = create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(plan_item)],
        )
        assert contract.created_by == planner_user

    def test_info_admin_can_create(self, project, supplier, info_admin_user, planner_user, plan_item):
        """T5e：信息管理员代录合同，必须指定责任计划员。"""
        contract = create_contract(
            project=project,
            user=info_admin_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(plan_item)],
            responsible_planner=planner_user,
        )
        assert contract.created_by == info_admin_user
        assert contract.responsible_planner == planner_user

    def test_planner_can_void(self, project, supplier, planner_user, plan_item):
        contract = create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(plan_item)],
        )
        result = void_contract(contract, "计划员作废", planner_user)
        assert result.is_voided

    def test_info_admin_can_void(self, project, supplier, info_admin_user, planner_user, plan_item):
        contract = create_contract(
            project=project,
            user=info_admin_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(plan_item)],
            responsible_planner=planner_user,
        )
        result = void_contract(contract, "信息管理员作废", info_admin_user)
        assert result.is_voided

    def test_keeper_readonly(self, keeper_user, project, supplier, plan_item):
        from django.contrib.auth.models import Permission
        from django.contrib.contenttypes.models import ContentType

        ct = ContentType.objects.get_for_model(ProcurementContract)
        add_perm = Permission.objects.get(content_type=ct, codename=f"add_{ct.model}")
        change_perm = Permission.objects.get(content_type=ct, codename=f"change_{ct.model}")
        assert not keeper_user.has_perm(f"procurement.{add_perm.codename}")
        assert not keeper_user.has_perm(f"procurement.{change_perm.codename}")

    def test_keeper_cannot_void(self, project, supplier, planner_user, keeper_user, plan_item):
        from django.contrib.auth.models import Permission
        from django.contrib.contenttypes.models import ContentType

        ct = ContentType.objects.get_for_model(ProcurementContract)
        delete_perm = Permission.objects.get(content_type=ct, codename=f"delete_{ct.model}")
        assert not keeper_user.has_perm(f"procurement.{delete_perm.codename}")


class TestContractNoPhysicalDelete:
    def test_contract_no_delete_in_admin(self, keeper_user):
        from django.contrib.auth.models import Permission
        from django.contrib.contenttypes.models import ContentType

        ct = ContentType.objects.get_for_model(ProcurementContract)
        delete_perm = Permission.objects.get(content_type=ct, codename=f"delete_{ct.model}")
        assert not keeper_user.has_perm(f"procurement.{delete_perm.codename}")

    def test_contract_only_void_not_delete(self, project, supplier, planner_user, plan_item):
        contract = create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[_make_item_data(plan_item)],
        )
        result = void_contract(contract, "测试作废", planner_user)
        assert result.is_voided
        assert ProcurementContract.objects.filter(pk=contract.pk).exists()
