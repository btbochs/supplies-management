"""T5e 步骤2：可见范围与可改权限共用函数测试。

覆盖：两名计划员互不可见、仓库管理员（直属/分管库别/草稿排除）、
信息管理员（全可见、仅改自己录入、采购计划只读）、部门主管只读、
超级用户、无角色默认拒绝、代办起止、经手记录可见。
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
from django.utils import timezone

from apps.core.models import (
    CategoryWarehouseMap,
    DelegationGrant,
    DelegationRole,
    DictCategory,
    DictWarehouse,
    KeeperWarehouseAssignment,
    MaterialVariety,
    PlannerKeeperLink,
    Project,
    ProjectStatus,
    Supplier,
    SupplierStatus,
    Team,
)
from apps.core.services.access import (
    can_create,
    can_edit,
    can_view,
    resolve_responsible_planner,
    visible_queryset,
)
from apps.core.services.staff import record_operation
from apps.planning.models import DemandPlan, DemandPlanItem, DemandPlanStatus
from apps.procurement.models import (
    ProcurementContract,
    ProcurementPlan,
    ProcurementSource,
)

pytestmark = pytest.mark.django_db


def _make_user(username, group_name=None):
    user = User.objects.create_user(username=username, password="x")
    if group_name:
        user.groups.add(Group.objects.get(name=group_name))
    return user


@pytest.fixture
def project():
    return Project.objects.create(project_name="测试项目", project_code="P001", status=ProjectStatus.ACTIVE)


@pytest.fixture
def team(project):
    return Team.objects.create(project=project, team_name="土建班组", leader="张三")


@pytest.fixture
def planner1():
    return _make_user("planner1", "计划员")


@pytest.fixture
def planner2():
    return _make_user("planner2", "计划员")


@pytest.fixture
def keeper1():
    return _make_user("keeper1", "仓库管理员")


@pytest.fixture
def keeper2():
    return _make_user("keeper2", "仓库管理员")


@pytest.fixture
def info1():
    return _make_user("info1", "信息管理员")


@pytest.fixture
def info2():
    return _make_user("info2", "信息管理员")


@pytest.fixture
def manager():
    return _make_user("manager1", "部门主管")


@pytest.fixture
def su(db):
    return User.objects.create_superuser(username="su1", password="x", email="su1@t.com")


def _make_material(name, spec, category=None):
    variety = MaterialVariety.objects.create(name=name, spec_model=spec, base_unit="个", category=category)
    return variety.concrete_materials.create()


def _make_plan(project, team, material, entered_by, responsible=None, status=DemandPlanStatus.SUBMITTED, qty=1):
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        submitted_by="张三",
        entered_by=entered_by,
        status=status,
        **({"responsible_planner": responsible} if responsible else {}),
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=Decimal(qty),
        unit="个",
        need_date=timezone.localdate(),
    )
    return plan


class TestPlannerVisibility:
    def test_sees_own_responsible(self, project, team, planner1, planner2):
        mat = _make_material("无缝钢管", "Φ159×6")
        own = _make_plan(project, team, mat, planner1)
        other = _make_plan(project, team, mat, planner2)
        qs = visible_queryset(planner1, DemandPlan)
        assert own in qs
        assert other not in qs

    def test_sees_own_operator_even_if_responsible_other(self, project, team, planner1, planner2, info1):
        """信息管理员代录、责任人是 planner1：planner1 可见可改；录入人 info1 可见可改。"""
        mat = _make_material("无缝钢管", "Φ159×6")
        plan = _make_plan(project, team, mat, info1, responsible=planner1)
        assert plan in visible_queryset(planner1, DemandPlan)
        assert can_edit(planner1, plan)
        assert plan in visible_queryset(info1, DemandPlan)
        assert can_edit(info1, plan)
        assert plan not in visible_queryset(planner2, DemandPlan)
        assert not can_edit(planner2, plan)

    def test_touched_visible_after_delegation_end(self, project, team, planner1, planner2):
        """调整 B：代办期间经手（有操作记录）的单据，代办结束后仍只读可见、不可改。"""
        mat = _make_material("无缝钢管", "Φ159×6")
        today = timezone.localdate()
        grant = DelegationGrant.objects.create(
            delegator=planner1,
            delegate=planner2,
            role=DelegationRole.PLANNER,
            start_date=today - timedelta(days=5),
            end_date=today + timedelta(days=5),
            created_by=planner1,
        )
        plan = _make_plan(project, team, mat, planner1)
        record_operation(plan, planner2, "edit")
        assert plan in visible_queryset(planner2, DemandPlan)
        assert can_edit(planner2, plan)

        grant.end_early(today - timedelta(days=1))
        assert plan in visible_queryset(planner2, DemandPlan)
        assert not can_edit(planner2, plan)

    def test_delegation_window_boundaries(self, project, team, planner1, planner2):
        mat = _make_material("无缝钢管", "Φ159×6")
        today = timezone.localdate()
        DelegationGrant.objects.create(
            delegator=planner1,
            delegate=planner2,
            role=DelegationRole.PLANNER,
            start_date=today + timedelta(days=1),
            end_date=today + timedelta(days=5),
            created_by=planner1,
        )
        plan = _make_plan(project, team, mat, planner1)
        assert plan not in visible_queryset(planner2, DemandPlan)
        assert not can_edit(planner2, plan)

    def test_draft_visible_to_responsible(self, project, team, planner1):
        mat = _make_material("无缝钢管", "Φ159×6")
        plan = _make_plan(project, team, mat, planner1, status=DemandPlanStatus.DRAFT)
        assert plan in visible_queryset(planner1, DemandPlan)


class TestKeeperVisibility:
    def test_linked_planner_docs_no_drafts(self, project, team, planner1, planner2, keeper1):
        mat = _make_material("无缝钢管", "Φ159×6")
        PlannerKeeperLink.objects.create(planner=planner1, keeper=keeper1)
        submitted = _make_plan(project, team, mat, planner1)
        draft = _make_plan(project, team, mat, planner1, status=DemandPlanStatus.DRAFT)
        other = _make_plan(project, team, mat, planner2)
        qs = visible_queryset(keeper1, DemandPlan)
        assert submitted in qs
        assert draft not in qs
        assert other not in qs

    def test_mapped_category_docs_no_drafts(self, project, team, planner1, keeper1):
        cat = DictCategory.objects.create(category_code="01", category_name="钢材")
        wh = DictWarehouse.objects.create(project=project, warehouse_name="一号库")
        CategoryWarehouseMap.objects.create(project=project, category=cat, warehouse=wh)
        KeeperWarehouseAssignment.objects.create(keeper=keeper1, warehouse=wh)

        mat_in = _make_material("螺纹钢", "Φ20", category=cat)
        mat_out = _make_material("水泥", "P.O42.5")
        p1 = _make_plan(project, team, mat_in, planner1)
        p2 = _make_plan(project, team, mat_out, planner1)
        draft_in = _make_plan(project, team, mat_in, planner1, status=DemandPlanStatus.DRAFT)
        qs = visible_queryset(keeper1, DemandPlan)
        assert p1 in qs
        assert p2 not in qs
        assert draft_in not in qs

    def test_two_keepers_isolated(self, project, team, planner1, planner2, keeper1, keeper2):
        mat = _make_material("无缝钢管", "Φ159×6")
        PlannerKeeperLink.objects.create(planner=planner1, keeper=keeper1)
        PlannerKeeperLink.objects.create(planner=planner2, keeper=keeper2)
        a = _make_plan(project, team, mat, planner1)
        b = _make_plan(project, team, mat, planner2)
        assert a in visible_queryset(keeper1, DemandPlan)
        assert b not in visible_queryset(keeper1, DemandPlan)
        assert b in visible_queryset(keeper2, DemandPlan)
        assert a not in visible_queryset(keeper2, DemandPlan)

    def test_keeper_cannot_edit_documents(self, project, team, planner1, keeper1):
        mat = _make_material("无缝钢管", "Φ159×6")
        PlannerKeeperLink.objects.create(planner=planner1, keeper=keeper1)
        plan = _make_plan(project, team, mat, planner1)
        assert not can_edit(keeper1, plan)
        assert not can_create(keeper1, DemandPlan)


class TestInfoAdminAndManager:
    def test_info_admin_sees_all_edits_own(self, project, team, planner1, info1, info2):
        mat = _make_material("无缝钢管", "Φ159×6")
        own = _make_plan(project, team, mat, info1, responsible=planner1)
        other_info = _make_plan(project, team, mat, info2, responsible=planner1)
        planner_own = _make_plan(project, team, mat, planner1)
        qs = visible_queryset(info1, DemandPlan)
        assert set(qs) == set(DemandPlan.objects.all())
        assert can_edit(info1, own)
        assert not can_edit(info1, other_info)
        assert not can_edit(info1, planner_own)

    def test_info_admin_procurement_plan_readonly(self, project, planner1, info1):
        pp = ProcurementPlan.objects.create(project=project, created_by=info1, responsible_planner=planner1)
        assert pp in visible_queryset(info1, ProcurementPlan)
        assert not can_edit(info1, pp)
        assert not can_create(info1, ProcurementPlan)

    def test_manager_readonly_all(self, project, team, planner1, manager):
        mat = _make_material("无缝钢管", "Φ159×6")
        plan = _make_plan(project, team, mat, planner1, status=DemandPlanStatus.DRAFT)
        assert plan in visible_queryset(manager, DemandPlan)
        assert can_view(manager, plan)
        assert not can_edit(manager, plan)
        assert not can_create(manager, DemandPlan)

    def test_superuser(self, project, team, planner1, su):
        mat = _make_material("无缝钢管", "Φ159×6")
        plan = _make_plan(project, team, mat, planner1)
        assert plan in visible_queryset(su, DemandPlan)
        assert can_edit(su, plan)
        assert can_create(su, DemandPlan)

    def test_no_role_default_deny(self, project, team, planner1, db):
        nobody = _make_user("nobody")
        mat = _make_material("无缝钢管", "Φ159×6")
        plan = _make_plan(project, team, mat, planner1)
        assert plan not in visible_queryset(nobody, DemandPlan)
        assert not can_view(nobody, plan)
        assert not can_edit(nobody, plan)
        assert not can_create(nobody, DemandPlan)


class TestCanViewEditContracts:
    def test_contract_rules(self, project, planner1, planner2, info1):
        supplier = Supplier.objects.create(supplier_name="供应商", status=SupplierStatus.QUALIFIED)
        c = ProcurementContract.objects.create(
            project=project,
            created_by=info1,
            responsible_planner=planner1,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="标的",
        )
        assert c in visible_queryset(planner1, ProcurementContract)
        assert can_edit(planner1, c)
        assert c not in visible_queryset(planner2, ProcurementContract)
        assert can_edit(info1, c)
        assert not can_edit(planner2, c)

    def test_procurement_plan_rules(self, project, planner1, planner2):
        pp = ProcurementPlan.objects.create(project=project, created_by=planner1)
        assert pp in visible_queryset(planner1, ProcurementPlan)
        assert can_edit(planner1, pp)
        assert can_create(planner1, ProcurementPlan)
        assert pp not in visible_queryset(planner2, ProcurementPlan)
        assert not can_edit(planner2, pp)


class TestUnregisteredModel:
    def test_raises(self, planner1, project):
        with pytest.raises(ValueError):
            visible_queryset(planner1, Project)


class TestResolveResponsiblePlanner:
    def test_planner_default_self(self, planner1):
        assert resolve_responsible_planner(planner1, None) == planner1

    def test_planner_delegate_choice(self, planner1, planner2):
        today = timezone.localdate()
        DelegationGrant.objects.create(
            delegator=planner1,
            delegate=planner2,
            role=DelegationRole.PLANNER,
            start_date=today,
            end_date=today + timedelta(days=3),
            created_by=planner1,
        )
        assert resolve_responsible_planner(planner2, planner1.pk) == planner1

    def test_planner_cannot_pick_arbitrary(self, planner1, planner2):
        from django.core.exceptions import ValidationError

        with pytest.raises(ValidationError):
            resolve_responsible_planner(planner2, planner1.pk)

    def test_info_admin_must_select_planner(self, info1, planner1):
        from django.core.exceptions import ValidationError

        with pytest.raises(ValidationError, match="责任计划员"):
            resolve_responsible_planner(info1, None)
        assert resolve_responsible_planner(info1, planner1.pk) == planner1

    def test_info_admin_cannot_select_non_planner(self, info1, info2):
        from django.core.exceptions import ValidationError

        with pytest.raises(ValidationError):
            resolve_responsible_planner(info1, info2.pk)

    def test_keeper_denied(self, keeper1, planner1):
        from django.core.exceptions import ValidationError

        with pytest.raises(ValidationError):
            resolve_responsible_planner(keeper1, planner1.pk)
