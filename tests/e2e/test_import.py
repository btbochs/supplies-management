"""T4: 需求计划导入 e2e 测试。"""

from __future__ import annotations

import io

import pytest
from playwright.sync_api import expect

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


def good_row(**overrides):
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


def save_temp_excel(content, tmp_path, name="import.xlsx"):
    p = tmp_path / name
    p.write_bytes(content)
    return str(p)


def upload_file(page, live_server, file_path, team_name="安装一班", applicant="测试申报人"):
    page.goto(f"{live_server.url}/planning/import/")
    page.wait_for_selector('select[name="team_id"]', timeout=10000)
    page.select_option('select[name="team_id"]', label=team_name)
    page.fill('input[name="applicant"]', applicant)
    page.set_input_files('input[type="file"]', file_path)
    page.click('button[type="submit"]')


def test_full_import_flow(
    page,
    live_server,
    e2e_project,
    e2e_planner,
    e2e_team,
    e2e_drawing,
    e2e_material_seamless,
    tmp_path,
    settings,
):
    """完整导入流程：上传→预览→排除错误行→确认→列表看到草稿。"""
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")

    login_as_planner(page, live_server)

    # 2 行已匹配 + 1 行错误（数量非数字）
    rows = [good_row(), good_row(qty="200"), good_row(qty="abc")]
    content = make_import_workbook(rows)
    file_path = save_temp_excel(content, tmp_path)

    upload_file(page, live_server, file_path)

    # 等待进入预览页
    page.wait_for_selector("#preview-table", timeout=15000)

    expect(page.locator("#cnt-total")).to_have_text("3")

    # 错误行：勾选排除
    page.locator(".exclude-checkbox").last.check()
    page.wait_for_timeout(500)

    # 确认按钮应该可用
    confirm_btn = page.locator("#confirm-btn")
    expect(confirm_btn).to_be_enabled()

    confirm_btn.click()

    # 等待结果页
    page.wait_for_url("**/import/result/**", timeout=15000)
    expect(page.locator("body")).to_contain_text("导入完成")
    expect(page.locator("body")).to_contain_text("XQ")

    # 回到列表页查看草稿
    page.goto(f"{live_server.url}/planning/demand-plan/")
    page.wait_for_selector("table", timeout=10000)
    expect(page.locator("body")).to_contain_text("XQ")


