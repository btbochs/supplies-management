"""T4-4b1: 预览页显示登记单位和折算提示（e2e 测试）。"""

from __future__ import annotations

import io
import re
from decimal import Decimal

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import login_as_planner

pytestmark = pytest.mark.e2e


def _make_workbook(rows, headers=None):
    from openpyxl import Workbook

    if headers is None:
        headers = [
            "图号",
            "用途",
            "物资名称",
            "规格型号",
            "材质",
            "标准号",
            "计量单位",
            "数量",
            "需用日期",
            "压力管道",
            "压力管道等级",
            "备注",
        ]
    wb = Workbook()
    ws = wb.active
    ws.title = "需求计划"
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()


def _row(**overrides):
    d = {
        "drawing": "D-E2E-001",
        "purpose": "主厂房管道",
        "name": "无缝钢管",
        "spec": "Φ159×6",
        "texture": "20",
        "std": "GB/T 8163-2018",
        "unit": "米",
        "qty": "100",
        "need_date": "2027-06-01",
        "pp": "否",
        "grade": "",
        "remark": "",
    }
    d.update(overrides)
    return [
        d["drawing"],
        d["purpose"],
        d["name"],
        d["spec"],
        d["texture"],
        d["std"],
        d["unit"],
        d["qty"],
        d["need_date"],
        d["pp"],
        d["grade"],
        d["remark"],
    ]


def _save_excel(content, tmp_path, name="import.xlsx"):
    p = tmp_path / name
    p.write_bytes(content)
    return str(p)


def _upload(page, live_server, file_path):
    page.goto(f"{live_server.url}/planning/import/")
    page.wait_for_selector('select[name="team_id"]', timeout=10000)
    page.select_option('select[name="team_id"]', label="安装一班")
    page.fill('input[name="applicant"]', "测试申报人")
    page.set_input_files('input[type="file"]', file_path)
    page.click('button[type="submit"]')


@pytest.fixture
def material_with_conversion(e2e_standard):
    from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialUnitConversion, MaterialVariety

    variety = MaterialVariety.objects.create(
        name="无缝钢管", spec_model="Φ159×6", base_unit="kg", default_theoretical_weight=Decimal("22.64")
    )
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster(variety=variety, material_texture=texture, standard_reference=e2e_standard)
    mat.save()
    MaterialUnitConversion.objects.create(
        variety=variety,
        site_unit="米",
        base_unit="kg",
        theoretical_weight_per_site_unit=Decimal("22.64"),
        is_active=True,
    )
    return mat


@pytest.fixture
def material_no_conversion(e2e_standard):
    from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialVariety

    variety = MaterialVariety.objects.create(name="钢板", spec_model="10×2000", base_unit="kg")
    texture = DictMaterialTexture.objects.create(texture_name="Q235B")
    mat = MaterialMaster(variety=variety, material_texture=texture, standard_reference=e2e_standard)
    mat.save()
    return mat


