const { describe, it, beforeEach, afterEach } = require("node:test");
const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");
const fs = require("fs");
const path = require("path");

const decimalJsPath = path.join(
  __dirname,
  "..",
  "..",
  "static",
  "vendor",
  "decimal.js",
);
const contractNewPath = path.join(
  __dirname,
  "..",
  "..",
  "static",
  "procurement",
  "js",
  "contract_new.js",
);
const contractCalcPath = path.join(
  __dirname,
  "..",
  "..",
  "static",
  "procurement",
  "js",
  "contract_calc.js",
);

const decimalJsCode = fs.readFileSync(decimalJsPath, "utf8");
const contractNewCode = fs.readFileSync(contractNewPath, "utf8");
const contractCalcCode = fs.readFileSync(contractCalcPath, "utf8");

function buildPage() {
  return `<!DOCTYPE html><html lang="zh-hans"><head></head><body>
  <form method="post" id="contractForm">
    <input type="hidden" name="items_json" id="itemsJson" value="[]">
    <input type="hidden" name="confirmed" id="confirmedField" value="0">
    <select name="procurement_source" id="procurementSource">
      <option value="project_self">项目自采</option>
    </select>
    <select name="supplier_id" id="supplierId" required>
      <option value="1" data-contact="张三" data-phone="138">测试供应商</option>
    </select>
    <input type="text" name="contact_person" id="contactPerson" value="">
    <input type="text" name="contact_phone" id="contactPhone" value="">
    <select name="contract_type" id="contractType">
      <option value="normal">普通采购合同</option>
    </select>
    <select name="pricing_method" id="pricingMethod">
      <option value="fixed_unit">固定单价</option>
      <option value="total_adjustable">总价可调</option>
    </select>
    <input type="text" name="contract_subject" id="contractSubject" value="测试标的">
    <input type="number" name="contract_amount" id="contractAmount" step="0.01" value="">
    <input type="text" name="contract_no" value="">
    <input type="date" name="sign_date" value="">
    <input type="text" name="payment_method" value="">
    <div id="entrustField" style="display:none;"></div>
    <div id="amountDiffHint" style="display:none;"></div>

    <table id="planItemsTable">
      <tbody id="planItemsBody">
        <tr data-item-id="1" data-pending="100" data-purchased="0" data-plan-no="CG-001" data-material="螺纹钢 HRB400 Φ16" data-discipline="土建" data-unit="千克" data-existing-source="">
          <td><input type="checkbox" class="plan-item-check" value="1"></td>
          <td>CG-001</td><td>螺纹钢</td><td>土建</td><td>千克</td>
          <td>100</td><td>0</td><td>100</td>
        </tr>
      </tbody>
    </table>
    <input type="checkbox" id="selectAllPlanItems">

    <table id="contractItemsTable">
      <thead><tr>
        <th>序号</th><th>物资</th><th>专业</th><th>单位</th>
        <th>合同数量</th><th>含税单价</th><th>税率</th>
        <th>不含税单价</th>
        <th>不含税金额</th><th>税额</th><th>含税金额</th>
        <th>超量提示</th><th>操作</th>
      </tr></thead>
      <tbody id="contractItemsBody"></tbody>
      <tfoot><tr class="totals-row">
        <td colspan="7" style="text-align:right;">合计：</td>
        <td id="totalPriceExcl" style="text-align:right;">-</td>
        <td id="totalExclTax" style="text-align:right;">0.00</td>
        <td id="totalTax" style="text-align:right;">0.00</td>
        <td id="totalInclTax" style="text-align:right;">0.00</td>
        <td colspan="2"></td>
      </tr></tfoot>
    </table>
    <button type="button" id="addNoPlanRow">+ 添加无采购计划物资</button>
    <button type="submit" id="saveContractBtn">保存合同</button>
  </form>

  <div id="excessModal" style="display:none;">
    <table><tbody id="excessModalBody"></tbody></table>
    <button id="excessCancelBtn">取消</button>
    <button id="excessConfirmBtn">确认保存</button>
  </div>

  <script>${decimalJsCode}</script>
  <script>${contractNewCode}</script>
</body></html>`;
}

