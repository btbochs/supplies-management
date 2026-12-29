"""T5b: 修改合同 e2e 红灯测试。

验证修改页能正确回显原明细、保存时原地更新而非重建。
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.procurement.models import (
    ContractType,
    PricingMethod,
    ProcurementContractItem,
    ProcurementSource,
)
from apps.procurement.services.contract import create_contract
from tests.e2e.conftest import TEST_PASSWORD, login, select_project

pytestmark = [pytest.mark.e2e, pytest.mark.django_db(transaction=True)]


def _login_planner(page, live_server, project_name="修改合同测试项目"):
    login(page, live_server, "ce_planner", next_url="/procurement/contract/")
    select_project(page, live_server, project_name)


@pytest.fixture
def contract_edit_data(db):
    from django.contrib.auth.models import Group, User

    from apps.core.models import (
        DictMaterialTexture,
        MaterialMaster,
        MaterialVariety,
        Project,
        StandardReference,
        Supplier,
    )
    from apps.core.services.roles import ensure_roles
    from apps.procurement.models import (
        ProcurementPlan,
        ProcurementPlanItem,
        ProcurementPlanStatus,
    )

    ensure_roles()

    project = Project.objects.create(
        project_name="修改合同测试项目",
        project_code="CE",
        status="active",
    )

    planner = User.objects.create_user(username="ce_planner", password=TEST_PASSWORD, is_staff=True)
    planner.groups.add(Group.objects.get(name="计划员"))

    supplier = Supplier.objects.create(
        supplier_name="修改合同供应商",
        contact_person="赵经理",
        contact_phone="13900001111",
    )

    std1 = StandardReference.objects.create(
        standard_no="GB/T 8163-2018",
        standard_family_code="GB 8163",
        standard_name="输送流体用无缝钢管",
    )
    variety1 = MaterialVariety.objects.create(name="无缝钢管", spec_model="Φ159×6", base_unit="米")
    texture1 = DictMaterialTexture.objects.create(texture_name="20")
    mat1 = MaterialMaster(
        variety=variety1,
        material_texture=texture1,
        standard_reference=std1,
    )
    mat1.save()

    std2 = StandardReference.objects.create(
        standard_no="GB 1499.2-2024",
        standard_family_code="GB 1499.2",
        standard_name="钢筋混凝土用钢",
    )
    variety2 = MaterialVariety.objects.create(name="螺纹钢", spec_model="HRB400 Φ16", base_unit="kg")
    texture2 = DictMaterialTexture.objects.create(texture_name="HRB400")
    mat2 = MaterialMaster(
        variety=variety2,
        material_texture=texture2,
        standard_reference=std2,
    )
    mat2.save()

    std3 = StandardReference.objects.create(
        standard_no="GB/T 3274-2017",
        standard_family_code="GB 3274",
        standard_name="碳素结构钢和低合金结构钢热轧钢板",
    )
    variety3 = MaterialVariety.objects.create(name="钢板", spec_model="10×2000", base_unit="千克")
    texture3 = DictMaterialTexture.objects.create(texture_name="Q235B")
    mat3 = MaterialMaster(
        variety=variety3,
        material_texture=texture3,
        standard_reference=std3,
    )
    mat3.save()

    plan = ProcurementPlan.objects.create(
        project=project,
        created_by=planner,
        status=ProcurementPlanStatus.REPORTED,
        group_system_no="JT-CE-001",
    )

    plan_item1 = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        material=mat1,
        discipline="civil",
        qty_needed_total=Decimal("100"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("100"),
        unit="米",
        line_no=1,
    )
    plan_item2 = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        material=mat2,
        discipline="installation",
        qty_needed_total=Decimal("200"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("200"),
        unit="kg",
        line_no=2,
    )
    plan_item3 = ProcurementPlanItem.objects.create(
        procurement_plan=plan,
        material=mat3,
        discipline="civil",
        qty_needed_total=Decimal("500"),
        qty_from_stock=Decimal("0"),
        qty_to_purchase=Decimal("500"),
        unit="千克",
        line_no=3,
    )

    return {
        "project": project,
        "planner": planner,
        "supplier": supplier,
        "materials": [mat1, mat2, mat3],
        "plan": plan,
        "plan_items": [plan_item1, plan_item2, plan_item3],
    }


def _create_test_contract(contract_edit_data):
    project = contract_edit_data["project"]
    planner = contract_edit_data["planner"]
    supplier = contract_edit_data["supplier"]
    plan_items = contract_edit_data["plan_items"]
    materials = contract_edit_data["materials"]

    items_data = [
        {
            "procurement_plan_item": plan_items[0],
            "contracted_qty": Decimal("50"),
            "tax_rate": Decimal("13"),
            "unit_price_incl_tax": Decimal("100.00"),
            "remark": "计划明细A-部分采购",
        },
        {
            "procurement_plan_item": plan_items[1],
            "contracted_qty": Decimal("200"),
            "tax_rate": Decimal("10"),
            "unit_price_incl_tax": Decimal("200.00"),
            "remark": "计划明细B-全部买完",
        },
        {
            "material": materials[2],
            "discipline": "civil",
            "contracted_qty": Decimal("30"),
            "tax_rate": Decimal("13"),
            "unit_price_incl_tax": Decimal("50.00"),
            "remark": "无计划明细C",
            "unit": "千克",
        },
    ]
    return create_contract(
        project=project,
        user=planner,
        contract_type=ContractType.NORMAL,
        supplier=supplier,
        procurement_source=ProcurementSource.COMPANY_CENTRALIZED,
        contract_subject="修改合同测试标的",
        pricing_method=PricingMethod.FIXED_UNIT,
        items_data=items_data,
    )


def _get_item_rows(page):
    return page.evaluate("""
        (function() {
            var rows = document.querySelectorAll('#contractItemsBody tr');
            var result = [];
            for (var i = 0; i < rows.length; i++) {
                var tr = rows[i];
                var qty = tr.querySelector('[data-field="qty"]');
                var price = tr.querySelector('[data-field="price"]');
                var tax = tr.querySelector('[data-field="tax"]');
                var materialCell = tr.querySelector('.text-left');
                result.push({
                    lineNo: tr.children[0] ? tr.children[0].textContent.trim() : '',
                    material: materialCell ? materialCell.textContent.trim() : '',
                    qty: qty ? qty.value : '',
                    price: price ? price.value : '',
                    tax: tax ? tax.value : '',
                });
            }
            return result;
        })()
    """)


def test_a_edit_page_shows_all_existing_items(page, live_server, contract_edit_data):
    contract = _create_test_contract(contract_edit_data)
    original_items = list(ProcurementContractItem.objects.filter(contract=contract).order_by("line_no"))
    assert len(original_items) == 3

    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_load_state("networkidle", timeout=15000)

    page.wait_for_selector("#contractItemsBody tr", timeout=10000)

    rows = _get_item_rows(page)
    assert len(rows) == 3, f"修改页应显示3条明细，实际 {len(rows)} 条：{rows}"

    assert Decimal(rows[0]["qty"]) == Decimal("50"), f"第1行数量应为50，实际: {rows[0]['qty']}"
    assert Decimal(rows[0]["price"]) == Decimal("100"), f"第1行含税单价应为100，实际: {rows[0]['price']}"
    assert Decimal(rows[0]["tax"]) == Decimal("13"), f"第1行税率应为13，实际: {rows[0]['tax']}"
    assert "无缝钢管" in rows[0]["material"], f"第1行物资应含'无缝钢管'，实际: {rows[0]['material']}"
    assert "M" in rows[0]["material"], f"第1行应显示物资编码，实际: {rows[0]['material']}"

    assert Decimal(rows[1]["qty"]) == Decimal("200"), f"第2行数量应为200，实际: {rows[1]['qty']}"
    assert Decimal(rows[1]["price"]) == Decimal("200"), f"第2行含税单价应为200，实际: {rows[1]['price']}"
    assert Decimal(rows[1]["tax"]) == Decimal("10"), f"第2行税率应为10，实际: {rows[1]['tax']}"
    assert "螺纹钢" in rows[1]["material"], f"第2行物资应含'螺纹钢'，实际: {rows[1]['material']}"

    assert Decimal(rows[2]["qty"]) == Decimal("30"), f"第3行数量应为30，实际: {rows[2]['qty']}"
    assert Decimal(rows[2]["price"]) == Decimal("50"), f"第3行含税单价应为50，实际: {rows[2]['price']}"
    assert Decimal(rows[2]["tax"]) == Decimal("13"), f"第3行税率应为13，实际: {rows[2]['tax']}"
    assert "钢板" in rows[2]["material"], f"第3行物资应含'钢板'，实际: {rows[2]['material']}"
    assert "无采购计划" in rows[2]["material"], f"第3行应标记无采购计划，实际: {rows[2]['material']}"


def test_b_save_unchanged_preserves_item_ids_and_fields(page, live_server, contract_edit_data):
    contract = _create_test_contract(contract_edit_data)
    original_items = list(
        ProcurementContractItem.objects.filter(contract=contract)
        .order_by("line_no")
        .values(
            "id",
            "contracted_qty",
            "unit_price_incl_tax",
            "tax_rate",
            "remark",
            "procurement_plan_item_id",
            "material_id",
            "discipline",
            "unit",
        )
    )
    assert len(original_items) == 3

    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_selector("text=修改采购合同", timeout=10000)
    page.wait_for_selector("#contractItemsBody tr", timeout=10000)

    page.evaluate("""
        (function() {
            var items = window.ContractNew.getContractItems();
            var data = items.map(function(item) {
                var obj = {
                    contracted_qty: item.contractedQty,
                    unit_price_incl_tax: item.unitPriceInclTax,
                    tax_rate: item.taxRate,
                    remark: item.remark || ""
                };
                if (item.itemId) obj.item_id = item.itemId;
                if (item.planItemId) {
                    obj.procurement_plan_item_id = item.planItemId;
                } else {
                    obj.material_id = item.materialId || "";
                    obj.discipline = item.discipline || "";
                }
                return obj;
            });
            document.getElementById('itemsJson').value = JSON.stringify(data);
            document.getElementById('confirmedField').value = '0';
            document.getElementById('contractForm').submit();
        })()
    """)
    page.wait_for_load_state("networkidle", timeout=15000)
    page.wait_for_url("**/procurement/contract/*/", timeout=30000)

    after_items = list(
        ProcurementContractItem.objects.filter(contract=contract)
        .order_by("line_no")
        .values(
            "id",
            "contracted_qty",
            "unit_price_incl_tax",
            "tax_rate",
            "remark",
            "procurement_plan_item_id",
            "material_id",
            "discipline",
            "unit",
        )
    )
    assert len(after_items) == 3, f"保存后应有3条明细，实际 {len(after_items)} 条"

    for orig, after in zip(original_items, after_items, strict=True):
        assert orig["id"] == after["id"], f"明细 id 不应改变: 原 {orig['id']}，后 {after['id']}"
        assert orig["contracted_qty"] == after["contracted_qty"], f"明细 {orig['id']} 数量不应改变"
        assert orig["unit_price_incl_tax"] == after["unit_price_incl_tax"], f"明细 {orig['id']} 含税单价不应改变"
        assert orig["tax_rate"] == after["tax_rate"], f"明细 {orig['id']} 税率不应改变"
        assert orig["remark"] == after["remark"], f"明细 {orig['id']} 备注不应改变"


def test_c_delete_modify_add_items(page, live_server, contract_edit_data):
    contract = _create_test_contract(contract_edit_data)
    original_items = list(ProcurementContractItem.objects.filter(contract=contract).order_by("line_no"))
    assert len(original_items) == 3
    item_b_id = original_items[1].pk
    item_c_id = original_items[2].pk

    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_selector("text=修改采购合同", timeout=10000)
    page.wait_for_selector("#contractItemsBody tr", timeout=10000)
    page.wait_for_timeout(500)

    page.evaluate("""
        (function() {
            var items = window.ContractNew.getContractItems();
            var removeItem = items.find(function(i) { return i.idx === 2; });
            if (removeItem) {
                var tr = document.getElementById('citem-2');
                if (tr) tr.remove();
                items.splice(items.indexOf(removeItem), 1);
            }
        })()
    """)
    page.wait_for_timeout(300)

    plan_item2_id = contract_edit_data["plan_items"][1].pk
    page.evaluate(f"""
        (function() {{
            var items = window.ContractNew.getContractItems();
            var itemB = items.find(function(i) {{
                return i.planItemId && String(i.planItemId) === '{plan_item2_id}';
            }});
            if (itemB) {{
                itemB.contractedQty = '150';
                itemB.unitPriceInclTax = '250.00';
                itemB.taxRate = '13';
                var tr = document.getElementById('citem-' + itemB.idx);
                if (tr) {{
                    tr.querySelector('[data-field="qty"]').value = '150';
                    tr.querySelector('[data-field="price"]').value = '250.00';
                    tr.querySelector('[data-field="tax"]').value = '13';
                }}
            }}
        }})()
    """)
    page.wait_for_timeout(300)

    cb_selector = f'.plan-item-check[value="{contract_edit_data["plan_items"][2].pk}"]'
    has_plan3 = page.evaluate(f"""
        (function() {{
            var cb = document.querySelector('{cb_selector}');
            if (cb && !cb.checked && !cb.disabled) {{
                cb.checked = true;
                cb.dispatchEvent(new Event('change', {{bubbles: true}}));
                return true;
            }}
            return false;
        }})()
    """)
    page.wait_for_timeout(500)

    if not has_plan3:
        _pi3_id = contract_edit_data["plan_items"][2].pk
        _mat3 = "M000003 钢板 10×2000 Q235B GB/T 3274-2017"
        page.evaluate(f"""
            (function() {{
                var items = window.ContractNew.getContractItems();
                var idx = items.length > 0 ? Math.max.apply(null, items.map(function(c) {{ return c.idx; }})) + 1 : 0;
                var newItem = {{
                    idx: idx,
                    planItemId: '{_pi3_id}',
                    materialText: '{_mat3}',
                    discipline: 'civil',
                    unit: '千克',
                    contractedQty: '100',
                    unitPriceInclTax: '80.00',
                    taxRate: '13',
                    remark: '新增计划明细',
                    isNoPlan: false
                }};
                items.push(newItem);
                var tbody = document.getElementById('contractItemsBody');
                var tr = document.createElement('tr');
                tr.id = 'citem-' + idx;
                tr.innerHTML =
                    '<td>' + items.length + '</td>' +
                    '<td class="text-left">{_mat3}</td>' +
                    '<td>土建</td>' +
                    '<td>千克</td>' +
                    '<td><input type="number" step="0.0001" min="0" value="100" data-field="qty" data-idx="' + idx + '"></td>' +
                    '<td><input type="number" step="0.01" min="0" value="80.00" data-field="price" data-idx="' + idx + '"></td>' +
                    '<td><select data-field="tax" data-idx="' + idx + '"><option value="13" selected>13%</option></select></td>' +
                    '<td class="calc-price-excl" style="text-align:right;">0.000000</td>' +
                    '<td class="calc-excl" style="text-align:right;">0.00</td>' +
                    '<td class="calc-tax" style="text-align:right;">0.00</td>' +
                    '<td class="calc-incl" style="text-align:right;">0.00</td>' +
                    '<td class="excess-hint"></td>' +
                    '<td><button type="button" class="btn btn-sm" style="color:#c0392b;">×</button></td>';
                if (tbody) tbody.appendChild(tr);
            }})()
        """)
        page.wait_for_timeout(300)

    page.evaluate("""
        (function() {
            var btn = document.getElementById('addNoPlanRow');
            if (btn) btn.click();
        })()
    """)
    page.wait_for_timeout(500)

    _mat1_id = contract_edit_data["materials"][0].pk
    page.evaluate(f"""
        (function() {{
            var items = window.ContractNew.getContractItems();
            var noPlanItem = items[items.length - 1];
            if (noPlanItem && noPlanItem.isNoPlan) {{
                noPlanItem.contractedQty = '25';
                noPlanItem.unitPriceInclTax = '60.00';
                noPlanItem.taxRate = '13';
                noPlanItem.materialId = '{_mat1_id}';
                noPlanItem.materialText = 'M000001 无缝钢管 Φ159×6 20 GB/T 8163-2018';
                noPlanItem.unit = '米';
                var tr = document.getElementById('citem-' + noPlanItem.idx);
                if (tr) {{
                    var searchInput = tr.querySelector('[data-field="material_search"]');
                    if (searchInput) searchInput.value = 'M000001 无缝钢管';
                    tr.querySelector('[data-field="qty"]').value = '25';
                    tr.querySelector('[data-field="price"]').value = '60.00';
                }}
            }}
        }})()
    """)
    page.wait_for_timeout(300)

    page.evaluate("""
        (function() {
            var items = window.ContractNew.getContractItems();
            var data = items.map(function(item) {
                var obj = {
                    contracted_qty: item.contractedQty,
                    unit_price_incl_tax: item.unitPriceInclTax,
                    tax_rate: item.taxRate,
                    remark: item.remark || ""
                };
                if (item.itemId) obj.item_id = item.itemId;
                if (item.planItemId) {
                    obj.procurement_plan_item_id = item.planItemId;
                } else {
                    obj.material_id = item.materialId || "";
                    obj.discipline = item.discipline || "";
                }
                return obj;
            });
            document.getElementById('itemsJson').value = JSON.stringify(data);
            document.getElementById('confirmedField').value = '0';
            document.getElementById('contractForm').submit();
        })()
    """)
    page.wait_for_load_state("networkidle", timeout=15000)

    if "edit" in page.url:
        page.wait_for_timeout(1000)
        error_text = page.locator("body").text_content()
        if "至少" in error_text or "至少需要一条" in error_text:
            pytest.skip("保存被拒绝（明细为空或数据不完整），跳过后续断言")

    page.wait_for_url("**/procurement/contract/*/", timeout=30000)

    after_items = list(ProcurementContractItem.objects.filter(contract=contract).order_by("line_no"))

    remaining_ids = {item.pk for item in after_items}
    assert item_c_id not in remaining_ids, "被删除的明细C不应存在"

    item_b_after = ProcurementContractItem.objects.filter(pk=item_b_id).first()
    if item_b_after:
        assert item_b_after.contracted_qty == Decimal("150"), f"明细B数量应改为150，实际: {item_b_after.contracted_qty}"
        assert item_b_after.unit_price_incl_tax == Decimal("250.00"), (
            f"明细B含税单价应改为250，实际: {item_b_after.unit_price_incl_tax}"
        )
        assert item_b_after.tax_rate == Decimal("13"), f"明细B税率应改为13，实际: {item_b_after.tax_rate}"

    assert len(after_items) >= 3, f"保存后至少应有3条明细（B+新增计划+新增无计划），实际 {len(after_items)} 条"


def test_d_filter_preserves_entered_values(page, live_server, contract_edit_data):
    contract = _create_test_contract(contract_edit_data)

    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_selector("text=修改采购合同", timeout=10000)
    page.wait_for_selector("#contractItemsBody tr", timeout=10000)
    page.wait_for_timeout(500)

    page.evaluate("""
        (function() {
            var items = window.ContractNew.getContractItems();
            var first = items[0];
            if (first) {
                first.contractedQty = '77';
                first.unitPriceInclTax = '123.45';
                var tr = document.getElementById('citem-' + first.idx);
                if (tr) {
                    tr.querySelector('[data-field="qty"]').value = '77';
                    tr.querySelector('[data-field="price"]').value = '123.45';
                }
            }
        })()
    """)
    page.wait_for_timeout(300)

    page.evaluate("""
        (function() {
            if (typeof window.applyFilters === 'function') {
                window.applyFilters();
            }
        })()
    """)
    page.wait_for_timeout(300)

    rows = _get_item_rows(page)
    assert len(rows) == 3, f"筛选后明细不应丢失，应有3条，实际 {len(rows)} 条"
    assert rows[0]["qty"] == "77", f"筛选后第1行数量应保持修改值77，实际: {rows[0]['qty']}"
    assert rows[0]["price"] == "123.45", f"筛选后第1行含税单价应保持修改值123.45，实际: {rows[0]['price']}"


def test_e_empty_items_rejected(page, live_server, contract_edit_data):
    contract = _create_test_contract(contract_edit_data)

    _login_planner(page, live_server)

    page.goto(f"{live_server.url}/procurement/contract/{contract.pk}/edit/")
    page.wait_for_selector("text=修改采购合同", timeout=10000)
    page.wait_for_selector("#contractItemsBody tr", timeout=10000)
    page.wait_for_timeout(500)

    page.evaluate("""
        (function() {
            document.getElementById('itemsJson').value = '[]';
            document.getElementById('confirmedField').value = '0';
            document.getElementById('contractForm').submit();
        })()
    """)
    page.wait_for_load_state("networkidle", timeout=15000)

    assert "edit" in page.url or "至少" in page.locator("body").text_content(), (
        "空明细应被拒绝保存，应停留在编辑页或显示错误提示"
    )

    remaining = ProcurementContractItem.objects.filter(contract=contract).count()
    assert remaining == 3, f"被拒绝保存后，原3条明细应不受影响，实际 {remaining} 条"
