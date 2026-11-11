"""T10: 附件测试 fixtures。"""

from __future__ import annotations

import pytest
from django.contrib.auth.models import Group, User

from apps.attachments.models import AttachmentType
from apps.attachments.registry import _ATTACHMENT_REGISTRY, register
from apps.core.models import Project, ProjectStatus


@pytest.fixture
def attachment_root(tmp_path, settings):
    """使用临时目录作为附件根目录。"""
    root = tmp_path / "attachments"
    root.mkdir()
    settings.ATTACHMENT_ROOT = root
    return root


@pytest.fixture
def t10_project(db):
    return Project.objects.create(project_name="T10测试项目", project_code="T10P", status=ProjectStatus.ACTIVE)


@pytest.fixture
def t10_planner(db):
    user = User.objects.create_user(username="test_planner_t10", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="计划员"))
    return user


@pytest.fixture
def t10_info_admin(db):
    user = User.objects.create_user(username="test_info_t10", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="信息管理员"))
    return user


@pytest.fixture
def t10_keeper(db):
    user = User.objects.create_user(username="test_keeper_t10", password="test123", is_staff=True)
    user.groups.add(Group.objects.get(name="仓库管理员"))
    return user


@pytest.fixture
def pdf_content():
    return b"%PDF-1.4 fake pdf content for testing"


@pytest.fixture
def jpg_content():
    return b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00fake jpg"


@pytest.fixture
def png_content():
    return b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR fake png content"


@pytest.fixture
def txt_content():
    return b"This is plain text, not a PDF"


@pytest.fixture
def exe_content():
    return b"MZ\x90\x00\x03\x00\x00\x00fake exe"


@pytest.fixture
def registered_test_model(t10_project):
    """注册 Project 作为测试对象（用于仓库管理员上传测试等场景）。"""
    register(
        Project,
        allowed_types=[AttachmentType.OTHER],
        upload_groups=["计划员", "信息管理员", "仓库管理员"],
        delete_groups=["计划员", "信息管理员"],
        view_groups=["计划员", "信息管理员", "仓库管理员"],
    )
    yield t10_project
    key = f"{t10_project._meta.app_label}.{t10_project.__class__.__name__}"
    _ATTACHMENT_REGISTRY.pop(key, None)