def test_unit_display_and_conversion_hint(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    material_with_conversion,
    tmp_path,
    settings,
):
    """a. 已匹配、表格单位写"米"的钢管行：单位列显示"kg"，有折算提示；状态徽章不为空。"""
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    login_as_planner(page, live_server)

    rows = [_row(unit="米", qty="100")]
    content = _make_workbook(rows)
    file_path = _save_excel(content, tmp_path)

    _upload(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    row_tr = page.locator("#row-2")
    unit_cell = row_tr.locator(".unit-cell")

    expect(unit_cell).to_contain_text("kg", timeout=5000)
    expect(unit_cell).to_contain_text(re.compile(r"折算|按理论重量"), timeout=5000)
    expect(unit_cell).to_contain_text(re.compile(r"2264"), timeout=5000)

    status_badge = page.locator("#status-2")
    badge_text = status_badge.inner_text().strip()
    assert badge_text != "", "status badge is empty! row match_status was not handled by JS"
    assert "已处理" in badge_text or "需确认" in badge_text or "已匹配" in badge_text, (
        f"unexpected badge text: '{badge_text}'"
    )

    cnt_qty_confirm = page.locator("#cnt-needs-qty-confirm").inner_text()
    assert int(cnt_qty_confirm) >= 1, f"需确认数量计数应 >=1，实际 {cnt_qty_confirm}"


def test_unit_mismatch_no_conversion_hint(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    material_with_conversion,
    tmp_path,
    settings,
):
    """b. 表格单位写"根"的行：出现"没有换算数据，请自行填写"的提示。"""
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    login_as_planner(page, live_server)

    rows = [_row(unit="根", qty="50")]
    content = _make_workbook(rows)
    file_path = _save_excel(content, tmp_path)

    _upload(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    row_tr = page.locator("#row-2")
    unit_cell = row_tr.locator(".unit-cell")

    expect(unit_cell).to_contain_text("kg", timeout=5000)
    expect(unit_cell).to_contain_text("没有换算数据", timeout=5000)

    status_badge = page.locator("#status-2")
    badge_text = status_badge.inner_text().strip()
    assert badge_text != "", "status badge is empty for no-conversion row"


def test_unit_consistent_no_hint(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    material_with_conversion,
    tmp_path,
    settings,
):
    """e. 表格单位与登记一致的行：只显示单位，没有提示。"""
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    login_as_planner(page, live_server)

    rows = [_row(unit="kg", qty="5")]
    content = _make_workbook(rows)
    file_path = _save_excel(content, tmp_path)

    _upload(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    row_tr = page.locator("#row-2")
    unit_cell = row_tr.locator(".unit-cell")

    expect(unit_cell).to_contain_text("kg", timeout=5000)
    unit_text = unit_cell.inner_text()
    assert "折算" not in unit_text
    assert "没有换算" not in unit_text
    assert "表格" not in unit_text


def test_select_candidate_shows_unit_hint(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    e2e_standard,
    tmp_path,
    settings,
):
    """需选择物资的行选了候选之后出现单位和提示。"""
    from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialUnitConversion, MaterialVariety

    variety = MaterialVariety.objects.create(
        name="无缝钢管", spec_model="Φ159×6", base_unit="kg", default_theoretical_weight=Decimal("22.64")
    )
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat_old = MaterialMaster(variety=variety, material_texture=texture, standard_reference=e2e_standard)
    mat_old.save()
    MaterialUnitConversion.objects.create(
        variety=variety,
        site_unit="米",
        base_unit="kg",
        theoretical_weight_per_site_unit=Decimal("22.64"),
        is_active=True,
    )

    from apps.core.models import StandardReference

    std_new = StandardReference.objects.create(
        standard_no="GB/T 8163-2008",
        standard_name="输送流体用无缝钢管",
        status="active",
        standard_family_code="GB 8163",
    )
    mat_new = MaterialMaster(variety=variety, material_texture=texture, standard_reference=std_new)
    mat_new.save()

    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    login_as_planner(page, live_server)

    rows = [_row(std="", texture="", unit="米", qty="100")]
    content = _make_workbook(rows)
    file_path = _save_excel(content, tmp_path)

    _upload(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    row_tr = page.locator("#row-2")
    select_el = row_tr.locator("select.needs-selection")
    expect(select_el).to_be_visible(timeout=5000)

    select_el.select_option(value=str(mat_old.pk))
    page.wait_for_timeout(1000)

    unit_cell = row_tr.locator(".unit-cell")
    expect(unit_cell).to_contain_text("kg", timeout=5000)
    expect(unit_cell).to_contain_text(re.compile(r"折算|按理论重量"), timeout=5000)


def test_unmatched_search_select_shows_unit_hint(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    e2e_standard,
    tmp_path,
    settings,
):
    """未匹配的行用搜索选了物资之后出现单位和提示。"""
    from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialUnitConversion, MaterialVariety

    variety = MaterialVariety.objects.create(
        name="特殊钢管", spec_model="Φ219×8", base_unit="kg", default_theoretical_weight=Decimal("30.5")
    )
    texture = DictMaterialTexture.objects.create(texture_name="30")
    mat = MaterialMaster(variety=variety, material_texture=texture, standard_reference=e2e_standard)
    mat.save()
    MaterialUnitConversion.objects.create(
        variety=variety,
        site_unit="米",
        base_unit="kg",
        theoretical_weight_per_site_unit=Decimal("30.5"),
        is_active=True,
    )

    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    login_as_planner(page, live_server)

    rows = [_row(name="特殊钢管", spec="Φ219×8", texture="30", std="GB/T 9999", unit="米", qty="50")]
    content = _make_workbook(rows)
    file_path = _save_excel(content, tmp_path)

    _upload(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    row_tr = page.locator("#row-2")
    search_input = row_tr.locator(".unmatched-search-input")
    expect(search_input).to_be_visible(timeout=5000)

    search_input.fill("特殊钢管")
    page.wait_for_timeout(1000)

    dropdown = row_tr.locator(".unmatched-dropdown")
    expect(dropdown).to_be_visible(timeout=5000)
    dropdown.locator(".ip-search-item").first.click()
    page.wait_for_timeout(1000)

    unit_cell = row_tr.locator(".unit-cell")
    expect(unit_cell).to_contain_text("kg", timeout=5000)
    expect(unit_cell).to_contain_text(re.compile(r"折算|按理论重量"), timeout=5000)


def test_full_flow_qty_confirm(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    e2e_standard,
    tmp_path,
    settings,
):
    """e2e 全流程：单位混合数据 → 填写数量或点"采用折算值"→ 确认 → 查数据库。"""
    from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialUnitConversion, MaterialVariety
    from apps.planning.models import DemandPlan

    variety = MaterialVariety.objects.create(
        name="无缝钢管", spec_model="Φ159×6", base_unit="kg", default_theoretical_weight=Decimal("22.64")
    )
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster(variety=variety, material_texture=texture, standard_reference=e2e_standard)
    mat.save()
    MaterialUnitConversion.objects.create(
        variety=variety,
        site_unit="米",
        base_unit="kg",
        theoretical_weight_per_site_unit=Decimal("22.64"),
        is_active=True,
    )

    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    login_as_planner(page, live_server)

    rows = [
        _row(unit="kg", qty="5"),
        _row(unit="米", qty="100"),
    ]
    content = _make_workbook(rows)
    file_path = _save_excel(content, tmp_path)

    _upload(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    row2 = page.locator("#row-2")
    row3 = page.locator("#row-3")

    row2_unit = row2.locator(".unit-cell")
    expect(row2_unit).to_contain_text("kg", timeout=5000)
    row2_text = row2_unit.inner_text()
    assert "折算" not in row2_text

    row3_unit = row3.locator(".unit-cell")
    expect(row3_unit).to_contain_text("kg", timeout=5000)
    expect(row3_unit).to_contain_text(re.compile(r"折算|按理论重量"), timeout=5000)

    confirm_btn = page.locator("#confirm-btn")
    expect(confirm_btn).to_be_disabled(timeout=3000)

    hint = page.locator("#confirm-hint")
    expect(hint).to_contain_text("需确认数量", timeout=3000)

    apply_btn = row3.locator(".apply-suggested-qty")
    expect(apply_btn).to_be_visible(timeout=3000)
    apply_btn.click()
    page.wait_for_timeout(300)

    qty_input = row3.locator(".qty-confirm-input")
    expect(qty_input).to_have_value(re.compile(r"2264"), timeout=3000)

    expect(confirm_btn).to_be_enabled(timeout=3000)

    confirm_btn.click()
    page.wait_for_url(re.compile(r"import/result"), timeout=15000)

    plan = DemandPlan.objects.filter(project=e2e_project).order_by("-pk").first()
    assert plan is not None, "导入后应创建草稿"
    items = list(plan.items.order_by("line_no"))
    assert len(items) == 2

    assert items[0].unit == "kg", f"第1行单位应为kg，实际为'{items[0].unit}'"
    assert items[0].qty == Decimal("5"), f"第1行数量应为5，实际为{items[0].qty}"

    assert items[1].unit == "kg", f"第2行单位应为kg，实际为'{items[1].unit}'"
    assert items[1].qty == Decimal("2264.0000"), f"第2行数量应为用户确认的2264.0000，实际为{items[1].qty}"
