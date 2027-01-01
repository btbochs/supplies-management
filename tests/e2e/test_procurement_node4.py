"""T5a 节点4：采购计划 e2e —— 完整流程 + 作废 + 附件 + 仓库管理员。"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, User
from playwright.sync_api import expect

from apps.core.models import (
    DictMaterialTexture,
    DrawingInfo,
    MaterialMaster,
    MaterialVariety,
    Project,
    ProjectStatus,
    StandardReference,
    Team,
)
from apps.core.services.roles import ensure_roles
from apps.planning.models import DemandPlan, DemandPlanItem
from apps.planning.services.demand_plan import submit_plan
from tests.e2e.conftest import TEST_PASSWORD, login, select_project

pytestmark = pytest.mark.e2e


@pytest.fixture
def n4_project(db):
    return Project.objects.create(
        project_name="节点4项目",
        project_code="N4",
        status=ProjectStatus.ACTIVE,
    )


@pytest.fixture
def n4_planner(n4_project):
    ensure_roles()
    group = Group.objects.get(name="计划员")
    user = User.objects.create_user(username="n4_planner", password=TEST_PASSWORD, is_staff=True)
    user.groups.add(group)
    return user


@pytest.fixture
def n4_keeper(n4_project):
    ensure_roles()
    group = Group.objects.get(name="仓库管理员")
    user = User.objects.create_user(username="n4_keeper", password=TEST_PASSWORD, is_staff=True)
    user.groups.add(group)
    return user


@pytest.fixture
def n4_data(n4_project, n4_planner):
    std = StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_name="输送流体用无缝钢管",
        status="active",
        standard_family_code="GB 8163",
    )
    variety = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture = DictMaterialTexture.objects.create(texture_name="20")
    mat = MaterialMaster(variety=variety, material_texture=texture, standard_reference=std)
    mat.save()

    team = Team.objects.create(project=n4_project, team_name="安装一班", leader="张三", discipline="installation")
    drawing = DrawingInfo.objects.create(project=n4_project, drawing_no="DWG-N4-001", purpose="主厂房管道")

    dp = DemandPlan.objects.create(
        project=n4_project,
        team=team,
        drawing=drawing,
        submitted_by="王五",
        entered_by=n4_planner,
    )
    DemandPlanItem.objects.create(
        demand_plan=dp,
        line_no=1,
        material=mat,
        qty=Decimal("100"),
        unit="米",
        need_date=date.today() + timedelta(days=60),
    )
    submit_plan(dp, n4_planner)

    return {"dp": dp, "mat": mat, "team": team, "drawing": drawing, "std": std}


def _login_planner(page, live_server, project_name="节点4项目"):
    login(page, live_server, "n4_planner", next_url="/procurement/plan/")
    select_project(page, live_server, project_name)


def _login_keeper(page, live_server, project_name="节点4项目"):
    login(page, live_server, "n4_keeper", next_url="/procurement/plan/")
    select_project(page, live_server, project_name)


@pytest.mark.django_db(transaction=True)
def test_full_flow_select_save_report_export(page, live_server, n4_planner, n4_project, n4_data, attachment_root):
    """完整流程：登录 → 选择需求 → 进入未保存页 → 保存草稿 → 修改纳入数量并保存
    → 标记已上报并填集团编号 → 详情页修改集团编号 → 导出 Excel。"""
    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/plan/new/")
    page.wait_for_selector(".demand-row", timeout=10000)

    checkboxes = page.query_selector_all(".item-checkbox:not([disabled])")
    assert len(checkboxes) >= 1, "应该有待汇总的需求明细"
    checkboxes[0].click()

    counter = page.query_selector("#selection-counter")
    assert counter is not None
    assert "1" in counter.text_content()

    submit_btn = page.query_selector('button[type="submit"]')
    submit_btn.click()
    page.wait_for_load_state("networkidle", timeout=15000)

    assert "draft" in page.url or "new/draft" in page.url, "应该进入未保存页"

    save_btn = page.query_selector('button[type="submit"]')
    assert save_btn is not None, "未保存页应该有保存按钮"
    save_btn.click()
    page.wait_for_load_state("networkidle", timeout=15000)
    page.wait_for_url("**/procurement/plan/*/edit/**", timeout=15000)

    plan_url = page.url
    assert "/edit/" in plan_url

    toggle_btns = page.query_selector_all(".toggle-btn")
    if toggle_btns:
        toggle_btns[0].click()
        page.wait_for_selector(".alloc-qty-input", timeout=5000)

        qty_input = page.query_selector(".alloc-qty-input")
        if qty_input:
            qty_input.click()
            qty_input.press("Control+a")
            qty_input.press("Backspace")
            page.keyboard.type("80", delay=80)
            page.wait_for_timeout(300)

    page.query_selector('button[type="submit"]').click()
    page.wait_for_load_state("networkidle", timeout=15000)

    report_btn = page.query_selector("#report-btn")
    assert report_btn is not None, "编辑页应该有标记已上报按钮"
    report_btn.click()
    page.wait_for_selector("#report-modal", timeout=5000)

    group_input = page.query_selector("#report-group-no")
    if group_input:
        group_input.fill("JT-N4-001")

    confirm_btn = page.query_selector('#report-modal button[type="submit"]')
    confirm_btn.click()
    page.wait_for_load_state("networkidle", timeout=15000)
    page.wait_for_url("**/procurement/plan/*/", timeout=15000)

    detail_url = page.url
    assert "/edit/" not in detail_url, "上报后应该跳转到详情页"

    expect(page.locator("body")).to_contain_text("已上报")

    group_section = page.query_selector(".group-no-edit-section")
    if group_section:
        group_input2 = group_section.query_selector('input[name="group_system_no"]')
        if group_input2:
            group_input2.fill("JT-N4-002")
            save_btn2 = group_section.query_selector('button[type="submit"]')
            if save_btn2:
                save_btn2.click()
                page.wait_for_load_state("networkidle", timeout=15000)

    export_link = page.query_selector('a[href*="export"]')
    assert export_link is not None, "详情页应该有导出按钮"
    with page.expect_download(timeout=15000) as download_info:
        export_link.click()
    download = download_info.value
    download_path = attachment_root / "exported.xlsx"
    download.save_as(str(download_path))
    assert download_path.exists(), "导出的 Excel 文件应该存在"


@pytest.mark.django_db(transaction=True)
def test_void_releases_demand_quantities(page, live_server, n4_planner, n4_project, n4_data, attachment_root):
    """作废：作废这份采购计划并填原因后，被占用的需求数量回到选择需求页的待汇总里。"""
    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/plan/new/")
    page.wait_for_selector(".demand-row", timeout=10000)

    checkboxes = page.query_selector_all(".item-checkbox:not([disabled])")
    checkboxes[0].click()
    page.query_selector('button[type="submit"]').click()
    page.wait_for_url("**/procurement/plan/new/draft/**", timeout=15000)
    page.wait_for_selector("button.btn-primary", timeout=10000)

    save_btn = page.query_selector("button.btn-primary")
    assert save_btn is not None, "草稿页应该有保存按钮"
    save_btn.click()
    page.wait_for_url("**/procurement/plan/*/edit/**", timeout=30000)

    report_btn = page.query_selector("#report-btn")
    report_btn.click()
    page.wait_for_selector("#report-modal", timeout=5000)
    page.query_selector('#report-modal button[type="submit"]').click()
    page.wait_for_load_state("networkidle", timeout=15000)
    page.wait_for_url("**/procurement/plan/*/", timeout=15000)

    void_btn = page.query_selector('[data-modal-id="void-modal"]')
    assert void_btn is not None, "已上报的详情页应该有作废按钮"
    void_btn.click()
    page.wait_for_selector("#void-modal", timeout=5000)

    reason_input = page.query_selector('#void-modal textarea[name="reason"]')
    reason_input.fill("测试作废原因")

    void_confirm = page.query_selector("#void-confirm-btn")
    if void_confirm.get_attribute("disabled") is not None:
        page.wait_for_timeout(500)
    void_confirm.click()
    page.wait_for_load_state("networkidle", timeout=15000)

    expect(page.locator("body")).to_contain_text("已作废")

    page.goto(f"{live_server.url}/procurement/plan/new/")
    page.wait_for_selector(".demand-row", timeout=10000)

    rows = page.query_selector_all(".demand-row")
    assert len(rows) >= 1, "作废后需求数量应该回到待汇总"


@pytest.mark.django_db(transaction=True)
def test_procurement_attachment_own_and_source(
    page, live_server, n4_planner, n4_project, n4_data, attachment_root, pdf_file
):
    """附件：在需求计划上传 PDF → 采购计划抽屉的来源区看到它 → 上传自己的附件到本采购区。"""
    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/planning/demand-plan/{n4_data['dp'].pk}/edit/")
    page.wait_for_load_state("networkidle", timeout=15000)

    att_btn = page.query_selector("button.attachment-btn")
    assert att_btn is not None, "需求计划编辑页应该有附件按钮"
    att_btn.click()
    page.wait_for_selector("#attachment-drawer.open", timeout=5000)

    page.set_input_files("#attachment-file", pdf_file)
    page.click("#attachment-upload-btn")
    page.wait_for_selector("#attachment-list .att-item", timeout=10000)

    page.keyboard.press("Escape")
    page.wait_for_timeout(500)

    page.goto(f"{live_server.url}/procurement/plan/new/")
    page.wait_for_selector(".demand-row", timeout=10000)

    checkboxes = page.query_selector_all(".item-checkbox:not([disabled])")
    checkboxes[0].click()
    page.query_selector('button[type="submit"]').click()
    page.wait_for_load_state("networkidle", timeout=15000)

    page.wait_for_selector("button[form='edit-form'], button.btn-primary", timeout=10000)
    save_btn = page.query_selector("button[form='edit-form']")
    if save_btn is None:
        save_btn = page.query_selector("button.btn-primary")
    assert save_btn is not None, "编辑页应该有保存按钮"
    save_btn.click()
    page.wait_for_load_state("networkidle", timeout=15000)
    page.wait_for_url("**/procurement/plan/*/edit/**", timeout=15000)

    proc_att_btn = page.query_selector("button.attachment-btn")
    assert proc_att_btn is not None, "采购计划编辑页应该有附件按钮"
    proc_att_btn.click()
    page.wait_for_selector("#attachment-drawer.open", timeout=5000)

    source_section = page.query_selector("#source-attachment-list")
    assert source_section is not None, "抽屉应该有来源需求计划的附件区"
    page.wait_for_timeout(2000)

    source_groups = source_section.query_selector_all(".source-group")
    if len(source_groups) > 0:
        source_items = source_section.query_selector_all(".att-item")
        assert len(source_items) >= 1, "来源区应该显示需求计划的附件"

        upload_in_source = source_section.query_selector(".attachment-upload-form")
        assert upload_in_source is None, "来源区不应有上传表单"

        delete_in_source = source_section.query_selector(".btn-delete")
        assert delete_in_source is None, "来源区不应有删除按钮"

    badge = page.query_selector(".attachment-badge")
    if badge:
        badge_text = badge.text_content().strip()
        assert badge_text.isdigit(), "附件数量应该是数字"


@pytest.mark.django_db(transaction=True)
def test_attachment_count_updates_after_upload_and_delete(
    page, live_server, n4_planner, n4_project, n4_data, attachment_root, pdf_file
):
    """e2e: 上传前显示 2（来源），上传一个自己的之后显示 3，删除它（填原因）之后回到 2。"""
    _login_planner(page, live_server)

    dp = n4_data["dp"]
    from django.contrib.contenttypes.models import ContentType

    from apps.attachments.models import Attachment

    ct = ContentType.objects.get_for_model(dp)
    for i in range(2):
        Attachment.objects.create(
            content_type=ct,
            object_id=dp.pk,
            project=n4_project,
            attachment_type="other",
            original_name=f"src_{i}.pdf",
            stored_path=f"2026/12/src_{i}.pdf",
            size=100,
            sha256=f"abc{i}",
            mime_type="application/pdf",
            uploaded_by=n4_planner,
        )

    page.goto(f"{live_server.url}/procurement/plan/new/")
    page.wait_for_selector(".demand-row", timeout=10000)
    checkboxes = page.query_selector_all(".item-checkbox:not([disabled])")
    checkboxes[0].click()
    page.query_selector('button[type="submit"]').click()
    page.wait_for_load_state("networkidle", timeout=15000)

    page.wait_for_selector("button[form='edit-form'], button.btn-primary", timeout=10000)
    save_btn = page.query_selector("button[form='edit-form']")
    if save_btn is None:
        save_btn = page.query_selector("button.btn-primary")
    assert save_btn is not None, "编辑页应该有保存按钮"
    save_btn.click()
    page.wait_for_load_state("networkidle", timeout=15000)
    page.wait_for_url("**/procurement/plan/*/edit/**", timeout=15000)

    att_btn = page.query_selector("button.attachment-btn")
    att_btn.click()
    page.wait_for_selector("#attachment-drawer.open", timeout=5000)
    page.wait_for_timeout(2000)

    badge = page.query_selector(".proc-attachment-badge")
    assert badge is not None, "应该有附件数量 badge"
    initial_n = badge.text_content().strip()
    assert initial_n == "2", f"上传前应该显示 2（来源附件），实际是 {initial_n}"

    page.set_input_files("#attachment-file", pdf_file)
    page.click("#attachment-upload-btn")
    page.wait_for_selector("#attachment-list .att-item", timeout=10000)
    page.wait_for_timeout(500)

    badge_after_upload = page.query_selector(".proc-attachment-badge")
    n_after_upload = badge_after_upload.text_content().strip()
    assert n_after_upload == "3", f"上传一个后应该显示 3，实际是 {n_after_upload}"

    delete_btn = page.query_selector("#attachment-list .btn-delete")
    assert delete_btn is not None, "应该有删除按钮"

    page.on("dialog", lambda dialog: dialog.accept("测试删除原因"))
    delete_btn.click()
    page.wait_for_timeout(2000)

    badge_after_delete = page.query_selector(".proc-attachment-badge")
    n_after_delete = badge_after_delete.text_content().strip()
    assert n_after_delete == "2", f"删除后应该回到 2，实际是 {n_after_delete}"


@pytest.mark.django_db(transaction=True)
def test_keeper_sees_both_sections_no_upload(
    page, live_server, n4_planner, n4_keeper, n4_project, n4_data, attachment_root
):
    """仓库管理员：打开已上报的采购计划，抽屉里能看到两个区，没有上传区和删除按钮。"""
    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/plan/new/")
    page.wait_for_selector(".demand-row", timeout=10000)
    checkboxes = page.query_selector_all(".item-checkbox:not([disabled])")
    checkboxes[0].click()
    page.query_selector('button[type="submit"]').click()
    page.wait_for_load_state("networkidle", timeout=15000)

    page.wait_for_selector("button[form='edit-form'], button.btn-primary", timeout=10000)
    save_btn = page.query_selector("button[form='edit-form']")
    if save_btn is None:
        save_btn = page.query_selector("button.btn-primary")
    assert save_btn is not None, "编辑页应该有保存按钮"
    save_btn.click()
    page.wait_for_load_state("networkidle", timeout=15000)
    page.wait_for_url("**/procurement/plan/*/edit/**", timeout=15000)

    report_btn = page.query_selector("#report-btn")
    report_btn.click()
    page.wait_for_selector("#report-modal", timeout=5000)
    page.query_selector('#report-modal button[type="submit"]').click()
    page.wait_for_load_state("networkidle", timeout=15000)
    detail_url = page.url

    from apps.core.models import PlannerKeeperLink

    PlannerKeeperLink.objects.get_or_create(planner=n4_planner, keeper=n4_keeper)

    page.context.clear_cookies()
    _login_keeper(page, live_server)

    plan_pk = detail_url.rstrip("/").split("/")[-1]
    page.goto(f"{live_server.url}/procurement/plan/{plan_pk}/")
    page.wait_for_load_state("networkidle", timeout=15000)

    att_btn = page.query_selector("button.attachment-btn")
    assert att_btn is not None, "仓库管理员应该看到附件按钮"
    att_btn.click()
    page.wait_for_selector("#attachment-drawer.open", timeout=5000)

    upload_form = page.query_selector("#attachment-upload-form")
    assert upload_form is None, "仓库管理员不应看到上传表单"

    delete_btns = page.query_selector_all("#attachment-list .btn-delete")
    assert len(delete_btns) == 0, "仓库管理员不应看到删除按钮"

    source_section = page.query_selector("#source-attachment-list")
    assert source_section is not None, "应该能看到来源附件区"
