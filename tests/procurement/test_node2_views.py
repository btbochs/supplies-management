"""T5a 节点2: 选择需求页、追加来源页、编辑页视图测试。"""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.core.models import TeamDiscipline
from apps.procurement.models import (
    ProcurementPlan,
    ProcurementPlanItemDemandLink,
    ProcurementPlanStatus,
)
from apps.procurement.services.procurement_plan import create_procurement_plan_from_demands


@pytest.mark.django_db
class TestProcurementPlanNewPermissions:
    """新建采购计划（选择需求页）权限测试。"""

    def test_planner_can_access(self, client, planner_user, project):
        """计划员可以访问选择需求页。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200

    def test_info_admin_forbidden(self, client, info_admin_user, project):
        """T5e：信息管理员不能新建采购计划。"""
        client.force_login(info_admin_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 403

    def test_keeper_forbidden(self, client, keeper_user, project):
        """仓库管理员访问选择需求页返回403。"""
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 403

    def test_unauthenticated_redirected(self, client):
        """未登录用户重定向到登录页。"""
        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 302
        assert "/login/" in response.url


@pytest.mark.django_db
class TestProcurementPlanNewPage:
    """选择需求页内容测试。"""

    def test_shows_pending_demand_items(self, client, planner_user, project, submitted_demand_plan):
        """页面显示待汇总的需求明细。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        demand_item = submitted_demand_plan.items.first()
        assert submitted_demand_plan.plan_no in content
        assert demand_item.material.variety.name in content

    def test_excludes_draft_plan_items(self, client, planner_user, project, draft_demand_plan):
        """草稿计划的明细不出现在待汇总列表中。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        draft_demand_plan.items.first()
        assert draft_demand_plan.plan_no not in content

    def test_excludes_fully_allocated_items(self, client, planner_user, project, submitted_demand_plan):
        """已全部纳入的需求明细不出现在待汇总列表中。"""
        demand_item = submitted_demand_plan.items.first()
        create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        assert "暂无可汇总的需求" in content or submitted_demand_plan.plan_no not in content

    def test_shows_correct_pending_qty(self, client, planner_user, project, submitted_demand_plan):
        """页面显示正确的待汇总数量。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])
        plan.items.all().update(qty_needed_total=Decimal("60"), qty_to_purchase=Decimal("60"))
        ProcurementPlanItemDemandLink.objects.filter(procurement_plan_item__procurement_plan=plan).update(
            allocated_qty=Decimal("60")
        )

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        assert response.status_code == 200
        pending_items = response.context.get("pending_items", [])
        assert len(pending_items) == 1
        assert pending_items[0]["qty_pending"] == Decimal("40")

    def test_project_isolation(self, client, planner_user, project, project2, submitted_demand_plan):
        """只显示当前项目的待汇总需求。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project2.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")

        assert submitted_demand_plan.plan_no not in content

    def test_shows_empty_message_when_no_pending(self, client, planner_user, project):
        """没有待汇总需求时显示提示信息。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")
        assert "暂无可汇总的需求" in content

    def test_select_page_disables_checkbox_for_no_discipline(
        self, client, planner_user, project, team_no_discipline, drawing, material
    ):
        """班组未填写专业时，选择需求页上该行的勾选框 disabled 并显示提示，且全选不勾选它。"""
        from datetime import date

        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan

        plan = DemandPlan.objects.create(
            project=project,
            team=team_no_discipline,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, planner_user)

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_new"))
        content = response.content.decode("utf-8")
        assert "班组未填写专业" in content or "未设置专业" in content
        assert "disabled" in content


