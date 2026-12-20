const { describe, it } = require("node:test");
const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");
const path = require("node:path");

const filterPath = path.resolve(
  __dirname,
  "../../static/procurement/js/select_demands_filter.js"
);
const SelectDemandsFilter = require(filterPath);

function createDOM(rows, filters) {
  let tableRows = "";
  for (const row of rows) {
    const disabledAttr = row.noDiscipline ? "disabled" : "";
    tableRows += `<tr class="demand-row" style="display: ${row.display || ""}"
      data-demand_plan_no="${row.planNo}"
      data-team="${row.team}"
      data-submitted_by="${row.submittedBy}"
      data-discipline="${row.discipline}"
      data-drawing="${row.drawing || ""}"
      data-purpose="${row.purpose || ""}"
      data-material="${row.materialId}"
      data-material_text="${row.materialText}"
      data-date_range="${row.needDate}">
      <td><input type="checkbox" class="item-checkbox" ${disabledAttr} ${row.checked ? "checked" : ""}></td>
      <td>${row.planNo}</td>
      <td>${row.team}</td>
      <td>${row.submittedBy}</td>
    </tr>`;
  }

  let filterPanels = "";
  for (const f of filters || []) {
    if (f.type === "date_range") {
      filterPanels += `<div class="filter-panel" data-filter-panel="date_range">
        <input type="date" name="date_from" value="${f.from || ""}">
        <input type="date" name="date_to" value="${f.to || ""}">
      </div>`;
    } else if (f.type === "keyword") {
      filterPanels += `<div class="filter-panel" data-filter-panel="${f.field}">
        <input type="text" class="filter-keyword" value="${f.value || ""}">
        <div class="filter-checkbox-list"></div>
      </div>`;
    } else {
      let options = "";
      for (const opt of f.options || []) {
        options += `<div class="filter-option"><input type="checkbox" name="${f.field}" value="${opt.value}" ${opt.checked ? "checked" : ""}><label>${opt.label}</label></div>`;
      }
      filterPanels += `<div class="filter-panel" data-filter-panel="${f.field}">
        <div class="filter-checkbox-list">${options}</div>
      </div>`;
    }
  }

  const html = `<html><body>
    <div id="container">
      ${filterPanels}
      <div id="selection-counter"></div>
      <div id="hidden-checked-warning" style="display:none"></div>
      <table>
        <thead><tr>
          <th><span class="filter-icon" data-field="demand_plan_no"></span></th>
          <th><span class="filter-icon" data-field="team"></span></th>
          <th><span class="filter-icon" data-field="submitted_by"></span></th>
          <th><span class="filter-icon" data-field="discipline"></span></th>
          <th><span class="filter-icon" data-field="material"></span></th>
          <th><span class="filter-icon" data-field="date_range"></span></th>
        </tr></thead>
        <tbody>${tableRows}</tbody>
      </table>
    </div>
  </body></html>`;

  const dom = new JSDOM(html);
  return dom.window.document;
}

const sampleRows = [
  {
    planNo: "XQ000001",
    team: "土建班组",
    submittedBy: "张三",
    discipline: "civil",
    drawing: "DWG-001",
    purpose: "基础",
    materialId: "1",
    materialText: "螺纹钢 HRB400 16",
    needDate: "2026-12-01",
  },
  {
    planNo: "XQ000001",
    team: "土建班组",
    submittedBy: "张三",
    discipline: "civil",
    drawing: "DWG-001",
    purpose: "基础",
    materialId: "2",
    materialText: "钢管 20 159",
    needDate: "2026-12-15",
  },
  {
    planNo: "XQ000002",
    team: "安装班组",
    submittedBy: "李四",
    discipline: "installation",
    drawing: "DWG-002",
    purpose: "管道",
    materialId: "1",
    materialText: "螺纹钢 HRB400 16",
    needDate: "2026-11-20",
  },
];

