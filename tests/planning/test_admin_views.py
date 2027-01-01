"""T3a 修复：需求计划后台页面级测试。

按 AGENTS.md 规则：每个业务操作都必须有用户能点到的入口，并用页面级测试验证。
"""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth.models import User
from django.test import Client

from apps.planning.models import (
    CancellationReasonType,
    DemandPlan,
    DemandPlanCancellation,
    DemandPlanItem,
    DemandPlanStatus,
)

pytestmark = pytest.mark.django_db

CHANGE_URL_TPL = "/admin/planning/demandplan/{}/change/"
SUBMIT_URL_TPL = "/admin/planning/demandplan/{}/submit/"
CANCEL_URL_TPL = "/admin/planning/demandplan/{}/cancel/"
RESUBMIT_URL_TPL = "/admin/planning/demandplan/{}/resubmit/"


def _login(client: Client, user: User) -> None:
    client.force_login(user)
    session = client.session
    session["current_project_id"] = user.entered_demand_plans.first().project_id
    session.save()


def _set_project(client: Client, plan: DemandPlan) -> None:
    session = client.session
    session["current_project_id"] = plan.project_id
    session.save()


class TestButtonVisibility:
    """后台 change_view 现在重定向到自定义页面，按钮可见性由自定义页面测试覆盖。"""

    def test_draft_redirects_to_edit_page(self, draft_plan_with_material, superuser):
        client = Client()
        client.force_login(superuser)
        _set_project(client, draft_plan_with_material)
        url = CHANGE_URL_TPL.format(draft_plan_with_material.pk)
        response = client.get(url)
        assert response.status_code == 302
        assert f"/planning/demand-plan/{draft_plan_with_material.pk}/edit/" in response["Location"]

    def test_submitted_redirects_to_detail_page(self, submitted_plan, superuser):
        client = Client()
        client.force_login(superuser)
        _set_project(client, submitted_plan)
        url = CHANGE_URL_TPL.format(submitted_plan.pk)
        response = client.get(url)
        assert response.status_code == 302
        assert response["Location"].endswith(f"/planning/demand-plan/{submitted_plan.pk}/")

    def test_cancelled_redirects_to_detail_page(self, submitted_plan, superuser):
        from apps.planning.services.demand_plan import cancel_plan

        cancel_plan(submitted_plan, superuser, CancellationReasonType.OTHER, "全部作废")
        client = Client()
        client.force_login(superuser)
        _set_project(client, submitted_plan)
        url = CHANGE_URL_TPL.format(submitted_plan.pk)
        response = client.get(url)
        assert response.status_code == 302
        assert response["Location"].endswith(f"/planning/demand-plan/{submitted_plan.pk}/")

    def test_keeper_cannot_access_admin(self, draft_plan_with_material, keeper_user):
        """仓库管理员无法访问后台"""
        client = Client()
        client.force_login(keeper_user)
        _set_project(client, draft_plan_with_material)
        url = CHANGE_URL_TPL.format(draft_plan_with_material.pk)
        response = client.get(url)
        assert response.status_code == 403


