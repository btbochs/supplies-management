/**
 * T4 预览页行背景色测试
 *
 * 状态类：row-needs-action（橙色）、row-error（红色）、row-excluded（灰色）
 * 任何时候最多一个状态类；处理好后无任何状态类。
 */

const assert = require('assert');
const { test, describe } = require('node:test');
const { JSDOM } = require('jsdom');
const path = require('path');
const fs = require('fs');

const materialFormatSource = fs.readFileSync(
  path.join(__dirname, '../../static/js/material_format.js'),
  'utf-8'
);

const jsSource = fs.readFileSync(
  path.join(__dirname, '../../static/planning/js/import_preview.js'),
  'utf-8'
);

const ALL_STATE_CLASSES = ['row-needs-action', 'row-error', 'row-excluded'];
const LEGACY_CLASSES = ['table-warning', 'table-danger'];

function buildRowHTML(r) {
  var ms = r.matchStatus || 'matched';
  var hasErr = r.errors ? '1' : '0';
  var hasWarn = r.warnings ? '1' : '0';
  var needsQtyConfirm = r.needsQtyConfirm ? '1' : '0';
  var needsQtyFix = r.needsQtyFix ? '1' : '0';
  var needsDateFix = r.needsDateFix ? '1' : '0';
  var needsPpFix = r.needsPpFix ? '1' : '0';
  var excl = r.excluded ? ' checked' : '';

  var matCell = '';
  if (r.errors) {
    matCell = '<span class="text-danger">' + r.errors + '</span>';
  } else if (ms === 'matched') {
    matCell = '<strong>钢管</strong>' +
      '<input type="hidden" name="select_' + r.excelRow + '" value="' + (r.matPk || 1) + '" class="selection-input" data-row="' + r.excelRow + '">';
  } else if (ms === 'needs_selection') {
    var saved = r.savedSelection ? ' selected' : '';
    matCell = '<select name="select_' + r.excelRow + '" class="form-select needs-selection" data-row="' + r.excelRow + '">' +
      '<option value="">请选择...</option>' +
      '<option value="100"' + saved + '>M100 - A</option>' +
      '<option value="101">M101 - B</option></select>';
  } else if (ms === 'unmatched') {
    var savedDisp = r.savedSelection ? '' : 'display:none;';
    var searchDisp = r.savedSelection ? 'display:none;' : '';
    matCell = '<div class="unmatched-container" data-row="' + r.excelRow + '">' +
      '<div class="unmatched-search-area" style="' + searchDisp + '">' +
      '<input type="text" class="unmatched-search-input" data-row="' + r.excelRow + '" autocomplete="off">' +
      '<div class="unmatched-dropdown" data-row="' + r.excelRow + '" style="display:none;"></div></div>' +
      '<div class="unmatched-selected-area" style="' + savedDisp + '">' +
      '<span class="unmatched-selected-display" data-row="' + r.excelRow + '"></span>' +
      '<button type="button" class="unmatched-clear-btn" data-row="' + r.excelRow + '">&times;</button></div>' +
      '<input type="hidden" name="select_' + r.excelRow + '" value="' + (r.savedSelection || '') + '" class="selection-input unmatched-input" data-row="' + r.excelRow + '"></div>';
  }

  var qtyCell = '';
  if (r.needsQtyConfirm || r.needsQtyFix) {
    qtyCell = '<input type="number" name="qty_' + r.excelRow + '" class="qty-confirm-input" data-row="' + r.excelRow + '" step="0.0001" min="0.0001" placeholder="填写数量">';
  } else {
    qtyCell = '100';
  }

  var dateCell = '';
  if (r.needsDateFix) {
    dateCell = '<input type="date" name="date_' + r.excelRow + '" class="date-fix-input" data-row="' + r.excelRow + '">';
  } else {
    dateCell = '2026-12-01';
  }

  var ppCell = '';
  if (r.needsPpFix) {
    ppCell = '<input type="radio" name="pp_' + r.excelRow + '" value="是" class="pp-radio" id="pp-yes-' + r.excelRow + '" data-row="' + r.excelRow + '">' +
      '<input type="radio" name="pp_' + r.excelRow + '" value="否" class="pp-radio" id="pp-no-' + r.excelRow + '" data-row="' + r.excelRow + '">' +
      '<select name="grade_' + r.excelRow + '" class="pp-grade-select" data-row="' + r.excelRow + '" disabled>' +
      '<option value="">请选择等级...</option><option value="GC1">GC1</option><option value="GC2">GC2</option></select>';
  } else {
    ppCell = '否';
  }

  var unitCell = r.needsQtyConfirm
    ? '<strong>千克</strong><button type="button" class="apply-suggested-qty" data-row="' + r.excelRow + '" data-suggested="2.5">采用折算值</button>'
    : '千克';

  return '<tr class="import-row" data-match-status="' + ms + '" data-excel-row="' + r.excelRow + '"' +
    ' data-has-errors="' + hasErr + '" data-has-warnings="' + hasWarn + '"' +
    ' data-needs-qty-confirm="' + needsQtyConfirm + '" data-needs-qty-fix="' + needsQtyFix + '"' +
    ' data-needs-date-fix="' + needsDateFix + '" data-needs-pp-fix="' + needsPpFix + '"' +
    ' data-excel-unit="' + (r.excelUnit || '') + '" data-excel-qty="' + (r.excelQty || '') + '"' +
    ' data-original-remark="" id="row-' + r.excelRow + '">' +
    '<td>' + r.excelRow + '</td>' +
    '<td class="material-cell">' + matCell + '</td>' +
    '<td class="qty-cell">' + qtyCell + '</td>' +
    '<td class="unit-cell">' + unitCell + '</td>' +
    '<td class="date-cell">' + dateCell + '</td>' +
    '<td>' + ppCell + '</td>' +
    '<td><span class="badge status-badge" id="status-' + r.excelRow + '" data-row="' + r.excelRow + '">已处理</span></td>' +
    '<td><input type="checkbox" name="exclude_' + r.excelRow + '" value="1" class="exclude-checkbox" data-row="' + r.excelRow + '"' + excl + '></td>' +
    '</tr>';
}

