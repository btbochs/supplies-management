"""T10b: delete_with_reason 服务函数测试。"""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth.models import Group, User

from apps.core.models import (
    DeletionLog,
    DictCategory,
    DictPressurePipeGrade,
    DictWarehouse,
    DrawingInfo,
    MaterialAlias,
    MaterialMaster,
    MaterialUnitConversion,
    Project,
    ProjectStatus,
    StandardReference,
    Supplier,
    Team,
)
from apps.planning.models import DemandPlan, DemandPlanItem


@pytest.fixture
def project(db):
    return Project.objects.create(project_name="测试项目", project_code="P001", status=ProjectStatus.ACTIVE)


@pytest.fixture
def std(db):
    return StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )


@pytest.fixture
def material(std):
    from apps.core.models import DictMaterialTexture, MaterialVariety

    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def team(project):
    return Team.objects.create(project=project, team_name="班组A")


@pytest.fixture
def drawing(project):
    return DrawingInfo.objects.create(project=project, drawing_no="DWG-001", drawing_version="v1")


@pytest.fixture
def planner(db):
    user = User.objects.create_user(username="planner_del", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def info_admin(db):
    user = User.objects.create_user(username="info_del", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="信息管理员"))
    return user


@pytest.fixture
def keeper(db):
    user = User.objects.create_user(username="keeper_del", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="仓库管理员"))
    return user


@pytest.fixture
def superuser(db):
    return User.objects.create_superuser(username="super_del", password="test123", email="s@b.com")


def _delete(obj, user, reason="测试删除"):
    from apps.core.services.deletion import delete_with_reason

    return delete_with_reason(obj, user, reason)


@pytest.mark.django_db
class TestReasonValidation:
    def test_empty_reason_rejected(self, material, planner):
        with pytest.raises(ValueError, match="删除原因不能为空"):
            _delete(material, planner, "")

    def test_whitespace_only_rejected(self, material, planner):
        with pytest.raises(ValueError, match="删除原因不能为空"):
            _delete(material, planner, "   ")

    def test_too_short_rejected(self, material, planner):
        with pytest.raises(ValueError, match="至少.*2.*个字"):
            _delete(material, planner, "删")

    def test_valid_reason_accepted(self, material, planner):
        _delete(material, planner, "测试删除")


@pytest.mark.django_db
class TestBasicDataDeletePermission:
    def test_planner_can_delete_unreferenced_material(self, material, planner):
        pk = material.pk
        _delete(material, planner, "无用物资")
        assert not MaterialMaster.objects.filter(pk=pk).exists()

    def test_planner_can_delete_supplier(self, planner):
        s = Supplier.objects.create(supplier_name="供应商A")
        pk = s.pk
        _delete(s, planner, "不再合作")
        assert not Supplier.objects.filter(pk=pk).exists()

    def test_planner_can_delete_warehouse(self, project, planner):
        w = DictWarehouse.objects.create(project=project, warehouse_name="临时仓库")
        pk = w.pk
        _delete(w, planner, "不再使用")
        assert not DictWarehouse.objects.filter(pk=pk).exists()

    def test_planner_can_delete_team(self, team, planner):
        pk = team.pk
        _delete(team, planner, "测试数据")
        assert not Team.objects.filter(pk=pk).exists()

    def test_planner_can_delete_drawing(self, drawing, planner):
        pk = drawing.pk
        _delete(drawing, planner, "作废图号")
        assert not DrawingInfo.objects.filter(pk=pk).exists()

    def test_info_admin_cannot_delete_basic_data(self, material, info_admin):
        with pytest.raises(PermissionError, match="无权"):
            _delete(material, info_admin, "测试")
        assert MaterialMaster.objects.filter(pk=material.pk).exists()

    def test_keeper_cannot_delete_basic_data(self, material, keeper):
        with pytest.raises(PermissionError, match="无权"):
            _delete(material, keeper, "测试")
        assert MaterialMaster.objects.filter(pk=material.pk).exists()

    def test_superuser_can_delete_basic_data(self, material, superuser):
        pk = material.pk
        _delete(material, superuser, "运维删除")
        assert not MaterialMaster.objects.filter(pk=pk).exists()


