from __future__ import annotations

import io

import pytest

from tests.e2e.conftest import login_as_planner

pytestmark = pytest.mark.e2e


def make_import_workbook(rows, headers=None):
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


def save_temp_excel(content, tmp_path, name="row_color.xlsx"):
    p = tmp_path / name
    p.write_bytes(content)
    return str(p)


CONTRAST_JS = """
() => {
    function linearize(c) {
        c = c / 255;
        return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    }
    function luminance(r, g, b) {
        return 0.2126 * linearize(r) + 0.7152 * linearize(g) + 0.0722 * linearize(b);
    }
    function parseRGBA(str) {
        var m = str.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?/);
        if (!m) return null;
        return {
            r: parseInt(m[1]), g: parseInt(m[2]), b: parseInt(m[3]),
            a: m[4] !== undefined ? parseFloat(m[4]) : 1
        };
    }
    function getEffectiveBg(el) {
        var node = el;
        var layers = [];
        while (node && node !== document.documentElement) {
            var style = getComputedStyle(node);
            var c = parseRGBA(style.backgroundColor);
            if (c && c.a > 0) {
                layers.unshift(c);
                if (c.a >= 1) break;
            }
            node = node.parentElement;
        }
        if (layers.length === 0) return [255, 255, 255];
        var result = { r: 255, g: 255, b: 255 };
        layers.forEach(function(c) {
            result.r = Math.round(c.r * c.a + result.r * (1 - c.a));
            result.g = Math.round(c.g * c.a + result.g * (1 - c.a));
            result.b = Math.round(c.b * c.a + result.b * (1 - c.a));
        });
        return [result.r, result.g, result.b];
    }
    var rows = document.querySelectorAll('#preview-table tbody tr');
    var results = [];
    rows.forEach(function(tr) {
        var td = tr.querySelector('td');
        if (!td) return;
        var style = getComputedStyle(td);
        var bg = getEffectiveBg(td);
        var fg = parseRGBA(style.color);
        if (!bg || !fg) return;
        var bgL = luminance(bg[0], bg[1], bg[2]);
        var fgL = luminance(fg.r, fg.g, fg.b);
        var L1 = Math.max(bgL, fgL);
        var L2 = Math.min(bgL, fgL);
        var ratio = (L1 + 0.05) / (L2 + 0.05);
        results.push({
            classes: tr.className,
            bgColor: style.backgroundColor,
            textColor: style.color,
            ratio: Math.round(ratio * 100) / 100
        });
    });
    return results;
}
"""


def get_row_bg_colors(page):
    return page.evaluate("""
    () => {
        var rows = document.querySelectorAll('#preview-table tbody tr');
        var results = [];
        rows.forEach(function(tr) {
            var td = tr.querySelector('td');
            if (!td) return;
            var style = getComputedStyle(td);
            results.push({
                classes: tr.className,
                bgColor: style.backgroundColor
            });
        });
        return results;
    }
    """)


def upload_and_get_preview(page, live_server, file_path, tmp_path):
    page.goto(f"{live_server.url}/planning/import/")
    page.wait_for_selector('select[name="team_id"]', timeout=10000)
    page.select_option('select[name="team_id"]', label="安装一班")
    page.fill('input[name="applicant"]', "测试")
    page.set_input_files('input[type="file"]', file_path)
    page.click('button[type="submit"]')
    page.wait_for_selector("#preview-table", timeout=15000)


def test_row_colors_server_rendered(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    e2e_material_seamless,
    e2e_grade,
    tmp_path,
    settings,
):
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")

    login_as_planner(page, live_server)

    rows = [
        [
            "D-E2E-001",
            "主厂房管道",
            "无缝钢管",
            "Φ159×6",
            "20",
            "GB/T 8163-2018",
            "米",
            "10",
            "2027-06-01",
            "否",
            "",
            "",
        ],
        [
            "D-E2E-001",
            "主厂房管道",
            "无缝钢管",
            "Φ159×6",
            "20",
            "GB/T 8163-2018",
            "米",
            "abc",
            "2027-06-01",
            "否",
            "",
            "",
        ],
        [
            "D-E2E-001",
            "主厂房管道",
            "无缝钢管",
            "Φ159×6",
            "20",
            "GB/T 8163-2018",
            "米",
            "10",
            "not-a-date",
            "否",
            "",
            "",
        ],
        [
            "D-E2E-001",
            "主厂房管道",
            "不存在的物资",
            "XX",
            "YY",
            "GB/T 9999-2099",
            "kg",
            "5",
            "2027-06-01",
            "否",
            "",
            "",
        ],
    ]
    content = make_import_workbook(rows)
    file_path = save_temp_excel(content, tmp_path)

    upload_and_get_preview(page, live_server, file_path, tmp_path)

    row_data = get_row_bg_colors(page)
    assert len(row_data) >= 4

    processed_bg = None
    needs_action_bgs = []
    error_bgs = []

    for r in row_data:
        cls = r["classes"]
        if "row-needs-action" in cls:
            needs_action_bgs.append(r["bgColor"])
        elif "row-error" in cls:
            error_bgs.append(r["bgColor"])
        elif "row-excluded" not in cls:
            processed_bg = r["bgColor"]

    assert processed_bg is not None, "No processed row found"
    assert len(needs_action_bgs) > 0, "No row-needs-action rows found"
    assert len(error_bgs) > 0, "No row-error rows found"

    for bg in needs_action_bgs:
        assert bg != processed_bg, f"row-needs-action bg ({bg}) should differ from processed bg ({processed_bg})"

    for bg in error_bgs:
        assert bg != processed_bg, f"row-error bg ({bg}) should differ from processed bg ({processed_bg})"