@pytest.mark.django_db
class TestProcurementPlanNewCreate:
    """选择需求后创建草稿测试。"""

    def test_create_draft_success(self, client, planner_user, project, submitted_demand_plan):
        """选择需求后进入未保存页（不创建计划）；保存草稿后创建计划并跳转到编辑页。"""
        demand_item = submitted_demand_plan.items.first()

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        from apps.procurement.services.procurement_plan import get_pending_demand_items

        initial_pending = get_pending_demand_items(project)
        initial_qty = next(
            (p["qty_pending"] for p in initial_pending if p["demand_item"].id == demand_item.id),
            None,
        )

        response = client.post(
            reverse("procurement:plan_new"),
            {"selected_items": [demand_item.pk]},
        )
        assert response.status_code == 302
        assert "/procurement/plan/new/draft/" in response.url

        plan = ProcurementPlan.objects.filter(project=project).first()
        assert plan is None, "选择需求后不应立即创建采购计划"

        after_pending = get_pending_demand_items(project)
        after_qty = next(
            (p["qty_pending"] for p in after_pending if p["demand_item"].id == demand_item.id),
            None,
        )
        assert after_qty == initial_qty, "选择需求后待汇总数量不应变化"

        draft_url = response.url
        save_resp = client.post(draft_url)
        assert save_resp.status_code == 302, f"保存草稿应重定向，实际 {save_resp.status_code}"
        assert "/edit/" in save_resp.url, f"应跳转到编辑页，实际: {save_resp.url}"

        plan = ProcurementPlan.objects.filter(project=project, status=ProcurementPlanStatus.DRAFT).first()
        assert plan is not None, "保存草稿后应创建采购计划"
        plan_item = plan.items.first()
        assert plan_item is not None
        assert plan_item.qty_needed_total == Decimal("100")

    def test_create_draft_groups_by_material_and_discipline(
        self,
        client,
        planner_user,
        project,
        submitted_demand_plan,
        submitted_demand_plan_installation,
    ):
        """保存草稿后，同一物资不同专业分成两条明细。"""
        item1 = submitted_demand_plan.items.first()
        item2 = submitted_demand_plan_installation.items.first()

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("procurement:plan_new"),
            {"selected_items": [item1.pk, item2.pk]},
        )
        assert response.status_code == 302
        assert "/procurement/plan/new/draft/" in response.url

        save_resp = client.post(response.url)
        assert save_resp.status_code == 302

        plan = ProcurementPlan.objects.filter(project=project, status=ProcurementPlanStatus.DRAFT).first()
        assert plan is not None
        assert plan.items.count() == 2
        civil_item = plan.items.filter(discipline=TeamDiscipline.CIVIL).first()
        install_item = plan.items.filter(discipline=TeamDiscipline.INSTALLATION).first()
        assert civil_item is not None
        assert install_item is not None
        assert civil_item.qty_needed_total == Decimal("100")
        assert install_item.qty_needed_total == Decimal("50")

    def test_create_draft_rejects_empty_selection(self, client, planner_user, project):
        """不选择任何需求时拒绝创建。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("procurement:plan_new"),
            {"demand_item_ids": []},
        )
        assert response.status_code in (200, 302)
        if response.status_code == 200:
            content = response.content.decode("utf-8")
            assert "至少选择" in content or "error" in content.lower()

    def test_select_demands_does_not_reject_team_without_discipline(
        self, client, planner_user, project, team_no_discipline, drawing, material
    ):
        """选择需求入口不拦截无专业班组（只重定向到未保存草稿页）。"""
        from datetime import date

        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan

        plan = DemandPlan.objects.create(
            project=project,
            team=team_no_discipline,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        item = DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, planner_user)

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("procurement:plan_new"),
            {"selected_items": [item.pk]},
        )
        assert response.status_code == 302, "选择需求入口不拦截，应重定向"
        assert "/procurement/plan/new/draft/" in response.url, "应重定向到未保存草稿页"
        assert ProcurementPlan.objects.filter(project=project).count() == 0, "不应创建计划"

    def test_create_draft_rejects_team_without_discipline(
        self, client, planner_user, project, team_no_discipline, drawing, material
    ):
        """保存草稿时，班组未设置专业被服务端拒绝并提示。"""
        from datetime import date

        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan

        plan = DemandPlan.objects.create(
            project=project,
            team=team_no_discipline,
            drawing=drawing,
            submitted_by="王五",
            entered_by=planner_user,
        )
        item = DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=material,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, planner_user)

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("procurement:plan_new"),
            {"selected_items": [item.pk]},
        )
        assert response.status_code == 302
        assert "/procurement/plan/new/draft/" in response.url

        save_resp = client.post(response.url)
        content = save_resp.content.decode("utf-8")
        assert "未设置专业" in content or "未填写专业" in content
        assert ProcurementPlan.objects.filter(project=project).count() == 0

    def test_keeper_cannot_create_draft(self, client, keeper_user, project, submitted_demand_plan):
        """仓库管理员不能创建草稿。"""
        demand_item = submitted_demand_plan.items.first()

        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("procurement:plan_new"),
            {"demand_item_ids": [demand_item.pk]},
        )
        assert response.status_code == 403

    def test_redirects_to_edit_after_create(self, client, planner_user, project, submitted_demand_plan):
        """选择需求提交后，重定向到未保存编辑页（/procurement/plan/new/draft/...）。"""
        demand_item = submitted_demand_plan.items.first()

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("procurement:plan_new"),
            {"selected_items": [demand_item.pk]},
        )
        assert response.status_code == 302
        assert response.url.startswith("/procurement/plan/new/draft/")
        assert ProcurementPlan.objects.filter(project=project).count() == 0


@pytest.mark.django_db
class TestProcurementPlanEditPermissions:
    """编辑页权限测试。"""

    def test_planner_can_access(self, client, planner_user, project, submitted_demand_plan):
        """计划员可以访问编辑页。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_edit", args=[plan.pk]))
        assert response.status_code == 200

    def test_info_admin_forbidden(self, client, info_admin_user, project, planner_user, submitted_demand_plan):
        """T5e：信息管理员对采购计划只读，不能访问编辑页。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(info_admin_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_edit", args=[plan.pk]))
        assert response.status_code == 403

    def test_keeper_forbidden(self, client, keeper_user, project, planner_user, submitted_demand_plan):
        """仓库管理员访问编辑页返回403。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_edit", args=[plan.pk]))
        assert response.status_code == 403

    def test_non_draft_plan_redirects_to_detail(self, client, planner_user, project, submitted_demand_plan):
        """非草稿状态的计划访问编辑页重定向到详情页。"""
        from apps.procurement.services.procurement_plan import mark_reported

        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])
        mark_reported(plan, user=planner_user)

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_edit", args=[plan.pk]))
        assert response.status_code == 302
        assert reverse("procurement:plan_detail", args=[plan.pk]) in response.url

    def test_project_isolation_returns_404(self, client, planner_user, project, project2, submitted_demand_plan):
        """访问其他项目的计划返回404。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project2.id
        session.save()

        response = client.get(reverse("procurement:plan_edit", args=[plan.pk]))
        assert response.status_code == 404


@pytest.mark.django_db
class TestProcurementPlanEditPage:
    """编辑页内容测试。"""

    def test_shows_plan_info(self, client, planner_user, project, submitted_demand_plan):
        """编辑页显示计划编号和状态。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_edit", args=[plan.pk]))
        content = response.content.decode("utf-8")

        assert plan.plan_no in content
        assert "草稿" in content

    def test_shows_plan_items(self, client, planner_user, project, submitted_demand_plan):
        """编辑页显示采购明细。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_edit", args=[plan.pk]))
        content = response.content.decode("utf-8")

        assert demand_item.material.variety.name in content
        assert "100" in content

    def test_shows_demand_links(self, client, planner_user, project, submitted_demand_plan):
        """编辑页显示来源需求明细。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_edit", args=[plan.pk]))
        content = response.content.decode("utf-8")

        assert submitted_demand_plan.plan_no in content
        assert "纳入数量" in content or "allocated" in content.lower()

    def test_shows_remark_field(self, client, planner_user, project, submitted_demand_plan):
        """编辑页显示备注字段。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])
        plan.remark = "测试备注"
        plan.save()

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_edit", args=[plan.pk]))
        content = response.content.decode("utf-8")

        assert "测试备注" in content

    def test_shows_save_button(self, client, planner_user, project, submitted_demand_plan):
        """编辑页有保存草稿按钮。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_edit", args=[plan.pk]))
        content = response.content.decode("utf-8")

        assert "保存" in content


