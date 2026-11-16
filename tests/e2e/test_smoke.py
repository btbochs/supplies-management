import re
from datetime import date, timedelta

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import login, login_as_planner, select_project

pytestmark = pytest.mark.e2e


def fill_plan_header(page, team_label, drawing_pk):
    page.select_option('select[name="team_id"]', label=team_label)
    page.select_option('select[name="drawing_id"]', str(drawing_pk))


def search_and_select_material(page, keyword, expected_text):
    search_input = page.locator(".item-row .material-search-input").first
    search_input.fill(keyword)
    page.wait_for_selector(".material-search-dropdown", timeout=5000)
    page.locator(".material-search-dropdown .search-result-item").first.click()
    page.wait_for_timeout(300)


def fill_first_row(page, qty, days_ahead=30):
    page.locator('input[name="item_qty"]').first.fill(str(qty))
    future_date = (date.today() + timedelta(days=days_ahead)).isoformat()
    page.locator('input[name="item_need_date"]').first.fill(future_date)


def create_and_submit_plan(page, live_server, team, drawing, qty=10):
    page.goto(f"{live_server.url}/planning/demand-plan/new/")
    page.wait_for_selector("#plan-form", timeout=10000)

    fill_plan_header(page, team.team_name, drawing.pk)
    page.fill('input[name="submitted_by"]', "测试申报人")

    search_and_select_material(page, "无缝 159", "无缝钢管")
    fill_first_row(page, qty)

    page.click('button[value="submit"]')
    page.wait_for_load_state("networkidle", timeout=15000)


class TestScenario1Login:
    def test_login_and_auto_select_project(self, page, live_server, e2e_project, e2e_planner):
        login(page, live_server, "e2e_planner", next_url="/planning/demand-plan/")
        select_project(page, live_server, "E2E测试项目")

        expect(page.locator("body")).to_contain_text("需求计划")
        expect(page.locator(".topbar-project")).to_contain_text("E2E测试项目")


class TestScenario2CreatePlan:
    def test_create_demand_plan_full_flow(
        self,
        page,
        live_server,
        e2e_project,
        e2e_team,
        e2e_drawing,
        e2e_material_seamless,
        e2e_material_plate,
        e2e_grade,
        e2e_planner,
    ):
        login_as_planner(page, live_server)

        page.goto(f"{live_server.url}/planning/demand-plan/new/")
        page.wait_for_selector("#plan-form", timeout=10000)
        expect(page).to_have_title(re.compile("新建"))

        fill_plan_header(page, e2e_team.team_name, e2e_drawing.pk)
        page.fill('input[name="submitted_by"]', "张三")

        search_and_select_material(page, "无缝 159", "无缝钢管")
        fill_first_row(page, 10)

        page.locator('input[value="true"]').first.check()
        page.click('button[value="save_draft"]')
        page.wait_for_load_state("networkidle", timeout=15000)

        expect(page.locator(".error-summary")).to_be_visible(timeout=5000)
        expect(page.locator(".error-summary")).to_contain_text("压力管道")

        page.locator(".grade-select").first.select_option(str(e2e_grade.pk))

        page.click('button[value="save_draft"]')
        page.wait_for_load_state("networkidle", timeout=15000)

        expect(page.locator("body")).to_contain_text("编辑需求计划")
        material_input = page.locator('input[name="material_search"]').first
        expect(material_input).to_have_value(re.compile("无缝钢管"))

        page.locator('button[title="在下方插入"]').first.click()
        rows = page.locator(".item-row")
        assert rows.count() == 2

        page.locator('button[title="上移"]').nth(1).click()
        page.wait_for_timeout(200)

        page.locator('button[title="下移"]').first.click()
        page.wait_for_timeout(200)

        page.locator('button[title="删除"]').nth(1).click()
        page.wait_for_timeout(200)
        rows = page.locator(".item-row")
        assert rows.count() == 1

        page.click('button[value="submit"]')
        page.wait_for_load_state("networkidle", timeout=15000)

        expect(page.locator("body")).to_contain_text("查看需求计划")
        expect(page.locator(".status-badge").first).to_contain_text("已提交")


