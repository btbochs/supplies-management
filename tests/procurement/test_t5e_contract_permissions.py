"""T5e 步骤5：采购合同权限与同一责任计划员链路测试。"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
from django.urls import reverse
from django.utils import timezone

from apps.core.models import (
    CategoryWarehouseMap,
    DelegationGrant,
    DelegationRole,
    DictCategory,
    DictWarehouse,
    DocumentOperationRecord,
    KeeperWarehouseAssignment,
    MaterialVariety,
    Project,
    ProjectStatus,
    Supplier,
    SupplierStatus,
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
from apps.procurement.services.contract import ContractError, create_contract, void_contract

pytestmark = pytest.mark.django_db


def _make_user(username, group_name):
    user = User.objects.create_user(username=username, password="x", is_staff=True)
    user.groups.add(Group.objects.get(name=group_name))
    return user


@pytest.fixture
def project_c(db):
    return Project.objects.create(project_name="合同项目", project_code="CT5E", status=ProjectStatus.ACTIVE)


@pytest.fixture
def planner_a(db):
    return _make_user("ct5e_planner_a", "计划员")


@pytest.fixture
def planner_b(db):
    return _make_user("ct5e_planner_b", "计划员")


@pytest.fixture
def keeper_c(db):
    return _make_user("ct5e_keeper", "仓库管理员")


@pytest.fixture
def info_c(db):
    return _make_user("ct5e_info", "信息管理员")


@pytest.fixture
def supplier_c(db):
    return Supplier.objects.create(supplier_name="合同供应商", status=SupplierStatus.QUALIFIED)


@pytest.fixture
def material_c(db):
    variety = MaterialVariety.objects.create(name="合同钢管", spec_model="Φ219×8", base_unit="米")
    return variety.concrete_materials.create()


def _reported_plan_item(project, material, planner):
    plan = ProcurementPlan.objects.create(project=project, created_by=planner, status=ProcurementPlanStatus.REPORTED)
    return ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        line_no=1,
        material=material,
        discipline="civil",
        qty_needed_total=Decimal("100"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("100"),
        unit="米",
    )


def _item_data(plan_item, qty=50):
    return {
        "procurement_plan_item": plan_item,
        "contracted_qty": Decimal(str(qty)),
        "unit_price_incl_tax": "100.00",
        "tax_rate": Decimal("13"),
    }


def _build_contract(project, supplier, plan_item, user, responsible=None, **kwargs):
    return create_contract(
        project=project,
        user=user,
        contract_type=ContractType.NORMAL,
        supplier=supplier,
        procurement_source=ProcurementSource.PROJECT_SELF,
        contract_subject="T5E合同",
        pricing_method=PricingMethod.FIXED_UNIT,
        items_data=[_item_data(plan_item)],
        **({"responsible_planner": responsible} if responsible else {}),
        **kwargs,
    )


def _login(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()


class TestSameResponsibleChainContract:
    def test_create_rejects_cross_responsible_plan(self, project_c, supplier_c, material_c, planner_a, planner_b):
        item_a = _reported_plan_item(project_c, material_c, planner_a)
        with pytest.raises(ContractError, match="责任计划员"):
            _build_contract(project_c, supplier_c, item_a, planner_b)

    def test_info_admin_proxy_entry(self, project_c, supplier_c, material_c, planner_a, info_c):
        item_a = _reported_plan_item(project_c, material_c, planner_a)
        contract = _build_contract(project_c, supplier_c, item_a, info_c, responsible=planner_a)
        assert contract.responsible_planner_id == planner_a.pk
        assert contract.created_by_id == info_c.pk
        assert DocumentOperationRecord.objects.filter(
            model_name="procurement.ProcurementContract", object_id=contract.pk, action="create"
        ).exists()

    def test_plan_items_api_lists_only_same_responsible(self, client, project_c, material_c, planner_a, planner_b):
        item_a = _reported_plan_item(project_c, material_c, planner_a)
        _reported_plan_item(project_c, material_c, planner_b)
        _login(client, planner_a, project_c)
        resp = client.get(reverse("procurement:contract_plan_items_api"))
        ids = [row["id"] for row in resp.json()["items"]]
        assert item_a.pk in ids
        assert resp.json()["items"][0]["plan_no"] == item_a.procurement_plan.plan_no
        # planner_b 的明细不出现
        resp_b_plans = ProcurementPlan.objects.filter(responsible_planner=planner_b)
        for row in resp.json()["items"]:
            assert row["plan_no"] not in [p.plan_no for p in resp_b_plans]

    def test_plan_items_api_rejects_arbitrary_responsible(self, client, project_c, material_c, planner_a, planner_b):
        _reported_plan_item(project_c, material_c, planner_a)
        _login(client, planner_b, project_c)
        resp = client.get(reverse("procurement:contract_plan_items_api") + f"?responsible_id={planner_a.pk}")
        assert resp.json()["items"] == []


class TestContractVisibility:
    def test_planner_isolation(self, client, project_c, supplier_c, material_c, planner_a, planner_b):
        item_a = _reported_plan_item(project_c, material_c, planner_a)
        contract = _build_contract(project_c, supplier_c, item_a, planner_a)

        _login(client, planner_b, project_c)
        content = client.get(reverse("procurement:contract_list")).content.decode()
        assert contract.system_no not in content
        assert client.get(reverse("procurement:contract_detail", args=[contract.pk])).status_code == 404
        assert client.get(reverse("procurement:contract_edit", args=[contract.pk])).status_code == 403
        resp = client.post(reverse("procurement:contract_void", args=[contract.pk]), {"void_reason": "x"})
        assert resp.status_code == 403

        _login(client, planner_a, project_c)
        content = client.get(reverse("procurement:contract_list")).content.decode()
        assert contract.system_no in content
        assert "责任计划员" in content

    def test_info_admin_sees_all_edits_own(self, client, project_c, supplier_c, material_c, planner_a, info_c):
        item_a = _reported_plan_item(project_c, material_c, planner_a)
        contract = _build_contract(project_c, supplier_c, item_a, planner_a)

        _login(client, info_c, project_c)
        content = client.get(reverse("procurement:contract_list")).content.decode()
        assert contract.system_no in content
        assert client.get(reverse("procurement:contract_detail", args=[contract.pk])).status_code == 200
        # 不是自己录入的：不能编辑
        assert client.get(reverse("procurement:contract_edit", args=[contract.pk])).status_code == 403

    def test_keeper_link_and_category(self, client, project_c, supplier_c, planner_a, keeper_c):
        cat = DictCategory.objects.create(category_code="CT01", category_name="合同钢材")
        wh = DictWarehouse.objects.create(project=project_c, warehouse_name="合同库")
        CategoryWarehouseMap.objects.create(project=project_c, category=cat, warehouse=wh)
        variety = MaterialVariety.objects.create(name="合同型钢", spec_model="HW200", base_unit="kg", category=cat)
        mat = variety.concrete_materials.create()
        item = _reported_plan_item(project_c, mat, planner_a)
        contract = _build_contract(project_c, supplier_c, item, planner_a)

        # 未关联、未分管：不可见
        _login(client, keeper_c, project_c)
        assert client.get(reverse("procurement:contract_detail", args=[contract.pk])).status_code == 404

        # 分管库别覆盖合同物资：可见
        KeeperWarehouseAssignment.objects.create(keeper=keeper_c, warehouse=wh)
        assert client.get(reverse("procurement:contract_detail", args=[contract.pk])).status_code == 200
        content = client.get(reverse("procurement:contract_list")).content.decode()
        assert contract.system_no in content

    def test_manager_readonly(self, client, project_c, supplier_c, material_c, planner_a):
        manager = _make_user("ct5e_manager", "部门主管")
        item = _reported_plan_item(project_c, material_c, planner_a)
        contract = _build_contract(project_c, supplier_c, item, planner_a)
        client.force_login(manager)
        resp = client.get(reverse("procurement:contract_detail", args=[contract.pk]))
        assert resp.status_code == 200
        assert client.get(reverse("procurement:contract_edit", args=[contract.pk])).status_code == 403


class TestContractResponsibleSelectionViews:
    def test_new_page_requires_responsible_for_info(self, client, project_c, info_c):
        _login(client, info_c, project_c)
        resp = client.get(reverse("procurement:contract_new"))
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "责任计划员" in content
        assert "responsibleSelect" in content

    def test_new_post_without_responsible_rejected(self, client, project_c, supplier_c, material_c, planner_a, info_c):
        import json

        item = _reported_plan_item(project_c, material_c, planner_a)
        _login(client, info_c, project_c)
        resp = client.post(
            reverse("procurement:contract_new"),
            {
                "procurement_source": ProcurementSource.PROJECT_SELF,
                "supplier_id": str(supplier_c.pk),
                "contract_type": ContractType.NORMAL,
                "pricing_method": PricingMethod.FIXED_UNIT,
                "contract_subject": "T5E",
                "items_json": json.dumps(
                    [
                        {
                            "procurement_plan_item_id": item.pk,
                            "contracted_qty": "10",
                            "unit_price_incl_tax": "10",
                            "tax_rate": "13",
                        }
                    ]
                ),
            },
        )
        assert ProcurementContract.objects.count() == 0
        assert "责任计划员" in resp.content.decode()

    def test_new_post_with_responsible_creates(self, client, project_c, supplier_c, material_c, planner_a, info_c):
        import json

        item = _reported_plan_item(project_c, material_c, planner_a)
        _login(client, info_c, project_c)
        resp = client.post(
            reverse("procurement:contract_new"),
            {
                "procurement_source": ProcurementSource.PROJECT_SELF,
                "supplier_id": str(supplier_c.pk),
                "contract_type": ContractType.NORMAL,
                "pricing_method": PricingMethod.FIXED_UNIT,
                "contract_subject": "T5E",
                "responsible_planner_id": str(planner_a.pk),
                "items_json": json.dumps(
                    [
                        {
                            "procurement_plan_item_id": item.pk,
                            "contracted_qty": "10",
                            "unit_price_incl_tax": "10",
                            "tax_rate": "13",
                        }
                    ]
                ),
            },
        )
        assert resp.status_code == 302
        contract = ProcurementContract.objects.get()
        assert contract.responsible_planner_id == planner_a.pk
        assert contract.created_by_id == info_c.pk

    def test_delegate_edits_during_and_after(self, client, project_c, supplier_c, material_c, planner_a, planner_b):
        item = _reported_plan_item(project_c, material_c, planner_a)
        contract = _build_contract(project_c, supplier_c, item, planner_a)
        today = timezone.localdate()
        grant = DelegationGrant.objects.create(
            delegator=planner_a,
            delegate=planner_b,
            role=DelegationRole.PLANNER,
            start_date=today - timedelta(days=1),
            end_date=today + timedelta(days=5),
            created_by=planner_a,
        )

        _login(client, planner_b, project_c)
        assert client.get(reverse("procurement:contract_edit", args=[contract.pk])).status_code == 200

        # 代办期内经手一次，留下操作记录
        from apps.core.services.staff import record_operation

        record_operation(contract, planner_b, "edit")

        # 提前结束（昨天到期）
        grant.end_early(today - timedelta(days=1))

        # 代办结束：不能再编辑，但经手过的仍可见（只读）
        assert client.get(reverse("procurement:contract_edit", args=[contract.pk])).status_code == 403
        assert client.get(reverse("procurement:contract_detail", args=[contract.pk])).status_code == 200


class TestContractDuplicateMessage:
    def test_duplicate_contract_no_shows_responsible(self, project_c, supplier_c, material_c, planner_a):
        item1 = _reported_plan_item(project_c, material_c, planner_a)
        c1 = _build_contract(project_c, supplier_c, item1, planner_a, contract_no="HT-DUP")
        variety2 = MaterialVariety.objects.create(name="合同钢管2", spec_model="Φ273×10", base_unit="米")
        mat2 = variety2.concrete_materials.create()
        item2 = _reported_plan_item(project_c, mat2, planner_a)
        with pytest.raises(ContractError) as ei:
            _build_contract(project_c, supplier_c, item2, planner_a, contract_no="HT-DUP")
        msg = str(ei.value)
        assert c1.system_no in msg
        assert planner_a.username in msg


class TestContractListFilter:
    def test_filter_by_responsible(self, client, project_c, supplier_c, material_c, planner_a, planner_b, info_c):
        item_a = _reported_plan_item(project_c, material_c, planner_a)
        c_a = _build_contract(project_c, supplier_c, item_a, planner_a)
        item_b = _reported_plan_item(project_c, material_c, planner_b)
        c_b = _build_contract(project_c, supplier_c, item_b, planner_b)

        _login(client, info_c, project_c)
        content = client.get(reverse("procurement:contract_list") + f"?responsible={planner_a.pk}").content.decode()
        assert f"/procurement/contract/{c_a.pk}/" in content
        assert f"/procurement/contract/{c_b.pk}/" not in content

        # 筛选取值接口
        resp = client.get(reverse("procurement:contract_filter_options") + "?column=responsible")
        values = [v["value"] for v in resp.json()["values"]]
        assert {str(planner_a.pk), str(planner_b.pk)} == set(values)


class TestContractVoidRecords:
    def test_void_recorded(self, project_c, supplier_c, material_c, planner_a):
        item = _reported_plan_item(project_c, material_c, planner_a)
        contract = _build_contract(project_c, supplier_c, item, planner_a)
        void_contract(contract, "取消", planner_a)
        assert DocumentOperationRecord.objects.filter(
            model_name="procurement.ProcurementContract", object_id=contract.pk, action="void"
        ).exists()
