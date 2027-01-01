"""T5e 步骤4：采购计划权限与同一责任计划员链路测试。"""

from __future__ import annotations

from datetime import date, timedelta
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
    PlannerKeeperLink,
    Project,
    ProjectStatus,
)
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan
from apps.procurement.models import ProcurementPlan
from apps.procurement.services.procurement_plan import (
    ProcurementPlanError,
    create_procurement_plan_from_demands,
    get_pending_demand_items,
    mark_completed,
    mark_reported,
    save_plan_allocations,
    update_group_system_no,
    void_plan,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def project_t5e(db):
    return Project.objects.create(project_name="T5E项目", project_code="T5E", status=ProjectStatus.ACTIVE)


def _make_user(username, group_name):
    user = User.objects.create_user(username=username, password="x", is_staff=True)
    user.groups.add(Group.objects.get(name=group_name))
    return user


@pytest.fixture
def planner_a(db):
    return _make_user("t5e_planner_a", "计划员")


@pytest.fixture
def planner_b(db):
    return _make_user("t5e_planner_b", "计划员")


@pytest.fixture
def keeper_a(db):
    return _make_user("t5e_keeper_a", "仓库管理员")


@pytest.fixture
def info_a(db):
    return _make_user("t5e_info_a", "信息管理员")


@pytest.fixture
def team_a(project_t5e):
    from apps.core.models import Team, TeamDiscipline

    return Team.objects.create(project=project_t5e, team_name="土建班", leader="张三", discipline=TeamDiscipline.CIVIL)


@pytest.fixture
def drawing_a(project_t5e):
    from apps.core.models import DrawingInfo

    return DrawingInfo.objects.create(project=project_t5e, drawing_no="DWG-T5E", purpose="主体")


@pytest.fixture
def material_a(db):
    variety = MaterialVariety.objects.create(name="无缝钢管T5E", spec_model="Φ159×6", base_unit="米")
    return variety.concrete_materials.create()


def _submitted_demand(project, team, drawing, material, entered_by, responsible=None, qty=100):
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        submitted_by="张三",
        entered_by=entered_by,
        **({"responsible_planner": responsible} if responsible else {}),
    )
    item = DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=Decimal(qty),
        unit="米",
        need_date=date(2026, 12, 1),
    )
    submit_plan(plan, entered_by)
    return plan, item


def _login(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()


class TestSameResponsibleChain:
    """调整 A：只能汇总同一责任计划员的需求明细（服务层强制）。"""

    def test_create_rejects_other_planner_demands(
        self, project_t5e, team_a, drawing_a, material_a, planner_a, planner_b
    ):
        _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_a)
        with pytest.raises(ProcurementPlanError, match="责任计划员"):
            create_procurement_plan_from_demands(
                project_t5e,
                planner_b,
                [DemandPlanItem.objects.first().pk],
                responsible_planner=planner_b,
            )

    def test_create_with_matching_responsible_ok(self, project_t5e, team_a, drawing_a, material_a, planner_a):
        _, item = _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_a)
        plan = create_procurement_plan_from_demands(project_t5e, planner_a, [item.pk])
        assert plan.responsible_planner_id == planner_a.pk
        assert DocumentOperationRecord.objects.filter(
            model_name="procurement.ProcurementPlan", object_id=plan.pk, action="create"
        ).exists()

    def test_save_allocations_rejects_cross_responsible(
        self, project_t5e, team_a, drawing_a, material_a, planner_a, planner_b
    ):
        _, item_a = _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_a)
        plan_b = ProcurementPlan.objects.create(project=project_t5e, created_by=planner_b)
        with pytest.raises(ProcurementPlanError, match="责任计划员"):
            save_plan_allocations(
                plan_b,
                [
                    {
                        "material_id": material_a.pk,
                        "discipline": "civil",
                        "unit": "米",
                        "remark": "",
                        "allocations": [{"demand_plan_item_id": item_a.pk, "allocated_qty": Decimal("1")}],
                    }
                ],
                planner_b,
            )

    def test_pending_items_filtered_by_responsible(
        self, project_t5e, team_a, drawing_a, material_a, planner_a, planner_b
    ):
        _, item_a = _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_a)
        _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_b)
        rows = get_pending_demand_items(project_t5e, responsible_planner=planner_a)
        assert [r["demand_item"].pk for r in rows] == [item_a.pk]

    def test_append_rejects_cross_responsible(
        self, client, project_t5e, team_a, drawing_a, material_a, planner_a, planner_b
    ):
        """追加来源页只列同责任计划员的需求；跨责任人追加被服务层拒绝。"""
        dp_a, item_a = _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_a)
        # planner_b 自己的需求和草稿计划（第一条已全额纳入，第二条待汇总）
        _dp_b1, item_b = _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_b, qty=50)
        dp_b2, _item_b2 = _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_b, qty=30)
        plan_b = create_procurement_plan_from_demands(project_t5e, planner_b, [item_b.pk])

        _login(client, planner_b, project_t5e)
        # 追加来源页不显示 planner_a 的需求，显示自己的待汇总需求
        resp = client.get(reverse("procurement:plan_add", args=[plan_b.pk]))
        assert resp.status_code == 200
        content = resp.content.decode()
        assert dp_a.plan_no not in content
        assert dp_b2.plan_no in content

        # 强行 POST planner_a 的需求明细被拒绝
        resp = client.post(reverse("procurement:plan_add", args=[plan_b.pk]), {"selected_items": [item_a.pk]})
        assert resp.status_code == 200
        assert "责任计划员" in resp.content.decode()


