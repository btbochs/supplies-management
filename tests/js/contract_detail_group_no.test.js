const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");

function buildDetailPage(itemsWithCalc) {
  let rows = "";
  for (const entry of itemsWithCalc) {
    const planDisplay = entry.group_system_no
      ? entry.group_system_no
      : '<span style="color:#999;">' + entry.plan_no + "</span>";
    rows += `<tr>
      <td>${entry.line_no}</td>
      <td>${entry.material}</td>
      <td>${entry.discipline}</td>
      <td>${entry.unit}</td>
      <td style="text-align:right;">${entry.contracted_qty}</td>
      <td style="text-align:right;">${entry.unit_price_incl_tax}</td>
      <td style="text-align:right;">${entry.tax_rate}%</td>
      <td style="text-align:right;">${entry.amount_excl_tax}</td>
      <td style="text-align:right;">${entry.tax_amount}</td>
      <td style="text-align:right;">${entry.amount_incl_tax}</td>
      <td class="plan-display">${planDisplay}</td>
    </tr>`;
  }

  return `<!DOCTYPE html><html lang="zh-hans"><head></head><body>
  <table class="data-table" id="contractDetailTable">
    <thead>
      <tr>
        <th>序号</th>
        <th>物资</th>
        <th>专业</th>
        <th>单位</th>
        <th>合同数量</th>
        <th>含税单价</th>
        <th>税率</th>
        <th>不含税金额</th>
        <th>税额</th>
        <th>含税金额</th>
        <th>采购计划编号</th>
      </tr>
    </thead>
    <tbody>${rows}</tbody>
  </table>
  </body></html>`;
}

describe("合同详情页 - 采购计划集团编号显示", () => {
  it("有集团编号时显示集团编号", () => {
    const items = [
      {
        line_no: 1,
        material: "螺纹钢 HRB400",
        discipline: "土建",
        unit: "千克",
        contracted_qty: "100",
        unit_price_incl_tax: "4659.51",
        tax_rate: "13",
        amount_excl_tax: "41234.60",
        tax_amount: "5360.50",
        amount_incl_tax: "46595.10",
        plan_no: "CG000001",
        group_system_no: "JT-2026-001",
      },
    ];
    const dom = new JSDOM(buildDetailPage(items));
    const doc = dom.window.document;

    const planCells = doc.querySelectorAll("td.plan-display");
    assert.equal(planCells.length, 1, "应有一条明细");
    const cell = planCells[0];
    assert.ok(
      cell.textContent.indexOf("JT-2026-001") !== -1,
      "有集团编号时应显示 JT-2026-001，实际：" + cell.textContent
    );
    const graySpan = cell.querySelector("span[style*='color']");
    assert.ok(
      !graySpan || graySpan.textContent.indexOf("JT-2026-001") !== -1,
      "显示集团编号时不应用灰色样式"
    );
    dom.window.close();
  });

  it("没有集团编号时灰字显示系统计划编号", () => {
    const items = [
      {
        line_no: 1,
        material: "钢管 Q235",
        discipline: "土建",
        unit: "千克",
        contracted_qty: "50",
        unit_price_incl_tax: "3000.00",
        tax_rate: "13",
        amount_excl_tax: "132743.36",
        tax_amount: "17256.64",
        amount_incl_tax: "150000.00",
        plan_no: "CG000003",
        group_system_no: "",
      },
    ];
    const dom = new JSDOM(buildDetailPage(items));
    const doc = dom.window.document;

    const planCells = doc.querySelectorAll("td.plan-display");
    assert.equal(planCells.length, 1, "应有一条明细");
    const cell = planCells[0];
    const graySpan = cell.querySelector("span[style*='color:#999']");
    assert.ok(
      graySpan,
      "没有集团编号时应有灰色 span 包裹系统编号"
    );
    assert.ok(
      graySpan.textContent.indexOf("CG000003") !== -1,
      "灰字应显示系统计划编号 CG000003，实际：" + graySpan.textContent
    );
    dom.window.close();
  });

  it("混合情况：有集团编号的显示集团编号，没有的灰字显示系统编号", () => {
    const items = [
      {
        line_no: 1,
        material: "螺纹钢",
        discipline: "土建",
        unit: "千克",
        contracted_qty: "100",
        unit_price_incl_tax: "4659.51",
        tax_rate: "13",
        amount_excl_tax: "41234.60",
        tax_amount: "5360.50",
        amount_incl_tax: "46595.10",
        plan_no: "CG000001",
        group_system_no: "JT-2026-001",
      },
      {
        line_no: 2,
        material: "电缆",
        discipline: "安装",
        unit: "米",
        contracted_qty: "200",
        unit_price_incl_tax: "50.00",
        tax_rate: "13",
        amount_excl_tax: "8849.56",
        tax_amount: "1150.44",
        amount_incl_tax: "10000.00",
        plan_no: "CG000002",
        group_system_no: "",
      },
    ];
    const dom = new JSDOM(buildDetailPage(items));
    const doc = dom.window.document;

    const planCells = doc.querySelectorAll("td.plan-display");
    assert.equal(planCells.length, 2, "应有两条明细");

    assert.ok(
      planCells[0].textContent.indexOf("JT-2026-001") !== -1,
      "第一条应显示集团编号 JT-2026-001"
    );
    assert.ok(
      !planCells[0].querySelector("span[style*='color:#999']"),
      "第一条不应有灰色文字"
    );

    const graySpan = planCells[1].querySelector("span[style*='color:#999']");
    assert.ok(graySpan, "第二条应有灰色 span");
    assert.ok(
      graySpan.textContent.indexOf("CG000002") !== -1,
      "第二条灰字应显示 CG000002"
    );
    dom.window.close();
  });
});
