"""T5b Step 2B: 采购合同列表、编辑、作废测试。"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import pytest

from apps.core.models import (
    DictMaterialTexture,
    MaterialMaster,
    MaterialVariety,
    StandardReference,
    Supplier,
    TeamDiscipline,
)
from apps.procurement.models import (
    ContractStatus,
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
    is_contract_referenced_by_receipt,
    update_contract,
    void_contract,
)


@pytest.fixture
def supplier(db):
    return Supplier.objects.create(supplier_name="测试供应商", contact_person="张三", contact_phone="13800138000")


@pytest.fixture
def supplier2(db):
    return Supplier.objects.create(supplier_name="另一个供应商", contact_person="李四", contact_phone="13900139000")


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


def _make_item_data(plan_item, qty=50, price="10.000000", tax_rate=13):
    return {
        "procurement_plan_item": plan_item,
        "contracted_qty": Decimal(str(qty)),
        "unit_price_excl_tax": price,
        "tax_rate": tax_rate,
    }


def build_contract(project, user, supplier, plan_item, **kwargs):
    defaults = {
        "project": project,
        "user": user,
        "contract_type": ContractType.NORMAL,
        "supplier": supplier,
        "procurement_source": ProcurementSource.PROJECT_SELF,
        "contract_subject": "测试合同",
        "pricing_method": PricingMethod.FIXED_UNIT,
        "items_data": [_make_item_data(plan_item)],
    }
    defaults.update(kwargs)
    return create_contract(**defaults)


def _setup_session(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.pk
    session.save()


def _build_items_json(plan_item_id=None, qty=50, price="10.00", tax_rate=13):
    item = {
        "contracted_qty": str(qty),
        "unit_price_incl_tax": price,
        "tax_rate": str(tax_rate),
    }
    if plan_item_id:
        item["procurement_plan_item_id"] = str(plan_item_id)
    return json.dumps([item])


@pytest.mark.django_db
class TestContractEditService:
    def test_update_contract_success(self, project, supplier, planner_user, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        updated = update_contract(
            contract,
            items_data=[_make_item_data(reported_plan_item, qty=80)],
            contract_subject="修改后的标的",
        )
        assert updated.contract_subject == "修改后的标的"
        assert updated.items.first().contracted_qty == Decimal("80")

    def test_update_voided_contract_rejected(self, project, supplier, planner_user, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        void_contract(contract, "作废", planner_user)
        with pytest.raises(ContractError, match="已作废"):
            update_contract(contract, items_data=[_make_item_data(reported_plan_item, qty=80)])

    def test_update_with_concurrency_check(self, project, supplier, planner_user, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        from django.utils import timezone

        stale_time = timezone.now() - timezone.timedelta(hours=1)
        with pytest.raises(ContractError, match="已被他人修改"):
            update_contract(
                contract,
                items_data=[_make_item_data(reported_plan_item, qty=80)],
                expected_updated_at=stale_time,
            )

    def test_update_with_correct_updated_at(self, project, supplier, planner_user, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        contract.refresh_from_db()
        updated = update_contract(
            contract,
            items_data=[_make_item_data(reported_plan_item, qty=80)],
            expected_updated_at=contract.updated_at,
        )
        assert updated.items.first().contracted_qty == Decimal("80")

    def test_receipt_referenced_only_allows_limited_fields(
        self, project, supplier, planner_user, reported_plan_item, monkeypatch
    ):
        from apps.procurement.services import contract as svc

        monkeypatch.setattr(svc, "is_contract_referenced_by_receipt", lambda c: True)
        c = build_contract(project, planner_user, supplier, reported_plan_item)
        updated = update_contract(
            c,
            items_data=[_make_item_data(reported_plan_item, qty=50)],
            contract_no="NEW-001",
            sign_date=date(2026, 6, 1),
            remark="新备注",
        )
        assert updated.contract_no == "NEW-001"
        assert updated.remark == "新备注"

    def test_receipt_referenced_rejects_other_changes(
        self, project, supplier, supplier2, planner_user, reported_plan_item, monkeypatch
    ):
        from apps.procurement.services import contract as svc

        monkeypatch.setattr(svc, "is_contract_referenced_by_receipt", lambda c: True)
        c = build_contract(project, planner_user, supplier, reported_plan_item)
        with pytest.raises(ContractError, match="已被收料引用"):
            update_contract(
                c,
                items_data=[_make_item_data(reported_plan_item, qty=50)],
                supplier=supplier2,
            )

    def test_contract_no_duplicate_check_excludes_self(self, project, supplier, planner_user, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item, contract_no="HT-TEST-001")
        updated = update_contract(
            contract,
            items_data=[_make_item_data(reported_plan_item, qty=50)],
            contract_no="HT-TEST-001",
        )
        assert updated.contract_no == "HT-TEST-001"

    def test_source_consistency_excludes_self(self, project, supplier, planner_user, reported_plan_item):
        contract = build_contract(
            project,
            planner_user,
            supplier,
            reported_plan_item,
            procurement_source=ProcurementSource.PROJECT_SELF,
        )
        updated = update_contract(
            contract,
            items_data=[_make_item_data(reported_plan_item, qty=50)],
            procurement_source=ProcurementSource.PROJECT_SELF,
        )
        assert updated.procurement_source == ProcurementSource.PROJECT_SELF


@pytest.mark.django_db
class TestContractVoidService:
    def test_void_contract_success(self, project, supplier, planner_user, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        voided = void_contract(contract, "测试作废原因", planner_user)
        voided.refresh_from_db()
        assert voided.status == ContractStatus.VOIDED
        assert voided.void_reason == "测试作废原因"
        assert voided.voided_by == planner_user
        assert voided.voided_at is not None

    def test_void_already_voided(self, project, supplier, planner_user, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        void_contract(contract, "第一次作废", planner_user)
        with pytest.raises(ContractError, match="已作废"):
            void_contract(contract, "第二次作废", planner_user)

    def test_void_empty_reason_rejected(self, project, supplier, planner_user, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        with pytest.raises(ContractError, match="作废原因"):
            void_contract(contract, "", planner_user)

    def test_void_whitespace_only_reason_rejected(self, project, supplier, planner_user, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        with pytest.raises(ContractError, match="作废原因"):
            void_contract(contract, "   ", planner_user)


@pytest.mark.django_db
class TestContractEditView:
    def test_planner_can_access_edit_page(self, client, planner_user, project, supplier, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, planner_user, project)
        resp = client.get(f"/procurement/contract/{contract.pk}/edit/")
        assert resp.status_code == 200

    def test_info_admin_cannot_edit_other_entry(
        self, client, info_admin_user, project, supplier, planner_user, reported_plan_item
    ):
        """T5e：信息管理员只能修改自己录入的合同。"""
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, info_admin_user, project)
        resp = client.get(f"/procurement/contract/{contract.pk}/edit/")
        assert resp.status_code == 403

    def test_info_admin_can_edit_own_entry(
        self, client, info_admin_user, project, supplier, planner_user, reported_plan_item
    ):
        """T5e：信息管理员代录（责任计划员=计划员）的合同可以修改。"""
        contract = build_contract(
            project, info_admin_user, supplier, reported_plan_item, responsible_planner=planner_user
        )
        _setup_session(client, info_admin_user, project)
        resp = client.get(f"/procurement/contract/{contract.pk}/edit/")
        assert resp.status_code == 200

    def test_keeper_cannot_access_edit_page(
        self, client, keeper_user, project, supplier, planner_user, reported_plan_item
    ):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, keeper_user, project)
        resp = client.get(f"/procurement/contract/{contract.pk}/edit/")
        assert resp.status_code == 403

    def test_edit_page_shows_existing_data(self, client, planner_user, project, supplier, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item, contract_subject="特殊标的测试")
        _setup_session(client, planner_user, project)
        resp = client.get(f"/procurement/contract/{contract.pk}/edit/")
        content = resp.content.decode()
        assert "特殊标的测试" in content
        assert contract.system_no in content or "修改采购合同" in content

    def test_edit_page_has_updated_at_field(self, client, planner_user, project, supplier, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, planner_user, project)
        resp = client.get(f"/procurement/contract/{contract.pk}/edit/")
        content = resp.content.decode()
        assert 'name="expected_updated_at"' in content

    def test_edit_save_success(self, client, planner_user, project, supplier, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, planner_user, project)
        items_json = _build_items_json(plan_item_id=reported_plan_item.pk, qty=60)
        resp = client.post(
            f"/procurement/contract/{contract.pk}/edit/",
            {
                "procurement_source": ProcurementSource.PROJECT_SELF,
                "supplier_id": supplier.pk,
                "contract_type": ContractType.NORMAL,
                "pricing_method": PricingMethod.FIXED_UNIT,
                "contract_subject": "修改后标的",
                "items_json": items_json,
                "confirmed": "0",
                "expected_updated_at": str(contract.updated_at),
            },
        )
        assert resp.status_code == 302
        contract.refresh_from_db()
        assert contract.contract_subject == "修改后标的"

    def test_edit_save_concurrency_error(self, client, planner_user, project, supplier, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, planner_user, project)
        items_json = _build_items_json(plan_item_id=reported_plan_item.pk, qty=60)
        stale = "2020-01-01 00:00:00+00:00"
        resp = client.post(
            f"/procurement/contract/{contract.pk}/edit/",
            {
                "procurement_source": ProcurementSource.PROJECT_SELF,
                "supplier_id": supplier.pk,
                "contract_type": ContractType.NORMAL,
                "pricing_method": PricingMethod.FIXED_UNIT,
                "contract_subject": "并发测试",
                "items_json": items_json,
                "confirmed": "0",
                "expected_updated_at": stale,
            },
        )
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "已被他人修改" in content

    def test_edit_voided_contract_redirects(self, client, planner_user, project, supplier, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        void_contract(contract, "作废", planner_user)
        _setup_session(client, planner_user, project)
        resp = client.get(f"/procurement/contract/{contract.pk}/edit/")
        assert resp.status_code == 302
        assert f"/procurement/contract/{contract.pk}/" in resp.url


@pytest.mark.django_db
class TestContractVoidView:
    def test_void_via_post_success(self, client, planner_user, project, supplier, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, planner_user, project)
        resp = client.post(
            f"/procurement/contract/{contract.pk}/void/",
            {"void_reason": "测试作废"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        contract.refresh_from_db()
        assert contract.status == ContractStatus.VOIDED

    def test_void_via_post_empty_reason(self, client, planner_user, project, supplier, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, planner_user, project)
        resp = client.post(
            f"/procurement/contract/{contract.pk}/void/",
            {"void_reason": ""},
        )
        assert resp.status_code == 400

    def test_keeper_cannot_void(self, client, keeper_user, project, supplier, planner_user, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, keeper_user, project)
        resp = client.post(
            f"/procurement/contract/{contract.pk}/void/",
            {"void_reason": "尝试作废"},
        )
        assert resp.status_code == 403

    def test_void_shows_on_detail(self, client, planner_user, project, supplier, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        void_contract(contract, "详情展示作废原因", planner_user)
        _setup_session(client, planner_user, project)
        resp = client.get(f"/procurement/contract/{contract.pk}/")
        content = resp.content.decode()
        assert "详情展示作废原因" in content


@pytest.mark.django_db
class TestContractListFilters:
    def test_list_page_renders(self, client, planner_user, project, supplier, reported_plan_item):
        build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, planner_user, project)
        resp = client.get("/procurement/contract/")
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "filters" in content or "筛选" in content or "filter" in content.lower()

    def test_filter_by_system_no(self, client, planner_user, project, supplier, reported_plan_item):
        c1 = build_contract(project, planner_user, supplier, reported_plan_item, contract_subject="合同A")
        build_contract(
            project,
            planner_user,
            supplier,
            reported_plan_item,
            contract_subject="合同B",
            items_data=[_make_item_data(reported_plan_item, qty=30)],
        )
        _setup_session(client, planner_user, project)
        resp = client.get(f"/procurement/contract/?system_no={c1.system_no}")
        content = resp.content.decode()
        assert c1.system_no in content

    def test_filter_by_supplier(self, client, planner_user, project, supplier, supplier2, material, reported_plan_item):
        build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, planner_user, project)
        resp = client.get(f"/procurement/contract/?supplier={supplier.pk}")
        assert resp.status_code == 200
        content = resp.content.decode()
        assert supplier.supplier_name in content

    def test_filter_by_status(self, client, planner_user, project, supplier, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        void_contract(contract, "作废", planner_user)
        _setup_session(client, planner_user, project)
        resp = client.get("/procurement/contract/?status=voided")
        content = resp.content.decode()
        assert contract.system_no in content

    def test_filter_by_procurement_source(self, client, planner_user, project, supplier, reported_plan_item):
        build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, planner_user, project)
        resp = client.get(f"/procurement/contract/?procurement_source={ProcurementSource.PROJECT_SELF}")
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "无缝钢管" in content or "HT" in content

    def test_filter_by_date_range(self, client, planner_user, project, supplier, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item, sign_date=date(2026, 6, 15))
        _setup_session(client, planner_user, project)
        resp = client.get("/procurement/contract/?sign_date_from=2026-06-01&sign_date_to=2026-06-30")
        content = resp.content.decode()
        assert contract.system_no in content

    def test_filter_options_api_returns_data(self, client, planner_user, project, supplier, reported_plan_item):
        build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, planner_user, project)
        resp = client.get("/procurement/api/contract-filter-options/?column=status")
        assert resp.status_code == 200
        data = resp.json()
        assert "values" in data
        assert len(data["values"]) > 0

    def test_voided_rows_have_class(self, client, planner_user, project, supplier, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        void_contract(contract, "作废", planner_user)
        _setup_session(client, planner_user, project)
        resp = client.get("/procurement/contract/")
        content = resp.content.decode()
        assert "voided-row" in content


@pytest.mark.django_db
class TestContractPermissions:
    def test_keeper_sees_detail_readonly(
        self, client, keeper_user, project, supplier, planner_user, reported_plan_item
    ):
        from apps.core.models import PlannerKeeperLink

        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        PlannerKeeperLink.objects.create(planner=planner_user, keeper=keeper_user)
        _setup_session(client, keeper_user, project)
        resp = client.get(f"/procurement/contract/{contract.pk}/")
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "修改" not in content or "/edit/" not in content

    def test_cross_project_404(self, client, planner_user, project, project2, supplier, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        _setup_session(client, planner_user, project2)
        resp = client.get(f"/procurement/contract/{contract.pk}/")
        assert resp.status_code == 404

    def test_no_delete_endpoint(self):
        from django.urls import NoReverseMatch, reverse

        with pytest.raises(NoReverseMatch):
            reverse("procurement:contract_delete", kwargs={"pk": 1})


@pytest.mark.django_db
class TestReceiptReferenceStub:
    def test_is_contract_referenced_by_receipt_returns_false(self, project, supplier, planner_user, reported_plan_item):
        contract = build_contract(project, planner_user, supplier, reported_plan_item)
        assert is_contract_referenced_by_receipt(contract) is False
