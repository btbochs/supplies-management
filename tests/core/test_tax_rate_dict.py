"""税率字典（DictTaxRate）测试。"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User


@pytest.mark.django_db
class TestDictTaxRateModel:
    def test_model_exists(self):
        from apps.core.models import DictTaxRate

        assert DictTaxRate is not None

    def test_create_tax_rate(self):
        from apps.core.models import DictTaxRate

        obj = DictTaxRate.objects.create(rate=Decimal("6"), is_active=True, is_default=False)
        assert obj.rate == Decimal("6")
        assert obj.is_active is True
        assert obj.is_default is False

    def test_initial_data_exists(self):
        from apps.core.models import DictTaxRate

        rates = set(DictTaxRate.objects.values_list("rate", flat=True))
        assert rates >= {Decimal("13"), Decimal("10"), Decimal("9"), Decimal("3")}

    def test_default_is_13(self):
        from apps.core.models import DictTaxRate

        default = DictTaxRate.objects.filter(is_default=True)
        assert default.count() == 1
        assert default.first().rate == Decimal("13")

    def test_rate_unique(self):
        from django.db import IntegrityError

        from apps.core.models import DictTaxRate

        DictTaxRate.objects.create(rate=Decimal("6"), is_active=True, is_default=False)
        with pytest.raises(IntegrityError):
            DictTaxRate.objects.create(rate=Decimal("6"), is_active=True, is_default=False)


@pytest.mark.django_db
class TestTaxRateServiceFunctions:
    def test_get_active_tax_rates(self):
        from apps.core.models import DictTaxRate
        from apps.core.services.tax_rate import get_active_tax_rates

        DictTaxRate.objects.filter(rate=Decimal("3")).update(is_active=False)
        active = get_active_tax_rates()
        active_values = [r.rate for r in active]
        assert Decimal("3") not in active_values
        assert Decimal("13") in active_values

    def test_get_default_tax_rate(self):
        from apps.core.services.tax_rate import get_default_tax_rate

        default = get_default_tax_rate()
        assert default == Decimal("13")

    def test_get_default_tax_rate_fallback(self):
        from apps.core.models import DictTaxRate
        from apps.core.services.tax_rate import get_default_tax_rate

        DictTaxRate.objects.all().update(is_default=False)
        default = get_default_tax_rate()
        assert default is not None
        assert default == Decimal("13")


@pytest.fixture
def project(db):
    from apps.core.models import Project, ProjectStatus

    return Project.objects.create(project_name="测试项目", project_code="P001", status=ProjectStatus.ACTIVE)


@pytest.fixture
def supplier(db):
    from apps.core.models import Supplier

    return Supplier.objects.create(supplier_name="测试供应商", contact_person="张三", contact_phone="13800138000")


@pytest.fixture
def material(db):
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
def planner_user(db):
    user = User.objects.create_user(username="test_planner_tax", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def reported_plan_item(project, material, planner_user):
    from apps.core.models import TeamDiscipline
    from apps.procurement.models import ProcurementPlan, ProcurementPlanItem, ProcurementPlanStatus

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


@pytest.mark.django_db
class TestTaxRateInContract:
    def test_deactivated_rate_not_in_active_list(self):
        from apps.core.models import DictTaxRate
        from apps.core.services.tax_rate import get_active_tax_rates

        DictTaxRate.objects.filter(rate=Decimal("9")).update(is_active=False)
        active = get_active_tax_rates()
        active_values = [r.rate for r in active]
        assert Decimal("9") not in active_values

    def test_old_contract_still_shows_deactivated_rate(self, project, supplier, planner_user, reported_plan_item):
        from apps.core.models import DictTaxRate
        from apps.procurement.models import ContractType, PricingMethod, ProcurementSource
        from apps.procurement.services.contract import create_contract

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
                    "procurement_plan_item": reported_plan_item,
                    "contracted_qty": Decimal("50"),
                    "unit_price_incl_tax": "10.00",
                    "tax_rate": 9,
                }
            ],
        )
        item = contract.items.first()
        assert item.tax_rate == Decimal("9")

        DictTaxRate.objects.filter(rate=Decimal("9")).update(is_active=False)

        item.refresh_from_db()
        assert item.tax_rate == Decimal("9")

    def test_edit_old_contract_with_deactivated_rate(self, project, supplier, planner_user, reported_plan_item):
        from apps.core.models import DictTaxRate
        from apps.procurement.models import ContractType, PricingMethod, ProcurementSource
        from apps.procurement.services.contract import create_contract, update_contract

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
                    "procurement_plan_item": reported_plan_item,
                    "contracted_qty": Decimal("50"),
                    "unit_price_incl_tax": "10.00",
                    "tax_rate": 9,
                }
            ],
        )

        DictTaxRate.objects.filter(rate=Decimal("9")).update(is_active=False)

        updated = update_contract(
            contract=contract,
            items_data=[
                {
                    "procurement_plan_item": reported_plan_item,
                    "contracted_qty": Decimal("60"),
                    "unit_price_incl_tax": "10.00",
                    "tax_rate": 9,
                }
            ],
        )
        item = updated.items.first()
        assert item.tax_rate == Decimal("9")
        assert item.contracted_qty == Decimal("60")

    def test_dict_change_does_not_affect_existing_amounts(self, project, supplier, planner_user, reported_plan_item):
        from apps.core.models import DictTaxRate
        from apps.procurement.models import ContractType, PricingMethod, ProcurementSource
        from apps.procurement.services.contract import create_contract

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
                    "procurement_plan_item": reported_plan_item,
                    "contracted_qty": Decimal("50"),
                    "unit_price_incl_tax": "100.00",
                    "tax_rate": 13,
                }
            ],
        )
        item = contract.items.first()
        saved_tax_rate = item.tax_rate
        saved_price_excl = item.unit_price_excl_tax
        saved_price_incl = item.unit_price_incl_tax

        DictTaxRate.objects.filter(rate=Decimal("13")).update(is_active=False)

        item.refresh_from_db()
        assert item.tax_rate == saved_tax_rate
        assert item.unit_price_excl_tax == saved_price_excl
        assert item.unit_price_incl_tax == saved_price_incl

    def test_invalid_tax_rate_rejected(self, project, supplier, planner_user, reported_plan_item):
        from apps.procurement.models import ContractType, PricingMethod, ProcurementSource
        from apps.procurement.services.contract import ContractError, create_contract

        with pytest.raises(ContractError, match="税率"):
            create_contract(
                project=project,
                user=planner_user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同",
                pricing_method=PricingMethod.FIXED_UNIT,
                items_data=[
                    {
                        "procurement_plan_item": reported_plan_item,
                        "contracted_qty": Decimal("50"),
                        "unit_price_incl_tax": "10.00",
                        "tax_rate": 99,
                    }
                ],
            )

    def test_deactivated_rate_rejected_for_new_contract(self, project, supplier, planner_user, reported_plan_item):
        from apps.core.models import DictTaxRate
        from apps.procurement.models import ContractType, PricingMethod, ProcurementSource
        from apps.procurement.services.contract import ContractError, create_contract

        DictTaxRate.objects.filter(rate=Decimal("10")).update(is_active=False)

        with pytest.raises(ContractError, match="税率"):
            create_contract(
                project=project,
                user=planner_user,
                contract_type=ContractType.NORMAL,
                supplier=supplier,
                procurement_source=ProcurementSource.PROJECT_SELF,
                contract_subject="测试合同",
                pricing_method=PricingMethod.FIXED_UNIT,
                items_data=[
                    {
                        "procurement_plan_item": reported_plan_item,
                        "contracted_qty": Decimal("50"),
                        "unit_price_incl_tax": "10.00",
                        "tax_rate": 10,
                    }
                ],
            )


@pytest.mark.django_db
class TestTaxRateAdmin:
    def test_superuser_can_access(self, client):
        user = User.objects.create_superuser(username="admin_tax", password="test123")
        client.force_login(user)
        resp = client.get("/admin/core/dicttaxrate/")
        assert resp.status_code == 200

    def test_superuser_admin_index_shows_tax_rate(self, client):
        user = User.objects.create_superuser(username="admin_tax_idx", password="test123")
        client.force_login(user)
        resp = client.get("/admin/")
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "税率" in content
        assert "/admin/core/dicttaxrate/" in content

    def test_non_superuser_cannot_access(self, client, planner_user):
        client.force_login(planner_user)
        resp = client.get("/admin/core/dicttaxrate/")
        assert resp.status_code == 403

    def test_cannot_delete_used_rate(self, client, project, supplier, planner_user, reported_plan_item):
        from apps.core.models import DictTaxRate
        from apps.procurement.models import ContractType, PricingMethod, ProcurementSource
        from apps.procurement.services.contract import create_contract

        create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[
                {
                    "procurement_plan_item": reported_plan_item,
                    "contracted_qty": Decimal("50"),
                    "unit_price_incl_tax": "10.00",
                    "tax_rate": 13,
                }
            ],
        )

        user = User.objects.create_superuser(username="admin_tax2", password="test123")
        client.force_login(user)
        tax_rate_obj = DictTaxRate.objects.get(rate=Decimal("13"))
        resp = client.post(
            f"/admin/core/dicttaxrate/{tax_rate_obj.pk}/delete/",
            {"reason": "测试删除"},
            follow=True,
        )
        assert resp.status_code == 200
        assert DictTaxRate.objects.filter(rate=Decimal("13")).exists()

    def test_can_deactivate_used_rate(self, client, project, supplier, planner_user, reported_plan_item):
        from apps.core.models import DictTaxRate
        from apps.procurement.models import ContractType, PricingMethod, ProcurementSource
        from apps.procurement.services.contract import create_contract

        create_contract(
            project=project,
            user=planner_user,
            contract_type=ContractType.NORMAL,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="测试合同",
            pricing_method=PricingMethod.FIXED_UNIT,
            items_data=[
                {
                    "procurement_plan_item": reported_plan_item,
                    "contracted_qty": Decimal("50"),
                    "unit_price_incl_tax": "10.00",
                    "tax_rate": 13,
                }
            ],
        )

        user = User.objects.create_superuser(username="admin_tax3", password="test123")
        client.force_login(user)
        tax_rate_obj = DictTaxRate.objects.get(rate=Decimal("13"))
        tax_rate_obj.is_active = False
        tax_rate_obj.save()
        tax_rate_obj.refresh_from_db()
        assert tax_rate_obj.is_active is False


@pytest.mark.django_db
class TestTaxRateViewContext:
    def test_contract_new_has_tax_rates_from_dict(self, client, project, planner_user):
        from decimal import Decimal

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()

        resp = client.get("/procurement/contract/new/")
        assert resp.status_code == 200
        tax_rate_choices = resp.context.get("tax_rate_choices")
        assert tax_rate_choices is not None
        values = [Decimal(c[0]) for c in tax_rate_choices]
        assert Decimal("13") in values
        assert Decimal("10") in values
        assert Decimal("9") in values
        assert Decimal("3") in values

    def test_deactivated_not_in_new_page(self, client, project, planner_user):
        from decimal import Decimal

        from apps.core.models import DictTaxRate

        DictTaxRate.objects.filter(rate=Decimal("3")).update(is_active=False)

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()

        resp = client.get("/procurement/contract/new/")
        assert resp.status_code == 200
        tax_rate_choices = resp.context["tax_rate_choices"]
        values = [Decimal(c[0]) for c in tax_rate_choices]
        assert Decimal("3") not in values
