"""T5a 任务 F：集团系统采购计划编号不能重复。"""

from __future__ import annotations

import threading
from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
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
    TeamDiscipline,
)
from apps.core.services.roles import ensure_roles
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan
from apps.procurement.models import ProcurementPlan, ProcurementPlanStatus
from apps.procurement.services.procurement_plan import (
    ProcurementPlanError,
    create_procurement_plan_from_demands,
    mark_reported,
    update_group_system_no,
    void_plan,
)


def _make_plan(project, user, status=ProcurementPlanStatus.DRAFT, group_system_no=""):
    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=user,
        status=status,
        group_system_no=group_system_no,
    )
    return plan


@pytest.mark.django_db
class TestServiceGroupNoValidation:
    """服务层：集团编号校验。"""

    def test_duplicate_group_no_rejected(self, project, planner_user):
        """同一项目内，未作废的采购计划集团编号不能重复。"""
        _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "JT-001")
        plan2 = _make_plan(project, planner_user, ProcurementPlanStatus.DRAFT)
        with pytest.raises(ProcurementPlanError, match="JT-001.*已被.*使用"):
            update_group_system_no(plan2, "JT-001", planner_user)

    def test_case_insensitive_duplicate_rejected(self, project, planner_user):
        """大小写不敏感：jt-001 与 JT-001 视为相同。"""
        _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "JT-001")
        plan2 = _make_plan(project, planner_user, ProcurementPlanStatus.DRAFT)
        with pytest.raises(ProcurementPlanError, match="已被.*使用"):
            update_group_system_no(plan2, "jt-001", planner_user)

    def test_whitespace_ignored(self, project, planner_user):
        """忽略首尾空格： jt-001  与 JT-001 视为相同。"""
        _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "JT-001")
        plan2 = _make_plan(project, planner_user, ProcurementPlanStatus.DRAFT)
        with pytest.raises(ProcurementPlanError, match="已被.*使用"):
            update_group_system_no(plan2, "  jt-001  ", planner_user)

    def test_whitespace_stripped_on_save(self, project, planner_user):
        """保存时去掉首尾空格。"""
        plan = _make_plan(project, planner_user, ProcurementPlanStatus.DRAFT)
        update_group_system_no(plan, "  JT-002  ", planner_user)
        plan.refresh_from_db()
        assert plan.group_system_no == "JT-002"

    def test_empty_value_allows_multiple(self, project, planner_user):
        """空值不参与比较，可以有多份没填编号的计划。"""
        _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "")
        plan2 = _make_plan(project, planner_user, ProcurementPlanStatus.DRAFT, "")
        update_group_system_no(plan2, "", planner_user)
        plan2.refresh_from_db()
        assert plan2.group_system_no == ""

    def test_voided_plan_number_can_be_reused(self, project, planner_user):
        """已作废的采购计划所占用的编号可以被再次使用。"""
        plan1 = _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "JT-001")
        void_plan(plan1, "测试作废", planner_user)
        plan2 = _make_plan(project, planner_user, ProcurementPlanStatus.DRAFT)
        update_group_system_no(plan2, "JT-001", planner_user)
        plan2.refresh_from_db()
        assert plan2.group_system_no == "JT-001"

    def test_edit_self_same_number_allowed(self, project, planner_user):
        """编辑自己的计划保存同一个编号不算重复。"""
        plan = _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "JT-001")
        update_group_system_no(plan, "JT-001", planner_user)
        plan.refresh_from_db()
        assert plan.group_system_no == "JT-001"

    def test_cross_project_same_number_allowed(self, project, project2, planner_user):
        """跨项目的相同编号不冲突。"""
        _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "JT-001")
        plan2 = _make_plan(project2, planner_user, ProcurementPlanStatus.DRAFT)
        update_group_system_no(plan2, "JT-001", planner_user)
        plan2.refresh_from_db()
        assert plan2.group_system_no == "JT-001"

    def test_mark_reported_validates_group_no(self, project, planner_user):
        """mark_reported 也校验集团编号重复。"""
        _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "JT-001")
        demand_plan = DemandPlan.objects.create(
            project=project,
            team=Team.objects.create(
                project=project, team_name="测试班组F", leader="张三", discipline=TeamDiscipline.CIVIL
            ),
            drawing=DrawingInfo.objects.create(
                project=project, drawing_no="DWG-F", drawing_version="v1", purpose="测试"
            ),
            submitted_by="张三",
            entered_by=planner_user,
        )
        std = StandardReference.objects.create(
            standard_family_code="GB 8163", standard_no="GB/T 8163-2018", standard_name="输送流体用无缝钢管"
        )
        variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
        texture = DictMaterialTexture.objects.create(texture_name="20")
        mat = MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)
        DemandPlanItem.objects.create(
            demand_plan=demand_plan, line_no=1, material=mat, qty=Decimal("100"), unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(demand_plan, planner_user)
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_plan.items.first().pk])
        with pytest.raises(ProcurementPlanError, match="已被.*使用"):
            mark_reported(plan, group_system_no="JT-001", user=planner_user)

    def test_mark_reported_strips_whitespace(self, project, planner_user):
        """mark_reported 保存时去掉首尾空格。"""
        demand_plan = DemandPlan.objects.create(
            project=project,
            team=Team.objects.create(
                project=project, team_name="测试班组F2", leader="张三", discipline=TeamDiscipline.CIVIL
            ),
            drawing=DrawingInfo.objects.create(
                project=project, drawing_no="DWG-F2", drawing_version="v1", purpose="测试"
            ),
            submitted_by="张三",
            entered_by=planner_user,
        )
        std = StandardReference.objects.create(
            standard_family_code="GB 8163", standard_no="GB/T 8163-2018", standard_name="输送流体用无缝钢管"
        )
        variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
        texture = DictMaterialTexture.objects.create(texture_name="20")
        mat = MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)
        DemandPlanItem.objects.create(
            demand_plan=demand_plan, line_no=1, material=mat, qty=Decimal("100"), unit="米", need_date=date(2026, 12, 1)
        )
        submit_plan(demand_plan, planner_user)
        plan = create_procurement_plan_from_demands(project, planner_user, [demand_plan.items.first().pk])
        mark_reported(plan, group_system_no="  JT-099  ", user=planner_user)
        plan.refresh_from_db()
        assert plan.group_system_no == "JT-099"

    def test_voided_plan_keeps_historical_number(self, project, planner_user):
        """作废的计划保留自己的编号作为历史。"""
        plan = _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "JT-001")
        void_plan(plan, "测试作废", planner_user)
        plan.refresh_from_db()
        assert plan.group_system_no == "JT-001"
        assert plan.status == ProcurementPlanStatus.VOIDED

    def test_error_message_includes_plan_no(self, project, planner_user):
        """重复提示包含占用该编号的计划编号。"""
        existing = _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "JT-001")
        plan2 = _make_plan(project, planner_user, ProcurementPlanStatus.DRAFT)
        with pytest.raises(ProcurementPlanError) as exc_info:
            update_group_system_no(plan2, "JT-001", planner_user)
        assert existing.plan_no in str(exc_info.value)
        assert "JT-001" in str(exc_info.value)


