"""T10b: 用户组权限与集中配置一致性测试。"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import Group


@pytest.mark.django_db
class TestPermissionAlignment:
    def test_planner_has_delete_for_basic_data(self):
        from apps.core.services.deletion import DELETE_PERMISSIONS
        from apps.core.services.roles import PLANNER

        planner_group = Group.objects.get(name=PLANNER)
        planner_perms = set(planner_group.permissions.values_list("codename", flat=True))
        for model_name, roles in DELETE_PERMISSIONS.items():
            if PLANNER in roles:
                codename = f"delete_{model_name.lower()}"
                assert codename in planner_perms, f"计划员应有 {codename}"

    def test_info_admin_has_delete_for_draft(self):
        from apps.core.services.deletion import DELETE_PERMISSIONS
        from apps.core.services.roles import INFO_ADMIN

        info_group = Group.objects.get(name=INFO_ADMIN)
        info_perms = set(info_group.permissions.values_list("codename", flat=True))
        for model_name, roles in DELETE_PERMISSIONS.items():
            if INFO_ADMIN in roles:
                codename = f"delete_{model_name.lower()}"
                assert codename in info_perms, f"信息管理员应有 {codename}"

    def test_keeper_delete_permissions_match_config(self):
        from apps.core.services.deletion import DELETE_PERMISSIONS
        from apps.core.services.roles import KEEPER

        keeper_group = Group.objects.get(name=KEEPER)
        keeper_perms = set(keeper_group.permissions.values_list("codename", flat=True))
        for model_name, roles in DELETE_PERMISSIONS.items():
            codename = f"delete_{model_name.lower()}"
            if KEEPER in roles:
                assert codename in keeper_perms, f"仓库管理员应有 {codename}"
            else:
                assert codename not in keeper_perms, f"仓库管理员不应有 {codename}"

    def test_no_extra_delete_perms_in_groups(self):
        from apps.core.services.deletion import DELETE_PERMISSIONS
        from apps.core.services.roles import INFO_ADMIN, KEEPER, PLANNER

        all_configured = set()
        for model_name, roles in DELETE_PERMISSIONS.items():
            for role in roles:
                all_configured.add((role, f"delete_{model_name.lower()}"))

        for role_name in [PLANNER, INFO_ADMIN, KEEPER]:
            group = Group.objects.get(name=role_name)
            group_delete_perms = {
                p for p in group.permissions.values_list("codename", flat=True) if p.startswith("delete_")
            }
            expected = {codename for rn, codename in all_configured if rn == role_name}
            extra = group_delete_perms - expected
            assert not extra, f"{role_name} 有多余的删除权限: {extra}"
