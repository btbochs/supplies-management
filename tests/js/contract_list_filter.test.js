const { describe, it, beforeEach, afterEach } = require('node:test');
const assert = require('node:assert');
const { JSDOM } = require('jsdom');

function buildHTML() {
  return `<!DOCTYPE html>
<html><head></head><body>
<table>
<thead><tr>
  <th>系统编号
    <span class="filter-icon" data-field="system_no"><svg></svg></span>
    <div class="filter-panel" data-filter-panel="system_no" style="display:none;">
      <h4>筛选系统编号</h4>
      <div class="filter-checkbox-list">
        <div class="filter-option">
          <input type="checkbox" name="system_no" value="HT2026-001" id="fp_sn_1">
          <label for="fp_sn_1">HT2026-001</label>
        </div>
        <div class="filter-option">
          <input type="checkbox" name="system_no" value="HT2026-002" id="fp_sn_2">
          <label for="fp_sn_2">HT2026-002</label>
        </div>
      </div>
      <div class="filter-panel-buttons">
        <button class="filter-clear" type="button">清除</button>
        <button class="filter-apply" type="button">应用</button>
      </div>
    </div>
  </th>
  <th>供方
    <span class="filter-icon" data-field="supplier"><svg></svg></span>
    <div class="filter-panel" data-filter-panel="supplier" style="display:none;">
      <h4>筛选供方</h4>
      <div class="filter-checkbox-list">
        <div class="filter-option">
          <input type="checkbox" name="supplier" value="1" id="fp_sup_1">
          <label for="fp_sup_1">供应商A</label>
        </div>
        <div class="filter-option">
          <input type="checkbox" name="supplier" value="2" id="fp_sup_2">
          <label for="fp_sup_2">供应商B</label>
        </div>
      </div>
      <div class="filter-panel-buttons">
        <button class="filter-clear" type="button">清除</button>
        <button class="filter-apply" type="button">应用</button>
      </div>
    </div>
  </th>
  <th>状态
    <span class="filter-icon" data-field="status"><svg></svg></span>
    <div class="filter-panel" data-filter-panel="status" style="display:none;">
      <h4>筛选状态</h4>
      <div class="filter-checkbox-list">
        <div class="filter-option">
          <input type="checkbox" name="status" value="active" id="fp_st_1">
          <label for="fp_st_1">有效</label>
        </div>
        <div class="filter-option">
          <input type="checkbox" name="status" value="voided" id="fp_st_2">
          <label for="fp_st_2">已作废</label>
        </div>
      </div>
      <div class="filter-panel-buttons">
        <button class="filter-clear" type="button">清除</button>
        <button class="filter-apply" type="button">应用</button>
      </div>
    </div>
  </th>
  <th>签订日期
    <span class="filter-icon" data-field="sign_date_range"><svg></svg></span>
    <div class="filter-panel" data-filter-panel="sign_date_range" style="display:none;">
      <h4>筛选签订日期</h4>
      <label class="filter-date-label">起始日期</label>
      <input type="date" name="sign_date_from" value="">
      <label class="filter-date-label">截止日期</label>
      <input type="date" name="sign_date_to" value="">
      <div class="filter-panel-buttons">
        <button class="filter-clear" type="button">清除</button>
        <button class="filter-apply" type="button">应用</button>
      </div>
    </div>
  </th>
</tr></thead>
<tbody></tbody>
</table>
</body></html>`;
}

