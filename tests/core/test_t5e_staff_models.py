"""T5e 步骤1：人员关系模型测试。

覆盖：直属关系、库别分管、分类→库别映射、代办授权、移交记录、单据操作记录、
三种单据的责任计划员字段（含创建时默认回落到实际操作人）。
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import timezone

from apps.core.models import (
    CategoryWarehouseMap,
    DelegationGrant,
    DelegationRole,
    DictCategory,
    DictWarehouse,
    DocumentOperationRecord,
    KeeperWarehouseAssignment,
    PlannerKeeperLink,
    Project,
    ProjectStatus,
    ResponsibilityTransferLog,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def project():
    return Project.objects.create(project_name="测试项目", project_code="P001", status=ProjectStatus.ACTIVE)


@pytest.fixture
def project2():
    return Project.objects.create(project_name="测试项目2", project_code="P002", status=ProjectStatus.ACTIVE)


def _make_user(username, group_name=None):
    user = User.objects.create_user(username=username, password="x")
    if group_name:
        user.groups.add(Group.objects.get(name=group_name))
    return user


@pytest.fixture
def planner():
    return _make_user("p1", "计划员")


@pytest.fixture
def planner2():
    return _make_user("p2", "计划员")


@pytest.fixture
def keeper():
    return _make_user("k1", "仓库管理员")


@pytest.fixture
def keeper2():
    return _make_user("k2", "仓库管理员")


@pytest.fixture
def info_admin():
    return _make_user("i1", "信息管理员")


@pytest.fixture
def warehouse(project):
    return DictWarehouse.objects.create(project=project, warehouse_name="一号库")


@pytest.fixture
def warehouse2(project):
    return DictWarehouse.objects.create(project=project, warehouse_name="二号库")


class TestPlannerKeeperLink:
    def test_create_ok(self, planner, keeper):
        link = PlannerKeeperLink.objects.create(planner=planner, keeper=keeper)
        assert link.pk is not None

    def test_duplicate_rejected(self, planner, keeper):
        PlannerKeeperLink.objects.create(planner=planner, keeper=keeper)
        with pytest.raises(IntegrityError):
            PlannerKeeperLink.objects.create(planner=planner, keeper=keeper)

    def test_planner_must_be_in_planner_group(self, keeper, info_admin):
        with pytest.raises(ValidationError, match="计划员"):
            PlannerKeeperLink.objects.create(planner=info_admin, keeper=keeper)

    def test_keeper_must_be_in_keeper_group(self, planner, info_admin):
        with pytest.raises(ValidationError, match="仓库管理员"):
            PlannerKeeperLink.objects.create(planner=planner, keeper=info_admin)

    def test_same_user_rejected(self, planner):
        planner.groups.add(Group.objects.get(name="仓库管理员"))
        with pytest.raises(ValidationError):
            PlannerKeeperLink.objects.create(planner=planner, keeper=planner)


class TestKeeperWarehouseAssignment:
    def test_create_ok(self, keeper, warehouse):
        KeeperWarehouseAssignment.objects.create(keeper=keeper, warehouse=warehouse)

    def test_one_warehouse_one_keeper(self, keeper, keeper2, warehouse):
        KeeperWarehouseAssignment.objects.create(keeper=keeper, warehouse=warehouse)
        with pytest.raises(IntegrityError):
            KeeperWarehouseAssignment.objects.create(keeper=keeper2, warehouse=warehouse)

    def test_one_keeper_multiple_warehouses(self, keeper, warehouse, warehouse2):
        KeeperWarehouseAssignment.objects.create(keeper=keeper, warehouse=warehouse)
        KeeperWarehouseAssignment.objects.create(keeper=keeper, warehouse=warehouse2)
        assert KeeperWarehouseAssignment.objects.filter(keeper=keeper).count() == 2

    def test_keeper_must_be_in_keeper_group(self, info_admin, warehouse):
        with pytest.raises(ValidationError, match="仓库管理员"):
            KeeperWarehouseAssignment.objects.create(keeper=info_admin, warehouse=warehouse)


class TestCategoryWarehouseMap:
    def test_create_ok(self, project, warehouse):
        cat = DictCategory.objects.create(category_code="01", category_name="钢材")
        CategoryWarehouseMap.objects.create(project=project, category=cat, warehouse=warehouse)

    def test_unique_per_project_category(self, project, warehouse, warehouse2):
        cat = DictCategory.objects.create(category_code="01", category_name="钢材")
        CategoryWarehouseMap.objects.create(project=project, category=cat, warehouse=warehouse)
        with pytest.raises(IntegrityError):
            CategoryWarehouseMap.objects.create(project=project, category=cat, warehouse=warehouse2)

    def test_same_category_different_project(self, project, project2, warehouse):
        cat = DictCategory.objects.create(category_code="01", category_name="钢材")
        wh2 = DictWarehouse.objects.create(project=project2, warehouse_name="P2库")
        CategoryWarehouseMap.objects.create(project=project, category=cat, warehouse=warehouse)
        CategoryWarehouseMap.objects.create(project=project2, category=cat, warehouse=wh2)

    def test_warehouse_must_belong_to_project(self, project, project2):
        cat = DictCategory.objects.create(category_code="01", category_name="钢材")
        wh2 = DictWarehouse.objects.create(project=project2, warehouse_name="P2库")
        with pytest.raises(ValidationError, match="项目"):
            CategoryWarehouseMap.objects.create(project=project, category=cat, warehouse=wh2)


class TestDelegationGrant:
    def test_create_ok(self, planner, planner2):
        g = DelegationGrant.objects.create(
            delegator=planner,
            delegate=planner2,
            role=DelegationRole.PLANNER,
            start_date=timezone.localdate(),
            end_date=timezone.localdate() + timedelta(days=7),
            created_by=planner,
        )
        assert g.pk is not None

    def test_self_delegation_rejected(self, planner):
        with pytest.raises(ValidationError, match="本人"):
            DelegationGrant.objects.create(
                delegator=planner,
                delegate=planner,
                role=DelegationRole.PLANNER,
                start_date=timezone.localdate(),
                end_date=timezone.localdate() + timedelta(days=7),
                created_by=planner,
            )

    def test_delegate_must_be_same_role(self, planner, info_admin):
        with pytest.raises(ValidationError, match="用户组"):
            DelegationGrant.objects.create(
                delegator=planner,
                delegate=info_admin,
                role=DelegationRole.PLANNER,
                start_date=timezone.localdate(),
                end_date=timezone.localdate() + timedelta(days=7),
                created_by=planner,
            )

    def test_delegator_must_be_same_role(self, planner, keeper):
        with pytest.raises(ValidationError, match="用户组"):
            DelegationGrant.objects.create(
                delegator=keeper,
                delegate=planner,
                role=DelegationRole.PLANNER,
                start_date=timezone.localdate(),
                end_date=timezone.localdate() + timedelta(days=7),
                created_by=planner,
            )

    def test_invalid_date_range(self, planner, planner2):
        today = timezone.localdate()
        with pytest.raises(ValidationError):
            DelegationGrant.objects.create(
                delegator=planner,
                delegate=planner2,
                role=DelegationRole.PLANNER,
                start_date=today + timedelta(days=5),
                end_date=today,
                created_by=planner,
            )

    def test_is_active_on_boundaries(self, planner, planner2):
        today = timezone.localdate()
        g = DelegationGrant.objects.create(
            delegator=planner,
            delegate=planner2,
            role=DelegationRole.PLANNER,
            start_date=today,
            end_date=today + timedelta(days=3),
            created_by=planner,
        )
        assert not g.is_active_on(today - timedelta(days=1))
        assert g.is_active_on(today)
        assert g.is_active_on(today + timedelta(days=3))
        assert not g.is_active_on(today + timedelta(days=4))

    def test_end_early(self, planner, planner2):
        today = timezone.localdate()
        g = DelegationGrant.objects.create(
            delegator=planner,
            delegate=planner2,
            role=DelegationRole.PLANNER,
            start_date=today - timedelta(days=2),
            end_date=today + timedelta(days=5),
            created_by=planner,
        )
        g.end_early(today)
        g.refresh_from_db()
        assert g.actual_end_date == today
        assert g.is_active_on(today)
        assert not g.is_active_on(today + timedelta(days=1))

    def test_end_early_before_start_rejected(self, planner, planner2):
        today = timezone.localdate()
        g = DelegationGrant.objects.create(
            delegator=planner,
            delegate=planner2,
            role=DelegationRole.PLANNER,
            start_date=today,
            end_date=today + timedelta(days=5),
            created_by=planner,
        )
        with pytest.raises(ValidationError):
            g.end_early(today - timedelta(days=1))


class TestResponsibilityTransferLog:
    def _make(self, planner, planner2):
        return ResponsibilityTransferLog.objects.create(
            from_user=planner,
            to_user=planner2,
            model_name="planning.DemandPlan",
            object_id=1,
            object_repr="需求计划 XQ000001",
            transferred_by=planner,
        )

    def test_create_ok(self, planner, planner2):
        log = self._make(planner, planner2)
        assert log.pk is not None

    def test_cannot_modify(self, planner, planner2):
        log = self._make(planner, planner2)
        log.reason = "改一下"
        with pytest.raises(PermissionError):
            log.save()

    def test_cannot_delete(self, planner, planner2):
        log = self._make(planner, planner2)
        with pytest.raises(PermissionError):
            log.delete()

    def test_queryset_update_delete_blocked(self, planner, planner2):
        self._make(planner, planner2)
        with pytest.raises(PermissionError):
            ResponsibilityTransferLog.objects.update(reason="x")
        with pytest.raises(PermissionError):
            ResponsibilityTransferLog.objects.all().delete()


class TestDocumentOperationRecord:
    def test_create_ok(self, planner):
        rec = DocumentOperationRecord.objects.create(
            model_name="planning.DemandPlan", object_id=1, user=planner, action="create"
        )
        assert rec.pk is not None

    def test_cannot_modify_or_delete(self, planner):
        rec = DocumentOperationRecord.objects.create(
            model_name="planning.DemandPlan", object_id=1, user=planner, action="create"
        )
        rec.action = "edit"
        with pytest.raises(PermissionError):
            rec.save()
        with pytest.raises(PermissionError):
            rec.delete()
        with pytest.raises(PermissionError):
            DocumentOperationRecord.objects.all().delete()


class TestResponsiblePlannerFields:
    """三种单据的责任计划员字段：显式指定保留，缺省回落到实际操作人。"""

    def _demand_plan(self, project, user, responsible=None):
        from apps.core.models import Team
        from apps.planning.models import DemandPlan

        team = Team.objects.create(project=project, team_name="班组", leader="张三")
        kwargs = {}
        if responsible is not None:
            kwargs["responsible_planner"] = responsible
        return DemandPlan.objects.create(project=project, team=team, submitted_by="张三", entered_by=user, **kwargs)

    def test_demand_plan_fallback_to_entered_by(self, project, planner):
        plan = self._demand_plan(project, planner)
        assert plan.responsible_planner_id == planner.pk

    def test_demand_plan_explicit_responsible_kept(self, project, planner, info_admin):
        plan = self._demand_plan(project, info_admin, responsible=planner)
        assert plan.responsible_planner_id == planner.pk
        assert plan.entered_by_id == info_admin.pk

    def test_procurement_plan_fallback(self, project, planner):
        from apps.procurement.models import ProcurementPlan

        pp = ProcurementPlan.objects.create(project=project, created_by=planner)
        assert pp.responsible_planner_id == planner.pk

    def test_contract_fallback(self, project, planner):
        from apps.core.models import Supplier, SupplierStatus
        from apps.procurement.models import ProcurementContract, ProcurementSource

        supplier = Supplier.objects.create(supplier_name="供应商", status=SupplierStatus.QUALIFIED)
        c = ProcurementContract.objects.create(
            project=project,
            created_by=planner,
            supplier=supplier,
            procurement_source=ProcurementSource.PROJECT_SELF,
            contract_subject="标的",
        )
        assert c.responsible_planner_id == planner.pk

    def test_verbose_names(self):
        from apps.planning.models import DemandPlan
        from apps.procurement.models import ProcurementContract, ProcurementPlan

        assert DemandPlan._meta.get_field("entered_by").verbose_name == "实际操作人"
        assert ProcurementPlan._meta.get_field("created_by").verbose_name == "实际操作人"
        assert ProcurementContract._meta.get_field("created_by").verbose_name == "实际操作人"
        assert DemandPlan._meta.get_field("responsible_planner").verbose_name == "责任计划员"


class TestStaffServices:
    def test_linked_ids(self, planner, planner2, keeper, keeper2):
        from apps.core.services.staff import linked_keeper_ids, linked_planner_ids

        PlannerKeeperLink.objects.create(planner=planner, keeper=keeper)
        PlannerKeeperLink.objects.create(planner=planner, keeper=keeper2)
        PlannerKeeperLink.objects.create(planner=planner2, keeper=keeper)
        assert linked_keeper_ids(planner) == {keeper.pk, keeper2.pk}
        assert linked_planner_ids(keeper) == {planner.pk, planner2.pk}
        assert linked_keeper_ids(keeper) == set()

    def test_assigned_warehouses(self, keeper, warehouse, warehouse2):
        from apps.core.services.staff import assigned_warehouse_ids

        KeeperWarehouseAssignment.objects.create(keeper=keeper, warehouse=warehouse)
        KeeperWarehouseAssignment.objects.create(keeper=keeper, warehouse=warehouse2)
        assert assigned_warehouse_ids(keeper) == {warehouse.pk, warehouse2.pk}

    def test_resolve_nearest_category(self, project, warehouse, warehouse2):
        from apps.core.services.staff import resolve_warehouse_for_category

        parent = DictCategory.objects.create(category_code="01", category_name="钢材")
        child = DictCategory.objects.create(category_code="0101", category_name="螺纹钢", parent=parent)
        grandchild = DictCategory.objects.create(category_code="010101", category_name="HRB400", parent=child)
        CategoryWarehouseMap.objects.create(project=project, category=parent, warehouse=warehouse)
        CategoryWarehouseMap.objects.create(project=project, category=child, warehouse=warehouse2)

        assert resolve_warehouse_for_category(grandchild, project) == warehouse2
        assert resolve_warehouse_for_category(parent, project) == warehouse

    def test_resolve_none_when_unmapped(self, project, warehouse):
        from apps.core.services.staff import resolve_warehouse_for_category

        cat = DictCategory.objects.create(category_code="02", category_name="水泥")
        assert resolve_warehouse_for_category(cat, project) is None
        assert resolve_warehouse_for_category(None, project) is None

    def test_mapped_category_ids_includes_descendants(self, keeper, project, warehouse):
        from apps.core.services.staff import mapped_category_ids_for_keeper

        parent = DictCategory.objects.create(category_code="01", category_name="钢材")
        child = DictCategory.objects.create(category_code="0101", category_name="螺纹钢", parent=parent)
        other = DictCategory.objects.create(category_code="02", category_name="水泥")
        CategoryWarehouseMap.objects.create(project=project, category=parent, warehouse=warehouse)
        KeeperWarehouseAssignment.objects.create(keeper=keeper, warehouse=warehouse)

        ids = mapped_category_ids_for_keeper(keeper)
        assert parent.pk in ids
        assert child.pk in ids
        assert other.pk not in ids

    def test_active_delegation_principals(self, planner, planner2, keeper, keeper2):
        from apps.core.services.staff import active_delegation_principal_ids

        today = timezone.localdate()
        DelegationGrant.objects.create(
            delegator=planner,
            delegate=planner2,
            role=DelegationRole.PLANNER,
            start_date=today - timedelta(days=1),
            end_date=today + timedelta(days=1),
            created_by=planner,
        )
        expired = DelegationGrant.objects.create(
            delegator=keeper,
            delegate=keeper2,
            role=DelegationRole.KEEPER,
            start_date=today - timedelta(days=10),
            end_date=today - timedelta(days=5),
            created_by=keeper,
        )
        assert active_delegation_principal_ids(planner2) == {planner.pk}
        assert active_delegation_principal_ids(keeper2) == set()
        # 指定日期判断
        assert active_delegation_principal_ids(keeper2, on_date=today - timedelta(days=7)) == {keeper.pk}
        # 提前结束后失效
        expired.end_early(today - timedelta(days=8))
        assert active_delegation_principal_ids(keeper2, on_date=today - timedelta(days=7)) == set()


class TestUnmappedCategoryReport:
    def _make_material(self, category):
        from apps.core.models import MaterialVariety

        variety = MaterialVariety.objects.create(
            name=f"物资{category.category_code}", spec_model="规格1", base_unit="个", category=category
        )
        return variety.concrete_materials.create()

    def test_report_lists_unmapped_only(self, project, warehouse):
        from apps.core.services.staff import unmapped_category_report

        mapped_parent = DictCategory.objects.create(category_code="01", category_name="钢材")
        mapped_child = DictCategory.objects.create(category_code="0101", category_name="螺纹钢", parent=mapped_parent)
        unmapped = DictCategory.objects.create(category_code="02", category_name="水泥")
        CategoryWarehouseMap.objects.create(project=project, category=mapped_parent, warehouse=warehouse)

        self._make_material(mapped_child)
        self._make_material(unmapped)

        report = unmapped_category_report()
        rows = {r["category"].pk: r for r in report[project.pk]["rows"]}
        assert unmapped.pk in rows
        assert rows[unmapped.pk]["material_count"] == 1
        assert mapped_child.pk not in rows
        assert mapped_parent.pk not in rows

    def test_report_no_category_materials(self, project, warehouse):
        from apps.core.models import MaterialVariety
        from apps.core.services.staff import unmapped_category_report

        variety = MaterialVariety.objects.create(name="散材", spec_model="无", base_unit="个")
        variety.concrete_materials.create()
        report = unmapped_category_report()
        assert report[project.pk]["no_category_count"] == 1


@pytest.fixture
def superuser(db):
    return User.objects.create_superuser(username="admin_su", password="x", email="su@test.com")


ADMIN_URLS = [
    "/admin/core/plannerkeeperlink/",
    "/admin/core/keeperwarehouseassignment/",
    "/admin/core/categorywarehousemap/",
    "/admin/core/delegationgrant/",
    "/admin/core/responsibilitytransferlog/",
    "/admin/core/documentoperationrecord/",
]


class TestStaffAdmin:
    @pytest.mark.parametrize("url", ADMIN_URLS)
    def test_superuser_can_access(self, client, superuser, url):
        client.force_login(superuser)
        assert client.get(url).status_code == 200

    @pytest.mark.parametrize("url", ADMIN_URLS)
    @pytest.mark.parametrize("group", ["计划员", "信息管理员", "仓库管理员", "部门主管"])
    def test_non_superuser_denied(self, client, url, group, db):
        user = _make_user(f"staff_{group}", group)
        user.is_staff = True
        user.save()
        client.force_login(user)
        resp = client.get(url)
        assert resp.status_code in (302, 403)

    def test_unmapped_report_shown(self, client, superuser, project, warehouse):
        from apps.core.models import MaterialVariety

        client.force_login(superuser)

        unmapped = DictCategory.objects.create(category_code="02", category_name="水泥")
        variety = MaterialVariety.objects.create(
            name="硅酸盐水泥", spec_model="P.O42.5", base_unit="吨", category=unmapped
        )
        variety.concrete_materials.create()

        resp = client.get("/admin/core/categorywarehousemap/")
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "未映射库别的分类" in content
        assert "水泥" in content

    def test_transfer_log_readonly_in_admin(self, client, superuser, planner, planner2):
        client.force_login(superuser)
        log = ResponsibilityTransferLog.objects.create(
            from_user=planner,
            to_user=planner2,
            model_name="planning.DemandPlan",
            object_id=1,
            object_repr="需求计划 XQ000001",
            transferred_by=superuser,
        )
        resp = client.get(f"/admin/core/responsibilitytransferlog/{log.pk}/change/")
        assert resp.status_code == 200
        resp = client.get("/admin/core/responsibilitytransferlog/add/")
        assert resp.status_code in (302, 403)


class TestMultiAssignmentAndUnion:
    """T5e 关系确认：一名仓库管理员可分管多个库别；计划员与仓库管理员多对多；
    后台可正常录入；可见范围取并集。"""

    def test_admin_can_create_links(self, client, superuser, planner, keeper):
        client.force_login(superuser)
        resp = client.post("/admin/core/plannerkeeperlink/add/", {"planner": planner.pk, "keeper": keeper.pk})
        assert resp.status_code == 302
        assert PlannerKeeperLink.objects.filter(planner=planner, keeper=keeper).exists()

    def test_admin_can_assign_multiple_warehouses_to_one_keeper(self, client, superuser, keeper, warehouse, warehouse2):
        client.force_login(superuser)
        resp = client.post(
            "/admin/core/keeperwarehouseassignment/add/", {"keeper": keeper.pk, "warehouse": warehouse.pk}
        )
        assert resp.status_code == 302
        resp = client.post(
            "/admin/core/keeperwarehouseassignment/add/", {"keeper": keeper.pk, "warehouse": warehouse2.pk}
        )
        assert resp.status_code == 302
        assert KeeperWarehouseAssignment.objects.filter(keeper=keeper).count() == 2

    def test_admin_can_link_one_keeper_to_multiple_planners(self, client, superuser, planner, planner2, keeper):
        client.force_login(superuser)
        for p in (planner, planner2):
            resp = client.post("/admin/core/plannerkeeperlink/add/", {"planner": p.pk, "keeper": keeper.pk})
            assert resp.status_code == 302
        assert PlannerKeeperLink.objects.filter(keeper=keeper).count() == 2

    def test_visibility_union_of_two_planners(self, project, planner, planner2, keeper):
        """仓库管理员可见范围 = 所有直属计划员单据的并集。"""
        from datetime import date as _date
        from decimal import Decimal as _D

        from apps.core.models import MaterialVariety, Team
        from apps.core.services.access import visible_queryset
        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan

        team = Team.objects.create(project=project, team_name="并集班组", leader="张三")
        variety = MaterialVariety.objects.create(name="并集钢管", spec_model="Φ1", base_unit="米")
        mat = variety.concrete_materials.create()
        PlannerKeeperLink.objects.create(planner=planner, keeper=keeper)
        PlannerKeeperLink.objects.create(planner=planner2, keeper=keeper)

        plans = []
        for owner in (planner, planner2):
            p = DemandPlan.objects.create(
                project=project, team=team, submitted_by="张三", usage_location="主体", entered_by=owner
            )
            DemandPlanItem.objects.create(
                demand_plan=p, line_no=1, material=mat, qty=_D(1), unit="米", need_date=_date(2026, 12, 1)
            )
            submit_plan(p, owner)
            plans.append(p)

        visible = set(visible_queryset(keeper, DemandPlan).values_list("pk", flat=True))
        assert {p.pk for p in plans} <= visible

    def test_visibility_union_of_two_warehouses(self, project, planner, keeper, warehouse, warehouse2):
        """分管多个库别时，可见范围 = 各库别映射分类物资单据的并集。"""
        from datetime import date as _date
        from decimal import Decimal as _D

        from apps.core.models import MaterialVariety, Team
        from apps.core.services.access import visible_queryset
        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan

        cat_a = DictCategory.objects.create(category_code="UA", category_name="钢材A")
        cat_b = DictCategory.objects.create(category_code="UB", category_name="水泥B")
        CategoryWarehouseMap.objects.create(project=project, category=cat_a, warehouse=warehouse)
        CategoryWarehouseMap.objects.create(project=project, category=cat_b, warehouse=warehouse2)
        KeeperWarehouseAssignment.objects.create(keeper=keeper, warehouse=warehouse)
        KeeperWarehouseAssignment.objects.create(keeper=keeper, warehouse=warehouse2)

        team = Team.objects.create(project=project, team_name="并集班组2", leader="李四")
        plans = []
        for name, cat in (("并集A", cat_a), ("并集B", cat_b)):
            variety = MaterialVariety.objects.create(name=name, spec_model="S1", base_unit="个", category=cat)
            mat = variety.concrete_materials.create()
            p = DemandPlan.objects.create(
                project=project, team=team, submitted_by="李四", usage_location="主体", entered_by=planner
            )
            DemandPlanItem.objects.create(
                demand_plan=p, line_no=1, material=mat, qty=_D(1), unit="个", need_date=_date(2026, 12, 1)
            )
            submit_plan(p, planner)
            plans.append(p)

        visible = set(visible_queryset(keeper, DemandPlan).values_list("pk", flat=True))
        assert {p.pk for p in plans} <= visible