function buildPageHTML(rows) {
  var tbody = rows.map(buildRowHTML).join('');
  return '<div id="import-error-container" style="display:none;"><div id="import-error-msg"></div></div>' +
    '<div id="summary">' +
    '<span class="summary-badge" data-filter="all">总: <span id="cnt-total">' + rows.length + '</span></span>' +
    '<span class="summary-badge" data-filter="processed">已匹配: <span id="cnt-matched">0</span></span>' +
    '<span class="summary-badge" data-filter="needs_selection">需选择: <span id="cnt-needs-selection">0</span></span>' +
    '<span class="summary-badge" data-filter="unmatched">未匹配: <span id="cnt-unmatched">0</span></span>' +
    '<span class="summary-badge" data-filter="error">错误: <span id="cnt-errors">0</span></span>' +
    '<span class="summary-badge" data-filter="warning">警告: <span id="cnt-warnings">0</span></span>' +
    '<span class="summary-badge" data-filter="excluded">排除: <span id="cnt-excluded">0</span></span>' +
    '<span class="summary-badge" data-filter="needs_qty_confirm">需确认数量: <span id="cnt-needs-qty-confirm">0</span></span>' +
    '<span class="summary-badge" data-filter="needs_fix">需修正: <span id="cnt-needs-fix">0</span></span>' +
    '</div>' +
    '<button type="button" id="apply-all-suggested-btn">全部采用折算值</button>' +
    '<form id="import-confirm-form" method="post" action="/test/">' +
    '<table id="preview-table"><thead><tr><th>行号</th></tr></thead><tbody>' + tbody + '</tbody></table>' +
    '<button type="submit" id="confirm-btn">确认导入</button>' +
    '<span id="confirm-hint" style="display:none;"></span>' +
    '</form>';
}

