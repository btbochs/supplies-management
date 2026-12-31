"""E2E：合同新建页"无采购计划"行的物资搜索（真实浏览器）。

缺陷：搜索结果下拉用 style.display="" 显示，但 .material-search-results 是被
CSS 类规则 display:none 隐藏的，清掉行内样式后仍然是隐藏的 —— 浏览器里
搜 PN16、弯头 都没有任何反应。
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from apps.core.models import DictMaterialTexture, DictPressureGrade, MaterialVariety, StandardReference
from apps.core.services.material import create_concrete_material
from tests.e2e.conftest import TEST_PASSWORD, login, select_project

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def elbow_pn16(db):
    """带压力等级 PN 16 的弯头（contract_test_data 里已有材质 20，用 get_or_create 避免撞唯一约束）。"""
    std, _ = StandardReference.objects.get_or_create(
        standard_no="GB/T 12459-2017",
        defaults={"standard_family_code": "GB 12459", "standard_name": "钢制对焊无缝管件"},
    )
    pn16, _ = DictPressureGrade.objects.get_or_create(system="PN", grade="16")
    texture, _ = DictMaterialTexture.objects.get_or_create(texture_name="20")
    variety, _ = MaterialVariety.objects.get_or_create(name="弯头", spec_model="Φ219×8", defaults={"base_unit": "个"})
    return create_concrete_material(
        variety=variety, material_texture=texture, pressure_grade=pn16, standard_reference=std
    )


def _login_planner(page: Page, live_server):
    login(page, live_server, "ct_planner", password=TEST_PASSWORD, next_url="/procurement/contract/new/")
    select_project(page, live_server, "合同测试项目")


@pytest.mark.e2e
def test_search_pn16_shows_dropdown(page: Page, live_server, contract_test_data, elbow_pn16):
    """搜 PN16：下拉必须真的显示出来，并且能点选填入。"""
    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle", timeout=15000)

    add_btn = page.locator("#addNoPlanRow")
    expect(add_btn).to_be_visible(timeout=10000)
    add_btn.click()

    search_input = page.locator('[data-field="material_search"]').first
    expect(search_input).to_be_visible(timeout=10000)
    search_input.fill("PN16")

    results = page.locator(".material-search-results").first
    expect(results).to_be_visible(timeout=10000)
    expect(results).to_contain_text("PN 16")
    expect(results).to_contain_text(elbow_pn16.material_code)

    results.locator(".search-item").first.click()
    expect(search_input).to_have_value(re.compile(r"PN 16"), timeout=5000)
    expect(search_input).to_have_value(re.compile(re.escape(elbow_pn16.material_code)))
    row = page.locator("#contractItemsBody tr").first
    expect(row.locator(".unit-cell")).to_have_text("个")


@pytest.mark.e2e
def test_search_by_name_shows_dropdown(page: Page, live_server, contract_test_data, elbow_pn16):
    """搜品名"弯头"也要有反应。"""
    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle", timeout=15000)
    page.locator("#addNoPlanRow").click()

    search_input = page.locator('[data-field="material_search"]').first
    expect(search_input).to_be_visible(timeout=10000)
    search_input.fill("弯头")

    results = page.locator(".material-search-results").first
    expect(results).to_be_visible(timeout=10000)
    expect(results.locator(".search-item").first).to_contain_text("弯头")


@pytest.mark.e2e
def test_search_no_match_shows_hint(page: Page, live_server, contract_test_data, elbow_pn16):
    """搜不到时也要有"没有找到"提示，不能毫无反应。"""
    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle", timeout=15000)
    page.locator("#addNoPlanRow").click()

    search_input = page.locator('[data-field="material_search"]').first
    expect(search_input).to_be_visible(timeout=10000)
    search_input.fill("完全不存在的物资zzz")

    results = page.locator(".material-search-results").first
    expect(results).to_be_visible(timeout=10000)
    expect(results).to_contain_text("没有找到")