describe("applyFilters - 单列筛选", () => {
  it("按需求计划编号筛选，只显示匹配行", () => {
    const doc = createDOM(sampleRows, [
      {
        field: "demand_plan_no",
        options: [
          { value: "XQ000001", label: "XQ000001", checked: true },
          { value: "XQ000002", label: "XQ000002", checked: false },
        ],
      },
    ]);
    const count = SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    assert.equal(count, 2);
    const rows = doc.querySelectorAll(".demand-row");
    assert.equal(rows[0].style.display, "");
    assert.equal(rows[1].style.display, "");
    assert.equal(rows[2].style.display, "none");
  });

  it("按班组筛选", () => {
    const doc = createDOM(sampleRows, [
      {
        field: "team",
        options: [
          { value: "安装班组", label: "安装班组", checked: true },
        ],
      },
    ]);
    const count = SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    assert.equal(count, 1);
    const rows = doc.querySelectorAll(".demand-row");
    assert.equal(rows[0].style.display, "none");
    assert.equal(rows[2].style.display, "");
  });

  it("按申报人筛选", () => {
    const doc = createDOM(sampleRows, [
      {
        field: "submitted_by",
        options: [{ value: "李四", label: "李四", checked: true }],
      },
    ]);
    const count = SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    assert.equal(count, 1);
    assert.equal(doc.querySelectorAll(".demand-row")[2].style.display, "");
  });

  it("按专业筛选", () => {
    const doc = createDOM(sampleRows, [
      {
        field: "discipline",
        options: [{ value: "civil", label: "土建", checked: true }],
      },
    ]);
    const count = SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    assert.equal(count, 2);
  });

  it("按物资关键词筛选", () => {
    const doc = createDOM(sampleRows, [
      { field: "material", type: "keyword", value: "钢管" },
    ]);
    const count = SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    assert.equal(count, 1);
    assert.equal(doc.querySelectorAll(".demand-row")[1].style.display, "");
  });

  it("按需用日期范围筛选", () => {
    const doc = createDOM(sampleRows, [
      {
        field: "date_range",
        type: "date_range",
        from: "2026-12-01",
        to: "2026-12-31",
      },
    ]);
    const count = SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    assert.equal(count, 2);
    const rows = doc.querySelectorAll(".demand-row");
    assert.equal(rows[0].style.display, "");
    assert.equal(rows[1].style.display, "");
    assert.equal(rows[2].style.display, "none");
  });
});

describe("多列组合筛选", () => {
  it("多列同时生效（AND）", () => {
    const doc = createDOM(sampleRows, [
      {
        field: "team",
        options: [{ value: "土建班组", label: "土建班组", checked: true }],
      },
      {
        field: "submitted_by",
        options: [{ value: "张三", label: "张三", checked: true }],
      },
    ]);
    const count = SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    assert.equal(count, 2);
  });

  it("同列多值（OR）", () => {
    const doc = createDOM(sampleRows, [
      {
        field: "submitted_by",
        options: [
          { value: "张三", label: "张三", checked: true },
          { value: "李四", label: "李四", checked: true },
        ],
      },
    ]);
    const count = SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    assert.equal(count, 3);
  });

  it("组合筛选：班组+日期", () => {
    const doc = createDOM(sampleRows, [
      {
        field: "team",
        options: [{ value: "土建班组", label: "土建班组", checked: true }],
      },
      {
        field: "date_range",
        type: "date_range",
        from: "2026-12-10",
        to: "",
      },
    ]);
    const count = SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    assert.equal(count, 1);
    assert.equal(doc.querySelectorAll(".demand-row")[1].style.display, "");
  });
});

describe("勾选状态在筛选前后保持不变", () => {
  it("隐藏行的勾选状态保持", () => {
    const rowsWithChecked = sampleRows.map((r, i) => ({
      ...r,
      checked: i === 2,
    }));
    const doc = createDOM(rowsWithChecked, [
      {
        field: "team",
        options: [{ value: "土建班组", label: "土建班组", checked: true }],
      },
    ]);
    SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    const rows = doc.querySelectorAll(".demand-row");
    assert.equal(rows[2].style.display, "none");
    const cb = rows[2].querySelector(".item-checkbox");
    assert.equal(cb.checked, true);
  });
});

describe("全选只作用于可见行", () => {
  it("隐藏行和置灰行不被全选", () => {
    const rowsData = [
      { ...sampleRows[0], checked: false },
      { ...sampleRows[1], checked: false },
      { ...sampleRows[2], checked: false, noDiscipline: true },
    ];
    const doc = createDOM(rowsData, [
      {
        field: "team",
        options: [{ value: "土建班组", label: "土建班组", checked: true }],
      },
    ]);
    SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    SelectDemandsFilter.selectAllVisible(
      doc.getElementById("container"),
      true
    );
    const cbs = doc.querySelectorAll(".item-checkbox");
    assert.equal(cbs[0].checked, true);
    assert.equal(cbs[1].checked, true);
    assert.equal(cbs[2].checked, false);
  });
});

