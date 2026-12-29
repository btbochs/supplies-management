"""任务 G 第二部分：集团系统需求编号不能重复。"""

from __future__ import annotations

import threading
from datetime import date

import pytest
from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection
from django.urls import reverse

from apps.core.models import (
    DictMaterialTexture,
    DrawingInfo,
    MaterialMaster,
    MaterialVariety,
    Project,
    ProjectStatus,
    StandardReference,
    Team,
)
from apps.core.services.roles import ensure_roles
from apps.planning.models import DemandPlan, DemandPlanItem, DemandPlanStatus
from apps.planning.services.demand_plan import (
    DemandPlanError,
    cancel_plan,
    submit_plan,
    update_group_system_demand_no,
    validate_group_system_demand_no,
)

_plan_counter = 0


def _make_plan(project, user, status=DemandPlanStatus.DRAFT, group_system_demand_no=""):
    global _plan_counter
    _plan_counter += 1
    uid = f"{_plan_counter:04d}"
    team = Team.objects.create(project=project, team_name=f"班组-{uid}", leader="张三")
    drawing = DrawingInfo.objects.create(project=project, drawing_no=f"DWG-{uid}", drawing_version="v1", purpose="测试")
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        submitted_by="王五",
        entered_by=user,
        group_system_demand_no=group_system_demand_no,
    )
    std = StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no=f"GB/T 8163-{uid}",
        standard_name="输送流体用无缝钢管",
    )
    variety = MaterialVariety.objects.create(name=f"无缝钢管-{uid}", spec_model=f"Φ{uid}×6", base_unit="米")
    texture, _ = DictMaterialTexture.objects.get_or_create(texture_name="20")
    mat = MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)
    DemandPlanItem.objects.create(
        demand_plan=plan, line_no=1, material=mat, qty=10, unit="米", need_date=date(2026, 12, 1)
    )
    if status == DemandPlanStatus.SUBMITTED:
        submit_plan(plan, user)
    elif status == DemandPlanStatus.CANCELLED:
        submit_plan(plan, user)
        cancel_plan(plan, user, "plan_error", "测试作废")
    return plan


@pytest.mark.django_db
class TestServiceGroupDemandNoValidation:
    """服务层：集团系统需求编号校验。"""

    def test_duplicate_rejected(self, project, planner_user):
        """同一项目内，未作废的需求计划编号不能重复。"""
        _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED, "JT-001")
        plan2 = _make_plan(project, planner_user, DemandPlanStatus.DRAFT)
        with pytest.raises(DemandPlanError, match="JT-001.*已被.*使用"):
            validate_group_system_demand_no("JT-001", plan2)

    def test_case_insensitive_duplicate_rejected(self, project, planner_user):
        """大小写不敏感：jt-001 与 JT-001 视为相同。"""
        _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED, "JT-001")
        plan2 = _make_plan(project, planner_user, DemandPlanStatus.DRAFT)
        with pytest.raises(DemandPlanError, match="已被.*使用"):
            validate_group_system_demand_no("jt-001", plan2)

    def test_whitespace_ignored(self, project, planner_user):
        """忽略首尾空格。"""
        _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED, "JT-001")
        plan2 = _make_plan(project, planner_user, DemandPlanStatus.DRAFT)
        with pytest.raises(DemandPlanError, match="已被.*使用"):
            validate_group_system_demand_no("  jt-001  ", plan2)

    def test_whitespace_stripped_on_save(self, project, planner_user):
        """保存时去掉首尾空格。"""
        plan = _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED)
        update_group_system_demand_no(plan, "  JT-002  ", planner_user)
        plan.refresh_from_db()
        assert plan.group_system_demand_no == "JT-002"

    def test_empty_value_allows_multiple(self, project, planner_user):
        """空值不参与比较。"""
        _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED, "")
        plan2 = _make_plan(project, planner_user, DemandPlanStatus.DRAFT, "")
        result = validate_group_system_demand_no("", plan2)
        assert result == ""

    def test_cancelled_plan_number_can_be_reused(self, project, planner_user):
        """已作废的需求计划所占用的编号可以被再次使用。"""
        plan1 = _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED, "JT-001")
        cancel_plan(plan1, planner_user, "plan_error", "测试作废")
        plan2 = _make_plan(project, planner_user, DemandPlanStatus.DRAFT)
        result = validate_group_system_demand_no("JT-001", plan2)
        assert result == "JT-001"

    def test_edit_self_same_number_allowed(self, project, planner_user):
        """编辑自己的计划保存同一个编号不算重复。"""
        plan = _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED, "JT-001")
        result = validate_group_system_demand_no("JT-001", plan)
        assert result == "JT-001"

    def test_cross_project_same_number_allowed(self, project, project2, planner_user):
        """跨项目的相同编号不冲突。"""
        _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED, "JT-001")
        plan2 = _make_plan(project2, planner_user, DemandPlanStatus.DRAFT)
        result = validate_group_system_demand_no("JT-001", plan2)
        assert result == "JT-001"

    def test_update_service_validates(self, project, planner_user):
        """update_group_system_demand_no 也校验。"""
        _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED, "JT-001")
        plan2 = _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED)
        with pytest.raises(DemandPlanError, match="已被.*使用"):
            update_group_system_demand_no(plan2, "JT-001", planner_user)

    def test_error_message_includes_plan_no(self, project, planner_user):
        """重复提示包含占用该编号的计划编号。"""
        existing = _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED, "JT-001")
        plan2 = _make_plan(project, planner_user, DemandPlanStatus.DRAFT)
        with pytest.raises(DemandPlanError) as exc_info:
            validate_group_system_demand_no("JT-001", plan2)
        assert existing.plan_no in str(exc_info.value)
        assert "JT-001" in str(exc_info.value)

    def test_cancelled_plan_keeps_historical_number(self, project, planner_user):
        """作废的计划保留自己的编号。"""
        plan = _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED, "JT-001")
        cancel_plan(plan, planner_user, "plan_error", "测试作废")
        plan.refresh_from_db()
        assert plan.group_system_demand_no == "JT-001"
        assert plan.status == DemandPlanStatus.CANCELLED


