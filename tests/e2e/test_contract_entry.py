"""E2E 测试：采购合同录入完整流程。"""

import pytest
from playwright.sync_api import Page, expect

from apps.procurement.models import ProcurementContract


@pytest.mark.e2e
def test_contract_full_entry_flow(page: Page, live_server, test_data):
    """测试完整合同录入流程：选择采购计划、填写价格、保存合同。"""
    # 登录
    page.goto(f"{live_server.url}/accounts/login/")
    page.fill('input[name="username"]', "test_planner")
    page.fill('input[name="password"]', "test123")
    page.click('button[type="submit"]')
    page.wait_for_load_state("networkidle")

    # 进入合同列表页
    page.goto(f"{live_server.url}/procurement/contract/")
    expect(page.locator("h1")).to_contain_text("采购合同")

    # 点击新建合同
    page.click('a:has-text("新建合同")')
    page.wait_for_load_state("networkidle")

    # 填写合同头信息
    page.fill('input[name="contract_no"]', "HT-TEST-001")
    page.fill('input[name="sign_date"]', "2026-12-24")
    page.select_option('select[name="supplier"]', label="测试供应商")
    page.fill('input[name="contract_subject"]', "测试合同标的")
    page.select_option('select[name="contract_type"]', "normal")
    page.select_option('select[name="pricing_method"]', "fixed_unit")
    page.select_option('select[name="procurement_source"]', "project_self")
    page.fill('input[name="contact_person"]', "张三")
    page.fill('input[name="contact_phone"]', "13800138000")

    # 选择采购计划明细（点击"选择采购计划"按钮）
    page.click('button:has-text("选择采购计划")')
    page.wait_for_load_state("networkidle")

    # 在弹出的采购计划列表中选择第一条
    expect(page.locator(".modal")).to_be_visible()
    page.check('tbody tr:first-child input[type="checkbox"]')
    page.click('button:has-text("确认选择")')
    page.wait_for_load_state("networkidle")

    # 验证采购计划明细已添加到合同明细表格
    expect(page.locator("#contract-items-table tbody tr")).to_have_count(1)

    # 填写数量和价格
    row = page.locator("#contract-items-table tbody tr:first-child")
    row.fill('input[name="contracted_qty"]', "100")
    row.fill('input[name="unit_price_incl_tax"]', "113.00")
    row.select_option('select[name="tax_rate"]', "13")

    # 等待自动计算
    page.wait_for_timeout(500)

    # 验证计算结果
    expect(row.locator(".amount-excl-tax")).to_have_text("10000.00")
    expect(row.locator(".tax-amount")).to_have_text("1300.00")
    expect(row.locator(".amount-incl-tax")).to_have_text("11300.00")

    # 验证合同总金额自动更新
    expect(page.locator("#total-contract-amount")).to_have_text("11300.00")

    # 保存合同
    page.click('button:has-text("保存合同")')
    page.wait_for_load_state("networkidle")

    # 验证跳转到详情页
    expect(page).to_have_url(f"{live_server.url}/procurement/contract/*/")
    expect(page.locator("h1")).to_contain_text("合同详情")

    # 验证合同已保存到数据库
    contract = ProcurementContract.objects.get(contract_no="HT-TEST-001")
    assert contract.status == "active"
    assert contract.items.count() == 1
    item = contract.items.first()
    assert item.contracted_qty == 100
    assert item.unit_price_incl_tax == 113
    assert item.tax_rate == 13
    assert item.unit_price_excl_tax == 100
    assert item.amount_excl_tax == 10000
    assert item.tax_amount == 1300
    assert item.amount_incl_tax == 11300


@pytest.mark.e2e
def test_contract_excess_25_percent_confirmation(page: Page, live_server, test_data):
    """测试超量 25% 时的弹窗确认流程。"""
    # 登录
    page.goto(f"{live_server.url}/accounts/login/")
    page.fill('input[name="username"]', "test_planner")
    page.fill('input[name="password"]', "test123")
    page.click('button[type="submit"]')
    page.wait_for_load_state("networkidle")

    # 进入新建合同页
    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle")

    # 填写合同头
    page.fill('input[name="contract_no"]', "HT-TEST-002")
    page.fill('input[name="sign_date"]', "2026-12-24")
    page.select_option('select[name="supplier"]', label="测试供应商")
    page.fill('input[name="contract_subject"]', "超量测试合同")
    page.select_option('select[name="contract_type"]', "normal")
    page.select_option('select[name="pricing_method"]', "fixed_unit")
    page.select_option('select[name="procurement_source"]', "project_self")

    # 选择采购计划（待采购数量为 100 的计划明细）
    page.click('button:has-text("选择采购计划")')
    page.wait_for_load_state("networkidle")
    page.check('tbody tr:first-child input[type="checkbox"]')
    page.click('button:has-text("确认选择")')
    page.wait_for_load_state("networkidle")

    # 填写超量数量（125，超出 25%）
    row = page.locator("#contract-items-table tbody tr:first-child")
    row.fill('input[name="contracted_qty"]', "125")
    row.fill('input[name="unit_price_incl_tax"]', "100.00")
    row.select_option('select[name="tax_rate"]', "13")

    # 验证显示超量提示
    expect(row.locator(".excess-warning")).to_be_visible()
    expect(row.locator(".excess-warning")).to_contain_text("超出 25.0%")

    # 点击保存，应弹出确认框
    page.click('button:has-text("保存合同")')
    expect(page.locator(".confirm-dialog")).to_be_visible()
    expect(page.locator(".confirm-dialog")).to_contain_text("超出计划数量")

    # 点击确认保存
    page.click('.confirm-dialog button:has-text("确认保存")')
    page.wait_for_load_state("networkidle")

    # 验证合同已保存
    expect(page).to_have_url(f"{live_server.url}/procurement/contract/*/")
    contract = ProcurementContract.objects.get(contract_no="HT-TEST-002")
    assert contract.items.first().contracted_qty == 125


