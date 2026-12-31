import os
import re
from datetime import date
from pathlib import Path

import pytest
from django.contrib.auth.models import Group, User

os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "1")

SCREENSHOT_DIR = Path(__file__).resolve().parent.parent.parent / "screenshots"

TEST_PASSWORD = "e2e_test_pass_2026"


@pytest.fixture(scope="session")
def screenshot_dir():
    SCREENSHOT_DIR.mkdir(exist_ok=True)
    return SCREENSHOT_DIR


@pytest.fixture(autouse=True)
def _screenshot_on_failure(request, page, screenshot_dir):
    yield
    rep = getattr(request.node, "rep_call", None)
    if rep and rep.failed:
        name = re.sub(r"[^\w\-.]", "_", request.node.nodeid)
        page.screenshot(path=str(screenshot_dir / f"{name}.png"), full_page=True)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


@pytest.fixture(autouse=True)
def _e2e_settings(settings):
    settings.LOGIN_URL = "/admin/login/"


@pytest.fixture
def attachment_root(tmp_path, settings):
    root = tmp_path / "e2e_attachments"
    root.mkdir()
    settings.ATTACHMENT_ROOT = str(root)
    return root


@pytest.fixture
def e2e_project(db):
    from apps.core.models import Project

    return Project.objects.create(
        project_name="E2E测试项目",
        project_code="E2E",
        status="active",
        start_date=date.today(),
    )


@pytest.fixture
def e2e_team(e2e_project):
    from apps.core.models import Team

    return Team.objects.create(project=e2e_project, team_name="安装一班", discipline="installation")


@pytest.fixture
def e2e_drawing(e2e_project):
    from apps.core.models import DrawingInfo

    return DrawingInfo.objects.create(
        project=e2e_project,
        drawing_no="D-E2E-001",
        purpose="主厂房管道",
    )


@pytest.fixture
def e2e_standard(db):
    from apps.core.models import StandardReference

    return StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
        status="active",
        standard_family_code="GB 8163",
    )


@pytest.fixture
def e2e_material_seamless(e2e_standard):
    from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialVariety

    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster(
        variety=variety,
        material_texture=texture,
        standard_reference=e2e_standard,
    )
    mat.save()
    return mat


@pytest.fixture
def e2e_material_plate(db):
    from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialVariety, StandardReference

    std = StandardReference.objects.create(
        standard_no="GB/T 3274-2017",
        standard_name="碳素结构钢和低合金结构钢热轧钢板",
        status="active",
        standard_family_code="GB 3274",
    )
    variety = MaterialVariety.objects.create(name="钢板", spec_model="10×2000", base_unit="千克")
    texture = DictMaterialTexture.objects.create(texture_name="Q235B")
    mat = MaterialMaster(
        variety=variety,
        material_texture=texture,
        standard_reference=std,
    )
    mat.save()
    return mat


@pytest.fixture
def e2e_grade(db):
    from apps.core.models import DictPressurePipeGrade

    return DictPressurePipeGrade.objects.create(
        grade_code="GC2",
        grade_name="GC2 级",
        default_required_documents="质量证明书、无损检测报告",
    )


@pytest.fixture
def e2e_planner(e2e_project):
    from apps.core.services.roles import ensure_roles

    ensure_roles()
    group = Group.objects.get(name="计划员")
    user = User.objects.create_user(
        username="e2e_planner",
        password=TEST_PASSWORD,
        is_staff=True,
    )
    user.groups.add(group)
    return user


@pytest.fixture
def e2e_info_admin(e2e_project):
    from apps.core.services.roles import ensure_roles

    ensure_roles()
    group = Group.objects.get(name="信息管理员")
    user = User.objects.create_user(
        username="e2e_info_admin",
        password=TEST_PASSWORD,
        is_staff=True,
    )
    user.groups.add(group)
    return user


@pytest.fixture
def e2e_keeper(e2e_project):
    from apps.core.services.roles import ensure_roles

    ensure_roles()
    group = Group.objects.get(name="仓库管理员")
    user = User.objects.create_user(
        username="e2e_keeper",
        password=TEST_PASSWORD,
        is_staff=True,
    )
    user.groups.add(group)
    return user