function setup(rows, fetchMock) {
  var html = buildPageHTML(rows);
  var dom = new JSDOM('<!DOCTYPE html><html><body>' + html + '</body></html>', {
    url: 'http://localhost/',
    pretendToBeVisual: true,
    runScripts: 'dangerously',
  });
  var win = dom.window;
  win.fetch = fetchMock || function () {
    return Promise.resolve({ ok: true, json: function () { return Promise.resolve([]); } });
  };
  var script = win.document.createElement('script');
  script.textContent = materialFormatSource + '\n' + jsSource;
  win.document.head.appendChild(script);
  win.IMPORT_PREVIEW_CONFIG = {
    confirmUrl: '/test/',
    searchApiUrl: '/api/material-search/',
    unitHintUrl: '/api/import-unit-hint/',
    csrfToken: 'test',
  };
  win.ImportPreview.initImportPreview(win.document);
  return { dom: dom, win: win, doc: win.document };
}

function getStateClasses(tr) {
  var found = [];
  ALL_STATE_CLASSES.forEach(function (c) { if (tr.classList.contains(c)) found.push(c); });
  return found;
}

function hasLegacyClasses(tr) {
  return LEGACY_CLASSES.some(function (c) { return tr.classList.contains(c); });
}

// ===== 入口 1：数量输入 =====

describe('行背景色 — 数量输入', function () {
  test('初始 needs_qty_fix → row-needs-action，无旧类', function () {
    var env = setup([{ excelRow: 2, matchStatus: 'matched', needsQtyFix: true }]);
    var tr = env.doc.getElementById('row-2');
    var classes = getStateClasses(tr);
    assert.deepStrictEqual(classes, ['row-needs-action'], '应有 row-needs-action，实际: ' + classes.join(','));
    assert.strictEqual(hasLegacyClasses(tr), false, '不应有 table-warning/table-danger');
    env.dom.window.close();
  });

  test('填入合法数量后：状态类全部消失', function () {
    var env = setup([{ excelRow: 2, matchStatus: 'matched', needsQtyFix: true }]);
    var tr = env.doc.getElementById('row-2');
    var inp = env.doc.querySelector('.qty-confirm-input');
    inp.value = '5';
    inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));

    var classes = getStateClasses(tr);
    assert.deepStrictEqual(classes, [], '处理好后不应有任何状态类，实际: ' + classes.join(','));
    assert.strictEqual(hasLegacyClasses(tr), false);
    env.dom.window.close();
  });

  test('清空数量后：回到 row-needs-action', function () {
    var env = setup([{ excelRow: 2, matchStatus: 'matched', needsQtyFix: true }]);
    var tr = env.doc.getElementById('row-2');
    var inp = env.doc.querySelector('.qty-confirm-input');

    inp.value = '5';
    inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));
    assert.deepStrictEqual(getStateClasses(tr), []);

    inp.value = '';
    inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));
    assert.deepStrictEqual(getStateClasses(tr), ['row-needs-action']);
    env.dom.window.close();
  });
});

// ===== 入口 2：日期输入 =====

describe('行背景色 — 日期输入', function () {
  test('初始 needs_date_fix → row-needs-action', function () {
    var env = setup([{ excelRow: 3, matchStatus: 'matched', needsDateFix: true }]);
    var tr = env.doc.getElementById('row-3');
    assert.deepStrictEqual(getStateClasses(tr), ['row-needs-action']);
    env.dom.window.close();
  });

  test('填入日期后：状态类消失', function () {
    var env = setup([{ excelRow: 3, matchStatus: 'matched', needsDateFix: true }]);
    var tr = env.doc.getElementById('row-3');
    var inp = env.doc.querySelector('.date-fix-input');
    inp.value = '2026-12-15';
    inp.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    assert.deepStrictEqual(getStateClasses(tr), []);
    env.dom.window.close();
  });

  test('清空日期后：回到 row-needs-action', function () {
    var env = setup([{ excelRow: 3, matchStatus: 'matched', needsDateFix: true }]);
    var tr = env.doc.getElementById('row-3');
    var inp = env.doc.querySelector('.date-fix-input');
    inp.value = '2026-12-15';
    inp.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    inp.value = '';
    inp.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    assert.deepStrictEqual(getStateClasses(tr), ['row-needs-action']);
    env.dom.window.close();
  });
});