class TestSubmitFlow:
    def test_submit_success_via_post(self, draft_plan_with_material, planner_user):
        client = Client()
        client.force_login(planner_user)
        _set_project(client, draft_plan_with_material)
        url = SUBMIT_URL_TPL.format(draft_plan_with_material.pk)
        response = client.post(url)
        assert response.status_code == 302
        draft_plan_with_material.refresh_from_db()
        assert draft_plan_with_material.status == DemandPlanStatus.SUBMITTED

    def test_submit_get_redirects(self, draft_plan_with_material, planner_user):
        client = Client()
        client.force_login(planner_user)
        _set_project(client, draft_plan_with_material)
        url = SUBMIT_URL_TPL.format(draft_plan_with_material.pk)
        response = client.get(url)
        assert response.status_code == 302

    def test_submit_keeper_denied(self, draft_plan_with_material, keeper_user):
        """仓库管理员无法访问后台，因此无法提交"""
        client = Client()
        client.force_login(keeper_user)
        _set_project(client, draft_plan_with_material)
        url = SUBMIT_URL_TPL.format(draft_plan_with_material.pk)
        response = client.post(url)
        # 仓库管理员无法访问后台，返回 403 或 302（重定向到登录页或错误页）
        assert response.status_code in [403, 302]
        draft_plan_with_material.refresh_from_db()
        assert draft_plan_with_material.status == DemandPlanStatus.DRAFT

    def test_submit_info_admin_success(self, draft_plan_with_material, info_admin_user, planner_user):
        """T5e：信息管理员可以在后台提交自己代录（责任计划员=计划员）的需求计划。"""
        draft_plan_with_material.entered_by = info_admin_user
        draft_plan_with_material.responsible_planner = planner_user
        draft_plan_with_material.save()
        client = Client()
        client.force_login(info_admin_user)
        _set_project(client, draft_plan_with_material)
        url = SUBMIT_URL_TPL.format(draft_plan_with_material.pk)
        response = client.post(url)
        assert response.status_code == 302
        draft_plan_with_material.refresh_from_db()
        assert draft_plan_with_material.status == DemandPlanStatus.SUBMITTED

    def test_submit_info_admin_others_draft_skipped(self, draft_plan_with_material, info_admin_user):
        """T5e：信息管理员不能提交他人录入的需求计划。"""
        client = Client()
        client.force_login(info_admin_user)
        _set_project(client, draft_plan_with_material)
        url = SUBMIT_URL_TPL.format(draft_plan_with_material.pk)
        response = client.post(url)
        # 后台 change 页本身仅超级用户可见，这里只验证提交被拒绝、状态未变
        assert response.status_code in (302, 403)
        draft_plan_with_material.refresh_from_db()
        assert draft_plan_with_material.status == DemandPlanStatus.DRAFT


class TestCancelFlow:
    def test_cancel_form_shows_items(self, submitted_plan, planner_user):
        client = Client()
        client.force_login(planner_user)
        _set_project(client, submitted_plan)
        url = CANCEL_URL_TPL.format(submitted_plan.pk)
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "作废范围" in content
        assert "原因类型" in content
        assert "原因说明" in content
        assert "整份作废" in content
        assert "部分作废" in content

    def test_cancel_entire_plan(self, submitted_plan, planner_user):
        client = Client()
        client.force_login(planner_user)
        _set_project(client, submitted_plan)
        url = CANCEL_URL_TPL.format(submitted_plan.pk)
        response = client.post(
            url,
            {
                "cancel_scope": "entire",
                "reason_type": CancellationReasonType.DESIGN_CHANGE,
                "reason_desc": "设计变更，全部作废",
            },
        )
        assert response.status_code == 302
        submitted_plan.refresh_from_db()
        assert submitted_plan.status == DemandPlanStatus.CANCELLED
        assert DemandPlanCancellation.objects.filter(demand_plan=submitted_plan).count() == 1

    def test_cancel_partial_items(self, submitted_plan, planner_user, material2):
        item2 = DemandPlanItem.objects.create(
            demand_plan=submitted_plan, material=material2, qty=50, unit="kg", line_no=2, need_date=date(2026, 12, 1)
        )
        client = Client()
        client.force_login(planner_user)
        _set_project(client, submitted_plan)
        url = CANCEL_URL_TPL.format(submitted_plan.pk)
        response = client.post(
            url,
            {
                "cancel_scope": "partial",
                "reason_type": CancellationReasonType.PLAN_ERROR,
                "reason_desc": "作废第二条",
                "selected_items": [str(item2.pk)],
            },
        )
        assert response.status_code == 302
        submitted_plan.refresh_from_db()
        assert submitted_plan.status == DemandPlanStatus.SUBMITTED
        assert DemandPlanCancellation.objects.filter(demand_plan=submitted_plan).count() == 1

    def test_cancel_partial_without_items_rejected(self, submitted_plan, planner_user):
        client = Client()
        client.force_login(planner_user)
        _set_project(client, submitted_plan)
        url = CANCEL_URL_TPL.format(submitted_plan.pk)
        response = client.post(
            url,
            {
                "cancel_scope": "partial",
                "reason_type": CancellationReasonType.PLAN_ERROR,
                "reason_desc": "测试",
            },
        )
        assert response.status_code == 200
        assert "至少勾选一条明细" in response.content.decode()

    def test_cancel_empty_reason_rejected(self, submitted_plan, planner_user):
        client = Client()
        client.force_login(planner_user)
        _set_project(client, submitted_plan)
        url = CANCEL_URL_TPL.format(submitted_plan.pk)
        response = client.post(
            url,
            {
                "cancel_scope": "entire",
                "reason_type": CancellationReasonType.OTHER,
                "reason_desc": "",
            },
        )
        assert response.status_code == 200
        assert "不能为空" in response.content.decode()


