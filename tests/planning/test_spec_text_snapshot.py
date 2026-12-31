"""T5d 第 5 条：需求计划明细的规格快照 spec_text_snapshot 由共用显示函数生成。

快照要包含编码、名称、规格型号、材质、压力等级、标准号（为空省略），
与 format_material_display 完全一致；历史数据不处理。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from apps.core.models import (
    DictMaterialTexture,
    DictPressureGrade,
    MaterialVariety,
    StandardReference,
)
from apps.core.services.material import create_concrete_material
from apps.core.utils import format_material_display
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan

pytestmark = pytest.mark.django_db


def _make_plan(project, team, drawing, planner_user, material, qty=Decimal("10")):
    plan = DemandPlan.objects.create(
        project=project,
        team=team,
        drawing=drawing,
        submitted_by="王五",
        entered_by=planner_user,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=material,
        qty=qty,
        unit=material.variety.base_unit,
        need_date=date(2026, 12, 1),
    )
    return plan


@pytest.fixture
def elbow_material(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 12459",
        standard_no="GB/T 12459-2017",
        standard_name="钢制对焊无缝管件",
    )
    pn16 = DictPressureGrade.objects.create(system="PN", grade="16")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    variety = MaterialVariety.objects.create(name="弯头", spec_model="Φ219×8", base_unit="个")
    return create_concrete_material(
        variety=variety, material_texture=texture, pressure_grade=pn16, standard_reference=std
    )


@pytest.fixture
def pipe_material(db):
    """没有压力等级的物资。"""
    std = StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )
    texture = DictMaterialTexture.objects.create(texture_name="20")
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="kg", site_unit="米")
    return create_concrete_material(variety=variety, material_texture=texture, standard_reference=std)


class TestSpecTextSnapshot:
    def test_snapshot_uses_shared_display_function(self, project, team, drawing, planner_user, elbow_material):
        plan = _make_plan(project, team, drawing, planner_user, elbow_material)
        submit_plan(plan, planner_user)

        item = plan.items.get()
        assert item.spec_text_snapshot == format_material_display(elbow_material)

    def test_snapshot_contains_pressure_grade(self, project, team, drawing, planner_user, elbow_material):
        plan = _make_plan(project, team, drawing, planner_user, elbow_material)
        submit_plan(plan, planner_user)

        snapshot = plan.items.get().spec_text_snapshot
        assert "PN 16" in snapshot
        assert elbow_material.material_code in snapshot
        assert "弯头" in snapshot
        assert "Φ219×8" in snapshot
        assert "20" in snapshot
        assert "GB/T 12459-2017" in snapshot

    def test_snapshot_omits_empty_pressure_grade(self, project, team, drawing, planner_user, pipe_material):
        plan = _make_plan(project, team, drawing, planner_user, pipe_material)
        submit_plan(plan, planner_user)

        snapshot = plan.items.get().spec_text_snapshot
        assert snapshot == format_material_display(pipe_material)
        assert "PN" not in snapshot
        assert "  " not in snapshot
