"""T4-任务5: 完整验收流程 e2e 测试。

复刻使用者的手动验收步骤：
1. 计划员登录，导入 → 选班组、填申报人、上传
2. 预览页：汇总条数字正确；底部待处理清单正确
3. 处理需选择物资、未匹配、排除错误行；单位与登记不一致的行，点"采用折算值"或手填数量
4. 清单消失，点确认，进入结果页
5. 打开草稿：每行单位都是物资登记单位，数量是确认的数
6. 再导入同一个文件：不勾选"确认重复导入"时无法确认；勾选后成功
"""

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
        "unit": "kg",
        "qty": "5",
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


def _save_excel(content, tmp_path, name="import_full.xlsx"):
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


def _build_test_data(e2e_standard, e2e_project):
    from apps.core.models import (
        DictMaterialTexture,
        MaterialMaster,
        MaterialUnitConversion,
        MaterialVariety,
        StandardReference,
    )

    v_main = MaterialVariety.objects.create(
        name="无缝钢管", spec_model="Φ159×6", base_unit="kg", default_theoretical_weight=Decimal("22.64")
    )
    t_main = DictMaterialTexture.objects.create(texture_name="20")
    mat_main = MaterialMaster(variety=v_main, material_texture=t_main, standard_reference=e2e_standard)
    mat_main.save()
    MaterialUnitConversion.objects.create(
        variety=v_main,
        site_unit="米",
        base_unit="kg",
        theoretical_weight_per_site_unit=Decimal("22.64"),
        is_active=True,
    )

    std_old = StandardReference.objects.create(
        standard_no="GB/T 8163-2008",
        standard_name="输送流体用无缝钢管",
        status="active",
        standard_family_code="GB 8163",
    )
    mat_old = MaterialMaster(variety=v_main, material_texture=t_main, standard_reference=std_old)
    mat_old.save()

    v_special = MaterialVariety.objects.create(name="特殊钢管", spec_model="Φ219×8", base_unit="kg")
    t_special = DictMaterialTexture.objects.create(texture_name="30")
    special_mat = MaterialMaster(variety=v_special, material_texture=t_special, standard_reference=e2e_standard)
    special_mat.save()

    return mat_main, mat_old, special_mat


def _build_rows():
    return [
        _row(unit="kg", qty="5"),
        _row(unit="米", qty="100"),
        _row(std="", texture="", unit="kg", qty="10"),
        _row(name="虚构物资XYZ", spec="Φ999×99", texture="ZZZ", std="GB/T 9999-2099", unit="kg", qty="1"),
        _row(qty="abc"),
        _row(unit="根", qty="50"),
        _row(unit="kg", qty="8", remark="宝钢"),
    ]


