"""T5b: 采购合同视图测试。"""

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
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanStatus,
    ProcurementSource,
)
from apps.procurement.services.contract import create_contract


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
def planner_user(db):
    user = User.objects.create_user(username="test_planner_t5b_view", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def keeper_user(db):
    user = User.objects.create_user(username="test_keeper_t5b_view", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="仓库管理员"))
    return user


@pytest.fixture
def reported_plan_item(project, material, planner_user):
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
def contract(project, supplier, planner_user, reported_plan_item):
    return create_contract(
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


@pytest.mark.django_db
class TestContractListView:
    def test_planner_can_access(self, client, planner_user, project, contract):
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        resp = client.get("/procurement/contract/")
        assert resp.status_code == 200
        assert contract.system_no in resp.content.decode()

    def test_keeper_can_view_list(self, client, keeper_user, project, contract):
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        resp = client.get("/procurement/contract/")
        assert resp.status_code == 200

    def test_new_button_visible_for_planner(self, client, planner_user, project):
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        resp = client.get("/procurement/contract/")
        assert "新建合同" in resp.content.decode()

    def test_new_button_hidden_for_keeper(self, client, keeper_user, project):
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        resp = client.get("/procurement/contract/")
        assert "新建合同" not in resp.content.decode()


@pytest.mark.django_db
class TestContractNewView:
    def test_planner_can_access(self, client, planner_user, project):
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        resp = client.get("/procurement/contract/new/")
        assert resp.status_code == 200

    def test_keeper_403(self, client, keeper_user, project):
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        resp = client.get("/procurement/contract/new/")
        assert resp.status_code == 403


@pytest.mark.django_db
class TestContractDetailView:
    def test_planner_can_view(self, client, planner_user, project, contract):
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        resp = client.get(f"/procurement/contract/{contract.pk}/")
        assert resp.status_code == 200
        assert contract.system_no in resp.content.decode()

    def test_keeper_can_view(self, client, keeper_user, planner_user, project, contract):
        from apps.core.models import PlannerKeeperLink

        PlannerKeeperLink.objects.create(planner=planner_user, keeper=keeper_user)
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        resp = client.get(f"/procurement/contract/{contract.pk}/")
        assert resp.status_code == 200

    def test_detail_shows_items(self, client, planner_user, project, contract):
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.pk
        session.save()
        resp = client.get(f"/procurement/contract/{contract.pk}/")
        content = resp.content.decode()
        assert "无缝钢管" in content
        assert "合计" in content