const contractListJS = `
function applyFilters() {
    var params = new URLSearchParams();
    document.querySelectorAll('.filter-panel').forEach(function(panel) {
        var field = panel.dataset.filterPanel;
        if (field === 'sign_date_range') {
            var fromInput = panel.querySelector('input[name="sign_date_from"]');
            var toInput = panel.querySelector('input[name="sign_date_to"]');
            if (fromInput && fromInput.value) params.append('sign_date_from', fromInput.value);
            if (toInput && toInput.value) params.append('sign_date_to', toInput.value);
        } else if (field === 'created_date_range') {
            var fromInput2 = panel.querySelector('input[name="created_date_from"]');
            var toInput2 = panel.querySelector('input[name="created_date_to"]');
            if (fromInput2 && fromInput2.value) params.append('created_date_from', fromInput2.value);
            if (toInput2 && toInput2.value) params.append('created_date_to', toInput2.value);
        } else {
            panel.querySelectorAll('.filter-checkbox-list input[type="checkbox"]:checked').forEach(function(cb) {
                params.append(cb.name, cb.value);
            });
        }
    });
    window.__lastNavigatedUrl = '?' + params.toString();
    window.location.href = window.__lastNavigatedUrl;
}

function showActiveFilters() {
    var params = new URLSearchParams(window.location.search);
    document.querySelectorAll('.filter-icon').forEach(function(icon) {
        var field = icon.dataset.field;
        if (field === 'sign_date_range') {
            if ((params.has('sign_date_from') && params.get('sign_date_from')) ||
                (params.has('sign_date_to') && params.get('sign_date_to'))) {
                icon.classList.add('active');
            } else {
                icon.classList.remove('active');
            }
        } else if (field === 'created_date_range') {
            if ((params.has('created_date_from') && params.get('created_date_from')) ||
                (params.has('created_date_to') && params.get('created_date_to'))) {
                icon.classList.add('active');
            } else {
                icon.classList.remove('active');
            }
        } else {
            if (params.has(field) && params.get(field)) {
                icon.classList.add('active');
            } else {
                icon.classList.remove('active');
            }
        }
    });
}

function removeFilter(field) {
    var params = new URLSearchParams(window.location.search);
    params.delete(field);
    window.__lastNavigatedUrl = '?' + params.toString();
    window.location.href = window.__lastNavigatedUrl;
}

function clearAllFilters() {
    window.__lastNavigatedUrl = window.location.pathname;
    window.location.href = window.location.pathname;
}
`;

function createDOM(urlSuffix) {
  const url = 'http://localhost/procurement/contract/list/' + (urlSuffix || '');
  const dom = new JSDOM(buildHTML(), {
    url: url,
    runScripts: 'outside-only',
    pretendToBeVisual: true,
  });
  dom.window.eval(contractListJS);
  return dom;
}

describe('合同列表 - applyFilters 筛选逻辑', function () {
  let dom;

  afterEach(function () {
    if (dom) dom.window.close();
  });

  it('未勾选任何筛选项时生成空查询参数', function () {
    dom = createDOM();
    dom.window.applyFilters();
    assert.strictEqual(dom.window.__lastNavigatedUrl, '?');
  });

  it('勾选单个复选框筛选生成正确 URL 参数', function () {
    dom = createDOM();
    const doc = dom.window.document;
    doc.querySelector('input[name="system_no"][value="HT2026-001"]').checked = true;

    dom.window.applyFilters();
    assert.strictEqual(dom.window.__lastNavigatedUrl, '?system_no=HT2026-001');
  });

  it('勾选多个同类复选框生成多个同名参数', function () {
    dom = createDOM();
    const doc = dom.window.document;
    doc.querySelector('input[name="system_no"][value="HT2026-001"]').checked = true;
    doc.querySelector('input[name="system_no"][value="HT2026-002"]').checked = true;

    dom.window.applyFilters();
    const url = dom.window.__lastNavigatedUrl;
    assert.ok(url.includes('system_no=HT2026-001'));
    assert.ok(url.includes('system_no=HT2026-002'));
  });

  it('跨多个筛选面板同时勾选生成合并参数', function () {
    dom = createDOM();
    const doc = dom.window.document;
    doc.querySelector('input[name="system_no"][value="HT2026-001"]').checked = true;
    doc.querySelector('input[name="supplier"][value="1"]').checked = true;
    doc.querySelector('input[name="status"][value="active"]').checked = true;

    dom.window.applyFilters();
    const url = dom.window.__lastNavigatedUrl;
    assert.ok(url.includes('system_no=HT2026-001'));
    assert.ok(url.includes('supplier=1'));
    assert.ok(url.includes('status=active'));
  });

  it('签订日期范围筛选正确包含在 URL 参数中', function () {
    dom = createDOM();
    const doc = dom.window.document;
    const fromInput = doc.querySelector('input[name="sign_date_from"]');
    const toInput = doc.querySelector('input[name="sign_date_to"]');
    fromInput.value = '2026-01-01';
    toInput.value = '2026-12-31';

    dom.window.applyFilters();
    const url = dom.window.__lastNavigatedUrl;
    assert.ok(url.includes('sign_date_from=2026-01-01'));
    assert.ok(url.includes('sign_date_to=2026-12-31'));
  });

  it('只填起始日期时只包含起始日期参数', function () {
    dom = createDOM();
    const doc = dom.window.document;
    doc.querySelector('input[name="sign_date_from"]').value = '2026-06-01';

    dom.window.applyFilters();
    const url = dom.window.__lastNavigatedUrl;
    assert.ok(url.includes('sign_date_from=2026-06-01'));
    assert.ok(!url.includes('sign_date_to'));
  });

  it('日期筛选与复选框筛选同时生效', function () {
    dom = createDOM();
    const doc = dom.window.document;
    doc.querySelector('input[name="system_no"][value="HT2026-001"]').checked = true;
    doc.querySelector('input[name="sign_date_from"]').value = '2026-01-01';

    dom.window.applyFilters();
    const url = dom.window.__lastNavigatedUrl;
    assert.ok(url.includes('system_no=HT2026-001'));
    assert.ok(url.includes('sign_date_from=2026-01-01'));
  });
});

