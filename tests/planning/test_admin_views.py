"""T3a 修复：需求计划后台页面级测试。

按 AGENTS.md 规则：每个业务操作都必须有用户能点到的入口，并用页面级测试验证。
"""

from __future__ import annotations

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
    def test_draft_planner_sees_submit_only(self, draft_plan_with_material, planner_user):
        client = Client()
        client.force_login(planner_user)
        _set_project(client, draft_plan_with_material)
        url = CHANGE_URL_TPL.format(draft_plan_with_material.pk)
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "提交</button>" in content
        assert "作废</a>" not in content
        assert "重报</button>" not in content

    def test_submitted_planner_sees_cancel_and_resubmit(self, submitted_plan, planner_user):
        client = Client()
        client.force_login(planner_user)
        _set_project(client, submitted_plan)
        url = CHANGE_URL_TPL.format(submitted_plan.pk)
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "作废</a>" in content
        assert "重报</button>" in content

    def test_cancelled_plan_no_buttons(self, submitted_plan, planner_user):
        from apps.planning.services.demand_plan import cancel_plan

        cancel_plan(submitted_plan, planner_user, CancellationReasonType.OTHER, "全部作废")
        client = Client()
        client.force_login(planner_user)
        _set_project(client, submitted_plan)
        url = CHANGE_URL_TPL.format(submitted_plan.pk)
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "提交</button>" not in content
        assert "作废</a>" not in content
        assert "重报</button>" not in content

    def test_keeper_sees_no_buttons_draft(self, draft_plan_with_material, keeper_user):
        client = Client()
        client.force_login(keeper_user)
        _set_project(client, draft_plan_with_material)
        url = CHANGE_URL_TPL.format(draft_plan_with_material.pk)
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "提交</button>" not in content
        assert "作废</a>" not in content
        assert "重报</button>" not in content

    def test_keeper_sees_no_buttons_submitted(self, submitted_plan, keeper_user):
        client = Client()
        client.force_login(keeper_user)
        _set_project(client, submitted_plan)
        url = CHANGE_URL_TPL.format(submitted_plan.pk)
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "提交</button>" not in content
        assert "作废</a>" not in content
        assert "重报</button>" not in content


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
        client = Client()
        client.force_login(keeper_user)
        _set_project(client, draft_plan_with_material)
        url = SUBMIT_URL_TPL.format(draft_plan_with_material.pk)
        response = client.post(url, follow=True)
        assert response.status_code == 200
        content = response.content.decode()
        assert "权限不足" in content
        draft_plan_with_material.refresh_from_db()
        assert draft_plan_with_material.status == DemandPlanStatus.DRAFT

    def test_submit_info_admin_success(self, draft_plan_with_material, info_admin_user):
        client = Client()
        client.force_login(info_admin_user)
        _set_project(client, draft_plan_with_material)
        url = SUBMIT_URL_TPL.format(draft_plan_with_material.pk)
        response = client.post(url)
        assert response.status_code == 302
        draft_plan_with_material.refresh_from_db()
        assert draft_plan_with_material.status == DemandPlanStatus.SUBMITTED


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
            demand_plan=submitted_plan, material=material2, qty=50, unit="吨", declared_text="螺纹钢"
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
    def test_resubmit_creates_draft(self, submitted_plan, planner_user):
        client = Client()
        client.force_login(planner_user)
        _set_project(client, submitted_plan)
        url = RESUBMIT_URL_TPL.format(submitted_plan.pk)
        response = client.post(url)
        assert response.status_code == 302
        new_plan = DemandPlan.objects.filter(origin_plan=submitted_plan).first()
        assert new_plan is not None
        assert new_plan.status == DemandPlanStatus.DRAFT
        assert new_plan.items.count() == submitted_plan.items.count()
        assert response.url.endswith(f"/{new_plan.pk}/change/")

    def test_resubmit_draft_rejected(self, draft_plan_with_material, planner_user):
        client = Client()
        client.force_login(planner_user)
        _set_project(client, draft_plan_with_material)
        url = RESUBMIT_URL_TPL.format(draft_plan_with_material.pk)
        response = client.post(url, follow=True)
        assert response.status_code == 200
        assert "只有已提交的计划才能重报" in response.content.decode()

    def test_resubmit_full_flow(self, submitted_plan, planner_user):
        client = Client()
        client.force_login(planner_user)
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


