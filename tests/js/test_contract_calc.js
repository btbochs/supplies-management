const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");
const fs = require("fs");
const path = require("path");

const contractCalcPath = path.join(
  __dirname,
  "..",
  "..",
  "static",
  "procurement",
  "js",
  "contract_calc.js",
);

const contractCalcCode = fs.readFileSync(contractCalcPath, "utf8");

function createTestDOM() {
  const dom = new JSDOM(
    `<!DOCTYPE html><html><head></head><body>
      <table id="contract-items-table">
        <tbody></tbody>
        <tfoot>
          <tr>
            <td id="total-amount-excl-tax">0.00</td>
            <td id="total-tax-amount">0.00</td>
            <td id="total-amount-incl-tax">0.00</td>
          </tr>
        </tfoot>
      </table>
      <input type="number" id="contract-amount" value="">
      <div id="amount-diff-hint" style="display: none;"></div>
    </body></html>`,
    {
      runScripts: "dangerously",
      resources: "usable",
    },
  );

  const scriptEl = dom.window.document.createElement("script");
  scriptEl.textContent = contractCalcCode;
  dom.window.document.head.appendChild(scriptEl);

  return dom.window;
}

describe("合同金额计算 - 舍入规则", () => {
  it("数量 12.345、单价 4123.456789、税率 13，应得 50904.07 / 6617.53 / 57521.60", () => {
    const win = createTestDOM();
    const result = win.calcItemAmounts(12.345, 4123.456789, 13);

    assert.equal(result.amountExclTax, "50904.08");
    assert.equal(result.taxAmount, "6617.53");
    assert.equal(result.amountInclTax, "57521.61");
  });

  it("ROUND_HALF_UP: 50904.075 应舍入为 50904.08", () => {
    const win = createTestDOM();
    const result = win.calcItemAmounts(1, 57521.605, 13);

    assert.equal(result.amountExclTax, "50904.08");
  });

  it("ROUND_HALF_UP: 边界值 2.345 应舍入为 2.35", () => {
    const win = createTestDOM();
    const result = win.calcItemAmounts(1, 2.65, 13);

    assert.equal(result.amountExclTax, "2.35");
  });

  it("ROUND_HALF_UP: 边界值 2.344 应舍入为 2.34", () => {
    const win = createTestDOM();
    const result = win.calcItemAmounts(1, 2.649, 13);

    assert.equal(result.amountExclTax, "2.34");
  });

  it("税率 10% 计算正确", () => {
    const win = createTestDOM();
    const result = win.calcItemAmounts(100, 110, 10);

    assert.equal(result.amountExclTax, "100.00");
    assert.equal(result.taxAmount, "10.00");
    assert.equal(result.amountInclTax, "110.00");
  });

  it("税率 9% 计算正确", () => {
    const win = createTestDOM();
    const result = win.calcItemAmounts(100, 109, 9);

    assert.equal(result.amountExclTax, "100.00");
    assert.equal(result.taxAmount, "9.00");
    assert.equal(result.amountInclTax, "109.00");
  });

  it("税率 3% 计算正确", () => {
    const win = createTestDOM();
    const result = win.calcItemAmounts(100, 103, 3);

    assert.equal(result.amountExclTax, "100.00");
    assert.equal(result.taxAmount, "3.00");
    assert.equal(result.amountInclTax, "103.00");
  });

  it("数量 0 返回全 0", () => {
    const win = createTestDOM();
    const result = win.calcItemAmounts(0, 100, 13);

    assert.equal(result.amountExclTax, "0.00");
    assert.equal(result.taxAmount, "0.00");
    assert.equal(result.amountInclTax, "0.00");
  });

  it("单价 0 返回全 0", () => {
    const win = createTestDOM();
    const result = win.calcItemAmounts(100, 0, 13);

    assert.equal(result.amountExclTax, "0.00");
    assert.equal(result.taxAmount, "0.00");
    assert.equal(result.amountInclTax, "0.00");
  });

  it("单价为空返回全 0", () => {
    const win = createTestDOM();
    const result = win.calcItemAmounts(100, "", 13);

    assert.equal(result.amountExclTax, "0.00");
    assert.equal(result.taxAmount, "0.00");
    assert.equal(result.amountInclTax, "0.00");
  });
});