def login(page, live_server, username, password=TEST_PASSWORD, next_url="/"):
    page.goto(f"{live_server.url}/admin/login/?next={next_url}")
    page.fill("#id_username", username)
    page.fill("#id_password", password)
    page.click('input[type="submit"]')
    page.wait_for_url(re.compile(r"(?!.*login)"), timeout=10000)


def select_project(page, live_server, project_name):
    if "/project/select" in page.url:
        page.click(f"text={project_name}")
        page.wait_for_url(re.compile(r"(?!.*project/select)"), timeout=10000)


def login_as_planner(page, live_server, project_name="E2E测试项目"):
    login(page, live_server, "e2e_planner", next_url="/planning/demand-plan/")
    select_project(page, live_server, project_name)


@pytest.fixture
def pdf_bytes():
    return b"%PDF-1.4 fake pdf content for e2e test"


@pytest.fixture
def exe_bytes():
    return b"MZ\x90\x00 fake exe content"


@pytest.fixture
def pdf_file(tmp_path, pdf_bytes):
    p = tmp_path / "test_evidence.pdf"
    p.write_bytes(pdf_bytes)
    return p


@pytest.fixture
def exe_file(tmp_path, exe_bytes):
    p = tmp_path / "malware.exe"
    p.write_bytes(exe_bytes)
    return p


@pytest.fixture
def contract_test_data(db):
    """采购合同 e2e 测试数据。"""
    from decimal import Decimal

    from apps.core.models import (
        MaterialMaster,
        Project,
        StandardReference,
        Supplier,
    )
    from apps.core.services.roles import ensure_roles
    from apps.procurement.models import (
        ProcurementPlan,
        ProcurementPlanItem,
        ProcurementPlanStatus,
    )

    ensure_roles()

    project = Project.objects.create(
        project_name="合同测试项目",
        project_code="CT",
        status="active",
    )

    from django.contrib.auth.models import Group, User

    planner = User.objects.create_user(username="ct_planner", password=TEST_PASSWORD, is_staff=True)
    planner.groups.add(Group.objects.get(name="计划员"))

    keeper = User.objects.create_user(username="ct_keeper", password=TEST_PASSWORD, is_staff=True)
    keeper.groups.add(Group.objects.get(name="仓库管理员"))

    supplier = Supplier.objects.create(
        supplier_name="测试供应商A",
        contact_person="张经理",
        contact_phone="13800001111",
    )

    std1 = StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB 8163",
        standard_name="输送流体用无缝钢管",
    )
    from apps.core.models import DictMaterialTexture, MaterialVariety

    variety1 = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture1 = DictMaterialTexture.objects.create(texture_name="20")
    mat1 = MaterialMaster(
        variety=variety1,
        material_texture=texture1,
        standard_reference=std1,
    )
    mat1.save()

    std2 = StandardReference.objects.create(
        standard_no="GB 1499.2-2024",
        standard_family_code="GB 1499.2",
        standard_name="钢筋混凝土用钢",
    )
    variety2 = MaterialVariety.objects.create(name="螺纹钢", spec_model="HRB400 Φ16", base_unit="kg")
    texture2 = DictMaterialTexture.objects.create(texture_name="HRB400")
    mat2 = MaterialMaster(
        variety=variety2,
        material_texture=texture2,
        standard_reference=std2,
    )
    mat2.save()

    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=planner,
        status=ProcurementPlanStatus.REPORTED,
        group_system_no="JT-CT-001",
    )

    plan_item1 = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        material=mat1,
        discipline="civil",
        qty_needed_total=Decimal("100"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("100"),
        unit="米",
        line_no=1,
    )
    plan_item2 = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        material=mat2,
        discipline="installation",
        qty_needed_total=Decimal("200"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("200"),
        unit="kg",
        line_no=2,
    )

    return {
        "project": project,
        "planner": planner,
        "keeper": keeper,
        "supplier": supplier,
        "materials": [mat1, mat2],
        "plan": plan,
        "plan_items": [plan_item1, plan_item2],
    }
