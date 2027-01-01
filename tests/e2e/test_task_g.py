"""任务 G e2e：附件面板 + 集团系统需求编号唯一性。"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import login, select_project

pytestmark = pytest.mark.e2e


def _create_draft_plan(page, live_server, team, drawing):
    page.goto(f"{live_server.url}/planning/demand-plan/new/")
    page.wait_for_selector("#plan-form", timeout=10000)
    page.select_option('select[name="team_id"]', label=team.team_name)
    page.select_option('select[name="drawing_id"]', str(drawing.pk))
    page.fill('input[name="submitted_by"]', "测试申报人")
    search_input = page.locator(".item-row .material-search-input").first
    search_input.fill("无缝 159")
    page.wait_for_selector(".material-search-dropdown", timeout=5000)
    page.locator(".material-search-dropdown .search-result-item").first.click()
    page.wait_for_timeout(300)
    page.locator('input[name="item_qty"]').first.fill("10")
    future_date = (date.today() + timedelta(days=30)).isoformat()
    page.locator('input[name="item_need_date"]').first.fill(future_date)
    page.click('button[value="save_draft"]')
    page.wait_for_load_state("networkidle", timeout=15000)


def _submit_plan(page):
    page.click('button[value="submit"]')
    page.wait_for_load_state("networkidle", timeout=15000)


def test_attachment_panel_on_draft_plan(
    page, live_server, e2e_project, e2e_team, e2e_drawing, e2e_material_seamless, e2e_planner, pdf_file
):
    """计划员打开草稿需求计划，能看到"附件"按钮，点开抽屉，能上传 PDF，列表出现。"""
    login(page, live_server, "e2e_planner", next_url="/planning/demand-plan/")
    select_project(page, live_server, "E2E测试项目")

    _create_draft_plan(page, live_server, e2e_team, e2e_drawing)
    page.wait_for_url("**/demand-plan/*/edit/**", timeout=15000)

    att_btn = page.locator("button.attachment-btn")
    expect(att_btn).to_be_visible()

    att_btn.click()
    page.wait_for_selector("#attachment-drawer.open", timeout=5000)

    page.set_input_files("#attachment-file", pdf_file)
    page.click("#attachment-upload-btn")
    page.wait_for_selector("#attachment-list .att-item", timeout=10000)

    page.locator("body").press("Escape")


def test_attachment_panel_on_submitted_plan(
    page, live_server, e2e_project, e2e_team, e2e_drawing, e2e_material_seamless, e2e_planner, pdf_file
):
    """已提交的计划仍然可以追加附件。"""
    login(page, live_server, "e2e_planner", next_url="/planning/demand-plan/")
    select_project(page, live_server, "E2E测试项目")

    _create_draft_plan(page, live_server, e2e_team, e2e_drawing)
    page.wait_for_url("**/demand-plan/*/edit/**", timeout=15000)
    _submit_plan(page)
    page.wait_for_url("**/demand-plan/*/", timeout=15000)

    att_btn = page.locator("button.attachment-btn")
    expect(att_btn).to_be_visible()

    att_btn.click()
    page.wait_for_selector("#attachment-drawer.open", timeout=5000)

    page.set_input_files("#attachment-file", pdf_file)
    page.click("#attachment-upload-btn")
    page.wait_for_selector("#attachment-list .att-item", timeout=10000)


def test_keeper_cannot_upload_attachment(
    page, live_server, e2e_project, e2e_team, e2e_drawing, e2e_material_seamless, e2e_planner, e2e_keeper
):
    """仓库管理员能看附件但没有上传按钮。"""
    login(page, live_server, "e2e_planner", next_url="/planning/demand-plan/")
    select_project(page, live_server, "E2E测试项目")
    _create_draft_plan(page, live_server, e2e_team, e2e_drawing)
    page.wait_for_url("**/demand-plan/*/edit/**", timeout=15000)
    _submit_plan(page)
    page.wait_for_url("**/demand-plan/*/", timeout=15000)
    plan_url = page.url

    from apps.core.models import PlannerKeeperLink

    PlannerKeeperLink.objects.create(planner=e2e_planner, keeper=e2e_keeper)

    page.context.clear_cookies()
    login(page, live_server, "e2e_keeper", next_url=plan_url.replace(live_server.url, ""))
    page.wait_for_load_state("networkidle", timeout=15000)

    att_btn = page.locator("button.attachment-btn")
    expect(att_btn).to_be_visible()
    att_btn.click()
    page.wait_for_selector("#attachment-drawer.open", timeout=5000)

    upload_form = page.locator("#attachment-upload-form")
    expect(upload_form).to_be_hidden()


def test_group_demand_no_duplicate_rejected_e2e(
    page, live_server, e2e_project, e2e_team, e2e_drawing, e2e_material_seamless, e2e_planner
):
    """e2e：保存草稿时，集团编号重复被拒绝，页面显示错误提示。"""
    login(page, live_server, "e2e_planner", next_url="/planning/demand-plan/")
    select_project(page, live_server, "E2E测试项目")

    _create_draft_plan(page, live_server, e2e_team, e2e_drawing)
    page.wait_for_url("**/demand-plan/*/edit/**", timeout=15000)

    page.fill('input[name="group_system_demand_no"]', "JT-E2E-001")
    page.click('button[value="save_draft"]')
    page.wait_for_load_state("networkidle", timeout=15000)
    page.wait_for_url("**/demand-plan/*/edit/**", timeout=15000)

    page.goto(f"{live_server.url}/planning/demand-plan/new/")
    page.wait_for_selector("#plan-form", timeout=10000)
    page.select_option('select[name="team_id"]', label=e2e_team.team_name)
    page.select_option('select[name="drawing_id"]', str(e2e_drawing.pk))
    page.fill('input[name="submitted_by"]', "测试申报人2")
    page.fill('input[name="group_system_demand_no"]', "JT-E2E-001")

    search_input = page.locator(".item-row .material-search-input").first
    search_input.fill("无缝 159")
    page.wait_for_selector(".material-search-dropdown", timeout=5000)
    page.locator(".material-search-dropdown .search-result-item").first.click()
    page.wait_for_timeout(300)
    page.locator('input[name="item_qty"]').first.fill("5")
    future_date = (date.today() + timedelta(days=30)).isoformat()
    page.locator('input[name="item_need_date"]').first.fill(future_date)

    page.click('button[value="save_draft"]')
    page.wait_for_load_state("networkidle", timeout=15000)

    expect(page.locator("body")).to_contain_text("已被")
    expect(page.locator("body")).to_contain_text("使用")