class TestResubmitFlow:
    def test_resubmit_creates_draft(self, submitted_plan, superuser):
        client = Client()
        client.force_login(superuser)
        _set_project(client, submitted_plan)
        url = RESUBMIT_URL_TPL.format(submitted_plan.pk)
        response = client.post(url)
        assert response.status_code == 302
        new_plan = DemandPlan.objects.filter(origin_plan=submitted_plan).first()
        assert new_plan is not None
        assert new_plan.status == DemandPlanStatus.DRAFT
        assert new_plan.items.count() == submitted_plan.items.count()
        assert response.url.endswith(f"/{new_plan.pk}/change/")

    def test_resubmit_draft_rejected(self, draft_plan_with_material, superuser):
        client = Client()
        client.force_login(superuser)
        _set_project(client, draft_plan_with_material)
        url = RESUBMIT_URL_TPL.format(draft_plan_with_material.pk)
        response = client.post(url, follow=True)
        assert response.status_code == 200
        assert "只有已提交的计划才能重报" in response.content.decode()

    def test_resubmit_full_flow(self, submitted_plan, superuser):
        client = Client()
        client.force_login(superuser)
        _set_project(client, submitted_plan)

        resubmit_url = RESUBMIT_URL_TPL.format(submitted_plan.pk)
        response = client.post(resubmit_url)
        assert response.status_code == 302
        new_plan = DemandPlan.objects.filter(origin_plan=submitted_plan).first()
        assert new_plan is not None
        assert new_plan.status == DemandPlanStatus.DRAFT

        new_item = new_plan.items.first()
        new_item.qty = 200
        new_item.save()

        submit_url = SUBMIT_URL_TPL.format(new_plan.pk)
        client.post(submit_url)
        new_plan.refresh_from_db()
        submitted_plan.refresh_from_db()
        assert new_plan.status == DemandPlanStatus.SUBMITTED
        assert submitted_plan.status == DemandPlanStatus.CANCELLED


class TestSubmittedPlanSpecSnapshot:
    def test_spec_snapshot_in_item_edit_page(self, submitted_plan, superuser):
        client = Client()
        client.force_login(superuser)
        _set_project(client, submitted_plan)
        item = submitted_plan.items.first()
        url = f"/admin/planning/demandplan/item/{item.pk}/edit/"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "无缝钢管" in content
        assert "Φ159×6" in content
        assert "规格快照" in content

    def test_detail_page_shows_items(self, submitted_plan, superuser):
        """自定义详情页 显示明细"""
        client = Client()
        client.force_login(superuser)
        _set_project(client, submitted_plan)
        url = f"/planning/demand-plan/{submitted_plan.pk}/"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "无缝钢管" in content


class TestMaterialDropdownDisplay:
    def test_material_info_shown_on_edit_page(self, draft_plan_with_material, superuser):
        """编辑页应显示物资信息"""
        client = Client()
        client.force_login(superuser)
        _set_project(client, draft_plan_with_material)
        url = f"/planning/demand-plan/{draft_plan_with_material.pk}/edit/"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        material = draft_plan_with_material.items.first().material
        assert material.material_code in content
        assert material.variety.name in content