describe("隐藏的已选行提示", () => {
  it("有隐藏的已选行时显示警告", () => {
    const rowsData = [
      { ...sampleRows[0], checked: false },
      { ...sampleRows[1], checked: false },
      { ...sampleRows[2], checked: true },
    ];
    const doc = createDOM(rowsData, [
      {
        field: "team",
        options: [{ value: "土建班组", label: "土建班组", checked: true }],
      },
    ]);
    SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    const warning = doc.getElementById("hidden-checked-warning");
    assert.notEqual(warning.style.display, "none");
    assert.ok(warning.textContent.includes("1"));
  });

  it("没有隐藏的已选行时隐藏警告", () => {
    const rowsData = [
      { ...sampleRows[0], checked: true },
      { ...sampleRows[1], checked: false },
      { ...sampleRows[2], checked: false },
    ];
    const doc = createDOM(rowsData, [
      {
        field: "team",
        options: [{ value: "土建班组", label: "土建班组", checked: true }],
      },
    ]);
    SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    const warning = doc.getElementById("hidden-checked-warning");
    assert.equal(warning.style.display, "none");
  });
});

describe("清除全部筛选", () => {
  it("清除后所有面板的选中状态和输入框都被清空", () => {
    const doc = createDOM(sampleRows, [
      {
        field: "team",
        options: [{ value: "土建班组", label: "土建班组", checked: true }],
      },
      { field: "material", type: "keyword", value: "钢管" },
    ]);
    SelectDemandsFilter.clearAllFilterUI(doc.getElementById("container"));
    const checked = doc.querySelectorAll(
      '.filter-panel input[type="checkbox"]:checked'
    );
    assert.equal(checked.length, 0);
    const textInputs = doc.querySelectorAll(
      '.filter-panel input[type="text"]'
    );
    for (const input of textInputs) {
      assert.equal(input.value, "");
    }
  });
});

describe("已选 N 条（当前显示 M 条）", () => {
  it("正确显示已选和可见数", () => {
    const rowsData = [
      { ...sampleRows[0], checked: true },
      { ...sampleRows[1], checked: true },
      { ...sampleRows[2], checked: false },
    ];
    const doc = createDOM(rowsData, [
      {
        field: "team",
        options: [{ value: "土建班组", label: "土建班组", checked: true }],
      },
    ]);
    SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    const counter = doc.getElementById("selection-counter");
    assert.ok(counter.textContent.includes("2"));
    assert.ok(counter.textContent.includes("2"));
  });
});

describe("高亮活跃筛选图标", () => {
  it("有筛选时对应图标添加 active 类", () => {
    const doc = createDOM(sampleRows, [
      {
        field: "team",
        options: [{ value: "土建班组", label: "土建班组", checked: true }],
      },
    ]);
    SelectDemandsFilter.applyFilters(doc.getElementById("container"));
    const teamIcon = doc.querySelector('.filter-icon[data-field="team"]');
    assert.ok(teamIcon.classList.contains("active"));
    const planIcon = doc.querySelector(
      '.filter-icon[data-field="demand_plan_no"]'
    );
    assert.ok(!planIcon.classList.contains("active"));
  });
});

describe("getVisibleRows 纯函数", () => {
  it("无筛选条件时返回所有行", () => {
    const doc = createDOM(sampleRows, []);
    const rows = doc.querySelectorAll(".demand-row");
    const visible = SelectDemandsFilter.getVisibleRows(rows, []);
    assert.equal(visible.length, 3);
  });

  it("多条件 AND", () => {
    const doc = createDOM(sampleRows, []);
    const rows = doc.querySelectorAll(".demand-row");
    const visible = SelectDemandsFilter.getVisibleRows(rows, [
      { field: "team", type: "values", values: ["土建班组"] },
      { field: "submitted_by", type: "values", values: ["张三"] },
    ]);
    assert.equal(visible.length, 2);
  });
});