describe('合同列表 - removeFilter 移除筛选', function () {
  let dom;

  afterEach(function () {
    if (dom) dom.window.close();
  });

  it('移除指定筛选参数后其他参数保留', function () {
    dom = createDOM('?system_no=HT2026-001&supplier=1&status=active');
    dom.window.removeFilter('supplier');

    const url = dom.window.__lastNavigatedUrl;
    assert.ok(url.includes('system_no=HT2026-001'));
    assert.ok(!url.includes('supplier'));
    assert.ok(url.includes('status=active'));
  });

  it('移除不存在的参数不报错', function () {
    dom = createDOM('?system_no=HT2026-001');
    dom.window.removeFilter('nonexistent');

    const url = dom.window.__lastNavigatedUrl;
    assert.ok(url.includes('system_no=HT2026-001'));
  });

  it('移除唯一参数后 URL 变为空查询', function () {
    dom = createDOM('?status=active');
    dom.window.removeFilter('status');

    assert.strictEqual(dom.window.__lastNavigatedUrl, '?');
  });
});

describe('合同列表 - clearAllFilters 清除所有筛选', function () {
  let dom;

  afterEach(function () {
    if (dom) dom.window.close();
  });

  it('清除所有筛选后跳转到基础路径', function () {
    dom = createDOM('?system_no=HT2026-001&supplier=1&sign_date_from=2026-01-01');
    dom.window.clearAllFilters();

    assert.strictEqual(dom.window.__lastNavigatedUrl, '/procurement/contract/list/');
  });

  it('无筛选时清除操作不报错', function () {
    dom = createDOM();
    dom.window.clearAllFilters();

    assert.strictEqual(dom.window.__lastNavigatedUrl, '/procurement/contract/list/');
  });
});

describe('合同列表 - showActiveFilters 高亮筛选图标', function () {
  let dom;

  afterEach(function () {
    if (dom) dom.window.close();
  });

  it('URL 有参数时对应筛选图标高亮', function () {
    dom = createDOM('?system_no=HT2026-001');
    dom.window.showActiveFilters();
    const doc = dom.window.document;

    const snIcon = doc.querySelector('.filter-icon[data-field="system_no"]');
    assert.ok(snIcon.classList.contains('active'));

    const supIcon = doc.querySelector('.filter-icon[data-field="supplier"]');
    assert.ok(!supIcon.classList.contains('active'));
  });

  it('多个参数时多个图标同时高亮', function () {
    dom = createDOM('?system_no=HT2026-001&status=active');
    dom.window.showActiveFilters();
    const doc = dom.window.document;

    assert.ok(doc.querySelector('.filter-icon[data-field="system_no"]').classList.contains('active'));
    assert.ok(doc.querySelector('.filter-icon[data-field="status"]').classList.contains('active'));
    assert.ok(!doc.querySelector('.filter-icon[data-field="supplier"]').classList.contains('active'));
  });

  it('签订日期范围参数高亮签订日期图标', function () {
    dom = createDOM('?sign_date_from=2026-01-01');
    dom.window.showActiveFilters();
    const doc = dom.window.document;

    const dateIcon = doc.querySelector('.filter-icon[data-field="sign_date_range"]');
    assert.ok(dateIcon.classList.contains('active'));
  });

  it('签订日期截止日期也能高亮图标', function () {
    dom = createDOM('?sign_date_to=2026-12-31');
    dom.window.showActiveFilters();
    const doc = dom.window.document;

    const dateIcon = doc.querySelector('.filter-icon[data-field="sign_date_range"]');
    assert.ok(dateIcon.classList.contains('active'));
  });

  it('无参数时所有图标不高亮', function () {
    dom = createDOM();
    dom.window.showActiveFilters();
    const doc = dom.window.document;

    doc.querySelectorAll('.filter-icon').forEach(function (icon) {
      assert.ok(!icon.classList.contains('active'), '图标 ' + icon.dataset.field + ' 不应高亮');
    });
  });

  it('参数值为空字符串时不高亮', function () {
    dom = createDOM('?system_no=');
    dom.window.showActiveFilters();
    const doc = dom.window.document;

    const snIcon = doc.querySelector('.filter-icon[data-field="system_no"]');
    assert.ok(!snIcon.classList.contains('active'));
  });
});
