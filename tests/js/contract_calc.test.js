const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");
const Decimal = require("decimal.js");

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

function loadCalc() {
  const wrapped =
    "globalThis.Decimal = require('decimal.js');\n" + contractCalcCode;
  const m = { exports: {} };
  const fn = new Function("module", "exports", "require", wrapped);
  fn(m, m.exports, require);
  return m.exports;
}

const calc = loadCalc();

describe("合同计算 - T5b 11.1 算例", () => {
  it("12.345 x 4659.51 税率 13% -> 含税金额 57521.65 / 不含税金额 50904.12 / 税额 6617.53 / 不含税单价 4123.460177", () => {
    const r = calc.calcItemAmounts("12.345", "4659.51", "13");
    assert.equal(r.inclTax, "57521.65");
    assert.equal(r.exclTax, "50904.12");
    assert.equal(r.taxAmt, "6617.53");
    assert.equal(r.unitPriceExcl, "4123.460177");
  });
});

describe("合同计算 - 各税率", () => {
  it("税率 10%", () => {
    const r = calc.calcItemAmounts("100", "110", "10");
    assert.equal(r.inclTax, "11000.00");
    assert.equal(r.exclTax, "10000.00");
    assert.equal(r.taxAmt, "1000.00");
  });

  it("税率 9%", () => {
    const r = calc.calcItemAmounts("100", "109", "9");
    assert.equal(r.inclTax, "10900.00");
    assert.equal(r.exclTax, "10000.00");
    assert.equal(r.taxAmt, "900.00");
  });

  it("税率 3%", () => {
    const r = calc.calcItemAmounts("100", "103", "3");
    assert.equal(r.inclTax, "10300.00");
    assert.equal(r.exclTax, "10000.00");
    assert.equal(r.taxAmt, "300.00");
  });
});

describe("合同计算 - 空值和零值", () => {
  it("数量为 0", () => {
    const r = calc.calcItemAmounts("0", "100", "13");
    assert.equal(r.inclTax, "0.00");
    assert.equal(r.exclTax, "0.00");
    assert.equal(r.taxAmt, "0.00");
  });

  it("单价为 0", () => {
    const r = calc.calcItemAmounts("100", "0", "13");
    assert.equal(r.inclTax, "0.00");
  });

  it("单价为空字符串", () => {
    const r = calc.calcItemAmounts("100", "", "13");
    assert.equal(r.inclTax, "0.00");
  });
});

describe("合同计算 - 舍入规则", () => {
  it("ROUND_HALF_UP: 含税金额中间值 .5 向上舍入", () => {
    const r = calc.calcItemAmounts("1", "2.345", "13");
    assert.equal(r.inclTax, "2.35");
  });

  it("ROUND_HALF_UP: 含税金额中间值 .4 向下舍入", () => {
    const r = calc.calcItemAmounts("1", "2.344", "13");
    assert.equal(r.inclTax, "2.34");
  });

  it("不含税单价保留 6 位小数", () => {
    const r = calc.calcItemAmounts("1", "113.123456789", "13");
    assert.equal(r.unitPriceExcl.split(".")[1].length, 6);
  });

  it("金额保留 2 位小数", () => {
    const r = calc.calcItemAmounts("100", "113.005", "13");
    const parts = r.exclTax.split(".");
    assert.equal(parts[1].length, 2);
  });
});

describe("合同合计", () => {
  it("单行明细合计", () => {
    const items = [{ qty: "100", price: "113", taxRate: "13" }];
    const t = calc.calcContractTotals(items);
    assert.equal(t.totalIncl, "11300.00");
    assert.equal(t.totalExcl, "10000.00");
    assert.equal(t.totalTax, "1300.00");
  });

  it("多行明细合计", () => {
    const items = [
      { qty: "100", price: "113", taxRate: "13" },
      { qty: "200", price: "110", taxRate: "10" },
    ];
    const t = calc.calcContractTotals(items);
    assert.equal(t.totalIncl, "33300.00");
    assert.equal(t.totalExcl, "30000.00");
    assert.equal(t.totalTax, "3300.00");
  });

  it("无明细合计为 0", () => {
    const t = calc.calcContractTotals([]);
    assert.equal(t.totalIncl, "0.00");
    assert.equal(t.totalExcl, "0.00");
    assert.equal(t.totalTax, "0.00");
  });
});

describe("超量 20% 检测", () => {
  it("超量 25% 返回 true", () => {
    const r = calc.checkExcess20Percent("100", "125");
    assert.equal(r.hasExcess, true);
  });

  it("刚好 20% 不算超量", () => {
    const r = calc.checkExcess20Percent("100", "120");
    assert.equal(r.hasExcess, false);
  });

  it("超量 21% 返回 true", () => {
    const r = calc.checkExcess20Percent("100", "121");
    assert.equal(r.hasExcess, true);
  });

  it("待采购数量为 0", () => {
    const r = calc.checkExcess20Percent("0", "100");
    assert.equal(r.hasExcess, false);
  });

  it("超量百分比计算", () => {
    const r = calc.checkExcess20Percent("100", "125");
    assert.equal(r.excessPercent, "25.0");
  });
});
