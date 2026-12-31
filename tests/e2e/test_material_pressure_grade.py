"""缺陷修复 e2e：需求计划录入页搜索带压力等级的物资（真实浏览器）。

场景：搜索"219"或"弯头"命中带压力等级（DictPressureGrade）的物资时，
接口不再 500，下拉显示两个不同压力等级的弯头，可选中、保存提交，
详情页显示压力等级；搜索无结果时显示"没有找到"。
"""

import re
from datetime import date, timedelta

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import login_as_planner

pytestmark = pytest.mark.e2e


@pytest.fixture
def e2e_elbow_materials(db):
    """两个带不同压力等级的弯头，单位"个"。"""
    from apps.core.models import (
        DictMaterialTexture,
        DictPressureGrade,
        MaterialVariety,
        StandardReference,
    )
    from apps.core.services.material import create_concrete_material

    std = StandardReference.objects.create(
        standard_family_code="GB 12459",
        standard_no="GB/T 12459-2017",
        standard_name="钢制对焊无缝管件",
    )
    pn16 = DictPressureGrade.objects.create(system="PN", grade="16")
    pn25 = DictPressureGrade.objects.create(system="PN", grade="25")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    variety = MaterialVariety.objects.create(name="弯头", spec_model="Φ219×8", base_unit="个")
    m16 = create_concrete_material(
        variety=variety, material_texture=texture, pressure_grade=pn16, standard_reference=std
    )
    m25 = create_concrete_material(
        variety=variety, material_texture=texture, pressure_grade=pn25, standard_reference=std
    )
    return {"m16": m16, "m25": m25}


def test_search_elbow_by_spec_selects_and_submits(
    page, live_server, e2e_project, e2e_team, e2e_drawing, e2e_elbow_materials, e2e_planner
):
    login_as_planner(page, live_server)
    page.goto(f"{live_server.url}/planning/demand-plan/new/")
    page.wait_for_selector("#plan-form", timeout=10000)

    page.select_option('select[name="team_id"]', label=e2e_team.team_name)
    page.select_option('select[name="drawing_id"]', str(e2e_drawing.pk))
    page.fill('input[name="submitted_by"]', "张三")

    # 搜"219"：以前 500 无反应，现在应显示两个带压力等级的弯头
    search_input = page.locator(".item-row .material-search-input").first
    search_input.fill("219")
    page.wait_for_selector(".material-search-dropdown .search-result-item", timeout=5000)
    items = page.locator(".material-search-dropdown .search-result-item")
    expect(items).to_have_count(2)
    dropdown_text = page.locator(".material-search-dropdown").inner_text()
    assert "PN 16" in dropdown_text
    assert "PN 25" in dropdown_text
    assert "弯头" in dropdown_text

    # 选中 PN 16 的弯头
    page.locator('.material-search-dropdown .search-result-item:has-text("PN 16")').first.click()
    page.wait_for_timeout(300)
    expect(search_input).to_have_value(re.compile(r"PN 16"))
    expect(search_input).to_have_value(re.compile(r"弯头"))
    expect(page.locator('input[name="item_unit"]').first).to_have_value("个")

    page.locator('input[name="item_qty"]').first.fill("10")
    future = (date.today() + timedelta(days=30)).isoformat()
    page.locator('input[name="item_need_date"]').first.fill(future)

    page.click('button[value="submit"]')
    page.wait_for_load_state("networkidle", timeout=15000)

    expect(page.locator("body")).to_contain_text("查看需求计划")
    expect(page.locator(".status-badge").first).to_contain_text("已提交")
    material_cell = page.locator("td.col-material").first
    expect(material_cell).to_contain_text("弯头")
    expect(material_cell).to_contain_text("PN 16")
    expect(material_cell).to_contain_text("Φ219×8")


def test_search_elbow_by_name_shows_both_grades(
    page, live_server, e2e_project, e2e_team, e2e_drawing, e2e_elbow_materials, e2e_planner
):
    login_as_planner(page, live_server)
    page.goto(f"{live_server.url}/planning/demand-plan/new/")
    page.wait_for_selector("#plan-form", timeout=10000)

    search_input = page.locator(".item-row .material-search-input").first
    search_input.fill("弯头")
    page.wait_for_selector(".material-search-dropdown .search-result-item", timeout=5000)
    items = page.locator(".material-search-dropdown .search-result-item")
    expect(items).to_have_count(2)

    # 键盘 Enter 选中第一条
    search_input.press("ArrowDown")
    search_input.press("Enter")
    page.wait_for_timeout(300)
    value = search_input.input_value()
    assert "弯头" in value
    assert "PN 16" in value or "PN 25" in value


def test_search_no_match_shows_not_found(
    page, live_server, e2e_project, e2e_team, e2e_drawing, e2e_elbow_materials, e2e_planner
):
    login_as_planner(page, live_server)
    page.goto(f"{live_server.url}/planning/demand-plan/new/")
    page.wait_for_selector("#plan-form", timeout=10000)

    search_input = page.locator(".item-row .material-search-input").first
    search_input.fill("绝不存在的物资zzz")
    page.wait_for_selector(".material-search-dropdown", timeout=5000)
    page.wait_for_function(
        "document.querySelector('.material-search-dropdown').style.display === 'block'", timeout=5000
    )
    expect(page.locator(".material-search-dropdown")).to_contain_text("没有找到")


def test_edit_page_shows_pressure_grade(
    page, live_server, e2e_project, e2e_team, e2e_drawing, e2e_elbow_materials, e2e_planner
):
    """保存草稿后再次打开编辑页，物资输入框显示压力等级。"""
    login_as_planner(page, live_server)
    page.goto(f"{live_server.url}/planning/demand-plan/new/")
    page.wait_for_selector("#plan-form", timeout=10000)

    page.select_option('select[name="team_id"]', label=e2e_team.team_name)
    page.select_option('select[name="drawing_id"]', str(e2e_drawing.pk))
    page.fill('input[name="submitted_by"]', "李四")

    search_input = page.locator(".item-row .material-search-input").first
    search_input.fill("弯头 219")
    page.wait_for_selector(".material-search-dropdown .search-result-item", timeout=5000)
    page.locator('.material-search-dropdown .search-result-item:has-text("PN 25")').first.click()
    page.wait_for_timeout(300)

    page.locator('input[name="item_qty"]').first.fill("5")
    future = (date.today() + timedelta(days=20)).isoformat()
    page.locator('input[name="item_need_date"]').first.fill(future)

    page.click('button[value="save_draft"]')
    page.wait_for_load_state("networkidle", timeout=15000)
    expect(page.locator("body")).to_contain_text("编辑需求计划")

    material_input = page.locator('input[name="material_search"]').first
    expect(material_input).to_have_value(re.compile(r"PN 25"))
    expect(material_input).to_have_value(re.compile(r"弯头"))