class TestPlannerIsolationProcurement:
    def test_list_and_detail_isolated(self, client, project_t5e, team_a, drawing_a, material_a, planner_a, planner_b):
        _, item_a = _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_a)
        plan_a = create_procurement_plan_from_demands(project_t5e, planner_a, [item_a.pk])

        _login(client, planner_b, project_t5e)
        content = client.get(reverse("procurement:plan_list")).content.decode()
        assert plan_a.plan_no not in content
        assert client.get(reverse("procurement:plan_detail", args=[plan_a.pk])).status_code == 404
        assert client.get(reverse("procurement:plan_export", args=[plan_a.pk])).status_code == 404

        _login(client, planner_a, project_t5e)
        content = client.get(reverse("procurement:plan_list")).content.decode()
        assert plan_a.plan_no in content
        assert "责任计划员" in content

    def test_write_denied_for_other_planner(
        self, client, project_t5e, team_a, drawing_a, material_a, planner_a, planner_b
    ):
        _, item_a = _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_a)
        plan_a = create_procurement_plan_from_demands(project_t5e, planner_a, [item_a.pk])
        mark_reported(plan_a, user=planner_a)

        _login(client, planner_b, project_t5e)
        assert client.post(reverse("procurement:plan_void", args=[plan_a.pk]), {"reason": "x"}).status_code == 403
        assert client.post(reverse("procurement:plan_complete", args=[plan_a.pk]), {}).status_code == 403
        assert (
            client.post(
                reverse("procurement:plan_update_group_no", args=[plan_a.pk]), {"group_system_no": "J"}
            ).status_code
            == 403
        )

    def test_keeper_linked_and_mapped(self, client, project_t5e, team_a, drawing_a, material_a, planner_a, keeper_a):
        _, item_a = _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_a)
        plan_a = create_procurement_plan_from_demands(project_t5e, planner_a, [item_a.pk])
        mark_reported(plan_a, user=planner_a)

        # 未关联：不可见
        _login(client, keeper_a, project_t5e)
        assert client.get(reverse("procurement:plan_detail", args=[plan_a.pk])).status_code == 404

        # 直属关系：可见
        PlannerKeeperLink.objects.create(planner=planner_a, keeper=keeper_a)
        assert client.get(reverse("procurement:plan_detail", args=[plan_a.pk])).status_code == 200

    def test_keeper_mapped_category_without_link(self, client, project_t5e, team_a, drawing_a, planner_a, keeper_a):
        cat = DictCategory.objects.create(category_code="T5E01", category_name="钢材T5E")
        wh = DictWarehouse.objects.create(project=project_t5e, warehouse_name="T5E库")
        CategoryWarehouseMap.objects.create(project=project_t5e, category=cat, warehouse=wh)
        KeeperWarehouseAssignment.objects.create(keeper=keeper_a, warehouse=wh)
        variety = MaterialVariety.objects.create(name="H型钢T5E", spec_model="200×200", base_unit="kg", category=cat)
        mat = variety.concrete_materials.create()
        _, item = _submitted_demand(project_t5e, team_a, drawing_a, mat, planner_a)
        plan = create_procurement_plan_from_demands(project_t5e, planner_a, [item.pk])
        mark_reported(plan, user=planner_a)

        _login(client, keeper_a, project_t5e)
        assert client.get(reverse("procurement:plan_detail", args=[plan.pk])).status_code == 200
        content = client.get(reverse("procurement:plan_list")).content.decode()
        assert plan.plan_no in content


