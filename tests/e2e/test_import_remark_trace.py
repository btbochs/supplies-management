"""T4-4e: 导入后备注列显示表格原值留痕（e2e 测试）。"""

from __future__ import annotations

import io
import re

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import login_as_planner

pytestmark = pytest.mark.e2e


def test_draft_shows_original_value_in_remark(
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
    """e2e: 单位不一致导入后，打开草稿编辑页，备注列显示'表格原值：100 米'。"""
    from decimal import Decimal

    from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialUnitConversion, MaterialVariety

    variety = MaterialVariety.objects.create(
        name="无缝钢管", spec_model="Φ159×6", base_unit="kg", default_theoretical_weight=Decimal("22.64")
    )
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster(
        variety=variety,
        material_texture=texture,
        standard_reference=e2e_standard,
        status="active",
    )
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

    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "需求计划"
    ws.append(
        [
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
    )
    ws.append(
        [
            "D-E2E-001",
            "主厂房管道",
            "无缝钢管",
            "Φ159×6",
            "20",
            "GB/T 8163-2018",
            "米",
            "100",
            "2027-06-01",
            "否",
            "",
            "",
        ]
    )
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    content = buf.read()

    file_path = tmp_path / "import.xlsx"
    file_path.write_bytes(content)

    page.goto(f"{live_server.url}/planning/import/")
    page.wait_for_selector('select[name="team_id"]', timeout=10000)
    page.select_option('select[name="team_id"]', label="安装一班")
    page.fill('input[name="applicant"]', "测试申报人")
    page.set_input_files('input[type="file"]', str(file_path))
    page.click('button[type="submit"]')

    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(500)

    apply_btn = page.locator(".apply-suggested-qty").first
    expect(apply_btn).to_be_visible(timeout=5000)
    apply_btn.click()
    page.wait_for_timeout(300)

    page.locator("#confirm-btn").click()
    page.wait_for_url(re.compile(r"import/result"), timeout=15000)

    page.goto(f"{live_server.url}/planning/demand-plan/")
    page.wait_for_selector("table", timeout=10000)

    plan_link = page.locator("a").filter(has_text="XQ").first
    plan_link.click()
    page.wait_for_selector("#items-table", timeout=10000)

    remark_cell = page.locator(".col-remark input[name='item_brand_or_special_requirement']").first
    remark_value = remark_cell.get_attribute("value")
    assert "表格原值：100 米" in remark_value, f"备注列应包含'表格原值：100 米'，实际为'{remark_value}'"
