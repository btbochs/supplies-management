"""T5e 步骤3：需求计划按责任归属的可见/可改测试。

覆盖：两名计划员互不可见、直属仓库管理员（不含草稿）、信息管理员代录必选责任计划员、
代办"代某人办理"、重报继承责任人、集团编号重复提示含责任人、操作记录（经手）、
筛选取值走可见范围、责任计划员列筛选。
"""

from __future__ import annotations

from datetime import date, timedelta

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
    PlannerKeeperLink,
)
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan

pytestmark = pytest.mark.django_db


@pytest.fixture
def planner2(db):
    user = User.objects.create_user(username="test_planner2_t5e", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def keeper2(db):
    user = User.objects.create_user(username="test_keeper2_t5e", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="仓库管理员"))
    return user


def _login(client, user, project):
    client.force_login(user)
    session = client.session
    session["current_project_id"] = project.id
    session.save()


def _post_data(team, drawing, material, **extra):
    data = {
        "team_id": str(team.pk),
        "drawing_id": str(drawing.pk),
        "usage_location": "",
        "submitted_by": "王五",
        "action": "save_draft",
        "material_id": [str(material.pk)],
        "item_qty": ["10"],
        "item_unit": ["米"],
        "item_need_date": ["2026-12-01"],
    }
    data.update({k: v for k, v in extra.items() if v is not None})
    return data


class TestPlannerIsolation:
    def test_list_only_shows_own(
        self, client, planner_user, planner2, project, submitted_plan, team, drawing, material
    ):
        other = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="赵六", entered_by=planner2
        )
        DemandPlanItem.objects.create(
            demand_plan=other, line_no=1, material=material, qty=1, unit="米", need_date=date(2026, 12, 1)
        )

        _login(client, planner_user, project)
        content = client.get(reverse("planning:demand_plan_list")).content.decode()
        assert submitted_plan.plan_no in content
        assert other.plan_no not in content

        _login(client, planner2, project)
        content = client.get(reverse("planning:demand_plan_list")).content.decode()
        assert other.plan_no in content
        assert submitted_plan.plan_no not in content

    def test_detail_404_for_other_planner(self, client, planner2, project, submitted_plan):
        _login(client, planner2, project)
        resp = client.get(reverse("planning:demand_plan_detail", args=[submitted_plan.pk]))
        assert resp.status_code == 404

    def test_write_operations_denied_for_other_planner(self, client, planner2, project, submitted_plan):
        _login(client, planner2, project)
        resp = client.post(
            reverse("planning:demand_plan_update_group_no", args=[submitted_plan.pk]),
            {"group_system_demand_no": "JT-X"},
        )
        assert resp.status_code == 403
        resp = client.get(reverse("planning:demand_plan_cancel", args=[submitted_plan.pk]))
        assert resp.status_code == 403
        resp = client.get(reverse("planning:demand_plan_resubmit", args=[submitted_plan.pk]))
        assert resp.status_code == 403

    def test_list_shows_responsible_column(self, client, planner_user, project, submitted_plan):
        _login(client, planner_user, project)
        content = client.get(reverse("planning:demand_plan_list")).content.decode()
        assert "责任计划员" in content
        assert planner_user.username in content

    def test_filter_by_responsible(
        self, client, planner_user, planner2, project, team, drawing, material, submitted_plan
    ):
        other = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="赵六", entered_by=planner2
        )
        DemandPlanItem.objects.create(
            demand_plan=other, line_no=1, material=material, qty=1, unit="米", need_date=date(2026, 12, 1)
        )
        # 信息管理员可见全部，用责任计划员筛选
        info = User.objects.create_user(username="info_filter_t5e", password="x", is_staff=True)
        info.groups.add(Group.objects.get(name="信息管理员"))
        _login(client, info, project)
        content = client.get(reverse("planning:demand_plan_list") + f"?responsible_id={planner2.pk}").content.decode()
        # 表格行（链接）只包含筛选命中的计划；筛选面板里会出现全部选项，不能用编号全文断言
        assert f"/planning/demand-plan/{other.pk}/" in content
        assert f"/planning/demand-plan/{submitted_plan.pk}/" not in content

    def test_filter_options_responsible_scoped(
        self, client, planner_user, planner2, project, team, drawing, material, submitted_plan
    ):
        DemandPlan.objects.create(project=project, team=team, drawing=drawing, submitted_by="赵六", entered_by=planner2)
        _login(client, planner_user, project)
        resp = client.get("/planning/api/demand-filter-options/?column=responsible_id")
        values = [v["value"] for v in resp.json()["values"]]
        assert str(planner_user.pk) in values
        assert str(planner2.pk) not in values