class TestMaterialRequired:
    def test_inline_item_without_material_rejected(self, draft_plan_with_material, planner_user):
        client = Client()
        client.force_login(planner_user)
        _set_project(client, draft_plan_with_material)
        url = CHANGE_URL_TPL.format(draft_plan_with_material.pk)

        existing_items = list(draft_plan_with_material.items.all())
        post_data = {
            "project": draft_plan_with_material.project.pk,
            "team": draft_plan_with_material.team.pk,
            "drawing": draft_plan_with_material.drawing.pk,
            "submitted_by": draft_plan_with_material.submitted_by,
            "entered_by": draft_plan_with_material.entered_by.pk,
            "status": draft_plan_with_material.status,
            "group_system_demand_no": "",
            "remark": "",
            "items-TOTAL_FORMS": "2",
            "items-INITIAL_FORMS": str(len(existing_items)),
            "items-MIN_NUM_FORMS": "0",
            "items-MAX_NUM_FORMS": "1000",
        }

        for i, existing in enumerate(existing_items):
            post_data[f"items-{i}-id"] = existing.pk
            post_data[f"items-{i}-demand_plan"] = draft_plan_with_material.pk
            post_data[f"items-{i}-material"] = existing.material.pk
            post_data[f"items-{i}-declared_text"] = existing.declared_text
            post_data[f"items-{i}-spec_text_snapshot"] = existing.spec_text_snapshot
            post_data[f"items-{i}-qty"] = str(existing.qty)
            post_data[f"items-{i}-unit"] = existing.unit
            post_data[f"items-{i}-need_date"] = ""
            post_data[f"items-{i}-is_pressure_pipe"] = ""
            post_data[f"items-{i}-pressure_pipe_grade"] = ""
            post_data[f"items-{i}-required_documents_note"] = ""
            post_data[f"items-{i}-brand_or_special_requirement"] = ""
            post_data[f"items-{i}-approval_status"] = "pending"
            post_data[f"items-{i}-current_submission_no"] = ""
            post_data[f"items-{i}-remark"] = ""
            post_data[f"items-{i}-DELETE"] = ""

        new_idx = len(existing_items)
        post_data[f"items-{new_idx}-demand_plan"] = draft_plan_with_material.pk
        post_data[f"items-{new_idx}-material"] = ""
        post_data[f"items-{new_idx}-declared_text"] = "没有物资的新行"
        post_data[f"items-{new_idx}-spec_text_snapshot"] = ""
        post_data[f"items-{new_idx}-qty"] = "10"
        post_data[f"items-{new_idx}-unit"] = "米"
        post_data[f"items-{new_idx}-need_date"] = ""
        post_data[f"items-{new_idx}-is_pressure_pipe"] = ""
        post_data[f"items-{new_idx}-pressure_pipe_grade"] = ""
        post_data[f"items-{new_idx}-required_documents_note"] = ""
        post_data[f"items-{new_idx}-brand_or_special_requirement"] = ""
        post_data[f"items-{new_idx}-approval_status"] = "pending"
        post_data[f"items-{new_idx}-current_submission_no"] = ""
        post_data[f"items-{new_idx}-remark"] = ""
        post_data[f"items-{new_idx}-DELETE"] = ""

        post_data["_save"] = "保存"

        response = client.post(url, post_data)
        assert response.status_code == 200
        content = response.content.decode()
        assert (
            "该字段是必填项" in content or "required" in content.lower() or "不能为空" in content or "请选择" in content
        )


class TestSubmittedPlanSpecSnapshot:
    def test_spec_snapshot_displayed(self, submitted_plan, planner_user):
        client = Client()
        client.force_login(planner_user)
        _set_project(client, submitted_plan)
        url = CHANGE_URL_TPL.format(submitted_plan.pk)
        response = client.get(url)
        assert response.status_code == 200
        content = response.content.decode()
        assert "无缝钢管" in content
        assert "Φ159×6" in content
        assert "规格快照" in content