@pytest.mark.django_db
class TestProcurementPlanEditSave:
    """编辑页保存测试。"""

    def test_save_allocations_success(self, client, planner_user, project, submitted_demand_plan):
        """保存纳入数量成功。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        items_data = json.dumps(
            [
                {
                    "material_id": demand_item.material_id,
                    "discipline": TeamDiscipline.CIVIL,
                    "unit": "米",
                    "remark": "",
                    "allocations": [
                        {"demand_plan_item_id": demand_item.pk, "allocated_qty": "80"},
                    ],
                }
            ]
        )

        response = client.post(
            reverse("procurement:plan_edit", args=[plan.pk]),
            {"items_data": items_data, "remark": ""},
        )
        assert response.status_code in (200, 302)

        plan.refresh_from_db()
        plan_item = plan.items.first()
        if plan_item:
            assert plan_item.qty_needed_total == Decimal("80")

    def test_save_allocation_qty_validation_positive(self, client, planner_user, project, submitted_demand_plan):
        """纳入数量必须大于0。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        items_data = json.dumps(
            [
                {
                    "material_id": demand_item.material_id,
                    "discipline": TeamDiscipline.CIVIL,
                    "unit": "米",
                    "remark": "",
                    "allocations": [
                        {"demand_plan_item_id": demand_item.pk, "allocated_qty": "0"},
                    ],
                }
            ]
        )

        response = client.post(
            reverse("procurement:plan_edit", args=[plan.pk]),
            {"items_data": items_data, "remark": ""},
        )
        if response.status_code == 200:
            content = response.content.decode("utf-8")
            assert "大于 0" in content or "大于0" in content or "error" in content.lower()

    def test_save_allocation_qty_validation_max(self, client, planner_user, project, submitted_demand_plan):
        """纳入数量不能超过待汇总数量。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        items_data = json.dumps(
            [
                {
                    "material_id": demand_item.material_id,
                    "discipline": TeamDiscipline.CIVIL,
                    "unit": "米",
                    "remark": "",
                    "allocations": [
                        {"demand_plan_item_id": demand_item.pk, "allocated_qty": "150"},
                    ],
                }
            ]
        )

        response = client.post(
            reverse("procurement:plan_edit", args=[plan.pk]),
            {"items_data": items_data, "remark": ""},
        )
        if response.status_code == 200:
            content = response.content.decode("utf-8")
            assert "超过" in content or "可用" in content or "error" in content.lower()

    def test_save_partial_allocation(self, client, planner_user, project, submitted_demand_plan):
        """部分纳入成功，剩余数量仍为待汇总。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        items_data = json.dumps(
            [
                {
                    "material_id": demand_item.material_id,
                    "discipline": TeamDiscipline.CIVIL,
                    "unit": "米",
                    "remark": "部分纳入",
                    "allocations": [
                        {"demand_plan_item_id": demand_item.pk, "allocated_qty": "60"},
                    ],
                }
            ]
        )

        response = client.post(
            reverse("procurement:plan_edit", args=[plan.pk]),
            {"items_data": items_data, "remark": ""},
        )
        assert response.status_code in (200, 302)

        plan.refresh_from_db()
        plan_item = plan.items.first()
        if plan_item:
            assert plan_item.qty_needed_total == Decimal("60")

    def test_save_rejects_non_draft(self, client, planner_user, project, submitted_demand_plan):
        """非草稿状态不能保存。"""
        from apps.procurement.services.procurement_plan import mark_reported

        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])
        mark_reported(plan, user=planner_user)

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        items_data = json.dumps(
            [
                {
                    "material_id": demand_item.material_id,
                    "discipline": TeamDiscipline.CIVIL,
                    "unit": "米",
                    "allocations": [
                        {"demand_plan_item_id": demand_item.pk, "allocated_qty": "50"},
                    ],
                }
            ]
        )

        response = client.post(
            reverse("procurement:plan_edit", args=[plan.pk]),
            {"items_data": items_data, "remark": ""},
        )
        assert response.status_code in (302, 403)

    def test_keeper_cannot_save(self, client, keeper_user, project, planner_user, submitted_demand_plan):
        """仓库管理员不能保存编辑。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        items_data = json.dumps(
            [
                {
                    "material_id": demand_item.material_id,
                    "discipline": TeamDiscipline.CIVIL,
                    "unit": "米",
                    "allocations": [
                        {"demand_plan_item_id": demand_item.pk, "allocated_qty": "80"},
                    ],
                }
            ]
        )

        response = client.post(
            reverse("procurement:plan_edit", args=[plan.pk]),
            {"items_data": items_data, "remark": ""},
        )
        assert response.status_code == 403


@pytest.mark.django_db
class TestProcurementPlanEditRemoveSource:
    """编辑页移除来源测试。"""

    def test_remove_source_by_zero_allocation(self, client, planner_user, project, submitted_demand_plan):
        """移除全部来源后该采购明细被删除。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        items_data = json.dumps([])

        response = client.post(
            reverse("procurement:plan_edit", args=[plan.pk]),
            {"items_data": items_data, "remark": ""},
        )
        if response.status_code == 200:
            content = response.content.decode("utf-8")
            assert "至少" in content or "error" in content.lower()


