"""T5e 步骤8：删除归属校验 + 移交责任（调整 C）。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User

from apps.core.models import ResponsibilityTransferLog, Supplier, SupplierStatus
from apps.core.services.deletion import delete_with_reason
from apps.core.services.transfer import TransferError, compute_transfer, execute_transfer
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementContract,
    ProcurementContractItem,
    ProcurementPlan,
    ProcurementPlanItem,
    ProcurementPlanItemDemandLink,
    ProcurementPlanStatus,
    ProcurementSource,
)

pytestmark = pytest.mark.django_db


def _make_user(username, group_name):
    user = User.objects.create_user(username=username, password="x", is_staff=True)
    user.groups.add(Group.objects.get(name=group_name))
    return user


@pytest.fixture
def project_t(db):
    from apps.core.models import Project, ProjectStatus

    return Project.objects.create(project_name="移交项目", project_code="TR", status=ProjectStatus.ACTIVE)


@pytest.fixture
def team_t(project_t):
    from apps.core.models import Team, TeamDiscipline

    return Team.objects.create(project=project_t, team_name="移交班组", leader="张三", discipline=TeamDiscipline.CIVIL)


@pytest.fixture
def material_t(db):
    from apps.core.models import MaterialVariety

    variety = MaterialVariety.objects.create(name="移交钢管", spec_model="Φ100", base_unit="米")
    return variety.concrete_materials.create()


@pytest.fixture
def planner_a(db):
    return _make_user("tr_planner_a", "计划员")


@pytest.fixture
def planner_b(db):
    return _make_user("tr_planner_b", "计划员")


@pytest.fixture
def info_t(db):
    return _make_user("tr_info", "信息管理员")


@pytest.fixture
def su_t(db):
    return User.objects.create_superuser(username="tr_su", password="x", email="su@t.com")


def _draft_plan(project, team, material, entered_by, responsible=None):
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        submitted_by="张三",
        usage_location="主体结构",
        entered_by=entered_by,
        **({"responsible_planner": responsible} if responsible else {}),
    )
    DemandPlanItem.objects.create(
        demand_plan=plan, line_no=1, material=material, qty=Decimal("10"), unit="米", need_date=date(2026, 12, 1)
    )
    return plan


class TestDeletionOwnership:
    def test_other_planner_cannot_delete(self, project_t, team_t, material_t, planner_a, planner_b):
        plan = _draft_plan(project_t, team_t, material_t, planner_a)
        with pytest.raises(PermissionError, match="自己负责"):
            delete_with_reason(plan, planner_b, "想删别人的")

    def test_info_admin_cannot_delete_others(self, project_t, team_t, material_t, planner_a, info_t):
        plan = _draft_plan(project_t, team_t, material_t, planner_a)
        with pytest.raises(PermissionError):
            delete_with_reason(plan, info_t, "代删")

    def test_info_admin_can_delete_own_entry(self, project_t, team_t, material_t, planner_a, info_t):
        plan = _draft_plan(project_t, team_t, material_t, info_t, responsible=planner_a)
        log = delete_with_reason(plan, info_t, "录错了")
        assert log is not None
        assert not DemandPlan.objects.filter(pk=plan.pk).exists()

    def test_responsible_planner_can_delete_proxy_entry(self, project_t, team_t, material_t, planner_a, info_t):
        """信息管理员代录的单据，责任计划员可以删除（沿用原删除规则）。"""
        plan = _draft_plan(project_t, team_t, material_t, info_t, responsible=planner_a)
        delete_with_reason(plan, planner_a, "不需要了")
        assert not DemandPlan.objects.filter(pk=plan.pk).exists()


def _chain(project, team, material, planner):
    """需求计划（已提交）→ 采购计划（已上报）→ 合同，全部归属 planner。"""
    from apps.planning.services.demand_plan import submit_plan

    demand = _draft_plan(project, team, material, planner)
    submit_plan(demand, planner)
    d_item = demand.items.first()

    pp = ProcurementPlan.objects.create(project=project, created_by=planner, status=ProcurementPlanStatus.REPORTED)
    pp_item = ProcurementPlanItem.objects.create(
        procurement_plan=pp,
        line_no=1,
        material=material,
        discipline="civil",
        qty_needed_total=Decimal("10"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("10"),
        unit="米",
    )
    ProcurementPlanItemDemandLink.objects.create(
        procurement_plan_item=pp_item, demand_plan_item=d_item, allocated_qty=Decimal("10")
    )

    supplier = Supplier.objects.create(supplier_name="移交供应商", status=SupplierStatus.QUALIFIED)
    contract = ProcurementContract.objects.create(
        project=project,
        created_by=planner,
        supplier=supplier,
        procurement_source=ProcurementSource.PROJECT_SELF,
        contract_subject="移交合同",
        contract_type=ContractType.NORMAL,
        pricing_method=PricingMethod.FIXED_UNIT,
    )
    ProcurementContractItem.objects.create(
        contract=contract,
        procurement_plan_item=pp_item,
        line_no=1,
        material=material,
        discipline="civil",
        contracted_qty=Decimal("5"),
        unit="米",
        tax_rate=Decimal("13"),
    )
    return demand, pp, contract


class TestTransfer:
    def test_chain_transferred_together(self, project_t, team_t, material_t, planner_a, planner_b, su_t):
        demand, pp, contract = _chain(project_t, team_t, material_t, planner_a)

        result = compute_transfer(planner_a, planner_b)
        labels = [label for _k, _o, label in result["documents"]]
        assert len(labels) == 3

        count = execute_transfer(planner_a, planner_b, su_t, reason="离职交接")
        assert count == 3
        demand.refresh_from_db()
        pp.refresh_from_db()
        contract.refresh_from_db()
        assert demand.responsible_planner_id == planner_b.pk
        assert pp.responsible_planner_id == planner_b.pk
        assert contract.responsible_planner_id == planner_b.pk
        # 实际操作人不变
        assert demand.entered_by_id == planner_a.pk
        assert pp.created_by_id == planner_a.pk
        assert contract.created_by_id == planner_a.pk
        # 移交记录
        logs = ResponsibilityTransferLog.objects.filter(from_user=planner_a, to_user=planner_b)
        assert logs.count() == 3
        assert {log.model_name for log in logs} == {
            "planning.DemandPlan",
            "procurement.ProcurementPlan",
            "procurement.ProcurementContract",
        }

    def test_blocker_third_party(self, project_t, team_t, material_t, planner_a, planner_b, su_t):
        """关联单据归属第三方时阻止移交（调整 C）。"""
        demand, pp, _contract = _chain(project_t, team_t, material_t, planner_a)
        planner_c = _make_user("tr_planner_c", "计划员")
        # 数据异常：采购计划被改成归属 C（绕过服务校验）
        ProcurementPlan.objects.filter(pk=pp.pk).update(responsible_planner=planner_c)

        with pytest.raises(TransferError, match="混合"):
            compute_transfer(planner_a, planner_b)
        # 未发生任何变更
        demand.refresh_from_db()
        assert demand.responsible_planner_id == planner_a.pk
        assert ResponsibilityTransferLog.objects.count() == 0

    def test_to_user_must_be_planner(self, project_t, team_t, material_t, planner_a, info_t, su_t):
        with pytest.raises(TransferError, match="计划员"):
            compute_transfer(planner_a, info_t)

    def test_same_user_rejected(self, planner_a, su_t):
        with pytest.raises(TransferError):
            compute_transfer(planner_a, planner_a)


class TestTransferAdminView:
    def test_superuser_flow(self, client, su_t, project_t, team_t, material_t, planner_a, planner_b):
        _demand, pp, _contract = _chain(project_t, team_t, material_t, planner_a)
        client.force_login(su_t)

        resp = client.get("/admin/core/responsibilitytransferlog/transfer/")
        assert resp.status_code == 200
        assert "移交责任" in resp.content.decode()

        # 预览
        resp = client.post(
            "/admin/core/responsibilitytransferlog/transfer/",
            {"from_user": planner_a.pk, "to_user": planner_b.pk, "reason": "离职"},
        )
        content = resp.content.decode()
        assert pp.plan_no in content
        assert "确认移交" in content

        # 确认执行
        resp = client.post(
            "/admin/core/responsibilitytransferlog/transfer/",
            {"from_user": planner_a.pk, "to_user": planner_b.pk, "reason": "离职", "confirm": "1"},
        )
        assert resp.status_code == 302
        pp.refresh_from_db()
        assert pp.responsible_planner_id == planner_b.pk
        assert ResponsibilityTransferLog.objects.count() == 3

    def test_non_superuser_denied(self, client, planner_a, su_t):
        client.force_login(planner_a)
        resp = client.get("/admin/core/responsibilitytransferlog/transfer/")
        assert resp.status_code in (302, 403)