@pytest.mark.e2e
def test_contract_leave_without_saving(page: Page, live_server, test_data):
    """测试中途离开不占用采购计划。"""
    # 登录
    page.goto(f"{live_server.url}/accounts/login/")
    page.fill('input[name="username"]', "test_planner")
    page.fill('input[name="password"]', "test123")
    page.click('button[type="submit"]')
    page.wait_for_load_state("networkidle")

    # 进入新建合同页
    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle")

    # 填写部分信息
    page.fill('input[name="contract_no"]', "HT-TEST-003")
    page.select_option('select[name="supplier"]', label="测试供应商")

    # 选择采购计划
    page.click('button:has-text("选择采购计划")')
    page.wait_for_load_state("networkidle")
    page.check('tbody tr:first-child input[type="checkbox"]')
    page.click('button:has-text("确认选择")')
    page.wait_for_load_state("networkidle")

    # 填写数量和价格
    row = page.locator("#contract-items-table tbody tr:first-child")
    row.fill('input[name="contracted_qty"]', "50")
    row.fill('input[name="unit_price_incl_tax"]', "100.00")

    # 不保存，直接返回列表页
    page.goto(f"{live_server.url}/procurement/contract/")
    page.wait_for_load_state("networkidle")

    # 验证采购计划未被占用（待采购数量仍为 100）
    from apps.procurement.models import ProcurementPlanItem

    plan_item = ProcurementPlanItem.objects.first()
    assert plan_item.pending_purchase_qty == 100


@pytest.mark.e2e
def test_contract_manual_material_entry(page: Page, live_server, test_data):
    """测试无采购计划的手工物资录入。"""
    # 登录
    page.goto(f"{live_server.url}/accounts/login/")
    page.fill('input[name="username"]', "test_planner")
    page.fill('input[name="password"]', "test123")
    page.click('button[type="submit"]')
    page.wait_for_load_state("networkidle")

    # 进入新建合同页
    page.goto(f"{live_server.url}/procurement/contract/new/")
    page.wait_for_load_state("networkidle")

    # 填写合同头
    page.fill('input[name="contract_no"]', "HT-TEST-004")
    page.fill('input[name="sign_date"]', "2026-12-24")
    page.select_option('select[name="supplier"]', label="测试供应商")
    page.fill('input[name="contract_subject"]', "手工物资合同")
    page.select_option('select[name="contract_type"]', "normal")
    page.select_option('select[name="pricing_method"]', "fixed_unit")
    page.select_option('select[name="procurement_source"]', "project_self")

    # 点击"添加手工物资"
    page.click('button:has-text("添加手工物资")')
    page.wait_for_load_state("networkidle")

    # 在弹出的物资列表中选择物资
    expect(page.locator(".modal")).to_be_visible()
    page.fill('.modal input[name="search"]', "螺纹钢")
    page.wait_for_timeout(500)
    page.click(".modal tbody tr:first-child")
    page.wait_for_load_state("networkidle")

    # 填写数量、价格、专业
    row = page.locator("#contract-items-table tbody tr:first-child")
    row.select_option('select[name="discipline"]', "civil")
    row.fill('input[name="contracted_qty"]', "50")
    row.fill('input[name="unit_price_incl_tax"]', "4000.00")
    row.select_option('select[name="tax_rate"]', "13")

    # 保存合同
    page.click('button:has-text("保存合同")')
    page.wait_for_load_state("networkidle")

    # 验证合同已保存
    expect(page).to_have_url(f"{live_server.url}/procurement/contract/*/")
    contract = ProcurementContract.objects.get(contract_no="HT-TEST-004")
    assert contract.items.count() == 1
    item = contract.items.first()
    assert item.procurement_plan_item is None  # 无采购计划
    assert item.material.name == "螺纹钢"
    assert item.discipline == "civil"
    assert item.contracted_qty == 50


@pytest.mark.e2e
def test_contract_warehouse_keeper_readonly(page: Page, live_server, test_data):
    """测试仓库管理员只能查看不能新建合同。"""
    # 登录仓库管理员
    page.goto(f"{live_server.url}/accounts/login/")
    page.fill('input[name="username"]', "test_keeper")
    page.fill('input[name="password"]', "test123")
    page.click('button[type="submit"]')
    page.wait_for_load_state("networkidle")

    # 进入合同列表页
    page.goto(f"{live_server.url}/procurement/contract/")
    page.wait_for_load_state("networkidle")

    # 验证没有"新建合同"按钮
    expect(page.locator('a:has-text("新建合同")')).not_to_be_visible()

    # 直接访问新建合同页，应返回 403
    response = page.goto(f"{live_server.url}/procurement/contract/new/")
    assert response.status == 403

    # 但可以查看已有合同
    from apps.procurement.models import ProcurementContract

    contract = ProcurementContract.objects.first()
    if contract:
        page.goto(f"{live_server.url}/procurement/contract/{contract.id}/")
        page.wait_for_load_state("networkidle")
        expect(page.locator("h1")).to_contain_text("合同详情")