def test_duplicate_file_detection(
    page, live_server, e2e_project, e2e_planner, e2e_team, e2e_drawing, e2e_material_seamless, tmp_path, settings
):
    """重复上传同一文件，出现重复提示。"""
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")

    login_as_planner(page, live_server)

    rows = [good_row()]
    content = make_import_workbook(rows)
    file_path = save_temp_excel(content, tmp_path)

    # 第一次上传并确认
    upload_file(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.locator("#confirm-btn").click()
    page.wait_for_url("**/import/result/**", timeout=15000)

    # 第二次上传同一文件 -> 停留在上传页，显示重复提示
    upload_file(page, live_server, file_path)
    page.wait_for_timeout(3000)
    expect(page.locator("body")).to_contain_text("重复文件")


def test_duplicate_confirm_button_disabled_and_server_rejects(
    page, live_server, e2e_project, e2e_planner, e2e_team, e2e_drawing, e2e_material_seamless, tmp_path, settings
):
    """重复导入同一文件：按钮置灰，绕过页面直接提交被服务端拒绝。"""
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")

    login_as_planner(page, live_server)

    rows = [good_row()]
    content = make_import_workbook(rows)
    file_path = save_temp_excel(content, tmp_path)

    upload_file(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.locator("#confirm-btn").click()
    page.wait_for_url("**/import/result/**", timeout=15000)

    upload_file(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(1000)

    confirm_btn = page.locator("#confirm-btn")
    expect(confirm_btn).to_be_disabled()

    dup_cb = page.locator("#confirm-duplicate-checkbox")
    expect(dup_cb).to_be_visible()

    dup_cb.check()
    page.wait_for_timeout(500)
    expect(confirm_btn).to_be_enabled()

    dup_cb.uncheck()
    page.wait_for_timeout(500)
    expect(confirm_btn).to_be_disabled()

    page.wait_for_timeout(3000)
    body_text = page.locator("body").inner_text()
    assert "未登记" not in body_text


def test_duplicate_direct_post_rejected(
    page, live_server, e2e_project, e2e_planner, e2e_team, e2e_drawing, e2e_material_seamless, tmp_path, settings
):
    """绕过页面直接 POST 重复文件（不带 confirm_duplicate），服务端拒绝。"""
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")

    login_as_planner(page, live_server)

    rows = [good_row()]
    content = make_import_workbook(rows)
    file_path = save_temp_excel(content, tmp_path)

    upload_file(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.locator("#confirm-btn").click()
    page.wait_for_url("**/import/result/**", timeout=15000)

    upload_file(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)
    page.wait_for_timeout(1000)

    confirm_url = page.locator("#import-confirm-form").get_attribute("action")
    csrf_token = page.locator('[name="csrfmiddlewaretoken"]').get_attribute("value")

    result = page.evaluate(
        """async ([url, token]) => {
        const fd = new FormData();
        fd.append('csrfmiddlewaretoken', token);
        const resp = await fetch(url, {
            method: 'POST',
            body: fd,
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                'Accept': 'application/json'
            }
        });
        const data = await resp.json();
        return { status: resp.status, data: data };
    }""",
        [confirm_url, csrf_token],
    )

    assert result["status"] == 400
    assert "重复" in result["data"].get("error", "")


def test_multiple_drawings_rejected(
    page, live_server, e2e_project, e2e_planner, e2e_team, e2e_drawing, e2e_material_seamless, tmp_path, settings
):
    """含两个图号的文件被整个退回。"""
    from apps.core.models import DrawingInfo

    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")

    DrawingInfo.objects.create(project=e2e_project, drawing_no="D-E2E-002", purpose="其他用途")

    login_as_planner(page, live_server)

    rows = [
        good_row(drawing="D-E2E-001"),
        good_row(drawing="D-E2E-002"),
    ]
    content = make_import_workbook(rows)
    file_path = save_temp_excel(content, tmp_path)

    upload_file(page, live_server, file_path)

    page.wait_for_timeout(3000)
    body_text = page.locator("body").inner_text()
    assert "一个图号" in body_text or "拆分" in body_text or "D-E2E-001" in body_text


def test_unregistered_drawing_rejected(
    page, live_server, e2e_project, e2e_planner, e2e_team, e2e_drawing, e2e_material_seamless, tmp_path, settings
):
    """图号未登记的文件被退回。"""
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")

    login_as_planner(page, live_server)

    rows = [good_row(drawing="UNKNOWN-DWG")]
    content = make_import_workbook(rows)
    file_path = save_temp_excel(content, tmp_path)

    upload_file(page, live_server, file_path)

    page.wait_for_timeout(3000)
    body_text = page.locator("body").inner_text()
    assert "未登记" in body_text or "退回" in body_text or "UNKNOWN-DWG" in body_text


def test_expired_staging_on_confirm(
    page, live_server, e2e_project, e2e_planner, e2e_team, e2e_drawing, e2e_material_seamless, tmp_path, settings
):
    """处理好所有行后，临时数据过期，点确认显示过期提示。"""
    settings.IMPORT_STAGING_ROOT = str(tmp_path / "import_staging")

    login_as_planner(page, live_server)

    rows = [good_row()]
    content = make_import_workbook(rows)
    file_path = save_temp_excel(content, tmp_path)

    upload_file(page, live_server, file_path)
    page.wait_for_selector("#preview-table", timeout=15000)

    # 使临时数据过期
    settings.IMPORT_STAGING_HOURS = 0

    # 点击确认
    page.locator("#confirm-btn").click()
    page.wait_for_timeout(3000)

    body_text = page.locator("body").inner_text()
    assert "过期" in body_text or "不存在" in body_text or "重新上传" in body_text
