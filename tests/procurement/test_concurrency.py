"""T5a: 采购计划并发测试。"""

from __future__ import annotations

import threading
from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
from django.db import connection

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
from apps.procurement.models import ProcurementPlan
from apps.procurement.services.procurement_plan import (
    ProcurementPlanError,
    create_procurement_plan_from_demands,
    get_allocated_qty_for_demand_item,
    save_plan_allocations,
)


@pytest.mark.django_db(transaction=True)
class TestConcurrentAllocation:
    @pytest.fixture(autouse=True)
    def setup_data(self):
        ensure_roles()
        self.project = Project.objects.create(
            project_name="并发测试项目", project_code="P-CONC", status=ProjectStatus.ACTIVE
        )
        std = StandardReference.objects.create(
            standard_family_code="GB 8163",
            standard_no="GB/T 8163-2018",
            standard_name="输送流体用无缝钢管",
        )

        variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
        texture = DictMaterialTexture.objects.create(texture_name="20")
        self.material = MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)
        self.team = Team.objects.create(
            project=self.project,
            team_name="并发测试班组",
            leader="张三",
            discipline=TeamDiscipline.CIVIL,
        )
        self.drawing = DrawingInfo.objects.create(
            project=self.project,
            drawing_no="DWG-CONC",
            drawing_version="v1",
            purpose="并发测试",
        )
        self.user = User.objects.create_user(username="test_concurrent_user", password="test123", is_staff=True)
        self.user.groups.add(Group.objects.get(name="计划员"))

    def test_concurrent_create_does_not_over_allocate(self):
        plan = DemandPlan.objects.create(
            project=self.project,
            team=self.team,
            drawing=self.drawing,
            submitted_by="张三",
            entered_by=self.user,
        )
        item = DemandPlanItem.objects.create(
            demand_plan=plan,
            line_no=1,
            material=self.material,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(plan, self.user)

        results = {"success": 0, "error": 0, "errors": []}
        barrier = threading.Barrier(2)
        project = self.project
        user = self.user

        def worker():
            barrier.wait()
            try:
                create_procurement_plan_from_demands(project, user, [item.pk])
                results["success"] += 1
            except ProcurementPlanError as e:
                results["error"] += 1
                results["errors"].append(str(e))
            finally:
                connection.close()

        t1 = threading.Thread(target=worker)
        t2 = threading.Thread(target=worker)
        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        total_allocated = get_allocated_qty_for_demand_item(item)
        assert total_allocated <= Decimal("100")
        assert results["success"] + results["error"] == 2
        assert results["success"] >= 1

    def test_concurrent_save_allocations_does_not_over_allocate(self):
        demand_plan = DemandPlan.objects.create(
            project=self.project,
            team=self.team,
            drawing=self.drawing,
            submitted_by="张三",
            entered_by=self.user,
        )
        demand_item = DemandPlanItem.objects.create(
            demand_plan=demand_plan,
            line_no=1,
            material=self.material,
            qty=Decimal("100"),
            unit="米",
            need_date=date(2026, 12, 1),
        )
        submit_plan(demand_plan, self.user)

        proc_plan1 = ProcurementPlan.objects.create(project=self.project, created_by=self.user)
        proc_plan2 = ProcurementPlan.objects.create(project=self.project, created_by=self.user)

        items_data = [
            {
                "material_id": self.material.pk,
                "discipline": TeamDiscipline.CIVIL,
                "unit": "米",
                "allocations": [
                    {"demand_plan_item_id": demand_item.pk, "allocated_qty": Decimal("100")},
                ],
            }
        ]

        results = {"success": 0, "error": 0}
        barrier = threading.Barrier(2)
        user = self.user

        def worker1():
            barrier.wait()
            try:
                save_plan_allocations(proc_plan1, items_data, user)
                results["success"] += 1
            except ProcurementPlanError:
                results["error"] += 1
            finally:
                connection.close()

        def worker2():
            barrier.wait()
            try:
                save_plan_allocations(proc_plan2, items_data, user)
                results["success"] += 1
            except ProcurementPlanError:
                results["error"] += 1
            finally:
                connection.close()

        t1 = threading.Thread(target=worker1)
        t2 = threading.Thread(target=worker2)
        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        total_allocated = get_allocated_qty_for_demand_item(demand_item)
        assert total_allocated <= Decimal("100")