class TestScenario3Attachment:
    def test_attachment_lifecycle(
        self,
        page,
        live_server,
        e2e_project,
        e2e_team,
        e2e_drawing,
        e2e_material_seamless,
        e2e_grade,
        e2e_planner,
        attachment_root,
        pdf_file,
        exe_file,
    ):
        login_as_planner(page, live_server)

        page.goto(f"{live_server.url}/planning/demand-plan/new/")
        page.wait_for_selector("#plan-form", timeout=10000)
        expect(page.locator(".attachment-btn")).to_be_disabled()

        fill_plan_header(page, e2e_team.team_name, e2e_drawing.pk)
        page.fill('input[name="submitted_by"]', "李四")

        search_and_select_material(page, "无缝 159", "无缝钢管")
        fill_first_row(page, 5, 15)

        page.click('button[value="save_draft"]')
        page.wait_for_load_state("networkidle", timeout=15000)

        expect(page.locator("body")).to_contain_text("编辑需求计划")

        page.click(".attachment-btn")
        page.wait_for_selector("#attachment-drawer.open", timeout=5000)

        page.wait_for_selector("#attachment-list", timeout=5000)
        expect(page.locator("#attachment-list")).to_contain_text("暂无附件")

        page.select_option("#attachment-type", "other")
        page.set_input_files("#attachment-file", str(pdf_file))
        page.click("#attachment-upload-btn")

        page.wait_for_selector("#attachment-list .att-item", timeout=10000)
        expect(page.locator("#attachment-list")).to_contain_text("test_evidence.pdf")

        page.click("#attachment-list .btn-download")
        page.wait_for_timeout(1000)

        page.set_input_files("#attachment-file", str(exe_file))
        page.click("#attachment-upload-btn")
        page.wait_for_selector("#attachment-status", timeout=5000)
        expect(page.locator("#attachment-status")).to_contain_text(
            re.compile("不允许|文件类型|不支持|错误|失败", re.IGNORECASE)
        )

        page.set_input_files("#attachment-file", str(pdf_file))
        page.click("#attachment-upload-btn")
        page.wait_for_timeout(3000)


class TestScenario4Cancel:
    def test_cancel_requires_evidence(
        self,
        page,
        live_server,
        e2e_project,
        e2e_team,
        e2e_drawing,
        e2e_material_seamless,
        e2e_grade,
        e2e_planner,
        attachment_root,
        pdf_file,
    ):
        login_as_planner(page, live_server)
        create_and_submit_plan(page, live_server, e2e_team, e2e_drawing, qty=20)
        expect(page.locator(".status-badge").first).to_contain_text("已提交")

        page.click(".btn-danger")
        page.wait_for_selector(".cancel-form", timeout=10000)
        expect(page.locator("body")).to_contain_text("作废需求计划")

        page.select_option('select[name="reason_type"]', "plan_error")
        page.fill('textarea[name="reason_desc"]', "测试作废原因")

        page.click("#submit-btn")
        page.wait_for_timeout(2000)

        page.set_input_files('input[name="evidence_files"]', str(pdf_file))
        page.click("#submit-btn")
        page.wait_for_load_state("networkidle", timeout=15000)

        expect(page.locator("body")).to_contain_text("已作废")

        page.click(".attachment-btn")
        page.wait_for_selector("#attachment-drawer.open", timeout=5000)
        page.wait_for_selector("#attachment-list .att-item", timeout=5000)
        expect(page.locator("#attachment-list")).to_contain_text("test_evidence.pdf")
        expect(page.locator("#attachment-list")).to_contain_text("作废依据")


class TestScenario5Permission:
    def test_keeper_no_upload_or_delete(
        self,
        page,
        live_server,
        e2e_project,
        e2e_team,
        e2e_drawing,
        e2e_material_seamless,
        e2e_grade,
        e2e_planner,
        e2e_keeper,
        attachment_root,
        pdf_file,
    ):
        login_as_planner(page, live_server)
        create_and_submit_plan(page, live_server, e2e_team, e2e_drawing, qty=8)
        plan_detail_url = page.url

        page.context.clear_cookies()

        login(page, live_server, "e2e_keeper")
        select_project(page, live_server, "E2E测试项目")

        page.goto(plan_detail_url)
        page.wait_for_selector(".readonly-page", timeout=10000)

        expect(page.locator("body")).to_contain_text("查看需求计划")

        page.click(".attachment-btn")
        page.wait_for_selector("#attachment-drawer.open", timeout=5000)
        expect(page.locator("#attachment-upload-form")).not_to_be_visible()
        expect(page.locator("#attachment-list")).not_to_contain_text("删除")

    def test_unauthenticated_download_rejected(self, page, live_server, db):
        page.goto(f"{live_server.url}/attachments/1/download/")
        page.wait_for_url(re.compile(r"login"), timeout=10000)
        expect(page.locator("#login-form")).to_be_visible(timeout=5000)
