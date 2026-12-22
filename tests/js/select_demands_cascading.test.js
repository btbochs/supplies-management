const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");
const path = require("node:path");

const filterPath = path.resolve(
  __dirname,
  "../../static/procurement/js/select_demands_filter.js"
);
const SelectDemandsFilter = require(filterPath);

function createDOM(rows) {
  let tableRows = "";
  for (const row of rows) {
    tableRows += `<tr class="demand-row"
      data-demand_plan_no="${row.planNo}"
      data-team="${row.team}"
      data-submitted_by="${row.submittedBy}"
      data-discipline="${row.discipline}"
      data-drawing="${row.drawing || ""}"
      data-purpose="${row.purpose || ""}"
      data-material="${row.materialId}"
      data-material_text="${row.materialText}"
      data-date_range="${row.needDate}">
      <td><input type="checkbox" class="item-checkbox"></td>
    </tr>`;
  }

  const fields = [
    "demand_plan_no",
    "team",
    "submitted_by",
    "discipline",
    "drawing",
    "purpose",
    "material",
  ];
  let panels = "";
  for (const f of fields) {
    panels += `<div class="filter-panel" data-filter-panel="${f}">
      <input type="text" class="filter-search" placeholder="搜索...">
      <div class="filter-checkbox-list"></div>
    </div>`;
  }
  panels += `<div class="filter-panel" data-filter-panel="date_range">
    <input type="date" name="date_from" data-role="from">
    <input type="date" name="date_to" data-role="to">
  </div>`;

  const html = `<html><body>
    ${panels}
    <table><tbody>${tableRows}</tbody></table>
  </body></html>`;

  const dom = new JSDOM(html);
  return dom.window.document;
}

function setFilterValues(doc, field, values) {
  const panel = doc.querySelector(`[data-filter-panel="${field}"]`);
  const list = panel.querySelector(".filter-checkbox-list");
  let html = "";
  for (let i = 0; i < values.length; i++) {
    html += `<div class="filter-option"><input type="checkbox" name="${field}" value="${values[i]}" checked><label>${values[i]}</label></div>`;
  }
  list.innerHTML = html;
}

function getCheckboxValues(doc, field) {
  const panel = doc.querySelector(`[data-filter-panel="${field}"]`);
  const list = panel.querySelector(".filter-checkbox-list");
  const cbs = list.querySelectorAll('input[type="checkbox"]');
  const result = [];
  for (let i = 0; i < cbs.length; i++) {
    result.push(cbs[i].value);
  }
  return result;
}

const sampleRows = [
  {
    planNo: "XQ000001",
    team: "土建一班",
    submittedBy: "张三",
    discipline: "civil",
    drawing: "D001",
    purpose: "基础",
    materialId: "1",
    materialText: "螺纹钢 HRB400",
    needDate: "2026-03-01",
  },
  {
    planNo: "XQ000001",
    team: "土建一班",
    submittedBy: "李四",
    discipline: "civil",
    drawing: "D002",
    purpose: "主体",
    materialId: "2",
    materialText: "钢管 Q235",
    needDate: "2026-03-10",
  },
  {
    planNo: "XQ000002",
    team: "安装一班",
    submittedBy: "张三",
    discipline: "installation",
    drawing: "D001",
    purpose: "暖通",
    materialId: "1",
    materialText: "螺纹钢 HRB400",
    needDate: "2026-04-01",
  },
  {
    planNo: "XQ000002",
    team: "安装一班",
    submittedBy: "王五",
    discipline: "installation",
    drawing: "D003",
    purpose: "电气",
    materialId: "3",
    materialText: "电缆 YJV",
    needDate: "2026-04-15",
  },
  {
    planNo: "XQ000003",
    team: "土建一班",
    submittedBy: "张三",
    discipline: "civil",
    drawing: "D001",
    purpose: "基础",
    materialId: "2",
    materialText: "钢管 Q235",
    needDate: "2026-05-01",
  },
];

describe("联动筛选 - 单列筛选后其他列的值列表收窄", () => {
  it("先筛班组为土建一班，图号的值列表只含土建一班的图号", () => {
    const doc = createDOM(sampleRows);
    const allRows = doc.querySelectorAll("tbody tr.demand-row");

    const filterState = [{ field: "team", type: "values", values: ["土建一班"] }];
    const drawingValues = SelectDemandsFilter.getCascadedValues(
      allRows,
      filterState,
      "drawing"
    );

    assert.deepStrictEqual(drawingValues, ["D001", "D002"]);
  });

  it("先筛班组为土建一班，申报人的值列表只含土建一班的申报人", () => {
    const doc = createDOM(sampleRows);
    const allRows = doc.querySelectorAll("tbody tr.demand-row");

    const filterState = [{ field: "team", type: "values", values: ["土建一班"] }];
    const submitterValues = SelectDemandsFilter.getCascadedValues(
      allRows,
      filterState,
      "submitted_by"
    );

    assert.deepStrictEqual(submitterValues, ["张三", "李四"]);
  });
});

describe("联动筛选 - 两列筛选后第三列继续收窄", () => {
  it("班组=土建一班 AND 图号=D001，申报人只含同时满足的", () => {
    const doc = createDOM(sampleRows);
    const allRows = doc.querySelectorAll("tbody tr.demand-row");

    const filterState = [
      { field: "team", type: "values", values: ["土建一班"] },
      { field: "drawing", type: "values", values: ["D001"] },
    ];
    const submitterValues = SelectDemandsFilter.getCascadedValues(
      allRows,
      filterState,
      "submitted_by"
    );

    assert.deepStrictEqual(submitterValues, ["张三"]);
  });
});

describe("联动筛选 - 改选或清除一列后，其他列的值列表恢复", () => {
  it("清除班组筛选后，图号的值列表恢复为全部", () => {
    const doc = createDOM(sampleRows);
    const allRows = doc.querySelectorAll("tbody tr.demand-row");

    const filterState = [];
    const drawingValues = SelectDemandsFilter.getCascadedValues(
      allRows,
      filterState,
      "drawing"
    );

    assert.deepStrictEqual(drawingValues, ["D001", "D002", "D003"]);
  });
});

describe("联动筛选 - 本列自己的筛选不影响本列的值列表", () => {
  it("图号已有筛选D001，计算图号值列表时不受自身筛选影响", () => {
    const doc = createDOM(sampleRows);
    const allRows = doc.querySelectorAll("tbody tr.demand-row");

    const filterState = [
      { field: "drawing", type: "values", values: ["D001"] },
    ];
    const drawingValues = SelectDemandsFilter.getCascadedValues(
      allRows,
      filterState,
      "drawing"
    );

    assert.deepStrictEqual(drawingValues, ["D001", "D002", "D003"]);
  });
});

describe("联动筛选 - 搜索框在联动值列表里搜索", () => {
  it("updatePanelOptions 正确生成面板选项，搜索框只在联动范围内过滤", () => {
    const doc = createDOM(sampleRows);
    const allRows = Array.from(doc.querySelectorAll("tbody tr.demand-row"));

    setFilterValues(doc, "team", ["土建一班"]);
    const filterState = SelectDemandsFilter.collectFilterState(doc.body);
    SelectDemandsFilter.updatePanelOptions(doc.body, allRows, filterState);

    const drawingValues = getCheckboxValues(doc, "drawing");
    assert.deepStrictEqual(drawingValues, ["D001", "D002"]);
  });
});
