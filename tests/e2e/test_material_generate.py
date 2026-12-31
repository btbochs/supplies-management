"""T5d 第 6、7 条 e2e：从品种生成具体物资（真实浏览器）。

覆盖三处入口：
- 需求计划录入页搜索下拉 → 从品种生成（新建 + 已存在直接选中）
- 需求计划导入预览 will_generate → 全部确认生成 → 确认导入（预览不写库、确认才写库）
- 合同"无采购计划"行搜索 → 从品种生成
"""

from __future__ import annotations

import io
import re
from datetime import date, timedelta

import pytest
from playwright.sync_api import Page, expect

from apps.core.models import (
    DictMaterialTexture,
    DictPressureGrade,
    MaterialMaster,
    MaterialVariety,
    StandardReference,
)
from apps.core.services.material import create_concrete_material
from tests.e2e.conftest import TEST_PASSWORD, login, login_as_planner, select_project

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


# ===== 公共数据 =====


@pytest.fixture
def gen_dicts(db):
    texture, _ = DictMaterialTexture.objects.get_or_create(texture_name="20")
    grade, _ = DictPressureGrade.objects.get_or_create(system="PN", grade="16")
    std, _ = StandardReference.objects.get_or_create(
        standard_no="GB/T 8163-2018",
        defaults={"standard_family_code": "GB 8163", "standard_name": "输送流体用无缝钢管"},
    )
    return {"texture": texture, "grade": grade, "std": std}


@pytest.fixture
def gen_variety(db, gen_dicts):
    """一个只有品种、没有对应具体物资的品种规格（Φ325×10）。"""
    v, _ = MaterialVariety.objects.get_or_create(name="无缝钢管", spec_model="Φ325×10", defaults={"base_unit": "米"})
    return v


# ===== 弹窗操作助手 =====


def _open_modal_from_entry(page: Page, entry_locator):
    entry_locator.click()
    page.wait_for_selector(".mg-overlay", timeout=8000)


def _modal_generate(page: Page, variety_query: str, texture: str | None, grade: str | None, standard: str | None):
    """在弹窗里选品种/材质/压力等级/标准号并点"立即生成"。"""
    vinput = page.locator(".mg-variety-input")
    vinput.fill(variety_query)
    page.wait_for_selector(".mg-variety-dropdown .mg-option", timeout=8000)
    page.locator(".mg-variety-dropdown .mg-option").first.click()
    page.wait_for_timeout(150)

    if texture:
        ti = page.locator(".mg-texture-input")
        ti.click()
        page.wait_for_timeout(100)
        page.locator('[data-mg-field="材质"] .mg-option', has_text=texture).first.click()
        page.wait_for_timeout(100)
    if grade:
        gi = page.locator(".mg-grade-input")
        gi.click()
        page.wait_for_timeout(100)
        page.locator('[data-mg-field="压力等级"] .mg-option', has_text=grade).first.click()
        page.wait_for_timeout(100)
    if standard:
        si = page.locator(".mg-standard-input")
        si.click()
        page.wait_for_timeout(100)
        page.locator('[data-mg-field="标准号"] .mg-option', has_text=standard).first.click()
        page.wait_for_timeout(100)

    page.locator(".mg-submit").click()


# ===== 1. 录入页 =====


def test_entry_page_generate_new_material(
    page: Page, live_server, e2e_project, e2e_team, e2e_drawing, e2e_planner, gen_variety, gen_dicts
):
    login_as_planner(page, live_server)
    page.goto(f"{live_server.url}/planning/demand-plan/new/")
    page.wait_for_selector("#plan-form", timeout=10000)

    page.select_option('select[name="team_id"]', label=e2e_team.team_name)
    page.select_option('select[name="drawing_id"]', str(e2e_drawing.pk))
    page.fill('input[name="submitted_by"]', "张三")

    before = MaterialMaster.objects.count()

    search_input = page.locator(".item-row .material-search-input").first
    search_input.fill("Φ325×10")
    page.wait_for_selector(".material-search-dropdown", timeout=8000)
    page.wait_for_function(
        "document.querySelector('.material-search-dropdown').style.display === 'block'", timeout=8000
    )
    entry = page.locator(".material-search-dropdown .search-generate-entry")
    expect(entry).to_be_visible(timeout=5000)

    _open_modal_from_entry(page, entry)
    _modal_generate(page, "Φ325×10", "20", "PN 16", "GB/T 8163-2018")

    page.wait_for_selector(".mg-overlay", state="detached", timeout=8000)
    expect(search_input).to_have_value(re.compile(r"Φ325×10"), timeout=5000)

    assert MaterialMaster.objects.count() == before + 1
    new_mat = MaterialMaster.objects.order_by("-pk").first()
    assert new_mat.variety_id == gen_variety.pk
    assert new_mat.material_texture_id == gen_dicts["texture"].pk
    assert new_mat.pressure_grade_id == gen_dicts["grade"].pk

    # 填数量、需用日期后保存，详情页应显示该物资
    page.locator('input[name="item_qty"]').first.fill("10")
    future = (date.today() + timedelta(days=30)).isoformat()
    page.locator('input[name="item_need_date"]').first.fill(future)
    page.click('button[value="submit"]')
    page.wait_for_load_state("networkidle", timeout=15000)
    expect(page.locator("td.col-material").first).to_contain_text("Φ325×10")