// ===== 入口 3：压力管道和等级选择 =====

describe('行背景色 — 压力管道和等级', function () {
  test('初始 needs_pp_fix → row-needs-action', function () {
    var env = setup([{ excelRow: 4, matchStatus: 'matched', needsPpFix: true }]);
    var tr = env.doc.getElementById('row-4');
    assert.deepStrictEqual(getStateClasses(tr), ['row-needs-action']);
    env.dom.window.close();
  });

  test('选"否"后：refreshRowVisuals 清除 row-needs-action', function () {
    var env = setup([{ excelRow: 4, matchStatus: 'matched', needsPpFix: true }]);
    var tr = env.doc.getElementById('row-4');
    var noRadio = env.doc.querySelector('#pp-no-4');
    noRadio.checked = true;
    noRadio.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    env.win.ImportPreview.refreshRowVisuals(tr);
    assert.deepStrictEqual(getStateClasses(tr), [], '选否后状态类应为空');
    env.dom.window.close();
  });

  test('选"是"并选等级后：refreshRowVisuals 清除 row-needs-action', function () {
    var env = setup([{ excelRow: 4, matchStatus: 'matched', needsPpFix: true }]);
    var tr = env.doc.getElementById('row-4');
    var yesRadio = env.doc.querySelector('#pp-yes-4');
    yesRadio.checked = true;
    yesRadio.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    env.win.ImportPreview.refreshRowVisuals(tr);
    assert.deepStrictEqual(getStateClasses(tr), ['row-needs-action'], '选是但未选等级仍需修正');

    var gradeSelect = env.doc.querySelector('.pp-grade-select');
    gradeSelect.disabled = false;
    gradeSelect.value = 'GC1';
    gradeSelect.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    env.win.ImportPreview.refreshRowVisuals(tr);
    assert.deepStrictEqual(getStateClasses(tr), [], '选等级后状态类应为空');
    env.dom.window.close();
  });

  test('取消选择后：refreshRowVisuals 恢复 row-needs-action', function () {
    var env = setup([{ excelRow: 4, matchStatus: 'matched', needsPpFix: true }]);
    var tr = env.doc.getElementById('row-4');
    var noRadio = env.doc.querySelector('#pp-no-4');
    noRadio.checked = true;
    noRadio.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    env.win.ImportPreview.refreshRowVisuals(tr);
    assert.deepStrictEqual(getStateClasses(tr), []);

    noRadio.checked = false;
    noRadio.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    env.win.ImportPreview.refreshRowVisuals(tr);
    assert.deepStrictEqual(getStateClasses(tr), ['row-needs-action'], '取消后应恢复 row-needs-action');
    env.dom.window.close();
  });
});

// ===== 入口 4：选择物资（下拉） =====

describe('行背景色 — 物资下拉选择', function () {
  test('初始 needs_selection 无选择 → row-needs-action', function () {
    var env = setup([{ excelRow: 5, matchStatus: 'needs_selection' }]);
    var tr = env.doc.getElementById('row-5');
    assert.deepStrictEqual(getStateClasses(tr), ['row-needs-action']);
    env.dom.window.close();
  });

  test('选择物资后：状态类消失（不调用 fetch）', function () {
    var env = setup([{ excelRow: 5, matchStatus: 'needs_selection' }], function () {
      return Promise.resolve({
        ok: true,
        json: function () {
          return Promise.resolve({ needs_qty_confirm: false, registered_unit: '千克' });
        },
      });
    });
    var tr = env.doc.getElementById('row-5');
    var sel = env.doc.querySelector('.needs-selection');
    sel.value = '100';
    sel.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    assert.deepStrictEqual(getStateClasses(tr), [], '选择后应无状态类');
    env.dom.window.close();
  });

  test('清除选择后：回到 row-needs-action', function () {
    var env = setup([{ excelRow: 5, matchStatus: 'needs_selection', savedSelection: 100 }], function () {
      return Promise.resolve({
        ok: true,
        json: function () {
          return Promise.resolve({ needs_qty_confirm: false, registered_unit: '千克' });
        },
      });
    });
    var tr = env.doc.getElementById('row-5');
    assert.deepStrictEqual(getStateClasses(tr), [], '预选后应无状态类');

    var sel = env.doc.querySelector('.needs-selection');
    sel.value = '';
    sel.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    assert.deepStrictEqual(getStateClasses(tr), ['row-needs-action']);
    env.dom.window.close();
  });
});