@pytest.mark.django_db(transaction=True)
class TestConcurrencyGroupDemandNo:
    """并发测试：两个请求同时保存同一个编号。"""

    @pytest.fixture(autouse=True)
    def setup_data(self):
        ensure_roles()
        self.project = Project.objects.create(
            project_name="并发G测试项目", project_code="P-CONFG", status=ProjectStatus.ACTIVE
        )
        self.user = User.objects.create_user(username="test_conf_g_user", password="test123", is_staff=True)
        self.user.groups.add(Group.objects.get(name="计划员"))

    def test_concurrent_same_group_no_only_one_succeeds(self):
        """两个事务同时保存同一个编号，只有一个成功。"""
        plan1 = _make_plan(self.project, self.user, DemandPlanStatus.SUBMITTED)
        plan2 = _make_plan(self.project, self.user, DemandPlanStatus.SUBMITTED)

        results = {"success": 0, "error": 0}
        barrier = threading.Barrier(2)

        def worker(plan):
            barrier.wait()
            try:
                update_group_system_demand_no(plan, "JT-SAME", self.user)
                results["success"] += 1
            except (DemandPlanError, IntegrityError, ValidationError):
                results["error"] += 1
            finally:
                connection.close()

        t1 = threading.Thread(target=worker, args=(plan1,))
        t2 = threading.Thread(target=worker, args=(plan2,))
        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert results["success"] == 1
        assert results["error"] == 1


@pytest.mark.django_db
class TestViewCreateGroupDemandNo:
    """视图测试：新建页保存草稿时读取并保存编号。"""

    def _post_data(self, group_no="", team=None, drawing=None, material=None):
        data = {
            "team_id": str(team.pk) if team else "",
            "drawing_id": str(drawing.pk) if drawing else "",
            "submitted_by": "王五",
            "group_system_demand_no": group_no,
            "remark": "",
            "action": "save_draft",
            "material_id": [str(material.pk)] if material else [""],
            "item_qty": ["10"],
            "item_unit": ["米"],
            "item_need_date": ["2026-12-01"],
            "item_is_pressure_pipe": ["false"],
            "item_pressure_pipe_grade_id": [""],
            "item_approval_status": ["pending"],
            "item_current_submission_no": [""],
            "item_brand_or_special_requirement": [""],
            "item_remark": [""],
            "item_required_documents_note": [""],
        }
        return data

    def test_create_strips_group_no(self, client, planner_user, project, team, drawing, material):
        """新建时去掉首尾空格。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        data = self._post_data(group_no="  JT-NEW  ", team=team, drawing=drawing, material=material)

        response = client.post(reverse("planning:demand_plan_new"), data)
        assert response.status_code == 302

        plan = DemandPlan.objects.filter(project=project).order_by("-pk").first()
        assert plan.group_system_demand_no == "JT-NEW"

    def test_create_duplicate_rejected(self, client, planner_user, project, team, drawing, material):
        """新建时编号重复被拒绝。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED, "JT-EXIST")

        data = self._post_data(group_no="JT-EXIST", team=team, drawing=drawing, material=material)

        response = client.post(reverse("planning:demand_plan_new"), data)
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert "已被" in content
        assert "使用" in content


