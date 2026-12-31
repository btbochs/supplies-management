const { describe, it, beforeEach, afterEach } = require("node:test");
const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");
const fs = require("fs");
const path = require("path");

const columnFilterCode = fs.readFileSync(
  path.join(__dirname, "../../static/js/column_filter.js"),
  "utf8"
);

function buildPage() {
  return `<!DOCTYPE html><html lang="zh-hans"><head>
<style>
th{position:sticky;top:0;z-index:10;background:#f5f5f5;}
.filter-icon{display:inline-block;width:16px;height:16px;margin-left:4px;cursor:pointer;vertical-align:middle;opacity:0.5;}
.filter-icon.active{opacity:1;}
.filter-panel{position:absolute;background:white;border:1px solid #ddd;border-radius:4px;box-shadow:0 2px 8px rgba(0,0,0,0.15);padding:12px;min-width:220px;z-index:1000;display:none;}
.filter-panel h4{margin:0 0 8px 0;font-size:14px;}
.filter-panel input[type="text"]{width:100%;padding:6px 8px;border:1px solid #ddd;border-radius:4px;margin-bottom:8px;box-sizing:border-box;}
.filter-panel-actions{display:flex;gap:8px;margin-bottom:8px;}
.filter-panel-actions button{padding:4px 10px;border:1px solid #ddd;border-radius:4px;cursor:pointer;font-size:12px;background:white;}
.filter-checkbox-list{max-height:200px;overflow-y:auto;margin-bottom:8px;}
.filter-option{display:flex;align-items:center;gap:6px;padding:3px 0;font-size:13px;}
.filter-option input[type="checkbox"]{flex-shrink:0;}
.filter-option label{cursor:pointer;}
.filter-panel-buttons{display:flex;gap:8px;margin-top:8px;}
.filter-panel-buttons button{flex:1;padding:6px 12px;border:1px solid #ddd;border-radius:4px;cursor:pointer;font-size:13px;}
.filter-apply{background:#1a5276;color:white;border-color:#1a5276 !important;}
.filter-clear{background:white;}
.plan-select-panel{max-height:400px;overflow-y:auto;border:1px solid #ddd;border-radius:4px;position:relative;}
</style>
</head><body>
<div style="height:60px;background:#333;position:fixed;top:0;left:0;right:0;z-index:999;"></div>
<div style="margin-top:80px;">
  <div class="plan-select-panel">
    <table id="step2Table" style="width:100%;border-collapse:collapse;">
      <thead>
        <tr>
          <th>
            采购计划编号
            <span class="filter-icon" data-field="plan_no">
              <svg viewBox="0 0 24 24" fill="currentColor"><path d="M3 17v2h6v-2H3z"/></svg>
            </span>
            <div class="filter-panel" data-filter-panel="plan_no">
              <h4>筛选采购计划编号</h4>
              <input type="text" class="filter-search" placeholder="搜索...">
              <div class="filter-panel-actions">
                <button type="button" class="select-all-btn">全选</button>
                <button type="button" class="clear-all-btn">清空</button>
              </div>
              <div class="filter-checkbox-list">
                <div class="filter-option"><input type="checkbox" value="CG000001"><label>CG000001</label></div>
                <div class="filter-option"><input type="checkbox" value="CG000002"><label>CG000002</label></div>
              </div>
              <div class="filter-panel-buttons">
                <button class="filter-clear" type="button">清除</button>
                <button class="filter-apply" type="button">应用</button>
              </div>
            </div>
          </th>
          <th>物资</th>
          <th>单位</th>
        </tr>
      </thead>
      <tbody>
        <tr><td>CG000001</td><td>螺纹钢</td><td>千克</td></tr>
      </tbody>
    </table>
  </div>

  <div style="margin-top:20px;">
    <table id="step3Table" style="width:100%;border-collapse:collapse;">
      <thead>
        <tr>
          <th>序号</th>
          <th>物资</th>
          <th>数量</th>
        </tr>
      </thead>
      <tbody>
        <tr><td>1</td><td>测试物资</td><td>100</td></tr>
      </tbody>
    </table>
  </div>
</div>

<script>${columnFilterCode}</script>
<script>
window.applyFilters = function() {};
window.showActiveFilters = function() {};
</script>
</body></html>`;
}

describe("列筛选弹出框 - 短表格不被遮挡", () => {
  let dom, window, document;

  beforeEach(() => {
    dom = new JSDOM(buildPage(), {
      url: "http://localhost:8000/test/",
      runScripts: "dangerously",
      pretendToBeVisual: true,
    });
    window = dom.window;
    document = window.document;
  });

  afterEach(() => {
    dom.window.close();
  });

  it("面板打开后被移到 document.body，不在 th 内", () => {
    const icon = document.querySelector('.filter-icon[data-field="plan_no"]');
    icon.click();

    const panel = document.querySelector('[data-filter-panel="plan_no"]');
    assert.ok(panel, "面板应存在");
    assert.equal(panel.parentElement, document.body, "面板应被移到 document.body");
  });

  it("面板 z-index 高于 sticky 表头", () => {
    const icon = document.querySelector('.filter-icon[data-field="plan_no"]');
    icon.click();

    const panel = document.querySelector('[data-filter-panel="plan_no"]');
    const zIndex = parseInt(panel.style.zIndex, 10);
    assert.ok(zIndex > 10, "面板 z-index 应大于 10（sticky 表头），实际：" + zIndex);
  });

  it("面板 position 为 fixed", () => {
    const icon = document.querySelector('.filter-icon[data-field="plan_no"]');
    icon.click();

    const panel = document.querySelector('[data-filter-panel="plan_no"]');
    assert.equal(panel.style.position, "fixed", "面板应为 fixed 定位");
    assert.equal(panel.style.display, "block", "面板应可见");
  });

  it("面板关闭后移回原位置", () => {
    const icon = document.querySelector('.filter-icon[data-field="plan_no"]');
    icon.click();

    const panel = document.querySelector('[data-filter-panel="plan_no"]');
    assert.equal(panel.parentElement, document.body, "打开后应在 body");

    icon.click();

    assert.notEqual(panel.parentElement, document.body, "关闭后应移回原位");
    assert.equal(panel.style.display, "none", "关闭后应隐藏");
  });

  it("全选按钮可点击", () => {
    const icon = document.querySelector('.filter-icon[data-field="plan_no"]');
    icon.click();

    const panel = document.querySelector('[data-filter-panel="plan_no"]');
    assert.ok(panel.style.display === "block", "面板应可见");

    const { JSDOM: _ } = require("jsdom");
    const win = panel.ownerDocument.defaultView;
    win.ColumnFilter.selectAllCheckboxes(panel);

    const cbs = panel.querySelectorAll('.filter-checkbox-list input[type="checkbox"]');
    let allChecked = true;
    cbs.forEach(function(cb) {
      if (!cb.checked) allChecked = false;
    });
    assert.ok(allChecked, "全选后所有复选框应被勾选");
  });

  it("应用按钮可点击且不报错", () => {
    const icon = document.querySelector('.filter-icon[data-field="plan_no"]');
    icon.click();

    const panel = document.querySelector('[data-filter-panel="plan_no"]');
    const applyBtn = panel.querySelector(".filter-apply");
    assert.ok(applyBtn, "应有应用按钮");

    assert.doesNotThrow(function() {
      applyBtn.click();
    }, "点击应用按钮不应报错");

    assert.equal(panel.style.display, "none", "应用后面板应关闭");
  });
});