class TestKeeperRules:
    def test_keeper_sees_linked_no_draft(self, client, planner_user, keeper_user, project, team, drawing, material):
        PlannerKeeperLink.objects.create(planner=planner_user, keeper=keeper_user)
        submitted = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=submitted, line_no=1, material=material, qty=1, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(submitted, planner_user)
        draft = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner_user
        )

        _login(client, keeper_user, project)
        content = client.get(reverse("planning:demand_plan_list")).content.decode()
        assert submitted.plan_no in content
        assert draft.plan_no not in content
        # 详情页：草稿不可见
        assert client.get(reverse("planning:demand_plan_detail", args=[draft.pk])).status_code == 404
        assert client.get(reverse("planning:demand_plan_detail", args=[submitted.pk])).status_code == 200

    def test_keeper_unlinked_denied(self, client, keeper_user, project, submitted_plan):
        _login(client, keeper_user, project)
        assert client.get(reverse("planning:demand_plan_detail", args=[submitted_plan.pk])).status_code == 404
        content = client.get(reverse("planning:demand_plan_list")).content.decode()
        assert submitted_plan.plan_no not in content

    def test_keeper_sees_mapped_category_docs(self, client, planner_user, keeper2, project, team, drawing, db):
        from apps.core.models import MaterialVariety

        cat = DictCategory.objects.create(category_code="01", category_name="钢材")
        wh = DictWarehouse.objects.create(project=project, warehouse_name="一号库")
        CategoryWarehouseMap.objects.create(project=project, category=cat, warehouse=wh)
        KeeperWarehouseAssignment.objects.create(keeper=keeper2, warehouse=wh)
        variety = MaterialVariety.objects.create(name="角钢", spec_model="L50×5", base_unit="kg", category=cat)
        mat = variety.concrete_materials.create()

        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=mat, qty=1, unit="kg", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, planner_user)

        _login(client, keeper2, project)
        content = client.get(reverse("planning:demand_plan_list")).content.decode()
        assert plan.plan_no in content
        assert client.get(reverse("planning:demand_plan_detail", args=[plan.pk])).status_code == 200

    def test_two_keepers_isolated(
        self, client, planner_user, planner2, keeper_user, keeper2, project, team, drawing, material
    ):
        PlannerKeeperLink.objects.create(planner=planner_user, keeper=keeper_user)
        PlannerKeeperLink.objects.create(planner=planner2, keeper=keeper2)
        p1 = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=p1, line_no=1, material=material, qty=1, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(p1, planner_user)
        p2 = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner2
        )
        DemandPlanItem.objects.create(
            demand_plan=p2, line_no=1, material=material, qty=1, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(p2, planner2)

        _login(client, keeper_user, project)
        content = client.get(reverse("planning:demand_plan_list")).content.decode()
        assert p1.plan_no in content
        assert p2.plan_no not in content


class TestResponsibleSelectionOnCreate:
    def test_info_admin_must_select(self, client, info_admin_user, project, team, drawing, material):
        _login(client, info_admin_user, project)
        resp = client.post(reverse("planning:demand_plan_new"), _post_data(team, drawing, material))
        assert DemandPlan.objects.count() == 0
        content = resp.content.decode()
        assert "必须选择责任计划员" in content

    def test_info_admin_creates_for_planner(
        self, client, info_admin_user, planner_user, project, team, drawing, material
    ):
        _login(client, info_admin_user, project)
        resp = client.post(
            reverse("planning:demand_plan_new"),
            _post_data(team, drawing, material, responsible_planner_id=str(planner_user.pk)),
        )
        assert resp.status_code == 302
        plan = DemandPlan.objects.get()
        assert plan.responsible_planner_id == planner_user.pk
        assert plan.entered_by_id == info_admin_user.pk
        # 责任计划员可编辑
        _login(client, planner_user, project)
        assert client.get(reverse("planning:demand_plan_edit", args=[plan.pk])).status_code == 200

    def test_info_admin_cannot_select_non_planner(
        self, client, info_admin_user, keeper_user, project, team, drawing, material
    ):
        _login(client, info_admin_user, project)
        resp = client.post(
            reverse("planning:demand_plan_new"),
            _post_data(team, drawing, material, responsible_planner_id=str(keeper_user.pk)),
        )
        assert DemandPlan.objects.count() == 0
        assert "计划员用户组" in resp.content.decode()

    def test_planner_default_self(self, client, planner_user, project, team, drawing, material):
        _login(client, planner_user, project)
        resp = client.post(reverse("planning:demand_plan_new"), _post_data(team, drawing, material))
        assert resp.status_code == 302
        plan = DemandPlan.objects.get()
        assert plan.responsible_planner_id == planner_user.pk

    def test_planner_cannot_pick_other(self, client, planner_user, planner2, project, team, drawing, material):
        _login(client, planner_user, project)
        resp = client.post(
            reverse("planning:demand_plan_new"),
            _post_data(team, drawing, material, responsible_planner_id=str(planner2.pk)),
        )
        assert DemandPlan.objects.count() == 0
        assert "代办授权" in resp.content.decode()

    def test_delegate_creates_for_principal(self, client, planner_user, planner2, project, team, drawing, material):
        today = timezone.localdate()
        DelegationGrant.objects.create(
            delegator=planner_user,
            delegate=planner2,
            role=DelegationRole.PLANNER,
            start_date=today,
            end_date=today + timedelta(days=3),
            created_by=planner_user,
        )
        _login(client, planner2, project)
        # 新建页出现"代某人办理"选项
        content = client.get(reverse("planning:demand_plan_new")).content.decode()
        assert f"代 {planner_user.username} 办理" in content

        resp = client.post(
            reverse("planning:demand_plan_new"),
            _post_data(team, drawing, material, responsible_planner_id=str(planner_user.pk)),
        )
        assert resp.status_code == 302
        plan = DemandPlan.objects.get()
        assert plan.responsible_planner_id == planner_user.pk
        assert plan.entered_by_id == planner2.pk
        # 代办期内 planner2 可继续编辑
        assert client.get(reverse("planning:demand_plan_edit", args=[plan.pk])).status_code == 200

    def test_keeper_cannot_create(self, client, keeper_user, project):
        _login(client, keeper_user, project)
        assert client.get(reverse("planning:demand_plan_new")).status_code == 403


class TestResubmitAndMessages:
    def test_resubmit_inherits_responsible(
        self, client, info_admin_user, planner_user, project, team, drawing, material
    ):
        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=info_admin_user,
            responsible_planner=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=1, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(plan, info_admin_user)

        _login(client, info_admin_user, project)
        resp = client.get(reverse("planning:demand_plan_resubmit", args=[plan.pk]))
        assert resp.status_code == 302
        new_plan = DemandPlan.objects.get(origin_plan=plan)
        assert new_plan.responsible_planner_id == planner_user.pk
        assert new_plan.entered_by_id == info_admin_user.pk

    def test_duplicate_group_no_message_includes_responsible(
        self, client, planner_user, project, team, drawing, material
    ):
        p1 = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
            group_system_demand_no="JT-001",
        )
        DemandPlanItem.objects.create(
            demand_plan=p1, line_no=1, material=material, qty=1, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(p1, planner_user)
        p2 = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner_user
        )
        DemandPlanItem.objects.create(
            demand_plan=p2, line_no=1, material=material, qty=1, unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(p2, planner_user)

        _login(client, planner_user, project)
        resp = client.post(
            reverse("planning:demand_plan_update_group_no", args=[p2.pk]),
            {"group_system_demand_no": "JT-001"},
        )
        assert resp.status_code == 302
        msgs = [m.message for m in resp.wsgi_request._messages]
        assert any(planner_user.username in m and p1.plan_no in m for m in msgs)


class TestOperationRecords:
    def test_operations_recorded(self, client, planner_user, project, team, drawing, material):
        _login(client, planner_user, project)
        resp = client.post(
            reverse("planning:demand_plan_new"),
            _post_data(team, drawing, material, action="submit"),
        )
        assert resp.status_code == 302
        plan = DemandPlan.objects.get()
        actions = set(
            DocumentOperationRecord.objects.filter(model_name="planning.DemandPlan", object_id=plan.pk).values_list(
                "action", flat=True
            )
        )
        assert {"create", "submit"} <= actions

        # 集团编号修改也留操作记录
        client.post(
            reverse("planning:demand_plan_update_group_no", args=[plan.pk]),
            {"group_system_demand_no": "JT-100"},
        )
        actions = set(
            DocumentOperationRecord.objects.filter(model_name="planning.DemandPlan", object_id=plan.pk).values_list(
                "action", flat=True
            )
        )
        assert "update_group_no" in actions


class TestImportResponsible:
    def test_upload_page_shows_required_selector_for_info_admin(self, client, info_admin_user, project):
        _login(client, info_admin_user, project)
        content = client.get(reverse("planning:import_upload")).content.decode()
        assert "责任计划员" in content
        assert "responsible_planner_id" in content

    def test_upload_rejected_without_responsible(self, client, info_admin_user, project, team):
        from django.core.files.uploadedfile import SimpleUploadedFile

        _login(client, info_admin_user, project)
        resp = client.post(
            reverse("planning:import_upload"),
            {
                "team_id": str(team.pk),
                "applicant": "张三",
                "file": SimpleUploadedFile("t5e.xlsx", b"dummy"),
            },
        )
        assert resp.status_code == 200
        assert "责任计划员" in resp.content.decode()

    def test_confirm_import_sets_responsible(self, project, team, drawing, material, info_admin_user, planner_user):
        from apps.planning.services.import_demand_plan import (
            confirm_import,
            parse_import_excel,
            save_staging,
        )
        from tests.planning.test_import_service import DEFAULT_HEADERS, _good_row, _make_workbook

        content = _make_workbook([_good_row(drawing="DWG-001")], DEFAULT_HEADERS)
        parse_result = parse_import_excel(content, "t5e.xlsx", project)
        assert parse_result["drawing_check"]["ok"]

        staging_id = save_staging(
            parse_result,
            content,
            info_admin_user,
            project,
            team.pk,
            "张三",
            responsible_planner_id=planner_user.pk,
        )
        result = confirm_import(staging_id, info_admin_user, project, [], {})
        plan = result["plan"]
        assert plan.responsible_planner_id == planner_user.pk
        assert plan.entered_by_id == info_admin_user.pk
        assert DocumentOperationRecord.objects.filter(
            model_name="planning.DemandPlan", object_id=plan.pk, action="import"
        ).exists()