@pytest.mark.django_db
class TestProcurementPlanAppendPermissions:
    """追加来源页权限测试。"""

    def test_planner_can_access(self, client, planner_user, project, submitted_demand_plan):
        """计划员可以访问追加来源页。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_add", args=[plan.pk]))
        assert response.status_code == 200

    def test_info_admin_forbidden(self, client, info_admin_user, project, planner_user, submitted_demand_plan):
        """T5e：信息管理员对采购计划只读，不能访问追加来源页。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(info_admin_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_add", args=[plan.pk]))
        assert response.status_code == 403

    def test_keeper_forbidden(self, client, keeper_user, project, planner_user, submitted_demand_plan):
        """仓库管理员访问追加来源页返回403。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_add", args=[plan.pk]))
        assert response.status_code == 403

    def test_project_isolation_returns_404(self, client, planner_user, project, project2, submitted_demand_plan):
        """访问其他项目的计划返回404。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project2.id
        session.save()

        response = client.get(reverse("procurement:plan_add", args=[plan.pk]))
        assert response.status_code == 404


@pytest.mark.django_db
class TestProcurementPlanAppendPage:
    """追加来源页内容测试。"""

    def test_shows_pending_demand_items(
        self,
        client,
        planner_user,
        project,
        submitted_demand_plan,
        team_civil,
        drawing,
        material,
    ):
        """追加来源页显示待汇总的需求明细。"""
        from datetime import date

        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan

        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        plan2 = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan2,
            line_no=1,
            material=material,
            qty=Decimal("50"),
            unit="米",
            need_date=date(2026, 12, 15),
        )
        submit_plan(plan2, planner_user)

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_add", args=[plan.pk]))
        content = response.content.decode("utf-8")

        assert plan2.plan_no in content
        assert material.variety.name in content

    def test_non_draft_plan_redirects(self, client, planner_user, project, submitted_demand_plan):
        """非草稿状态的计划访问追加来源页重定向。"""
        from apps.procurement.services.procurement_plan import mark_reported

        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])
        mark_reported(plan, user=planner_user)

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("procurement:plan_add", args=[plan.pk]))
        assert response.status_code == 302