// ===== 入口 5：选择物资（搜索） =====

describe('行背景色 — 物资搜索选择', function () {
  test('初始 unmatched → row-error', function () {
    var env = setup([{ excelRow: 6, matchStatus: 'unmatched' }]);
    var tr = env.doc.getElementById('row-6');
    assert.deepStrictEqual(getStateClasses(tr), ['row-error']);
    env.dom.window.close();
  });

  test('搜索选中后：状态类消失', function () {
    var env = setup([{ excelRow: 6, matchStatus: 'unmatched' }], function () {
      return Promise.resolve({
        ok: true,
        json: function () {
          return Promise.resolve({ needs_qty_confirm: false, registered_unit: '千克' });
        },
      });
    });
    var tr = env.doc.getElementById('row-6');
    var material = { id: 42, code: 'M000042', name: '钢板', spec: '10mm', texture: 'Q235B', standard: 'GB 3274' };
    env.win.ImportPreview.applyUnmatchedSelection('6', material, env.doc);
    assert.deepStrictEqual(getStateClasses(tr), [], '搜索选中后应无状态类');
    env.dom.window.close();
  });

  test('清除搜索选择后：回到 row-error', function () {
    var env = setup([{ excelRow: 6, matchStatus: 'unmatched', savedSelection: 42 }], function () {
      return Promise.resolve({
        ok: true,
        json: function () {
          return Promise.resolve({ needs_qty_confirm: false, registered_unit: '千克' });
        },
      });
    });
    var tr = env.doc.getElementById('row-6');
    assert.deepStrictEqual(getStateClasses(tr), [], '预选后应无状态类');

    env.win.ImportPreview.clearUnmatchedSelection('6', env.doc);
    assert.deepStrictEqual(getStateClasses(tr), ['row-error']);
    env.dom.window.close();
  });
});

// ===== 入口 6：清除选择（通用） =====

describe('行背景色 — 清除选择后回到错误/需处理状态', function () {
  test('清除 unmatched 选择 → row-error', function () {
    var env = setup([{ excelRow: 6, matchStatus: 'unmatched', savedSelection: 42 }]);
    var tr = env.doc.getElementById('row-6');
    env.win.ImportPreview.clearUnmatchedSelection('6', env.doc);
    assert.deepStrictEqual(getStateClasses(tr), ['row-error']);
    env.dom.window.close();
  });

  test('清除 needs_selection 选择 → row-needs-action', function () {
    var env = setup([{ excelRow: 5, matchStatus: 'needs_selection', savedSelection: 100 }]);
    var tr = env.doc.getElementById('row-5');
    var sel = env.doc.querySelector('.needs-selection');
    sel.value = '';
    sel.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    assert.deepStrictEqual(getStateClasses(tr), ['row-needs-action']);
    env.dom.window.close();
  });
});

// ===== 入口 7：采用折算值 =====

describe('行背景色 — 采用折算值', function () {
  test('点击"采用折算值"后：状态类消失', function () {
    var env = setup([{ excelRow: 7, matchStatus: 'matched', needsQtyConfirm: true }]);
    var tr = env.doc.getElementById('row-7');
    assert.deepStrictEqual(getStateClasses(tr), ['row-needs-action']);

    var btn = env.doc.querySelector('.apply-suggested-qty');
    btn.click();
    assert.deepStrictEqual(getStateClasses(tr), [], '采用折算值后应无状态类');
    env.dom.window.close();
  });
});

// ===== 入口 8：全部采用折算值 =====

