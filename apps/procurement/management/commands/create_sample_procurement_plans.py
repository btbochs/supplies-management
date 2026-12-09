"""生成采购计划测试数据的管理命令。"""

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.core.models import MaterialMaster, Project
from apps.planning.models import DemandPlanItem
from apps.procurement.services.procurement_plan import (
    create_procurement_plan_from_demands,
    mark_completed,
    mark_reported,
    void_plan,
)


class Command(BaseCommand):
    help = "生成采购计划测试数据（需要已存在的项目、用户和需求计划明细）"

    def add_arguments(self, parser):
        parser.add_argument(
            "--project-code",
            type=str,
            default="P001",
            help="项目编码，默认 P001",
        )
        parser.add_argument(
            "--username",
            type=str,
            default="test_planner",
            help="用户名，默认 test_planner",
        )

    def handle(self, *args, **options):
        project_code = options["project_code"]
        username = options["username"]

        try:
            project = Project.objects.get(project_code=project_code)
        except Project.DoesNotExist:
            raise CommandError(f"项目 {project_code} 不存在")

        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            raise CommandError(f"用户 {username} 不存在")

        demand_items = list(
            DemandPlanItem.objects.filter(
                demand_plan__project=project,
                demand_plan__status="submitted",
            ).select_related("demand_plan", "material")[:10]
        )

        if len(demand_items) < 3:
            raise CommandError(
                f"项目 {project_code} 中已提交的需求计划明细不足 3 条，"
                f"当前只有 {len(demand_items)} 条。"
                f"请先创建并提交需求计划。"
            )

        self.stdout.write(f"找到 {len(demand_items)} 条需求计划明细")

        with transaction.atomic():
            ids_1 = [demand_items[0].id]
            plan1 = create_procurement_plan_from_demands(
                project=project,
                user=user,
                demand_item_ids=ids_1,
                remark="测试草稿状态",
            )
            self.stdout.write(self.style.SUCCESS(f"创建草稿计划: {plan1.plan_no}"))

            ids_2 = [demand_items[1].id]
            plan2 = create_procurement_plan_from_demands(
                project=project,
                user=user,
                demand_item_ids=ids_2,
                remark="测试已上报状态",
            )
            mark_reported(plan2, "JT-TEST-001", user)
            self.stdout.write(self.style.SUCCESS(f"创建已上报计划: {plan2.plan_no}"))

            ids_3 = [demand_items[2].id]
            plan3 = create_procurement_plan_from_demands(
                project=project,
                user=user,
                demand_item_ids=ids_3,
                remark="测试已完成状态",
            )
            mark_reported(plan3, "JT-TEST-002", user)
            mark_completed(plan3)
            self.stdout.write(self.style.SUCCESS(f"创建已完成计划: {plan3.plan_no}"))

            if len(demand_items) >= 4:
                ids_4 = [demand_items[3].id]
                plan4 = create_procurement_plan_from_demands(
                    project=project,
                    user=user,
                    demand_item_ids=ids_4,
                    remark="测试已作废状态",
                )
                mark_reported(plan4, "JT-TEST-003", user)
                void_plan(plan4, "测试作废", user)
                self.stdout.write(self.style.SUCCESS(f"创建已作废计划: {plan4.plan_no}"))

        self.stdout.write(self.style.SUCCESS("\n测试数据生成完成！"))
        self.stdout.write(f"请访问: http://127.0.0.1:8000/procurement/plan/")