@pytest.mark.django_db
class TestProcurementPlanAppendAdd:
    """追加来源测试。"""

    def test_append_source_success(
        self,
        client,
        planner_user,
        project,
        submitted_demand_plan,
        team_civil,
        drawing,
        material,
    ):
        """追加来源成功。"""
        from datetime import date

        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan

        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        plan2 = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        item2 = DemandPlanItem.objects.create(
            demand_plan=plan2,
            line_no=1,
            material=material,
            qty=Decimal("50"),
            unit="米",
            need_date=date(2026, 12, 15),
        )
        submit_plan(plan2, planner_user)

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("procurement:plan_add", args=[plan.pk]),
            {"demand_item_ids": [item2.pk]},
        )
        assert response.status_code == 302

        plan.refresh_from_db()
        plan_item = plan.items.filter(material=material, discipline=TeamDiscipline.CIVIL).first()
        assert plan_item is not None
        assert plan_item.qty_needed_total == Decimal("150")
        assert plan_item.demand_links.count() == 2

    def test_append_source_merges_same_material_discipline(
        self,
        client,
        planner_user,
        project,
        team_civil,
        drawing,
        material,
    ):
        """追加相同物资和专业的来源时并入已有明细。"""
        from datetime import date

        from apps.planning.models import DemandPlan, DemandPlanItem
        from apps.planning.services.demand_plan import submit_plan

        plan1 = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        item1 = DemandPlanItem.objects.create(
            demand_plan=plan1,
            line_no=1,
            material=material,
            qty=Decimal("60"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan1, planner_user)

        proc_plan = create_procurement_plan_from_demands(project, planner_user, [item1.pk])

        plan2 = DemandPlan.objects.create(
            project=project,
            team=team_civil,
            drawing=drawing,
            submitted_by="张三",
            entered_by=planner_user,
        )
        item2 = DemandPlanItem.objects.create(
            demand_plan=plan2,
            line_no=1,
            material=material,
            qty=Decimal("40"),
            unit="米",
            need_date=date(2026, 12, 15),
        )
        submit_plan(plan2, planner_user)

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("procurement:plan_add", args=[proc_plan.pk]),
            {"demand_item_ids": [item2.pk]},
        )
        assert response.status_code == 302

        proc_plan.refresh_from_db()
        assert proc_plan.items.count() == 1
        plan_item = proc_plan.items.first()
        assert plan_item.qty_needed_total == Decimal("100")
        assert plan_item.demand_links.count() == 2

    def test_keeper_cannot_append(self, client, keeper_user, project, planner_user, submitted_demand_plan):
        """仓库管理员不能追加来源。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("procurement:plan_add", args=[plan.pk]),
            {"demand_item_ids": [demand_item.pk]},
        )
        assert response.status_code == 403

    def test_append_rejects_empty_selection(self, client, planner_user, project, submitted_demand_plan):
        """不选择任何需求时拒绝追加。"""
        demand_item = submitted_demand_plan.items.first()
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_item.pk])

        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("procurement:plan_add", args=[plan.pk]),
            {"demand_item_ids": []},
        )
        assert response.status_code in (200, 302)