describe('行背景色 — 全部采用折算值', function () {
  test('点击"全部采用折算值"后：所有有折算值的行状态类消失', function () {
    var env = setup([
      { excelRow: 2, matchStatus: 'matched', needsQtyConfirm: true },
      { excelRow: 3, matchStatus: 'matched', needsQtyConfirm: true },
      { excelRow: 4, matchStatus: 'matched' },
    ]);
    var tr2 = env.doc.getElementById('row-2');
    var tr3 = env.doc.getElementById('row-3');
    assert.deepStrictEqual(getStateClasses(tr2), ['row-needs-action']);
    assert.deepStrictEqual(getStateClasses(tr3), ['row-needs-action']);

    var applyAllBtn = env.doc.getElementById('apply-all-suggested-btn');
    applyAllBtn.click();
    assert.deepStrictEqual(getStateClasses(tr2), [], '行2 处理后应无状态类');
    assert.deepStrictEqual(getStateClasses(tr3), [], '行3 处理后应无状态类');
    env.dom.window.close();
  });
});

// ===== 入口 9：勾选/取消排除 =====

describe('行背景色 — 排除', function () {
  test('勾选排除 → row-excluded（不是 row-needs-action 或 row-error）', function () {
    var env = setup([{ excelRow: 2, matchStatus: 'matched' }]);
    var tr = env.doc.getElementById('row-2');
    var cb = env.doc.querySelector('.exclude-checkbox');
    cb.checked = true;
    cb.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    assert.deepStrictEqual(getStateClasses(tr), ['row-excluded'], '排除后应只有 row-excluded');
    env.dom.window.close();
  });

  test('取消排除 → 状态类消失（回到已处理）', function () {
    var env = setup([{ excelRow: 2, matchStatus: 'matched', excluded: true }]);
    var tr = env.doc.getElementById('row-2');
    assert.deepStrictEqual(getStateClasses(tr), ['row-excluded']);

    var cb = env.doc.querySelector('.exclude-checkbox');
    cb.checked = false;
    cb.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    assert.deepStrictEqual(getStateClasses(tr), [], '取消排除后应无状态类');
    env.dom.window.close();
  });

  test('排除有错误的行 → row-excluded（不是 row-error）', function () {
    var env = setup([{ excelRow: 2, matchStatus: '', errors: '数量超长' }]);
    var tr = env.doc.getElementById('row-2');
    assert.deepStrictEqual(getStateClasses(tr), ['row-error'], '错误行初始为 row-error');

    var cb = env.doc.querySelector('.exclude-checkbox');
    cb.checked = true;
    cb.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    assert.deepStrictEqual(getStateClasses(tr), ['row-excluded'], '排除后应为 row-excluded 而非 row-error');
    env.dom.window.close();
  });
});

// ===== 入口 10：import-unit-hint 返回之后 =====