class TestItemEditPage:
    def test_item_edit_page_accessible(self, draft_plan_with_material, planner_user):
        """明细编辑页面应可访问"""
        client = Client()
        client.force_login(planner_user)
        _set_project(client, draft_plan_with_material)
        item = draft_plan_with_material.items.first()
        url = f"/admin/planning/demandplan/item/{item.pk}/edit/"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "编辑明细" in content
        assert "无缝钢管" in content

    def test_item_edit_page_submitted_readonly(self, submitted_plan, planner_user):
        """已提交计划的明细编辑页面应为只读"""
        client = Client()
        client.force_login(planner_user)
        _set_project(client, submitted_plan)
        item = submitted_plan.items.first()
        url = f"/admin/planning/demandplan/item/{item.pk}/edit/"
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "只读模式" in content

    def test_item_edit_save_draft(self, draft_plan_with_material, superuser, material2):
        """草稿状态的明细可以编辑并保存"""
        client = Client()
        client.force_login(superuser)
        _set_project(client, draft_plan_with_material)
        item = draft_plan_with_material.items.first()
        url = f"/admin/planning/demandplan/item/{item.pk}/edit/"

        post_data = {
            "material": material2.pk,
            "qty": "150",
            "unit": "kg",
            "need_date": "2026-12-31",
            "is_pressure_pipe": "",
            "pressure_pipe_grade": "",
            "required_documents_note": "",
            "brand_or_special_requirement": "",
            "approval_status": "pending",
            "current_submission_no": "",
            "remark": "测试备注",
        }
        response = client.post(url, post_data, follow=True)
        assert response.status_code == 200
        item.refresh_from_db()
        assert item.qty == 150
        assert item.material == material2
        assert item.unit == "kg"

    def test_item_edit_auto_fills_unit(self, draft_plan_with_material, planner_user):
        """选择物资后，单位应自动填充为物资的计量单位"""
        client = Client()
        client.force_login(planner_user)
        _set_project(client, draft_plan_with_material)
        item = draft_plan_with_material.items.first()
        url = f"/admin/planning/demandplan/item/{item.pk}/edit/"

        post_data = {
            "material": draft_plan_with_material.items.first().material.pk,
            "qty": "100",
            "unit": "",
            "need_date": "",
            "is_pressure_pipe": "",
            "pressure_pipe_grade": "",
            "required_documents_note": "",
            "brand_or_special_requirement": "",
            "approval_status": "pending",
            "current_submission_no": "",
            "remark": "",
        }
        response = client.post(url, post_data, follow=True)
        assert response.status_code == 200
        item.refresh_from_db()
        assert item.unit == "米"


class TestBatchCancelAction:
    def test_action_cancel_in_changelist(self, submitted_plan, superuser):
        """列表页应有'作废选中的已提交计划'选项"""
        client = Client()
        client.force_login(superuser)
        _set_project(client, submitted_plan)
        response = client.get("/admin/planning/demandplan/")
        assert response.status_code == 200
        content = response.content.decode()
        assert "作废选中的已提交计划" in content

    def test_action_cancel_shows_form(self, submitted_plan, superuser):
        """选择作废 action 应显示确认表单"""
        client = Client()
        client.force_login(superuser)
        _set_project(client, submitted_plan)
        response = client.post(
            "/admin/planning/demandplan/",
            {
                "action": "action_cancel",
                "_selected_action": [str(submitted_plan.pk)],
            },
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "批量作废需求计划" in content
        assert submitted_plan.plan_no in content

    def test_action_cancel_confirms(self, submitted_plan, superuser):
        """确认作废后，计划应变为已作废"""
        client = Client()
        client.force_login(superuser)
        _set_project(client, submitted_plan)
        response = client.post(
            "/admin/planning/demandplan/",
            {
                "action": "action_cancel",
                "_selected_action": [str(submitted_plan.pk)],
                "apply_cancel": "1",
                "reason_type": "plan_error",
                "reason_desc": "测试批量作废",
            },
            follow=True,
        )
        assert response.status_code == 200
        submitted_plan.refresh_from_db()
        assert submitted_plan.status == DemandPlanStatus.CANCELLED
        content = response.content.decode()
        assert "成功作废" in content

    def test_action_cancel_no_draft_shows_warning(self, draft_plan_with_material, superuser):
        """选择草稿执行作废 action 应提示"""
        client = Client()
        client.force_login(superuser)
        _set_project(client, draft_plan_with_material)
        response = client.post(
            "/admin/planning/demandplan/",
            {
                "action": "action_cancel",
                "_selected_action": [str(draft_plan_with_material.pk)],
            },
            follow=True,
        )
        assert response.status_code == 200
        content = response.content.decode()
        assert "未选中任何已提交且属于你负责的计划" in content

    def test_action_cancel_keeper_denied(self, submitted_plan, keeper_user):
        """仓库管理员不能访问后台，因此无法执行作废 action"""
        client = Client()
        client.force_login(keeper_user)
        _set_project(client, submitted_plan)
        response = client.post(
            "/admin/planning/demandplan/",
            {
                "action": "action_cancel",
                "_selected_action": [str(submitted_plan.pk)],
            },
            follow=True,
        )
        # 仓库管理员无法访问后台，返回 403
        assert response.status_code == 403
        submitted_plan.refresh_from_db()
        assert submitted_plan.status == DemandPlanStatus.SUBMITTED
