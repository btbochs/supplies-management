"""T10: 附件测试 fixtures。"""

from __future__ import annotations

from datetime import date

import pytest
from django.contrib.auth.models import Group, User

from apps.attachments.models import AttachmentType
from apps.attachments.registry import _ATTACHMENT_REGISTRY, register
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
from apps.planning.models import DemandPlan, DemandPlanItem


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
def t10_project2(db):
    return Project.objects.create(project_name="T10其他项目", project_code="T10P2", status=ProjectStatus.ACTIVE)


@pytest.fixture
def t10_team(t10_project):
    return Team.objects.create(project=t10_project, team_name="T10班组", leader="张三")


@pytest.fixture
def t10_drawing(t10_project):
    return DrawingInfo.objects.create(project=t10_project, drawing_no="DWG-T10", purpose="测试")


@pytest.fixture
def t10_material(db):
    std = StandardReference.objects.create(
        standard_family_code="GB 8163",
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    return MaterialMaster.objects.create(variety=variety, material_texture=texture, standard_reference=std)


@pytest.fixture
def t10_demand_plan(t10_project, t10_team, t10_drawing, t10_planner, t10_material):
    plan = DemandPlan.objects.create(
        project=t10_project,
        team=t10_team,
        drawing=t10_drawing,
        submitted_by="王五",
        entered_by=t10_planner,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=t10_material,
        qty=10,
        unit="米",
        need_date=date(2026, 12, 1),
    )
    return plan


@pytest.fixture
def t10_demand_plan_other_project(t10_project2, t10_planner, t10_material):
    team2 = Team.objects.create(project=t10_project2, team_name="其他班组", leader="李四")
    drawing2 = DrawingInfo.objects.create(project=t10_project2, drawing_no="DWG-OTHER", purpose="其他")
    plan = DemandPlan.objects.create(
        project=t10_project2,
        team=team2,
        drawing=drawing2,
        submitted_by="赵六",
        entered_by=t10_planner,
    )
    DemandPlanItem.objects.create(
        demand_plan=plan,
        line_no=1,
        material=t10_material,
        qty=5,
        unit="米",
        need_date=date(2026, 12, 1),
    )
    return plan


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
def t10_superuser(db):
    return User.objects.create_superuser(username="test_super_t10", password="test123", email="super@test.com")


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
    """注册 Project 作为测试对象（模拟收料单配置：仓库管理员可上传）。"""
    register(
        Project,
        allowed_types=[AttachmentType.OTHER, AttachmentType.CHANGE_EVIDENCE],
        upload_groups=["计划员", "信息管理员", "仓库管理员"],
        delete_groups=["计划员", "信息管理员"],
        view_groups=["计划员", "信息管理员", "仓库管理员"],
    )
    yield t10_project
    key = f"{t10_project._meta.app_label}.{t10_project.__class__.__name__}"
    _ATTACHMENT_REGISTRY.pop(key, None)
