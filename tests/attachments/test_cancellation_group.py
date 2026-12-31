"""T10: DemandPlanCancellation group_id 字段测试。"""

from __future__ import annotations

import uuid
from datetime import date

import pytest
from django.contrib.auth.models import Group, User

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
from apps.planning.models import (
    CancellationReasonType,
    DemandPlan,
    DemandPlanCancellation,
    DemandPlanItem,
)


@pytest.fixture
def cancel_project(db):
    return Project.objects.create(project_name="T10Cancel", project_code="T10C", status=ProjectStatus.ACTIVE)


@pytest.fixture
def cancel_team(cancel_project):
    return Team.objects.create(project=cancel_project, team_name="班组", leader="张三")


@pytest.fixture
def cancel_drawing(cancel_project):
    return DrawingInfo.objects.create(project=cancel_project, drawing_no="DWG-T10", purpose="测试")


@pytest.fixture
def cancel_material(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 8163", standard_no="GB/T 8163-2018", standard_name="无缝钢管"
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def cancel_user(db):
    user = User.objects.create_user(username="test_cancel_t10", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.mark.django_db
class TestCancellationGroupId:
    def test_group_id_nullable(self, cancel_project, cancel_team, cancel_drawing, cancel_user, cancel_material):
        plan = DemandPlan.objects.create(
            project=cancel_project,
            team=cancel_team,
            drawing=cancel_drawing,
            submitted_by="王五",
            entered_by=cancel_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=cancel_material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        cancel = DemandPlanCancellation.objects.create(
            demand_plan=plan,
            reason_type=CancellationReasonType.PLAN_ERROR,
            reason_desc="测试",
            recorded_by=cancel_user,
        )
        assert cancel.group_id is None

    def test_group_id_settable(self, cancel_project, cancel_team, cancel_drawing, cancel_user, cancel_material):
        plan = DemandPlan.objects.create(
            project=cancel_project,
            team=cancel_team,
            drawing=cancel_drawing,
            submitted_by="王五",
            entered_by=cancel_user,
        )
        DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=cancel_material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        gid = uuid.uuid4()
        cancel = DemandPlanCancellation.objects.create(
            demand_plan=plan,
            reason_type=CancellationReasonType.PLAN_ERROR,
            reason_desc="测试",
            recorded_by=cancel_user,
            group_id=gid,
        )
        cancel.refresh_from_db()
        assert cancel.group_id == gid

    def test_multiple_cancellations_same_group(
        self, cancel_project, cancel_team, cancel_drawing, cancel_user, cancel_material
    ):
        plan = DemandPlan.objects.create(
            project=cancel_project,
            team=cancel_team,
            drawing=cancel_drawing,
            submitted_by="王五",
            entered_by=cancel_user,
        )
        item1 = DemandPlanItem.objects.create(
            demand_plan=plan, line_no=1, material=cancel_material, qty=10, unit="米", need_date=date(2026, 12, 1)
        )
        item2 = DemandPlanItem.objects.create(
            demand_plan=plan, line_no=2, material=cancel_material, qty=20, unit="米", need_date=date(2026, 12, 1)
        )
        gid = uuid.uuid4()
        c1 = DemandPlanCancellation.objects.create(
            demand_plan=plan,
            demand_plan_item=item1,
            reason_type=CancellationReasonType.PLAN_ERROR,
            reason_desc="测试",
            recorded_by=cancel_user,
            group_id=gid,
        )
        c2 = DemandPlanCancellation.objects.create(
            demand_plan=plan,
            demand_plan_item=item2,
            reason_type=CancellationReasonType.PLAN_ERROR,
            reason_desc="测试",
            recorded_by=cancel_user,
            group_id=gid,
        )
        same_group = DemandPlanCancellation.objects.filter(group_id=gid)
        assert same_group.count() == 2
        assert c1.group_id == c2.group_id
