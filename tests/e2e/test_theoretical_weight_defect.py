"""缺陷修复 e2e 测试：理论重量换算不依赖 MaterialUnitConversion 记录。

问题：种子导入后 MaterialUnitConversion 表为空，但品种规格有 default_theoretical_weight。
导入预览中，无缝钢管 Φ159×6 表格单位"米"时提示"没有换算数据"。

修复后：导入预览应显示折算建议值（100 米 × 22.6379 ≈ 2263.79 千克）。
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


def _save_excel(content, tmp_path, name="import_no_conv.xlsx"):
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
def material_only_variety_weight(e2e_standard):
    """品种有 default_theoretical_weight，没有 MaterialUnitConversion。"""
    from apps.core.models import DictMaterialTexture, MaterialMaster, MaterialVariety

    variety = MaterialVariety.objects.create(
        name="无缝钢管",
        spec_model="Φ159×6",
        base_unit="千克",
        site_unit="米",
        default_theoretical_weight=Decimal("22.6379"),
    )
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster(variety=variety, material_texture=texture, standard_reference=e2e_standard)
    mat.save()
    return mat


def test_import_preview_conversion_without_unit_conversion_record(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    material_only_variety_weight,
    tmp_path,
    settings,
):
    """只有 default_theoretical_weight 时，导入预览应显示折算值而非'没有换算数据'。"""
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

    expect(unit_cell).to_contain_text("千克", timeout=5000)
    expect(unit_cell).not_to_contain_text("没有换算数据", timeout=3000)
    expect(unit_cell).to_contain_text(re.compile(r"折算|按理论重量"), timeout=5000)
    expect(unit_cell).to_contain_text(re.compile(r"2263"), timeout=5000)