describe('行背景色 — import-unit-hint 返回之后', function () {
  test('onMaterialSelected 返回 needs_qty_confirm=false → 无状态类', async function () {
    var env = setup([{ excelRow: 8, matchStatus: 'needs_selection' }], function (url) {
      if (url.indexOf('import-unit-hint') !== -1) {
        return Promise.resolve({
          ok: true,
          json: function () {
            return Promise.resolve({ needs_qty_confirm: false, registered_unit: '千克', remark_trace: '' });
          },
        });
      }
      return Promise.resolve({ ok: true, json: function () { return Promise.resolve([]); } });
    });
    var tr = env.doc.getElementById('row-8');
    var sel = env.doc.querySelector('.needs-selection');
    sel.value = '100';
    sel.dispatchEvent(new env.win.Event('change', { bubbles: true }));

    await new Promise(function (r) { setTimeout(r, 100); });

    assert.deepStrictEqual(getStateClasses(tr), [], 'hint 返回后无状态类，实际: ' + getStateClasses(tr).join(','));
    assert.strictEqual(hasLegacyClasses(tr), false, '不应有旧类');
    env.dom.window.close();
  });

  test('onMaterialSelected 返回 needs_qty_confirm=true → row-needs-action', async function () {
    var env = setup([{ excelRow: 8, matchStatus: 'needs_selection' }], function (url) {
      if (url.indexOf('import-unit-hint') !== -1) {
        return Promise.resolve({
          ok: true,
          json: function () {
            return Promise.resolve({
              needs_qty_confirm: true,
              registered_unit: '千克',
              hint: '表格：100 米 → 千克',
              suggested_qty: '2.5',
              remark_trace: '表格原值：100 米',
            });
          },
        });
      }
      return Promise.resolve({ ok: true, json: function () { return Promise.resolve([]); } });
    });
    var tr = env.doc.getElementById('row-8');
    var sel = env.doc.querySelector('.needs-selection');
    sel.value = '100';
    sel.dispatchEvent(new env.win.Event('change', { bubbles: true }));

    await new Promise(function (r) { setTimeout(r, 100); });

    assert.deepStrictEqual(getStateClasses(tr), ['row-needs-action'], 'hint 返回 needs_qty_confirm 后应有 row-needs-action');
    env.dom.window.close();
  });

  test('更换物资后 hint 返回无折算 → 旧状态类被清除', async function () {
    var env = setup([{ excelRow: 8, matchStatus: 'needs_selection' }], function (url) {
      if (url.indexOf('import-unit-hint') !== -1) {
        return Promise.resolve({
          ok: true,
          json: function () {
            return Promise.resolve({ needs_qty_confirm: false, registered_unit: '千克', remark_trace: '' });
          },
        });
      }
      return Promise.resolve({ ok: true, json: function () { return Promise.resolve([]); } });
    });
    var tr = env.doc.getElementById('row-8');

    tr.classList.add('table-warning');
    tr.classList.add('row-needs-action');

    var sel = env.doc.querySelector('.needs-selection');
    sel.value = '100';
    sel.dispatchEvent(new env.win.Event('change', { bubbles: true }));

    await new Promise(function (r) { setTimeout(r, 100); });

    assert.strictEqual(tr.classList.contains('table-warning'), false, '旧类 table-warning 应被清除');
    assert.strictEqual(tr.classList.contains('row-needs-action'), false, 'row-needs-action 应被清除（已处理）');
    assert.deepStrictEqual(getStateClasses(tr), [], '应无任何状态类');
    env.dom.window.close();
  });
});

// ===== 状态类互斥 =====

describe('行背景色 — 状态类互斥（任何时候最多一个）', function () {
  test('同时有 row-needs-action 和 row-error 的情况不会出现', function () {
    var env = setup([{ excelRow: 2, matchStatus: 'matched', needsQtyFix: true }]);
    var tr = env.doc.getElementById('row-2');
    var classes = getStateClasses(tr);
    assert.ok(classes.length <= 1, '状态类数量应 <= 1，实际: ' + classes.length + ' (' + classes.join(',') + ')');
    env.dom.window.close();
  });

  test('服务端渲染旧类在 initImportPreview 后被清除', function () {
    var html = buildPageHTML([{ excelRow: 2, matchStatus: 'matched' }]);
    html = html.replace('class="import-row"', 'class="import-row table-warning"');
    var dom = new JSDOM('<!DOCTYPE html><html><body>' + html + '</body></html>', {
      url: 'http://localhost/',
      pretendToBeVisual: true,
      runScripts: 'dangerously',
    });
    var win = dom.window;
    win.fetch = function () {
      return Promise.resolve({ ok: true, json: function () { return Promise.resolve([]); } });
    };
    var script = win.document.createElement('script');
    script.textContent = materialFormatSource + '\n' + jsSource;
    win.document.head.appendChild(script);
    win.IMPORT_PREVIEW_CONFIG = { confirmUrl: '/test/', searchApiUrl: '/api/', csrfToken: 'test' };
    win.ImportPreview.initImportPreview(win.document);

    var tr = win.document.getElementById('row-2');
    assert.strictEqual(tr.classList.contains('table-warning'), false, 'table-warning 应被清除');
    assert.strictEqual(tr.classList.contains('table-danger'), false, 'table-danger 应被清除');
    assert.deepStrictEqual(getStateClasses(tr), [], '已处理行应无状态类');
    dom.window.close();
  });
});
