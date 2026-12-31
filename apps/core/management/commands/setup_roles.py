"""T1: 创建四个用户组并分配权限（幂等）。"""

from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.core.services.roles import (
    DEPARTMENT_MANAGER,
    INFO_ADMIN,
    KEEPER,
    PLANNER,
    ensure_roles,
)


class Command(BaseCommand):
    help = "创建计划员、信息管理员、仓库管理员、部门主管四个用户组并分配权限"

    def handle(self, *args, **options):
        ensure_roles()
        self.stdout.write(
            self.style.SUCCESS(f"已创建/更新四个用户组：{PLANNER}、{INFO_ADMIN}、{KEEPER}、{DEPARTMENT_MANAGER}")
        )
