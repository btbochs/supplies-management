const { describe, it, beforeEach, afterEach } = require("node:test");
const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");
const fs = require("fs");
const path = require("path");

const columnFilterCode = fs.readFileSync(
  path.join(__dirname, "../../static/js/column_filter.js"),
  "utf8"
);
const selectDemandsFilterCode = fs.readFileSync(
  path.join(__dirname, "../../static/procurement/js/select_demands_filter.js"),
  "utf8"
);
const decimalJsCode = fs.readFileSync(
  path.join(__dirname, "../../static/vendor/decimal.js"),
  "utf8"
);
const contractNewCode = fs.readFileSync(
  path.join(__dirname, "../../static/procurement/js/contract_new.js"),
  "utf8"
);

function buildPage() {
  return `<!DOCTYPE html><html lang="zh-hans"><head>
<style>
.filter-icon{display:inline-block;width:16px;height:16px;margin-left:4px;cursor:pointer;vertical-align:middle;opacity:0.5;}
.filter-icon.active{opacity:1;}
.filter-panel{position:fixed;background:white;border:1px solid #ddd;border-radius:4px;box-shadow:0 2px 8px rgba(0,0,0,0.15);padding:12px;min-width:220px;z-index:1000;display:none;}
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
</style>
</head><body>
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
  </select>
  <input type="text" name="contract_subject" id="contractSubject" value="测试标的">
  <input type="number" name="contract_amount" id="contractAmount" step="0.01" value="">
  <input type="text" name="contract_no" value="">
  <input type="date" name="sign_date" value="">
  <input type="text" name="payment_method" value="">
  <div id="entrustField" style="display:none;"></div>
  <div id="amountDiffHint" style="display:none;"></div>

  <div class="form-section">
    <h3>选择采购计划明细</h3>
    <div class="plan-select-panel">
      <table class="plan-items-table" id="planItemsTable">
        <thead>
          <tr>
            <th style="width:30px;"><input type="checkbox" id="selectAllPlanItems"></th>
            <th>
              采购计划编号
              <span class="filter-icon" data-field="plan_no">
                <svg viewBox="0 0 24 24" fill="currentColor"><path d="M3 17v2h6v-2H3zM3 5v2h10V5H3zm10 16v-2h8v-2h-8v-2h-2v6h2zM7 9v2H3v2h4v2h2V9H7zm14 4v-2H11v2h10zm-6-4h2V7h4V5h-4V3h-2v6z"/></svg>
              </span>
              <div class="filter-panel" data-filter-panel="plan_no">
                <h4>筛选采购计划编号</h4>
                <input type="text" class="filter-search" placeholder="搜索..." oninput="ColumnFilter.filterCheckboxOptions(this)">
                <div class="filter-panel-actions">
                  <button type="button" onclick="ColumnFilter.selectAllCheckboxes(this.closest('.filter-panel'))">全选</button>
                  <button type="button" onclick="ColumnFilter.clearAllCheckboxes(this.closest('.filter-panel'))">清空</button>
                </div>
                <div class="filter-checkbox-list"></div>
                <div class="filter-panel-buttons">
                  <button class="filter-clear" type="button">清除</button>
                  <button class="filter-apply" type="button">应用</button>
                </div>
              </div>
            </th>
            <th>
              集团编号
              <span class="filter-icon" data-field="group_system_no">
                <svg viewBox="0 0 24 24" fill="currentColor"><path d="M3 17v2h6v-2H3zM3 5v2h10V5H3zm10 16v-2h8v-2h-8v-2h-2v6h2zM7 9v2H3v2h4v2h2V9H7zm14 4v-2H11v2h10zm-6-4h2V7h4V5h-4V3h-2v6z"/></svg>
              </span>
              <div class="filter-panel" data-filter-panel="group_system_no">
                <h4>筛选集团编号</h4>
                <input type="text" class="filter-search" placeholder="搜索..." oninput="ColumnFilter.filterCheckboxOptions(this)">
                <div class="filter-panel-actions">
                  <button type="button" onclick="ColumnFilter.selectAllCheckboxes(this.closest('.filter-panel'))">全选</button>
                  <button type="button" onclick="ColumnFilter.clearAllCheckboxes(this.closest('.filter-panel'))">清空</button>
                </div>
                <div class="filter-checkbox-list"></div>
                <div class="filter-panel-buttons">
                  <button class="filter-clear" type="button">清除</button>
                  <button class="filter-apply" type="button">应用</button>
                </div>
              </div>
            </th>
            <th>需求计划编号</th>
            <th>物资</th>
            <th>
              专业
              <span class="filter-icon" data-field="discipline">
                <svg viewBox="0 0 24 24" fill="currentColor"><path d="M3 17v2h6v-2H3zM3 5v2h10V5H3zm10 16v-2h8v-2h-8v-2h-2v6h2zM7 9v2H3v2h4v2h2V9H7zm14 4v-2H11v2h10zm-6-4h2V7h4V5h-4V3h-2v6z"/></svg>
              </span>
              <div class="filter-panel" data-filter-panel="discipline">
                <h4>筛选专业</h4>
                <div class="filter-checkbox-list"></div>
                <div class="filter-panel-buttons">
                  <button class="filter-clear" type="button">清除</button>
                  <button class="filter-apply" type="button">应用</button>
                </div>
              </div>
            </th>
            <th>单位</th>
            <th style="text-align:right;">需采购</th>
            <th style="text-align:right;">已采购</th>
            <th style="text-align:right;">待采购</th>
          </tr>
        </thead>
        <tbody id="planItemsBody">
          <tr class="plan-row" data-item-id="1" data-pending="100" data-purchased="0" data-plan_no="CG000001" data-group_system_no="JT-2026-001" data-discipline="civil" data-unit="千克" data-existing-source="" data-material="1" data-material_text="螺纹钢 HRB400 Φ16">
            <td><input type="checkbox" class="plan-item-check item-checkbox" value="1"></td>
            <td>CG000001</td>
            <td>JT-2026-001</td>
            <td>XQ000001</td>
            <td>螺纹钢 HRB400 Φ16</td>
            <td>土建</td>
            <td>千克</td>
            <td style="text-align:right;">100</td>
            <td style="text-align:right;">0</td>
            <td style="text-align:right;">100</td>
          </tr>
          <tr class="plan-row" data-item-id="2" data-pending="50" data-purchased="0" data-plan_no="CG000001" data-group_system_no="JT-2026-001" data-discipline="civil" data-unit="千克" data-existing-source="" data-material="2" data-material_text="钢管 Q235">
            <td><input type="checkbox" class="plan-item-check item-checkbox" value="2"></td>
            <td>CG000001</td>
            <td>JT-2026-001</td>
            <td>XQ000002</td>
            <td>钢管 Q235</td>
            <td>土建</td>
            <td>千克</td>
            <td style="text-align:right;">50</td>
            <td style="text-align:right;">0</td>
            <td style="text-align:right;">50</td>
          </tr>
          <tr class="plan-row" data-item-id="3" data-pending="200" data-purchased="0" data-plan_no="CG000002" data-group_system_no="JT-2026-002" data-discipline="installation" data-unit="米" data-existing-source="" data-material="3" data-material_text="电缆 YJV">
            <td><input type="checkbox" class="plan-item-check item-checkbox" value="3"></td>
            <td>CG000002</td>
            <td>JT-2026-002</td>
            <td>XQ000003</td>
            <td>电缆 YJV</td>
            <td>安装</td>
            <td>米</td>
            <td style="text-align:right;">200</td>
            <td style="text-align:right;">0</td>
            <td style="text-align:right;">200</td>
          </tr>
          <tr class="plan-row" data-item-id="4" data-pending="80" data-purchased="0" data-plan_no="CG000003" data-group_system_no="" data-discipline="civil" data-unit="千克" data-existing-source="" data-material="1" data-material_text="螺纹钢 HRB400 Φ16">
            <td><input type="checkbox" class="plan-item-check item-checkbox" value="4"></td>
            <td>CG000003</td>
            <td></td>
            <td>XQ000004</td>
            <td>螺纹钢 HRB400 Φ16</td>
            <td>土建</td>
            <td>千克</td>
            <td style="text-align:right;">80</td>
            <td style="text-align:right;">0</td>
            <td style="text-align:right;">80</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>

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
<script>${selectDemandsFilterCode}</script>
<script>${columnFilterCode}</script>
<script>${contractNewCode}</script>
<script>
(function() {
  var container = document.querySelector('.plan-select-panel') || document.body;

  function buildFilterOptions() {
    var rows = container.querySelectorAll('tbody tr.plan-row');
    var filterState = SelectDemandsFilter.collectFilterState(container);
    SelectDemandsFilter.updatePanelOptions(container, Array.from(rows), filterState);
  }

  function applyPageFilters() {
    var rows = container.querySelectorAll('tbody tr.plan-row');
    var filterState = SelectDemandsFilter.collectFilterState(container);
    var visible = SelectDemandsFilter.getVisibleRows(Array.from(rows), filterState);
    var visibleSet = new Set(visible);
    for (var i = 0; i < rows.length; i++) {
      rows[i].style.display = visibleSet.has(rows[i]) ? '' : 'none';
    }
    SelectDemandsFilter.highlightActiveIcons(container);
    SelectDemandsFilter.updatePanelOptions(container, Array.from(rows), filterState);
  }

  window.applyFilters = applyPageFilters;
  window.showActiveFilters = function() {};
  window.onFilterPanelOpening = function(field, panel) {
    var rows = container.querySelectorAll('tbody tr.plan-row');
    var filterState = SelectDemandsFilter.collectFilterState(container);
    SelectDemandsFilter.updatePanelOptions(container, Array.from(rows), filterState);
  };

  buildFilterOptions();
})();
</script>
</body></html>`;
}