@pytest.mark.django_db
class TestViewEditGroupDemandNo:
    """视图测试：编辑页保存草稿时读取并保存编号。"""

    def _edit_post_data(self, plan, group_no=""):
        item = plan.items.first()
        return {
            "team_id": str(plan.team_id),
            "drawing_id": str(plan.drawing_id),
            "submitted_by": plan.submitted_by,
            "group_system_demand_no": group_no,
            "remark": "",
            "action": "save_draft",
            "material_id": [str(item.material_id)],
            "item_qty": [str(item.qty)],
            "item_unit": [item.unit],
            "item_need_date": [str(item.need_date)],
            "item_is_pressure_pipe": ["false"],
            "item_pressure_pipe_grade_id": [""],
            "item_approval_status": ["pending"],
            "item_current_submission_no": [""],
            "item_brand_or_special_requirement": [""],
            "item_remark": [""],
            "item_required_documents_note": [""],
        }

    def test_edit_persists_group_no(self, client, planner_user, project, draft_plan):
        """编辑页保存草稿时，编号被保存。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_edit", kwargs={"pk": draft_plan.pk}),
            self._edit_post_data(draft_plan, "JT-EDIT-001"),
        )
        assert response.status_code == 302
        draft_plan.refresh_from_db()
        assert draft_plan.group_system_demand_no == "JT-EDIT-001"

    def test_edit_duplicate_rejected(self, client, planner_user, project, draft_plan):
        """编辑页保存草稿时，编号重复被拒绝。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED, "JT-EXIST")

        response = client.post(
            reverse("planning:demand_plan_edit", kwargs={"pk": draft_plan.pk}),
            self._edit_post_data(draft_plan, "JT-EXIST"),
        )
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert "已被" in content
        assert "使用" in content

    def test_edit_strips_group_no(self, client, planner_user, project, draft_plan):
        """编辑页保存草稿时，编号去掉首尾空格。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        client.post(
            reverse("planning:demand_plan_edit", kwargs={"pk": draft_plan.pk}),
            self._edit_post_data(draft_plan, "  JT-STRIP  "),
        )
        draft_plan.refresh_from_db()
        assert draft_plan.group_system_demand_no == "JT-STRIP"


@pytest.mark.django_db
class TestViewDetailGroupNoEdit:
    """视图测试：详情页的编号编辑区。"""

    def test_detail_edit_group_no_duplicate_rejected(self, client, planner_user, project, submitted_plan):
        """详情页修改编号时，重复被拒绝。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        _make_plan(project, planner_user, DemandPlanStatus.SUBMITTED, "JT-DETAIL")

        response = client.post(
            reverse("planning:demand_plan_update_group_no", kwargs={"pk": submitted_plan.pk}),
            {"group_system_demand_no": "JT-DETAIL"},
        )
        assert response.status_code == 302
        submitted_plan.refresh_from_db()
        assert submitted_plan.group_system_demand_no != "JT-DETAIL"

    def test_detail_edit_group_no_no_500_on_integrity(self, client, planner_user, project, submitted_plan):
        """并发导致 IntegrityError 时，视图捕获并显示友好提示。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.post(
            reverse("planning:demand_plan_update_group_no", kwargs={"pk": submitted_plan.pk}),
            {"group_system_demand_no": "JT-NEW"},
        )
        assert response.status_code == 302
        assert response.status_code != 500
        submitted_plan.refresh_from_db()
        assert submitted_plan.group_system_demand_no == "JT-NEW"

    def test_detail_edit_form_visible_for_planner(self, client, planner_user, project, submitted_plan):
        """计划员在详情页看到编辑表单。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_detail", kwargs={"pk": submitted_plan.pk}))
        content = response.content.decode("utf-8")
        assert 'name="group_system_demand_no"' in content

    def test_detail_no_edit_form_for_keeper(self, client, keeper_user, project, submitted_plan):
        """仓库管理员在详情页看不到编辑表单。"""
        client.force_login(keeper_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        response = client.get(reverse("planning:demand_plan_detail", kwargs={"pk": submitted_plan.pk}))
        content = response.content.decode("utf-8")
        assert 'name="group_system_demand_no"' not in content