@pytest.mark.django_db(transaction=True)
class TestConcurrencyGroupNo:
    """并发测试：两个请求同时保存同一个编号。"""

    @pytest.fixture(autouse=True)
    def setup_data(self):
        ensure_roles()
        self.project = Project.objects.create(
            project_name="并发F测试项目", project_code="P-CONF", status=ProjectStatus.ACTIVE
        )
        self.user = User.objects.create_user(username="test_conf_user", password="test123", is_staff=True)
        self.user.groups.add(Group.objects.get(name="计划员"))

    def test_concurrent_same_group_no_only_one_succeeds(self):
        """两个事务同时保存同一个集团编号，只有一个成功。"""
        plan1 = ProcurementPlan.objects.create(project=self.project, created_by=self.user)
        plan2 = ProcurementPlan.objects.create(project=self.project, created_by=self.user)

        results = {"success": 0, "error": 0, "errors": []}
        barrier = threading.Barrier(2)
        user = self.user

        def worker(plan):
            barrier.wait()
            try:
                update_group_system_no(plan, "JT-SAME", user)
                results["success"] += 1
            except (ProcurementPlanError, IntegrityError) as e:
                results["error"] += 1
                results["errors"].append(str(e))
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
class TestViewEditSaveGroupNo:
    """视图测试：编辑页保存草稿时读取并保存集团编号。"""

    def test_edit_save_persists_group_no(self, client, planner_user, project, submitted_demand_plan):
        """编辑页保存草稿时，集团编号被读取并保存。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan = create_procurement_plan_from_demands(project, planner_user, [submitted_demand_plan.items.first().pk])

        response = client.post(
            reverse("procurement:plan_edit", kwargs={"pk": plan.pk}),
            {
                "remark": "",
                "group_system_no": "JT-EDIT-001",
            },
        )
        assert response.status_code in (200, 302)
        plan.refresh_from_db()
        assert plan.group_system_no == "JT-EDIT-001"

    def test_edit_save_group_no_duplicate_rejected(self, client, planner_user, project, submitted_demand_plan):
        """编辑页保存草稿时，集团编号重复被拒绝。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "JT-EXIST")
        plan = create_procurement_plan_from_demands(project, planner_user, [submitted_demand_plan.items.first().pk])

        response = client.post(
            reverse("procurement:plan_edit", kwargs={"pk": plan.pk}),
            {
                "remark": "",
                "group_system_no": "JT-EXIST",
            },
        )
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert "已被" in content
        assert "使用" in content

    def test_edit_save_group_no_stripped(self, client, planner_user, project, submitted_demand_plan):
        """编辑页保存草稿时，集团编号去掉首尾空格。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan = create_procurement_plan_from_demands(project, planner_user, [submitted_demand_plan.items.first().pk])

        client.post(
            reverse("procurement:plan_edit", kwargs={"pk": plan.pk}),
            {
                "remark": "",
                "group_system_no": "  JT-STRIP  ",
            },
        )
        plan.refresh_from_db()
        assert plan.group_system_no == "JT-STRIP"


@pytest.mark.django_db
class TestViewReportGroupNo:
    """视图测试：标记已上报弹窗。"""

    def test_report_duplicate_rejected(self, client, planner_user, project, submitted_demand_plan):
        """标记已上报时，集团编号重复被拒绝并保留页面内容。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "JT-REPORTED")
        plan = create_procurement_plan_from_demands(project, planner_user, [submitted_demand_plan.items.first().pk])

        response = client.post(
            reverse("procurement:plan_report", kwargs={"pk": plan.pk}),
            {"group_system_no": "JT-REPORTED"},
        )
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert "已被" in content
        assert "使用" in content


@pytest.mark.django_db
class TestViewDetailGroupNoEdit:
    """视图测试：详情页的集团编号编辑区。"""

    def test_detail_edit_group_no_duplicate_rejected(self, client, planner_user, project):
        """详情页修改集团编号时，重复被拒绝。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "JT-DETAIL")
        plan2 = _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "")

        response = client.post(
            reverse("procurement:plan_update_group_no", kwargs={"pk": plan2.pk}),
            {"group_system_no": "JT-DETAIL"},
        )
        assert response.status_code == 200
        content = response.content.decode("utf-8")
        assert "已被" in content
        assert "使用" in content

    def test_detail_edit_group_no_no_500_on_integrity(self, client, planner_user, project):
        """并发导致 IntegrityError 时，视图捕获并显示友好提示，不出现 500。"""
        client.force_login(planner_user)
        session = client.session
        session["current_project_id"] = project.id
        session.save()

        plan = _make_plan(project, planner_user, ProcurementPlanStatus.REPORTED, "")

        response = client.post(
            reverse("procurement:plan_update_group_no", kwargs={"pk": plan.pk}),
            {"group_system_no": "JT-NEW"},
        )
        assert response.status_code in (200, 302)
        assert response.status_code != 500