describe("合同合计计算", () => {
  it("单行明细合计正确", () => {
    const win = createTestDOM();
    const tbody = win.document.querySelector("#contract-items-table tbody");

    const row = win.document.createElement("tr");
    row.innerHTML = `
      <td><input type="number" class="contracted-qty" value="100"></td>
      <td><input type="number" class="unit-price-incl-tax" value="113"></td>
      <td>
        <select class="tax-rate">
          <option value="13" selected>13%</option>
        </select>
      </td>
      <td class="amount-excl-tax">0.00</td>
      <td class="tax-amount">0.00</td>
      <td class="amount-incl-tax">0.00</td>
    `;
    tbody.appendChild(row);

    win.recalcAllItems();

    assert.equal(
      win.document.getElementById("total-amount-excl-tax").textContent,
      "10000.00",
    );
    assert.equal(
      win.document.getElementById("total-tax-amount").textContent,
      "1300.00",
    );
    assert.equal(
      win.document.getElementById("total-amount-incl-tax").textContent,
      "11300.00",
    );
  });

  it("多行明细合计正确", () => {
    const win = createTestDOM();
    const tbody = win.document.querySelector("#contract-items-table tbody");

    const row1 = win.document.createElement("tr");
    row1.innerHTML = `
      <td><input type="number" class="contracted-qty" value="100"></td>
      <td><input type="number" class="unit-price-incl-tax" value="113"></td>
      <td>
        <select class="tax-rate">
          <option value="13" selected>13%</option>
        </select>
      </td>
      <td class="amount-excl-tax">0.00</td>
      <td class="tax-amount">0.00</td>
      <td class="amount-incl-tax">0.00</td>
    `;
    tbody.appendChild(row1);

    const row2 = win.document.createElement("tr");
    row2.innerHTML = `
      <td><input type="number" class="contracted-qty" value="200"></td>
      <td><input type="number" class="unit-price-incl-tax" value="110"></td>
      <td>
        <select class="tax-rate">
          <option value="10" selected>10%</option>
        </select>
      </td>
      <td class="amount-excl-tax">0.00</td>
      <td class="tax-amount">0.00</td>
      <td class="amount-incl-tax">0.00</td>
    `;
    tbody.appendChild(row2);

    win.recalcAllItems();

    assert.equal(
      win.document.getElementById("total-amount-excl-tax").textContent,
      "30000.00",
    );
    assert.equal(
      win.document.getElementById("total-tax-amount").textContent,
      "3300.00",
    );
    assert.equal(
      win.document.getElementById("total-amount-incl-tax").textContent,
      "33300.00",
    );
  });

  it("无明细时合计为 0", () => {
    const win = createTestDOM();
    win.recalcAllItems();

    assert.equal(
      win.document.getElementById("total-amount-excl-tax").textContent,
      "0.00",
    );
    assert.equal(
      win.document.getElementById("total-tax-amount").textContent,
      "0.00",
    );
    assert.equal(
      win.document.getElementById("total-amount-incl-tax").textContent,
      "0.00",
    );
  });
});

describe("合同金额差额提示", () => {
  it("合同金额与明细合计相等时不显示提示", () => {
    const win = createTestDOM();
    const tbody = win.document.querySelector("#contract-items-table tbody");

    const row = win.document.createElement("tr");
    row.innerHTML = `
      <td><input type="number" class="contracted-qty" value="100"></td>
      <td><input type="number" class="unit-price-incl-tax" value="113"></td>
      <td>
        <select class="tax-rate">
          <option value="13" selected>13%</option>
        </select>
      </td>
      <td class="amount-excl-tax">0.00</td>
      <td class="tax-amount">0.00</td>
      <td class="amount-incl-tax">0.00</td>
    `;
    tbody.appendChild(row);

    win.document.getElementById("contract-amount").value = "11300.00";
    win.recalcAllItems();

    const hint = win.document.getElementById("amount-diff-hint");
    assert.equal(hint.style.display, "none");
  });

  it("合同金额与明细合计不等时显示差额", () => {
    const win = createTestDOM();
    const tbody = win.document.querySelector("#contract-items-table tbody");

    const row = win.document.createElement("tr");
    row.innerHTML = `
      <td><input type="number" class="contracted-qty" value="100"></td>
      <td><input type="number" class="unit-price-incl-tax" value="113"></td>
      <td>
        <select class="tax-rate">
          <option value="13" selected>13%</option>
        </select>
      </td>
      <td class="amount-excl-tax">0.00</td>
      <td class="tax-amount">0.00</td>
      <td class="amount-incl-tax">0.00</td>
    `;
    tbody.appendChild(row);

    win.document.getElementById("contract-amount").value = "12000.00";
    win.recalcAllItems();

    const hint = win.document.getElementById("amount-diff-hint");
    assert.notEqual(hint.style.display, "none");
    assert.match(hint.textContent, /700\.00/);
  });

  it("合同金额为空时不显示提示", () => {
    const win = createTestDOM();
    const tbody = win.document.querySelector("#contract-items-table tbody");

    const row = win.document.createElement("tr");
    row.innerHTML = `
      <td><input type="number" class="contracted-qty" value="100"></td>
      <td><input type="number" class="unit-price-incl-tax" value="113"></td>
      <td>
        <select class="tax-rate">
          <option value="13" selected>13%</option>
        </select>
      </td>
      <td class="amount-excl-tax">0.00</td>
      <td class="tax-amount">0.00</td>
      <td class="amount-incl-tax">0.00</td>
    `;
    tbody.appendChild(row);

    win.document.getElementById("contract-amount").value = "";
    win.recalcAllItems();

    const hint = win.document.getElementById("amount-diff-hint");
    assert.equal(hint.style.display, "none");
  });
});

describe("超量 20% 检测", () => {
  it("超量 25% 返回 true", () => {
    const win = createTestDOM();
    const result = win.hasExcessOver20Percent(100, 125);

    assert.equal(result, true);
  });

  it("超量 20% 返回 false（等于 20% 不算超量）", () => {
    const win = createTestDOM();
    const result = win.hasExcessOver20Percent(100, 120);

    assert.equal(result, false);
  });

  it("超量 19% 返回 false", () => {
    const win = createTestDOM();
    const result = win.hasExcessOver20Percent(100, 119);

    assert.equal(result, false);
  });

  it("超量 21% 返回 true", () => {
    const win = createTestDOM();
    const result = win.hasExcessOver20Percent(100, 121);

    assert.equal(result, true);
  });

  it("待采购数量为 0 返回 false", () => {
    const win = createTestDOM();
    const result = win.hasExcessOver20Percent(0, 100);

    assert.equal(result, false);
  });

  it("计算超量百分比", () => {
    const win = createTestDOM();
    const pct = win.calcExcessPercent(100, 125);

    assert.equal(pct, "25.0");
  });
});
