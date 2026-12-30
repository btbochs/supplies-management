"""物资种子数据后台导入 e2e 测试。"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from django.contrib.auth.models import User
from playwright.sync_api import expect

pytestmark = pytest.mark.e2e

SEED_FILE = Path(__file__).resolve().parent.parent.parent / "docs" / "seed" / "物资编码种子数据.xlsx"
TEST_PASSWORD = "e2e_superuser_pass"

_NEW_RE = re.compile(r"新增[:：]\s*(\d+)")


@pytest.fixture
def e2e_superuser(db):
    return User.objects.create_superuser(
        username="e2e_superuser",
        password=TEST_PASSWORD,
        email="su@test.local",
    )


def _login_superuser(page, live_server):
    page.goto(f"{live_server.url}/admin/login/?next=/admin/")
    page.fill("#id_username", "e2e_superuser")
    page.fill("#id_password", TEST_PASSWORD)
    page.click('input[type="submit"]')
    page.wait_for_url(re.compile(r"(?!.*login)"), timeout=10000)


def _extract_new_count(section_locator) -> int:
    text = section_locator.locator(".status-new").first.inner_text()
    m = _NEW_RE.search(text)
    assert m, f"新增数解析失败: {text!r}"
    return int(m.group(1))


def _upload_seed_and_wait_preview(page):
    page.set_input_files('input[type="file"]', str(SEED_FILE))
    page.click('button[type="submit"]')
    page.wait_for_selector(".summary", timeout=60000)


def _goto_admin_variety_list(page, live_server):
    page.goto(f"{live_server.url}/admin/core/materialvariety/")
    page.wait_for_load_state("networkidle", timeout=15000)


def _goto_admin_concrete_list(page, live_server):
    page.goto(f"{live_server.url}/admin/core/materialmaster/")
    page.wait_for_load_state("networkidle", timeout=15000)


def test_variety_admin_has_import_export_buttons(page, live_server, e2e_superuser, db):
    _login_superuser(page, live_server)
    _goto_admin_variety_list(page, live_server)
    expect(page.locator("text=导入物资编码")).to_be_visible()
    expect(page.locator("text=导出物资编码")).to_be_visible()
    expect(page.locator("text=下载模板")).to_be_visible()


def test_concrete_admin_has_import_export_buttons(page, live_server, e2e_superuser, db):
    _login_superuser(page, live_server)
    _goto_admin_concrete_list(page, live_server)
    expect(page.locator("text=导入物资编码")).to_be_visible()
    expect(page.locator("text=导出物资编码")).to_be_visible()
    expect(page.locator("text=下载模板")).to_be_visible()


def test_seed_import_flow_and_idempotent(
    page,
    live_server,
    e2e_superuser,
    db,
):
    assert SEED_FILE.exists(), f"种子文件不存在: {SEED_FILE}"

    _login_superuser(page, live_server)

    _goto_admin_variety_list(page, live_server)
    page.click("text=导入物资编码")
    page.wait_for_selector('input[type="file"]', timeout=10000)

    _upload_seed_and_wait_preview(page)

    body = page.locator("body").inner_text()
    assert "品种规格" in body
    assert "具体物资" in body

    variety_section = page.locator(".summary .sheet-section").filter(has_text="品种规格")
    variety_new = _extract_new_count(variety_section)
    assert variety_new == 197, f"品种规格新增数不是197: {variety_new}"

    concrete_section = page.locator(".summary .sheet-section").filter(has_text="具体物资")
    concrete_new = _extract_new_count(concrete_section)
    assert concrete_new == 255, f"具体物资新增数不是255: {concrete_new}"

    page.click("text=确认导入")
    page.wait_for_selector(".summary", timeout=60000)
    expect(page.locator("body")).to_contain_text("导入成功")

    _goto_admin_variety_list(page, live_server)
    page.wait_for_selector("#result_list", timeout=15000)
    from apps.core.models import MaterialMaster, MaterialVariety

    assert MaterialVariety.objects.count() == 197, f"品种规格总数不是197: {MaterialVariety.objects.count()}"

    _goto_admin_concrete_list(page, live_server)
    page.wait_for_selector("#result_list", timeout=15000)
    assert MaterialMaster.objects.count() == 255, f"具体物资总数不是255: {MaterialMaster.objects.count()}"

    _goto_admin_variety_list(page, live_server)
    page.click("text=导入物资编码")
    page.wait_for_selector('input[type="file"]', timeout=10000)

    _upload_seed_and_wait_preview(page)

    variety_section2 = page.locator(".summary .sheet-section").filter(has_text="品种规格")
    variety_new2 = _extract_new_count(variety_section2)
    assert variety_new2 == 0, f"第二次导入品种规格新增数不是0: {variety_new2}"

    concrete_section2 = page.locator(".summary .sheet-section").filter(has_text="具体物资")
    concrete_new2 = _extract_new_count(concrete_section2)
    assert concrete_new2 == 0, f"第二次导入具体物资新增数不是0: {concrete_new2}"
