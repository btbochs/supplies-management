"""采购合同附件 e2e 测试。"""

from __future__ import annotations

from decimal import Decimal

import pytest
from playwright.sync_api import expect

from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementSource,
)
from apps.procurement.services.contract import create_contract
from tests.e2e.conftest import TEST_PASSWORD, login, select_project

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def _login(page, live_server, username, project_name="合同测试项目"):
    login(page, live_server, username, password=TEST_PASSWORD, next_url="/procurement/contract/")
    select_project(page, live_server, project_name)


def _create_contract(contract_test_data, qty=Decimal("50")):
    project = contract_test_data["project"]
    planner = contract_test_data["planner"]
    plan_item = contract_test_data["plan_items"][0]
    return create_contract(
        project=project,
        user=planner,
        contract_type=ContractType.NORMAL,
        supplier=contract_test_data["supplier"],
        procurement_source=ProcurementSource.COMPANY_CENTRALIZED,
        contract_subject="附件测试合同",
        pricing_method=PricingMethod.FIXED_UNIT,
        items_data=[
            {
                "procurement_plan_item": plan_item,
                "contracted_qty": qty,
                "tax_rate": Decimal("13"),
                "unit_price_incl_tax": Decimal("10.00"),
            }
        ],
    )


def _open_drawer_and_upload(page, pdf_file):
    page.locator(".attachment-btn").click()
    page.wait_for_selector("#attachment-drawer.open", timeout=5000)
    page.select_option("#attachment-type", "contract")
    page.set_input_files("#attachment-file", str(pdf_file))
    page.click("#attachment-upload-btn")
    page.wait_for_selector("#attachment-list .att-item", timeout=10000)


def test_upload_updates_count_badge(page, live_server, contract_test_data, pdf_file, attachment_root):
    contract = _create_contract(contract_test_data)
    _login(page, live_server, "ct_planner")
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/")
    page.wait_for_selector("text=合同详情", timeout=10000)

    badge = page.locator(".attachment-btn .attachment-badge")
    expect(badge).to_have_count(0)

    _open_drawer_and_upload(page, pdf_file)

    badge = page.locator(".attachment-btn .attachment-badge")
    expect(badge).to_be_visible()
    expect(badge).to_have_text("1")


def test_count_correct_after_refresh(page, live_server, contract_test_data, pdf_file, attachment_root):
    contract = _create_contract(contract_test_data)
    _login(page, live_server, "ct_planner")
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/")
    page.wait_for_selector("text=合同详情", timeout=10000)

    _open_drawer_and_upload(page, pdf_file)
    expect(page.locator(".attachment-btn .attachment-badge")).to_have_text("1")

    page.reload()
    page.wait_for_selector("text=合同详情", timeout=10000)

    badge = page.locator(".attachment-btn .attachment-badge")
    expect(badge).to_be_visible()
    expect(badge).to_have_text("1")


def test_delete_requires_reason(page, live_server, contract_test_data, pdf_file, attachment_root):
    contract = _create_contract(contract_test_data)
    _login(page, live_server, "ct_planner")
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/")
    page.wait_for_selector("text=合同详情", timeout=10000)

    _open_drawer_and_upload(page, pdf_file)

    def dismiss_dialog(dialog):
        dialog.dismiss()

    page.on("dialog", dismiss_dialog)
    page.locator("#attachment-list .btn-delete").click()
    page.wait_for_selector("#attachment-status", timeout=5000)
    expect(page.locator("#attachment-status")).to_contain_text("不能为空")
    page.remove_listener("dialog", dismiss_dialog)

    def accept_dialog(dialog):
        dialog.accept("传错了文件")

    page.on("dialog", accept_dialog)
    page.locator("#attachment-list .btn-delete").click()
    page.wait_for_timeout(3000)
    page.remove_listener("dialog", accept_dialog)
    att_items = page.locator("#attachment-list .att-item").count()
    assert att_items == 0, f"删除后应无附件，实际仍有 {att_items}"


def test_keeper_no_upload_or_delete(page, live_server, contract_test_data, pdf_file, attachment_root):
    from apps.core.models import PlannerKeeperLink

    contract = _create_contract(contract_test_data)
    PlannerKeeperLink.objects.get_or_create(
        planner=contract_test_data["planner"], keeper=contract_test_data["keeper"]
    )
    _login(page, live_server, "ct_planner")
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/")
    page.wait_for_selector("text=合同详情", timeout=10000)

    _open_drawer_and_upload(page, pdf_file)
    page.locator(".attachment-drawer-close").click()
    page.wait_for_timeout(500)

    page.context.clear_cookies()
    _login(page, live_server, "ct_keeper")
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/")
    page.wait_for_selector("text=合同详情", timeout=10000)

    page.locator(".attachment-btn").click()
    page.wait_for_selector("#attachment-drawer.open", timeout=5000)
    page.wait_for_selector("#attachment-list .att-item", timeout=10000)

    expect(page.locator("#attachment-upload-form")).to_have_count(0)
    expect(page.locator("#attachment-list .btn-delete")).to_have_count(0)
    expect(page.locator("#attachment-list .btn-download")).to_be_visible()


def test_voided_contract_can_view_attachment(page, live_server, contract_test_data, pdf_file, attachment_root):
    contract = _create_contract(contract_test_data)
    _login(page, live_server, "ct_planner")
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/")
    page.wait_for_selector("text=合同详情", timeout=10000)

    _open_drawer_and_upload(page, pdf_file)
    page.locator(".attachment-drawer-close").click()
    page.wait_for_timeout(500)

    page.click("text=作废")
    page.wait_for_selector("#voidModal", state="visible", timeout=5000)
    page.fill('#voidModal textarea[name="void_reason"]', "测试作废")
    page.click('#voidModal button[type="submit"]')
    page.wait_for_load_state("networkidle", timeout=15000)
    page.wait_for_selector("text=已作废", timeout=10000)

    page.locator(".attachment-btn").click()
    page.wait_for_selector("#attachment-drawer.open", timeout=5000)
    page.wait_for_selector("#attachment-list .att-item", timeout=10000)
    expect(page.locator("#attachment-list .btn-download")).to_be_visible()


def test_edit_page_has_attachment_button(page, live_server, contract_test_data, attachment_root):
    contract = _create_contract(contract_test_data)
    _login(page, live_server, "ct_planner")
    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_selector("text=修改采购合同", timeout=10000)

    expect(page.locator(".attachment-btn")).to_be_visible()
