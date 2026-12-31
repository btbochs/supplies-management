"""T1: 管理命令测试（setup_roles、create_test_users、rebuild_lineage_groups）。"""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command

from apps.core.models import DictMaterialTexture, StandardReference, StandardStatus
from apps.core.services.material import create_concrete_material, create_variety

pytestmark = pytest.mark.django_db

User = get_user_model()


class TestSetupRolesCommand:
    def test_creates_groups(self):
        # 迁移已创建用户组，这里验证它们存在
        assert Group.objects.filter(name="计划员").exists()
        assert Group.objects.filter(name="信息管理员").exists()
        assert Group.objects.filter(name="仓库管理员").exists()

    def test_idempotent(self):
        # 再次运行 setup_roles 不应报错
        call_command("setup_roles")
        call_command("setup_roles")
        assert Group.objects.filter(name="计划员").count() == 1

    def test_groups_have_permissions(self):
        planner = Group.objects.get(name="计划员")
        assert planner.permissions.count() > 0


class TestCreateTestUsersCommand:
    def test_creates_users_without_prior_setup(self, monkeypatch, settings):
        """在只执行过迁移的空数据库上直接运行 create_test_users 应成功。"""
        settings.DEBUG = True
        monkeypatch.setenv("TEST_PASSWORD", "testpass123")
        call_command("create_test_users")
        assert User.objects.filter(username="test_planner").exists()
        assert User.objects.filter(username="test_info").exists()
        assert User.objects.filter(username="test_keeper").exists()

    def test_users_in_correct_groups(self, monkeypatch, settings):
        settings.DEBUG = True
        monkeypatch.setenv("TEST_PASSWORD", "testpass123")
        call_command("create_test_users")
        planner = User.objects.get(username="test_planner")
        assert planner.groups.filter(name="计划员").exists()
        info = User.objects.get(username="test_info")
        assert info.groups.filter(name="信息管理员").exists()
        keeper = User.objects.get(username="test_keeper")
        assert keeper.groups.filter(name="仓库管理员").exists()

    def test_idempotent(self, monkeypatch, settings):
        settings.DEBUG = True
        monkeypatch.setenv("TEST_PASSWORD", "testpass123")
        call_command("create_test_users")
        monkeypatch.setenv("TEST_PASSWORD", "newpass456")
        call_command("create_test_users")
        assert User.objects.filter(username="test_planner").count() == 1
        planner = User.objects.get(username="test_planner")
        assert planner.check_password("newpass456")

    def test_refuses_debug_false(self, settings):
        settings.DEBUG = False
        from django.core.management import call_command
        from django.core.management.base import CommandError

        with pytest.raises(CommandError):
            call_command("create_test_users")


class TestRebuildLineageGroupsCommand:
    def test_rebuilds_lineage(self):
        std1 = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2008",
            standard_name="test",
            status=StandardStatus.ABOLISHED,
        )
        std2 = StandardReference.objects.create(
            standard_family_code="GB/T 8163",
            standard_no="GB/T 8163-2018",
            standard_name="test",
            status=StandardStatus.ACTIVE,
        )
        texture = DictMaterialTexture.objects.create(texture_name="20号")
        variety = create_variety(name="无缝钢管", spec_model="Φ159×6", base_unit="kg")
        m1 = create_concrete_material(variety, material_texture=texture, standard_reference=std1)
        m2 = create_concrete_material(variety, material_texture=texture, standard_reference=std2)
        old_lineage = m1.lineage_group_id
        assert m1.lineage_group_id == m2.lineage_group_id
        call_command("rebuild_lineage_groups")
        m1.refresh_from_db()
        m2.refresh_from_db()
        assert m1.lineage_group_id == m2.lineage_group_id
        assert m1.lineage_group_id == old_lineage

    def test_idempotent(self):
        texture = DictMaterialTexture.objects.create(texture_name="混合")
        variety = create_variety(name="辅材", spec_model="杂项", base_unit="个")
        m = create_concrete_material(variety, material_texture=texture)
        lineage_before = m.lineage_group_id
        call_command("rebuild_lineage_groups")
        call_command("rebuild_lineage_groups")
        m.refresh_from_db()
        assert m.lineage_group_id == lineage_before
