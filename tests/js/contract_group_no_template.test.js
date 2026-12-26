const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");

function readWithPartials(mainFile) {
  const content = fs.readFileSync(mainFile, "utf8");
  const includeRegex = /\{%\s*include\s+"([^"]+)"[^%]*%\}/g;
  const templatesDir = path.join(__dirname, "../../templates");
  const partials = [];
  let m;
  while ((m = includeRegex.exec(content)) !== null) {
    const partialPath = path.join(templatesDir, m[1]);
    if (fs.existsSync(partialPath)) {
      partials.push(fs.readFileSync(partialPath, "utf8"));
    }
  }
  return content + "\n" + partials.join("\n");
}

const templateCode = readWithPartials(
  path.join(__dirname, "../../templates/procurement/contract_new.html")
);

describe("合同录入第二步模板 - 集团编号列筛选（红灯检查）", () => {
  it("模板应引入 column_filter.js", () => {
    assert.ok(
      templateCode.indexOf("column_filter.js") !== -1,
      "contract_new.html 应引入 column_filter.js"
    );
  });

  it("模板应引入 select_demands_filter.js", () => {
    assert.ok(
      templateCode.indexOf("select_demands_filter.js") !== -1,
      "contract_new.html 应引入 select_demands_filter.js（复用选择需求页的筛选组件）"
    );
  });

  it("模板应包含集团编号列的筛选面板", () => {
    assert.ok(
      templateCode.indexOf('data-filter-panel="group_system_no"') !== -1,
      "模板应有 data-filter-panel=\"group_system_no\" 筛选面板"
    );
  });

  it("模板应包含集团编号列的筛选图标", () => {
    assert.ok(
      templateCode.indexOf('data-field="group_system_no"') !== -1,
      "模板应有 data-field=\"group_system_no\" 筛选图标"
    );
  });

  it("采购计划明细行应有 plan-row 类名", () => {
    assert.ok(
      templateCode.indexOf("plan-row") !== -1,
      "采购计划明细 <tr> 应有 class=\"plan-row\" 以便 SelectDemandsFilter 识别"
    );
  });

  it("采购计划明细行应有 data-group_system_no 属性", () => {
    assert.ok(
      templateCode.indexOf("data-group_system_no") !== -1,
      "采购计划明细行应有 data-group_system_no 属性"
    );
  });

  it("采购计划明细行应有 data-plan_no 属性", () => {
    assert.ok(
      templateCode.indexOf("data-plan_no") !== -1,
      "采购计划明细行应有 data-plan_no 属性（下划线格式，供 SelectDemandsFilter 使用）"
    );
  });

  it("第二步表格应有集团编号列头", () => {
    const step2Section = templateCode.indexOf("选择采购计划明细");
    assert.ok(step2Section !== -1, "应有第二步标题");
    const afterStep2 = templateCode.substring(step2Section);
    assert.ok(
      afterStep2.indexOf("集团编号") !== -1,
      "第二步表格应有集团编号列头"
    );
  });
});

const detailTemplatePath = path.join(
  __dirname,
  "../../templates/procurement/contract_detail.html"
);
const detailTemplateCode = fs.readFileSync(detailTemplatePath, "utf8");

describe("合同详情页模板 - 采购计划集团编号显示（红灯检查）", () => {
  it("明细表应显示采购计划的集团编号", () => {
    assert.ok(
      detailTemplateCode.indexOf("group_system_no") !== -1,
      "合同详情明细表应引用 group_system_no"
    );
  });

  it("明细表应同时包含采购计划编号和采购计划集团编号两列", () => {
    assert.ok(
      detailTemplateCode.indexOf("采购计划编号") !== -1,
      "合同详情明细表应有'采购计划编号'列头"
    );
    assert.ok(
      detailTemplateCode.indexOf("采购计划集团编号") !== -1,
      "合同详情明细表应有'采购计划集团编号'列头"
    );
  });

  it("集团编号为空时应显示—而非灰字 fallback", () => {
    assert.ok(
      detailTemplateCode.indexOf("—") !== -1,
      "集团编号为空时应显示'—'"
    );
    assert.ok(
      detailTemplateCode.indexOf("无采购计划") !== -1,
      "无采购计划时应显示'无采购计划'"
    );
  });
});
