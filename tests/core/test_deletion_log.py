"""T10b: DeletionLog 模型测试。"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import User

from apps.core.models import DeletionLog, Project, ProjectStatus


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(username="admin_log", password="test123", email="a@b.com")


@pytest.fixture
def test_project(db):
    return Project.objects.create(project_name="测试项目", project_code="P001", status=ProjectStatus.ACTIVE)


@pytest.mark.django_db
class TestDeletionLogCreate:
    def test_create_deletion_log(self, admin_user, test_project):
        log = DeletionLog.objects.create(
            object_type="MaterialMaster",
            object_id=999,
            object_name="物资 M000123",
            snapshot={"material_code": "M000123", "name": "钢管"},
            project=test_project,
            reason="测试删除",
            deleted_by=admin_user,
        )
        assert log.pk is not None
        assert log.object_type == "MaterialMaster"
        assert log.object_id == 999
        assert log.object_name == "物资 M000123"
        assert log.snapshot == {"material_code": "M000123", "name": "钢管"}
        assert log.project == test_project
        assert log.reason == "测试删除"
        assert log.deleted_by == admin_user
        assert log.deleted_at is not None

    def test_create_without_project(self, admin_user):
        log = DeletionLog.objects.create(
            object_type="Supplier",
            object_id=1,
            object_name="供应商 A",
            snapshot={},
            reason="无用数据",
            deleted_by=admin_user,
        )
        assert log.project is None


@pytest.mark.django_db
class TestDeletionLogImmutable:
    def test_queryset_delete_raises(self, admin_user):
        DeletionLog.objects.create(object_type="X", object_id=1, object_name="X", reason="test", deleted_by=admin_user)
        with pytest.raises(PermissionError, match="删除日志不可删除"):
            DeletionLog.objects.all().delete()

    def test_queryset_update_raises(self, admin_user):
        DeletionLog.objects.create(object_type="X", object_id=1, object_name="X", reason="test", deleted_by=admin_user)
        with pytest.raises(PermissionError, match="删除日志不可修改"):
            DeletionLog.objects.all().update(reason="改过的原因")

    def test_filter_delete_raises(self, admin_user):
        DeletionLog.objects.create(object_type="X", object_id=1, object_name="X", reason="test", deleted_by=admin_user)
        with pytest.raises(PermissionError, match="删除日志不可删除"):
            DeletionLog.objects.filter(object_type="X").delete()

    def test_filter_update_raises(self, admin_user):
        DeletionLog.objects.create(object_type="X", object_id=1, object_name="X", reason="test", deleted_by=admin_user)
        with pytest.raises(PermissionError, match="删除日志不可修改"):
            DeletionLog.objects.filter(object_type="X").update(reason="改")

    def test_instance_save_after_create_raises(self, admin_user):
        log = DeletionLog.objects.create(
            object_type="X", object_id=1, object_name="X", reason="test", deleted_by=admin_user
        )
        log.reason = "修改了"
        with pytest.raises(PermissionError, match="删除日志不可修改"):
            log.save()

    def test_instance_delete_raises(self, admin_user):
        log = DeletionLog.objects.create(
            object_type="X", object_id=1, object_name="X", reason="test", deleted_by=admin_user
        )
        with pytest.raises(PermissionError, match="删除日志不可删除"):
            log.delete()