@pytest.mark.django_db
class TestReferencedBasicDataReject:
    def test_material_referenced_by_demand_plan(self, material, project, team, drawing, planner):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        with pytest.raises(ValueError, match="被.*引用"):
            _delete(material, planner, "删除")
        assert MaterialMaster.objects.filter(pk=material.pk).exists()

    def test_team_referenced_by_demand_plan(self, team, project, drawing, planner, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        with pytest.raises(ValueError, match="被.*引用"):
            _delete(team, planner, "删除")
        assert Team.objects.filter(pk=team.pk).exists()

    def test_drawing_referenced_by_demand_plan(self, drawing, project, team, planner, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        with pytest.raises(ValueError, match="被.*引用"):
            _delete(drawing, planner, "删除")
        assert DrawingInfo.objects.filter(pk=drawing.pk).exists()

    def test_reject_message_contains_reference_info(self, material, project, team, drawing, planner):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        with pytest.raises(ValueError, match="需求计划"):
            _delete(material, planner, "删除")


@pytest.mark.django_db
class TestDeletionLogCreation:
    def test_log_created_on_delete(self, material, planner):
        pk = material.pk
        _delete(material, planner, "无用物资清理")
        log = DeletionLog.objects.get(object_type="MaterialMaster", object_id=pk)
        assert log.reason == "无用物资清理"
        assert log.deleted_by == planner
        assert "material_code" in log.snapshot or "name" in log.snapshot

    def test_log_snapshot_content(self, planner):
        s = Supplier.objects.create(supplier_name="供应商B", credit_code="91110000")
        pk = s.pk
        _delete(s, planner, "不再合作")
        log = DeletionLog.objects.get(object_type="Supplier", object_id=pk)
        assert log.snapshot["supplier_name"] == "供应商B"

    def test_log_project_set(self, project, planner):
        w = DictWarehouse.objects.create(project=project, warehouse_name="临时仓库")
        pk = w.pk
        _delete(w, planner, "不再使用")
        log = DeletionLog.objects.get(object_type="DictWarehouse", object_id=pk)
        assert log.project == project


@pytest.mark.django_db
class TestCannotDeleteProtectedObjects:
    def test_cannot_delete_submitted_plan(self, project, team, drawing, planner, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        from apps.planning.services.demand_plan import submit_plan

        submit_plan(plan, planner)
        with pytest.raises(ValueError, match="不可删除"):
            _delete(plan, planner, "删除")
        plan.refresh_from_db()
        assert plan.status == "submitted"

    def test_cannot_delete_cancellation_record(self, project, team, drawing, planner, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        from apps.planning.services.demand_plan import cancel_plan, submit_plan

        submit_plan(plan, planner)
        cancel_plan(plan, planner, "plan_error", "测试作废")
        from apps.planning.models import DemandPlanCancellation

        cancellation = DemandPlanCancellation.objects.first()
        with pytest.raises(ValueError, match="不可删除"):
            _delete(cancellation, planner, "删除")

    def test_cannot_delete_deletion_log(self, planner, superuser):
        s = Supplier.objects.create(supplier_name="供应商C")
        _delete(s, planner, "不再合作")
        log = DeletionLog.objects.first()
        with pytest.raises(ValueError, match="不可删除"):
            _delete(log, superuser, "删除日志")

    def test_cannot_delete_system_setting(self, planner, superuser):
        from apps.core.models import SystemSetting

        setting = SystemSetting.objects.create(key="test_key", value="test_value")
        with pytest.raises(ValueError, match="不可删除"):
            _delete(setting, superuser, "删除设置")


@pytest.mark.django_db
class TestDraftDelete:
    def test_planner_can_delete_draft(self, project, team, drawing, planner, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        pk = plan.pk
        _delete(plan, planner, "录入错误")
        assert not DemandPlan.objects.filter(pk=pk).exists()

    def test_info_admin_can_delete_draft(self, project, team, drawing, info_admin, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=info_admin
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        pk = plan.pk
        _delete(plan, info_admin, "录入错误")
        assert not DemandPlan.objects.filter(pk=pk).exists()

    def test_keeper_cannot_delete_draft(self, project, team, drawing, keeper, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=keeper
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        with pytest.raises(PermissionError, match="无权"):
            _delete(plan, keeper, "删除")
        assert DemandPlan.objects.filter(pk=plan.pk).exists()

    def test_draft_delete_creates_log(self, project, team, drawing, planner, material):
        plan = DemandPlan.objects.create(
            project=project, team=team, drawing=drawing, submitted_by="王五", entered_by=planner
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        pk = plan.pk
        _delete(plan, planner, "录入错误")
        log = DeletionLog.objects.get(object_type="DemandPlan", object_id=pk)
        assert log.reason == "录入错误"
        assert "plan_no" in log.snapshot


@pytest.mark.django_db
class TestDeleteSubData:
    def test_planner_can_delete_alias(self, material, planner):
        alias = MaterialAlias.objects.create(variety=material.variety, alias_name="别名A")
        pk = alias.pk
        _delete(alias, planner, "多余别名")
        assert not MaterialAlias.objects.filter(pk=pk).exists()

    def test_planner_can_delete_conversion(self, material, planner):
        conv = MaterialUnitConversion.objects.create(
            variety=material.variety, site_unit="米", base_unit="kg", theoretical_weight_per_site_unit="0.0239"
        )
        pk = conv.pk
        _delete(conv, planner, "多余换算")
        assert not MaterialUnitConversion.objects.filter(pk=pk).exists()

    def test_planner_can_delete_category(self, planner):
        cat = DictCategory.objects.create(category_code="99", category_name="测试分类")
        pk = cat.pk
        _delete(cat, planner, "测试数据")
        assert not DictCategory.objects.filter(pk=pk).exists()

    def test_planner_can_delete_grade(self, planner):
        grade = DictPressurePipeGrade.objects.create(grade_code="TEST", grade_name="测试等级")
        pk = grade.pk
        _delete(grade, planner, "测试数据")
        assert not DictPressurePipeGrade.objects.filter(pk=pk).exists()
