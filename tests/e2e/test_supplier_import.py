"""供应商 Excel 导入 e2e 测试。"""

from __future__ import annotations

import re
import tempfile

import openpyxl
import pytest
from django.contrib.auth.models import Group, User
from playwright.sync_api import expect

from apps.core.models import Supplier, SupplierStatus
from apps.core.services.roles import ensure_roles

pytestmark = pytest.mark.e2e

TEST_PASSWORD = "e2e_supplier_pass"


@pytest.fixture
def e2e_superuser(db):
    return User.objects.create_superuser(
        username="e2e_supplier_su",
        password=TEST_PASSWORD,
        email="su_supplier@test.local",
    )


@pytest.fixture
def e2e_info(db):
    ensure_roles()
    group = Group.objects.get(name="信息管理员")
    user = User.objects.create_user(username="e2e_supplier_info", password=TEST_PASSWORD, is_staff=True)
    user.groups.add(group)
    return user


@pytest.fixture
def e2e_keeper(db):
    ensure_roles()
    group = Group.objects.get(name="仓库管理员")
    user = User.objects.create_user(username="e2e_supplier_keeper", password=TEST_PASSWORD, is_staff=True)
    user.groups.add(group)
    return user


def _login(page, live_server, username, password=TEST_PASSWORD):
    page.goto(f"{live_server.url}/admin/login/?next=/admin/")
    page.fill("#id_username", username)
    page.fill("#id_password", password)
    page.click('input[type="submit"]')
    page.wait_for_url(re.compile(r"(?!.*login)"), timeout=10000)


def _create_supplier_excel(rows: list[tuple]) -> str:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "供应商"
    for row in rows:
        ws.append(row)
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
        wb.save(f.name)
        return f.name


HEADER = ("供应商名称", "统一社会信用代码", "联系人", "联系电话", "状态", "备注")


def test_supplier_admin_has_import_export_buttons(page, live_server, e2e_superuser, db):
    _login(page, live_server, "e2e_supplier_su")
    page.goto(f"{live_server.url}/admin/core/supplier/")
    page.wait_for_load_state("networkidle", timeout=15000)
    expect(page.locator("text=导入供应商")).to_be_visible()
    expect(page.locator("text=导出供应商")).to_be_visible()
    expect(page.locator("text=下载模板")).to_be_visible()


def test_supplier_import_full_flow(page, live_server, e2e_superuser, db):
    _login(page, live_server, "e2e_supplier_su")
    page.goto(f"{live_server.url}/admin/core/supplier/")
    page.wait_for_load_state("networkidle", timeout=15000)
    page.click("text=导入供应商")
    page.wait_for_selector('input[type="file"]', timeout=10000)

    excel_path = _create_supplier_excel(
        [
            HEADER,
            ("宝钢集团", "91310000", "张经理", "13800000001", "合格", ""),
            ("鞍钢股份", "91210000", "李经理", "13900000002", "合格", "重点供应商"),
        ]
    )
    page.set_input_files('input[type="file"]', excel_path)
    page.click('button[type="submit"]')
    page.wait_for_selector(".summary", timeout=30000)

    body = page.locator("body").inner_text()
    assert "新增: 2" in body

    page.click("text=确认导入")
    page.wait_for_selector(".summary", timeout=30000)
    expect(page.locator("body")).to_contain_text("导入成功")

    assert Supplier.objects.filter(supplier_name="宝钢集团").exists()
    assert Supplier.objects.filter(supplier_name="鞍钢股份").exists()


def test_supplier_import_existing_skipped(page, live_server, e2e_superuser, db):
    Supplier.objects.create(supplier_name="宝钢集团", status=SupplierStatus.QUALIFIED)

    _login(page, live_server, "e2e_supplier_su")
    page.goto(f"{live_server.url}/core/supplier/import/")
    page.wait_for_selector('input[type="file"]', timeout=10000)

    excel_path = _create_supplier_excel(
        [
            HEADER,
            ("宝钢集团", "NEW_CODE", "新联系人", "138", "黑名单", ""),
            ("新供应商", "", "", "", "合格", ""),
        ]
    )
    page.set_input_files('input[type="file"]', excel_path)
    page.click('button[type="submit"]')
    page.wait_for_selector(".summary", timeout=30000)

    body = page.locator("body").inner_text()
    assert "已存在: 1" in body
    assert "新增: 1" in body

    page.click("text=确认导入")
    page.wait_for_selector(".summary", timeout=30000)

    supplier = Supplier.objects.get(supplier_name="宝钢集团")
    assert supplier.credit_code == ""
    assert supplier.contact_person == ""


def test_supplier_import_existing_updated_with_checkbox(page, live_server, e2e_superuser, db):
    existing = Supplier.objects.create(
        supplier_name="宝钢集团",
        credit_code="OLD_CODE",
        contact_person="旧联系人",
        status=SupplierStatus.QUALIFIED,
    )

    _login(page, live_server, "e2e_supplier_su")
    page.goto(f"{live_server.url}/core/supplier/import/")
    page.wait_for_selector('input[type="file"]', timeout=10000)

    excel_path = _create_supplier_excel(
        [
            HEADER,
            ("宝钢集团", "NEW_CODE", "新联系人", "138", "黑名单", ""),
        ]
    )
    page.set_input_files('input[type="file"]', excel_path)
    page.click('button[type="submit"]')
    page.wait_for_selector(".summary", timeout=30000)

    checkbox = page.locator(f'input[name="update_{existing.pk}"]')
    checkbox.check()

    page.click("text=确认导入")
    page.wait_for_selector(".summary", timeout=30000)

    supplier = Supplier.objects.get(pk=existing.pk)
    assert supplier.credit_code == "NEW_CODE"
    assert supplier.contact_person == "新联系人"
    assert supplier.status == SupplierStatus.BLACKLIST


def test_supplier_template_download(page, live_server, e2e_superuser, db):
    _login(page, live_server, "e2e_supplier_su")
    page.goto(f"{live_server.url}/admin/core/supplier/")
    page.wait_for_load_state("networkidle", timeout=15000)
    with page.expect_download() as download_info:
        page.click("text=下载模板")
    download = download_info.value
    assert download.suggested_filename.endswith(".xlsx")


def test_supplier_export_download(page, live_server, e2e_superuser, db):
    Supplier.objects.create(supplier_name="导出测试供应商", contact_person="王经理")
    _login(page, live_server, "e2e_supplier_su")
    page.goto(f"{live_server.url}/admin/core/supplier/")
    page.wait_for_load_state("networkidle", timeout=15000)
    with page.expect_download() as download_info:
        page.click("text=导出供应商")
    download = download_info.value
    assert download.suggested_filename.endswith(".xlsx")


def test_info_admin_can_import(page, live_server, e2e_info, db):
    _login(page, live_server, "e2e_supplier_info")
    page.goto(f"{live_server.url}/core/supplier/import/")
    page.wait_for_selector('input[type="file"]', timeout=10000)
    expect(page.locator("h1")).to_contain_text("导入供应商")


def test_keeper_cannot_access_import(page, live_server, e2e_keeper, db):
    _login(page, live_server, "e2e_supplier_keeper")
    page.goto(f"{live_server.url}/core/supplier/import/")
    page.wait_for_load_state("networkidle", timeout=10000)
    body = page.locator("body").inner_text()
    assert "权限" in body or "permission" in body.lower() or "denied" in body.lower()