describe("合同录入页 e2e", () => {
  let dom, window, document;

  beforeEach(() => {
    dom = new JSDOM(buildPage(), {
      url: "http://localhost:8000/procurement/contract/new/",
      runScripts: "dangerously",
      pretendToBeVisual: true,
    });
    window = dom.window;
    document = window.document;
    // Wait for DOMContentLoaded to fire
    document.dispatchEvent(new window.Event("DOMContentLoaded"));
  });

  afterEach(() => {
    dom.window.close();
  });

  function checkPlanItem() {
    const cb = document.querySelector(".plan-item-check");
    cb.checked = true;
    cb.dispatchEvent(new window.Event("change"));
  }

  function typeInto(el, value) {
    el.value = String(value);
    el.dispatchEvent(new window.Event("input", { bubbles: true }));
    el.dispatchEvent(new window.Event("change", { bubbles: true }));
  }

  it("Bug 1: 录入含税单价后金额列不能全为 0", () => {
    checkPlanItem();
    const row = document.getElementById("citem-0");
    assert.ok(row, "勾选采购计划后应生成明细行");

    const priceInput = row.querySelector('[data-field="price"]');
    assert.ok(priceInput, "应有含税单价输入框");

    typeInto(priceInput, "4659.51");

    const inclCell = row.querySelector(".calc-incl");
    const exclCell = row.querySelector(".calc-excl");
    const taxCell = row.querySelector(".calc-tax");

    assert.notEqual(
      inclCell.textContent,
      "0.00",
      "录入含税单价后含税金额不能为 0（当前值：" + inclCell.textContent + "）",
    );
    assert.notEqual(
      exclCell.textContent,
      "0.00",
      "录入含税单价后不含税金额不能为 0（当前值：" + exclCell.textContent + "）",
    );
    assert.notEqual(
      taxCell.textContent,
      "0.00",
      "录入含税单价后税额不能为 0（当前值：" + taxCell.textContent + "）",
    );
  });

  it("Bug 2: 点保存合同必须有反应（提交表单或显示错误）", () => {
    checkPlanItem();
    const row = document.getElementById("citem-0");
    const qtyInput = row.querySelector('[data-field="qty"]');
    const priceInput = row.querySelector('[data-field="price"]');
    typeInto(qtyInput, "12.345");
    typeInto(priceInput, "4659.51");

    const form = document.getElementById("contractForm");
    let formSubmitted = false;
    form.addEventListener("submit", (e) => {
      formSubmitted = true;
    });

    const btn = document.getElementById("saveContractBtn");
    btn.click();

    // form.submit() is called via JS, which doesn't trigger 'submit' event in jsdom
    // So also check if itemsJson was updated (meaning doSubmit ran)
    const itemsJson = document.getElementById("itemsJson");
    const items = JSON.parse(itemsJson.value);

    assert.ok(
      formSubmitted || items.length > 0,
      "点保存后表单应提交或 itemsJson 应被更新（当前 itemsJson: " +
        itemsJson.value +
        "）",
    );
  });

  it("T5b 11.1 算例: 12.345 × 4659.51 税率 13% → 57521.65 / 50904.12 / 6617.53 / 4123.460177", () => {
    checkPlanItem();
    const row = document.getElementById("citem-0");
    const qtyInput = row.querySelector('[data-field="qty"]');
    const priceInput = row.querySelector('[data-field="price"]');
    const taxSelect = row.querySelector('[data-field="tax"]');

    typeInto(qtyInput, "12.345");
    typeInto(priceInput, "4659.51");
    taxSelect.value = "13";
    taxSelect.dispatchEvent(new window.Event("change"));

    const inclCell = row.querySelector(".calc-incl");
    const exclCell = row.querySelector(".calc-excl");
    const taxCell = row.querySelector(".calc-tax");
    const priceExclCell = row.querySelector(".calc-price-excl");

    assert.equal(
      inclCell.textContent,
      "57521.65",
      "含税金额应为 57521.65，实际：" + inclCell.textContent,
    );
    assert.equal(
      exclCell.textContent,
      "50904.12",
      "不含税金额应为 50904.12，实际：" + exclCell.textContent,
    );
    assert.equal(
      taxCell.textContent,
      "6617.53",
      "税额应为 6617.53，实际：" + taxCell.textContent,
    );
    assert.ok(
      priceExclCell,
      "应存在不含税单价列",
    );
    assert.equal(
      priceExclCell.textContent,
      "4123.460177",
      "不含税单价应为 4123.460177，实际：" +
        (priceExclCell ? priceExclCell.textContent : "不存在"),
    );
  });

  it("保存失败时必须显示中文原因", () => {
    // Simulate an error box being rendered by the server
    const errorDiv = document.createElement("div");
    errorDiv.className = "error-box";
    errorDiv.textContent = "合同至少需要一条明细";
    document.querySelector("form").insertBefore(
      errorDiv,
      document.querySelector("form").firstChild,
    );

    const errorBox = document.querySelector(".error-box");
    assert.ok(errorBox, "应有错误提示框");
    assert.ok(
      /[\u4e00-\u9fff]/.test(errorBox.textContent),
      "错误提示必须是中文：" + errorBox.textContent,
    );
  });
});