def test_full_acceptance_flow(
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
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")

    mat_main, mat_old, special_mat = _build_test_data(e2e_standard, e2e_project)

    login_as_planner(page, live_server)

    rows = _build_rows()
    content = _make_workbook(rows)
    file_path = _save_excel(content, tmp_path)

    _upload(page, live_server, file_path)

    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(1000)

    expect(page.locator("#cnt-total")).to_have_text("7")

    hint = page.locator("#confirm-hint")
    expect(hint).to_be_visible(timeout=3000)
    hint_text = hint.inner_text()
    assert "需选择" in hint_text or "未匹配" in hint_text or "需确认" in hint_text or "需修正" in hint_text, (
        f"待处理清单应显示未处理项，实际: {hint_text!r}"
    )

    confirm_btn = page.locator("#confirm-btn")
    expect(confirm_btn).to_be_disabled(timeout=3000)

    row4 = page.locator("#row-4")
    select_el = row4.locator("select.needs-selection")
    expect(select_el).to_be_visible(timeout=5000)
    select_el.select_option(value=str(mat_main.pk))
    page.wait_for_timeout(500)

    row5 = page.locator("#row-5")
    search_input = row5.locator(".unmatched-search-input")
    expect(search_input).to_be_visible(timeout=5000)
    search_input.fill("特殊钢管")
    page.wait_for_timeout(1000)
    dropdown = row5.locator(".unmatched-dropdown")
    expect(dropdown).to_be_visible(timeout=5000)
    dropdown.locator(".ip-search-item").first.click()
    page.wait_for_timeout(500)

    row6 = page.locator("#row-6")
    row6.locator(".exclude-checkbox").check()
    page.wait_for_timeout(300)

    row3 = page.locator("#row-3")
    apply_btn = row3.locator(".apply-suggested-qty")
    expect(apply_btn).to_be_visible(timeout=5000)
    apply_btn.click()
    page.wait_for_timeout(300)
    qty_input_row3 = row3.locator(".qty-confirm-input")
    expect(qty_input_row3).to_have_value(re.compile(r"2264"), timeout=3000)

    row7 = page.locator("#row-7")
    qty_input_row7 = row7.locator(".qty-confirm-input")
    expect(qty_input_row7).to_be_visible(timeout=5000)
    qty_input_row7.click()
    page.keyboard.type("1.5", delay=50)
    page.wait_for_timeout(300)

    page.wait_for_timeout(500)

    expect(confirm_btn).to_be_enabled(timeout=5000)

    hint_after = hint.inner_text()
    assert hint_after == "" or hint_after.strip() == "", f"所有行处理后待处理清单应为空，实际: {hint_after!r}"

    confirm_btn.click()
    page.wait_for_url(re.compile(r"import/result"), timeout=15000)

    expect(page.locator("body")).to_contain_text("导入完成")
    expect(page.locator("body")).to_contain_text("XQ")

    from apps.planning.models import DemandPlan

    plan = DemandPlan.objects.filter(project=e2e_project).order_by("-pk").first()
    assert plan is not None, "导入后应创建草稿"

    items = list(plan.items.order_by("line_no"))
    assert len(items) == 6, f"排除1行后应有6行明细，实际{len(items)}行"

    assert items[0].unit == "kg", f"第1行单位应为kg，实际'{items[0].unit}'"
    assert items[0].qty == Decimal("5"), f"第1行数量应为5，实际{items[0].qty}"

    assert items[1].unit == "kg", f"第2行单位应为kg，实际'{items[1].unit}'"
    assert items[1].qty == Decimal("2264.000"), f"第2行数量应为折算值2264.000，实际{items[1].qty}"

    assert items[2].unit == "kg", f"第3行(需选择)单位应为kg，实际'{items[2].unit}'"
    assert items[2].qty == Decimal("10")

    assert items[3].unit == "kg", f"第4行(未匹配搜索选)单位应为kg，实际'{items[3].unit}'"

    assert items[4].unit == "kg", f"第5行(根→吨)单位应为kg，实际'{items[4].unit}'"
    assert items[4].qty == Decimal("1.5"), f"第5行数量应为用户填的1.5，实际{items[4].qty}"

    assert items[5].unit == "kg", f"第6行单位应为kg，实际'{items[5].unit}'"
    assert items[5].qty == Decimal("8")

    page.goto(f"{live_server.url}/planning/demand-plan/")
    page.wait_for_selector("table", timeout=10000)
    plan_link = page.locator("a").filter(has_text="XQ").first
    plan_link.click()
    page.wait_for_load_state("networkidle", timeout=10000)

    expect(page.locator("body")).to_contain_text("编辑需求计划", timeout=5000)

    unit_inputs = page.locator("input[name='item_unit']")
    unit_count = unit_inputs.count()
    for i in range(unit_count):
        val = unit_inputs.nth(i).get_attribute("value")
        assert val == "kg", f"草稿第{i + 1}行单位应为kg，实际'{val}'"

    _upload(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(1000)

    dup_banner = page.locator("#duplicate-banner")
    expect(dup_banner).to_be_visible(timeout=5000)
    expect(dup_banner).to_contain_text("重复文件")

    confirm_btn2 = page.locator("#confirm-btn")
    expect(confirm_btn2).to_be_disabled(timeout=3000)

    dup_cb = page.locator("#confirm-duplicate-checkbox")
    expect(dup_cb).to_be_visible()

    expect(dup_cb).not_to_be_checked()

    dup_cb.check()
    page.wait_for_timeout(500)

    row4_2 = page.locator("#row-4")
    select_el_2 = row4_2.locator("select.needs-selection")
    if select_el_2.count() > 0:
        select_el_2.select_option(value=str(mat_main.pk))
        page.wait_for_timeout(300)

    row5_2 = page.locator("#row-5")
    search_input_2 = row5_2.locator(".unmatched-search-input")
    if search_input_2.count() > 0 and search_input_2.is_visible():
        search_input_2.fill("特殊钢管")
        page.wait_for_timeout(1000)
        dropdown_2 = row5_2.locator(".unmatched-dropdown")
        if dropdown_2.is_visible():
            dropdown_2.locator(".ip-search-item").first.click()
            page.wait_for_timeout(300)

    row6_2 = page.locator("#row-6")
    if row6_2.locator(".exclude-checkbox").count() > 0:
        row6_2.locator(".exclude-checkbox").check()
        page.wait_for_timeout(300)

    row3_2 = page.locator("#row-3")
    apply_btn_2 = row3_2.locator(".apply-suggested-qty")
    if apply_btn_2.count() > 0 and apply_btn_2.is_visible():
        apply_btn_2.click()
        page.wait_for_timeout(300)

    row7_2 = page.locator("#row-7")
    qty_input_2 = row7_2.locator(".qty-confirm-input")
    if qty_input_2.count() > 0 and qty_input_2.is_visible():
        qty_input_2.click()
        page.keyboard.type("1.5", delay=50)
        page.wait_for_timeout(300)

    page.wait_for_timeout(500)
    expect(confirm_btn2).to_be_enabled(timeout=5000)

    confirm_btn2.click()
    page.wait_for_url(re.compile(r"import/result"), timeout=15000)
    expect(page.locator("body")).to_contain_text("导入完成")

    plan_count = DemandPlan.objects.filter(project=e2e_project).count()
    assert plan_count == 2, f"重复导入后应有2份草稿，实际{plan_count}份"
