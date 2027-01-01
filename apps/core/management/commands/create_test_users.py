"""T1/T5e: 创建测试账号（含第二名计划员、第二名仓库管理员，用于验证人员隔离）。"""

from __future__ import annotations

import getpass
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError

from apps.core.services.roles import ensure_roles_if_missing

USERS = [
    ("test_planner", "计划员"),
    ("test_planner2", "计划员"),
    ("test_info", "信息管理员"),
    ("test_keeper", "仓库管理员"),
    ("test_keeper2", "仓库管理员"),
    ("test_manager", "部门主管"),
]


class Command(BaseCommand):
    help = "创建测试账号（计划员×2、信息管理员、仓库管理员×2、部门主管），密码从环境变量或交互输入获取"

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("生产环境（DEBUG=False）不允许运行此命令")

        password = os.environ.get("TEST_PASSWORD")
        if not password:
            password = getpass.getpass("请输入测试账号的统一密码：")
        if not password:
            raise CommandError("密码不能为空")

        ensure_roles_if_missing()

        User = get_user_model()
        for username, group_name in USERS:
            group = Group.objects.get(name=group_name)
            user, created = User.objects.get_or_create(username=username)
            user.set_password(password)
            user.is_staff = True
            user.save()
            user.groups.clear()
            user.groups.add(group)
            action = "创建" if created else "更新密码"
            self.stdout.write(self.style.SUCCESS(f"{action}：{username} → {group_name}"))