class TestDelegationProcurement:
    def test_delegate_creates_plan_for_principal(
        self, client, project_t5e, team_a, drawing_a, material_a, planner_a, planner_b
    ):
        today = timezone.localdate()
        DelegationGrant.objects.create(
            delegator=planner_a,
            delegate=planner_b,
            role=DelegationRole.PLANNER,
            start_date=today,
            end_date=today + timedelta(days=2),
            created_by=planner_a,
        )
        _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_a)

        _login(client, planner_b, project_t5e)
        # 默认（自己）看不到 planner_a 的需求
        resp = client.get(reverse("procurement:plan_new"))
        assert resp.status_code == 200
        # 选择"代 planner_a 办理"后列出他的需求
        resp = client.get(reverse("procurement:plan_new") + f"?responsible_id={planner_a.pk}")
        assert resp.status_code == 200

        item = DemandPlanItem.objects.first()
        resp = client.post(
            reverse("procurement:plan_new"),
            {"selected_items": [item.pk], "responsible_planner_id": str(planner_a.pk)},
        )
        assert resp.status_code == 302
        resp = client.post(resp.url, {})
        plan = ProcurementPlan.objects.get()
        assert plan.responsible_planner_id == planner_a.pk
        assert plan.created_by_id == planner_b.pk

    def test_delegate_cannot_pick_non_principal(self, client, project_t5e, planner_a, planner_b):
        _login(client, planner_b, project_t5e)
        resp = client.get(reverse("procurement:plan_new") + f"?responsible_id={planner_a.pk}")
        assert resp.status_code == 200
        assert "代办授权" in resp.content.decode()


class TestOperationRecordsProcurement:
    def test_status_operations_recorded(self, project_t5e, team_a, drawing_a, material_a, planner_a):
        _, item = _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_a)
        plan = create_procurement_plan_from_demands(project_t5e, planner_a, [item.pk])
        mark_reported(plan, group_system_no="JT-T5E", user=planner_a)
        update_group_system_no(plan, "JT-T5E2", planner_a)
        mark_completed(plan, user=planner_a)
        actions = set(
            DocumentOperationRecord.objects.filter(
                model_name="procurement.ProcurementPlan", object_id=plan.pk
            ).values_list("action", flat=True)
        )
        assert {"create", "report", "update_group_no", "complete"} <= actions

    def test_void_recorded(self, project_t5e, team_a, drawing_a, material_a, planner_a):
        _, item = _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_a)
        plan = create_procurement_plan_from_demands(project_t5e, planner_a, [item.pk])
        mark_reported(plan, user=planner_a)
        void_plan(plan, "取消采购", planner_a)
        assert DocumentOperationRecord.objects.filter(
            model_name="procurement.ProcurementPlan", object_id=plan.pk, action="void"
        ).exists()


class TestDuplicateGroupNoMessage:
    def test_message_includes_responsible(self, project_t5e, team_a, drawing_a, material_a, planner_a):
        _, item1 = _submitted_demand(project_t5e, team_a, drawing_a, material_a, planner_a, qty=10)
        variety2 = MaterialVariety.objects.create(name="钢板T5E", spec_model="10mm", base_unit="kg")
        mat2 = variety2.concrete_materials.create()
        _, item2 = _submitted_demand(project_t5e, team_a, drawing_a, mat2, planner_a, qty=20)
        p1 = create_procurement_plan_from_demands(project_t5e, planner_a, [item1.pk])
        p2 = create_procurement_plan_from_demands(project_t5e, planner_a, [item2.pk])
        mark_reported(p1, group_system_no="JT-DUP", user=planner_a)
        with pytest.raises(ProcurementPlanError) as ei:
            mark_reported(p2, group_system_no="JT-DUP", user=planner_a)
        msg = str(ei.value)
        assert p1.plan_no in msg
        assert planner_a.username in msg