describe("合同录入第二步 - 集团编号列筛选 e2e", () => {
  let dom, window, document;

  beforeEach(() => {
    dom = new JSDOM(buildPage(), {
      url: "http://localhost:8000/procurement/contract/new/",
      runScripts: "dangerously",
      pretendToBeVisual: true,
    });
    window = dom.window;
    document = window.document;
    document.dispatchEvent(new window.Event("DOMContentLoaded"));
  });

  afterEach(() => {
    dom.window.close();
  });

  it("集团编号列存在且筛选面板已初始化", () => {
    const filterIcon = document.querySelector(
      '.filter-icon[data-field="group_system_no"]'
    );
    assert.ok(filterIcon, "应存在集团编号列的筛选图标");

    const panel = document.querySelector(
      '[data-filter-panel="group_system_no"]'
    );
    assert.ok(panel, "应存在集团编号筛选面板");

    const checkboxList = panel.querySelector(".filter-checkbox-list");
    assert.ok(checkboxList, "筛选面板应有复选框列表");

    const options = checkboxList.querySelectorAll(".filter-option");
    assert.ok(
      options.length >= 2,
      "集团编号筛选选项应至少有 2 个（JT-2026-001, JT-2026-002），实际：" + options.length
    );

    let hasJT001 = false;
    let hasJT002 = false;
    for (let i = 0; i < options.length; i++) {
      const cb = options[i].querySelector('input[type="checkbox"]');
      if (cb && cb.value === "JT-2026-001") hasJT001 = true;
      if (cb && cb.value === "JT-2026-002") hasJT002 = true;
    }
    assert.ok(hasJT001, "应有 JT-2026-001 选项");
    assert.ok(hasJT002, "应有 JT-2026-002 选项");
  });

  it("按集团编号筛选后其他行正确隐藏", () => {
    const panel = document.querySelector(
      '[data-filter-panel="group_system_no"]'
    );
    const list = panel.querySelector(".filter-checkbox-list");
    const checkboxes = list.querySelectorAll('input[type="checkbox"]');

    let jt001Cb = null;
    for (let i = 0; i < checkboxes.length; i++) {
      if (checkboxes[i].value === "JT-2026-001") {
        jt001Cb = checkboxes[i];
        break;
      }
    }
    assert.ok(jt001Cb, "应找到 JT-2026-001 的复选框");
    jt001Cb.checked = true;

    const applyBtn = panel.querySelector(".filter-apply");
    applyBtn.click();

    const rows = document.querySelectorAll("tbody tr.plan-row");
    const visibleRows = [];
    for (let i = 0; i < rows.length; i++) {
      if (rows[i].style.display !== "none") {
        visibleRows.push(rows[i]);
      }
    }

    assert.equal(
      visibleRows.length,
      2,
      "筛选 JT-2026-001 后应显示 2 行（item-id=1,2），实际显示 " + visibleRows.length + " 行"
    );
    for (let i = 0; i < visibleRows.length; i++) {
      assert.equal(
        visibleRows[i].dataset.group_system_no,
        "JT-2026-001",
        "可见行的集团编号应为 JT-2026-001"
      );
    }
  });

  it("按集团编号筛选后采购计划编号列选项收窄（联动）", () => {
    const groupPanel = document.querySelector(
      '[data-filter-panel="group_system_no"]'
    );
    const groupList = groupPanel.querySelector(".filter-checkbox-list");
    const groupCbs = groupList.querySelectorAll('input[type="checkbox"]');

    let jt001Cb = null;
    for (let i = 0; i < groupCbs.length; i++) {
      if (groupCbs[i].value === "JT-2026-001") {
        jt001Cb = groupCbs[i];
        break;
      }
    }
    assert.ok(jt001Cb, "应找到 JT-2026-001");
    jt001Cb.checked = true;

    const applyBtn = groupPanel.querySelector(".filter-apply");
    applyBtn.click();

    const planNoPanel = document.querySelector(
      '[data-filter-panel="plan_no"]'
    );
    const planNoList = planNoPanel.querySelector(".filter-checkbox-list");
    const planNoOptions = planNoList.querySelectorAll(
      ".filter-option input[type='checkbox']"
    );
    const planNoValues = [];
    for (let i = 0; i < planNoOptions.length; i++) {
      planNoValues.push(planNoOptions[i].value);
    }

    assert.ok(
      planNoValues.indexOf("CG000001") !== -1,
      "采购计划编号应包含 CG000001，实际选项：" + planNoValues.join(", ")
    );
    assert.ok(
      planNoValues.indexOf("CG000003") === -1,
      "采购计划编号不应包含 CG000003（集团编号非 JT-2026-001），实际选项：" +
        planNoValues.join(", ")
    );
  });

  it("按集团编号筛选后专业列选项收窄（联动）", () => {
    const groupPanel = document.querySelector(
      '[data-filter-panel="group_system_no"]'
    );
    const groupList = groupPanel.querySelector(".filter-checkbox-list");
    const groupCbs = groupList.querySelectorAll('input[type="checkbox"]');

    let jt002Cb = null;
    for (let i = 0; i < groupCbs.length; i++) {
      if (groupCbs[i].value === "JT-2026-002") {
        jt002Cb = groupCbs[i];
        break;
      }
    }
    assert.ok(jt002Cb, "应找到 JT-2026-002");
    jt002Cb.checked = true;

    const applyBtn = groupPanel.querySelector(".filter-apply");
    applyBtn.click();

    const disciplinePanel = document.querySelector(
      '[data-filter-panel="discipline"]'
    );
    const disciplineList = disciplinePanel.querySelector(
      ".filter-checkbox-list"
    );
    const disciplineOptions = disciplineList.querySelectorAll(
      ".filter-option input[type='checkbox']"
    );
    const disciplineValues = [];
    for (let i = 0; i < disciplineOptions.length; i++) {
      disciplineValues.push(disciplineOptions[i].value);
    }

    assert.ok(
      disciplineValues.indexOf("installation") !== -1,
      "专业应包含 installation（安装），实际选项：" + disciplineValues.join(", ")
    );
    assert.ok(
      disciplineValues.indexOf("civil") === -1,
      "JT-2026-002 下专业不应包含 civil（土建），实际选项：" +
        disciplineValues.join(", ")
    );
  });

  it("清除集团编号筛选后其他列选项恢复", () => {
    const groupPanel = document.querySelector(
      '[data-filter-panel="group_system_no"]'
    );
    const groupList = groupPanel.querySelector(".filter-checkbox-list");
    const groupCbs = groupList.querySelectorAll('input[type="checkbox"]');

    let jt001Cb = null;
    for (let i = 0; i < groupCbs.length; i++) {
      if (groupCbs[i].value === "JT-2026-001") {
        jt001Cb = groupCbs[i];
        break;
      }
    }
    jt001Cb.checked = true;
    groupPanel.querySelector(".filter-apply").click();

    const planNoPanel = document.querySelector(
      '[data-filter-panel="plan_no"]'
    );
    let planNoCount1 = planNoPanel.querySelectorAll(
      ".filter-checkbox-list .filter-option"
    ).length;
    assert.equal(planNoCount1, 1, "筛选 JT-2026-001 后采购计划编号应只有 1 个选项（CG000001）");

    const allPanels = document.querySelectorAll(".filter-panel");
    for (let p = 0; p < allPanels.length; p++) {
      const cbs = allPanels[p].querySelectorAll(
        ".filter-checkbox-list input[type=checkbox]"
      );
      for (let i = 0; i < cbs.length; i++) {
        cbs[i].checked = false;
      }
    }
    groupPanel.querySelector(".filter-apply").click();

    const planNoCount2 = planNoPanel.querySelectorAll(
      ".filter-checkbox-list .filter-option"
    ).length;
    assert.ok(
      planNoCount2 >= 3,
      "清除全部筛选后采购计划编号应恢复到至少 3 个选项（CG000001, CG000002, CG000003），实际：" +
        planNoCount2
    );
  });

  it("勾选保持 - 先勾选采购计划编号再按集团编号筛选，原勾选不丢失", () => {
    const planNoPanel = document.querySelector(
      '[data-filter-panel="plan_no"]'
    );
    const planNoList = planNoPanel.querySelector(".filter-checkbox-list");
    const planNoCbs = planNoList.querySelectorAll('input[type="checkbox"]');

    let cg001Cb = null;
    for (let i = 0; i < planNoCbs.length; i++) {
      if (planNoCbs[i].value === "CG000001") {
        cg001Cb = planNoCbs[i];
        break;
      }
    }
    assert.ok(cg001Cb, "应找到 CG000001 的复选框");
    cg001Cb.checked = true;
    planNoPanel.querySelector(".filter-apply").click();

    const groupPanel = document.querySelector(
      '[data-filter-panel="group_system_no"]'
    );
    const groupList = groupPanel.querySelector(".filter-checkbox-list");
    const groupCbs = groupList.querySelectorAll('input[type="checkbox"]');

    let jt001Cb = null;
    for (let i = 0; i < groupCbs.length; i++) {
      if (groupCbs[i].value === "JT-2026-001") {
        jt001Cb = groupCbs[i];
        break;
      }
    }
    jt001Cb.checked = true;
    groupPanel.querySelector(".filter-apply").click();

    const planNoPanel2 = document.querySelector(
      '[data-filter-panel="plan_no"]'
    );
    const planNoList2 = planNoPanel2.querySelector(".filter-checkbox-list");
    const planNoCbs2 = planNoList2.querySelectorAll('input[type="checkbox"]');

    let cg001StillChecked = false;
    for (let i = 0; i < planNoCbs2.length; i++) {
      if (planNoCbs2[i].value === "CG000001" && planNoCbs2[i].checked) {
        cg001StillChecked = true;
        break;
      }
    }
    assert.ok(
      cg001StillChecked,
      "先勾选 CG000001，再按集团编号筛选后，CG000001 的勾选应保持"
    );
  });
});