def test_fix_row_updates_color(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    e2e_material_seamless,
    e2e_grade,
    tmp_path,
    settings,
):
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")

    login_as_planner(page, live_server)

    rows = [
        [
            "D-E2E-001",
            "主厂房管道",
            "无缝钢管",
            "Φ159×6",
            "20",
            "GB/T 8163-2018",
            "米",
            "10",
            "2027-06-01",
            "否",
            "",
            "",
        ],
        [
            "D-E2E-001",
            "主厂房管道",
            "无缝钢管",
            "Φ159×6",
            "20",
            "GB/T 8163-2018",
            "米",
            "abc",
            "2027-06-01",
            "否",
            "",
            "",
        ],
    ]
    content = make_import_workbook(rows)
    file_path = save_temp_excel(content, tmp_path)

    upload_and_get_preview(page, live_server, file_path, tmp_path)

    processed_bg = page.evaluate("""
    () => {
        var tr = document.querySelector('#preview-table tbody tr:not(.row-needs-action):not(.row-error):not(.row-excluded)');
        if (!tr) return null;
        var td = tr.querySelector('td');
        return td ? getComputedStyle(td).backgroundColor : null;
    }
    """)
    assert processed_bg is not None, "No processed row found for reference color"

    broken_tr = page.locator("#preview-table tbody tr.row-needs-action").first
    assert broken_tr.count() > 0, "No row-needs-action found"

    qty_input = broken_tr.locator(".qty-fix-input").first
    if qty_input.count() == 0:
        qty_input = broken_tr.locator(".qty-confirm-input").first
    assert qty_input.count() > 0, "No qty input found in needs-action row"

    qty_input.click()
    page.keyboard.type("5.5", delay=50)

    page.wait_for_timeout(1000)

    fixed_bg = page.evaluate("""
    () => {
        var rows = document.querySelectorAll('#preview-table tbody tr');
        for (var i = 0; i < rows.length; i++) {
            var cls = rows[i].className;
            if (cls.indexOf('row-needs-action') === -1
                && cls.indexOf('row-error') === -1
                && cls.indexOf('row-excluded') === -1) {
                var td = rows[i].querySelector('td');
                if (td) return getComputedStyle(td).backgroundColor;
            }
        }
        return null;
    }
    """)

    assert fixed_bg is not None, "No processed row found after fix"
    assert fixed_bg == processed_bg, f"Fixed row bg ({fixed_bg}) should match processed bg ({processed_bg})"


def test_contrast_ratio_light(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    e2e_material_seamless,
    e2e_grade,
    tmp_path,
    settings,
):
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    page.emulate_media(color_scheme="light")

    login_as_planner(page, live_server)

    rows = [
        [
            "D-E2E-001",
            "主厂房管道",
            "无缝钢管",
            "Φ159×6",
            "20",
            "GB/T 8163-2018",
            "米",
            "10",
            "2027-06-01",
            "否",
            "",
            "",
        ],
        [
            "D-E2E-001",
            "主厂房管道",
            "无缝钢管",
            "Φ159×6",
            "20",
            "GB/T 8163-2018",
            "米",
            "abc",
            "2027-06-01",
            "否",
            "",
            "",
        ],
        [
            "D-E2E-001",
            "主厂房管道",
            "不存在的物资",
            "XX",
            "YY",
            "GB/T 9999-2099",
            "kg",
            "5",
            "2027-06-01",
            "否",
            "",
            "",
        ],
    ]
    content = make_import_workbook(rows)
    file_path = save_temp_excel(content, tmp_path)

    upload_and_get_preview(page, live_server, file_path, tmp_path)

    results = page.evaluate(CONTRAST_JS)
    assert len(results) > 0

    for r in results:
        assert r["ratio"] >= 4.5, (
            f"Contrast ratio {r['ratio']} < 4.5 for row with classes '{r['classes']}', "
            f"bg={r['bgColor']}, text={r['textColor']}"
        )


def test_contrast_ratio_dark(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    e2e_material_seamless,
    e2e_grade,
    tmp_path,
    settings,
):
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")
    page.emulate_media(color_scheme="dark")

    login_as_planner(page, live_server)

    rows = [
        [
            "D-E2E-001",
            "主厂房管道",
            "无缝钢管",
            "Φ159×6",
            "20",
            "GB/T 8163-2018",
            "米",
            "10",
            "2027-06-01",
            "否",
            "",
            "",
        ],
        [
            "D-E2E-001",
            "主厂房管道",
            "无缝钢管",
            "Φ159×6",
            "20",
            "GB/T 8163-2018",
            "米",
            "abc",
            "2027-06-01",
            "否",
            "",
            "",
        ],
        [
            "D-E2E-001",
            "主厂房管道",
            "不存在的物资",
            "XX",
            "YY",
            "GB/T 9999-2099",
            "kg",
            "5",
            "2027-06-01",
            "否",
            "",
            "",
        ],
    ]
    content = make_import_workbook(rows)
    file_path = save_temp_excel(content, tmp_path)

    upload_and_get_preview(page, live_server, file_path, tmp_path)

    results = page.evaluate(CONTRAST_JS)
    assert len(results) > 0

    for r in results:
        assert r["ratio"] >= 4.5, (
            f"Contrast ratio {r['ratio']} < 4.5 for row with classes '{r['classes']}', "
            f"bg={r['bgColor']}, text={r['textColor']} (dark mode)"
        )