def test_entry_page_generate_existing_combo_selects(
    page: Page, live_server, e2e_project, e2e_team, e2e_drawing, e2e_planner, gen_variety, gen_dicts
):
    # 预先生成该组合
    existing = create_concrete_material(
        variety=gen_variety,
        material_texture=gen_dicts["texture"],
        pressure_grade=gen_dicts["grade"],
        standard_reference=gen_dicts["std"],
    )
    login_as_planner(page, live_server)
    page.goto(f"{live_server.url}/planning/demand-plan/new/")
    page.wait_for_selector("#plan-form", timeout=10000)
    page.select_option('select[name="team_id"]', label=e2e_team.team_name)
    page.select_option('select[name="drawing_id"]', str(e2e_drawing.pk))
    page.fill('input[name="submitted_by"]', "张三")

    before = MaterialMaster.objects.count()

    search_input = page.locator(".item-row .material-search-input").first
    search_input.fill("Φ325×10")
    page.wait_for_selector(".material-search-dropdown", timeout=8000)
    page.wait_for_function(
        "document.querySelector('.material-search-dropdown').style.display === 'block'", timeout=8000
    )
    entry = page.locator(".material-search-dropdown .search-generate-entry")
    _open_modal_from_entry(page, entry)
    _modal_generate(page, "Φ325×10", "20", "PN 16", "GB/T 8163-2018")
    page.wait_for_selector(".mg-overlay", state="detached", timeout=8000)

    # 组合已存在：不新建，直接选中已有
    assert MaterialMaster.objects.count() == before
    hidden = page.locator('.item-row input[name="material_id"]').first
    expect(hidden).to_have_value(str(existing.pk), timeout=5000)


# ===== 2. 导入预览 will_generate =====


def _make_import(rows, headers):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "需求计划"
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


IMPORT_HEADERS = [
    "图号",
    "使用部位",
    "用途",
    "物资名称",
    "规格型号",
    "材质",
    "压力等级",
    "标准号",
    "计量单位",
    "数量",
    "需用日期",
    "压力管道",
    "压力管道等级",
    "备注",
]


def test_import_will_generate_flow(
    page: Page, live_server, e2e_project, e2e_team, e2e_drawing, e2e_planner, gen_variety, gen_dicts, tmp_path, settings
):
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "staging")
    login_as_planner(page, live_server)

    before = MaterialMaster.objects.count()
    row = [
        "D-E2E-001",
        "",
        "主厂房管道",
        "无缝钢管",
        "Φ325×10",
        "20",
        "PN16",
        "GB/T 8163-2018",
        "米",
        "50",
        "2027-06-01",
        "否",
        "",
        "",
    ]
    content = _make_import([row], IMPORT_HEADERS)
    fpath = tmp_path / "gen_import.xlsx"
    fpath.write_bytes(content)

    page.goto(f"{live_server.url}/planning/import/")
    page.wait_for_selector('select[name="team_id"]', timeout=10000)
    page.select_option('select[name="team_id"]', label=e2e_team.team_name)
    page.fill('input[name="applicant"]', "测试申报人")
    page.set_input_files('input[type="file"]', str(fpath))
    page.click('button[type="submit"]')

    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    # 预览显示"将生成新物资"，且不含预计编码
    expect(page.locator("#cnt-will-generate")).to_have_text("1")
    body_text = page.locator("#preview-table").inner_text()
    assert "将生成新物资" in body_text
    assert "确认后编号" in body_text

    # 预览阶段不写库
    assert MaterialMaster.objects.count() == before

    # 未确认生成时确认按钮禁用
    confirm_btn = page.locator("#confirm-btn")
    expect(confirm_btn).to_be_disabled(timeout=3000)

    # 全部确认生成
    page.locator("#confirm-all-generate-btn").click()
    page.wait_for_timeout(300)
    expect(page.locator(".gen-confirm-checkbox").first).to_be_checked()
    expect(confirm_btn).to_be_enabled(timeout=3000)

    confirm_btn.click()
    page.wait_for_url(re.compile(r"/planning/import/result/"), timeout=15000)

    # 确认后才写库
    assert MaterialMaster.objects.count() == before + 1
    new_mat = MaterialMaster.objects.order_by("-pk").first()
    assert new_mat.variety_id == gen_variety.pk
    assert new_mat.pressure_grade_id == gen_dicts["grade"].pk


# ===== 3. 合同无采购计划 =====


def test_contract_no_plan_generate(page: Page, live_server, contract_test_data, gen_variety, gen_dicts):
    login(page, live_server, "ct_planner", password=TEST_PASSWORD, next_url="/procurement/contract/new/")
    select_project(page, live_server, "合同测试项目")

    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle", timeout=15000)

    before = MaterialMaster.objects.count()
    page.locator("#addNoPlanRow").click()
    search_input = page.locator('[data-field="material_search"]').first
    search_input.fill("Φ325×10")

    results = page.locator(".material-search-results").first
    page.wait_for_selector(".material-search-results .search-generate-entry", timeout=8000)
    entry = results.locator(".search-generate-entry")
    expect(entry).to_be_visible(timeout=5000)

    _open_modal_from_entry(page, entry)
    _modal_generate(page, "Φ325×10", "20", "PN 16", "GB/T 8163-2018")
    page.wait_for_selector(".mg-overlay", state="detached", timeout=8000)

    expect(search_input).to_have_value(re.compile(r"Φ325×10"), timeout=5000)
    row = page.locator("#contractItemsBody tr").first
    expect(row.locator(".unit-cell")).to_have_text("米")
    assert MaterialMaster.objects.count() == before + 1
