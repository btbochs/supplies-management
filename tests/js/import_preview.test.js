/**
 * T4: 导入预览页交互测试（jsdom）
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

function createPreviewDOM(rows) {
  var tbody = '';
  rows.forEach(function (r) {
    var matchStatus = r.matchStatus || 'matched';
    var hasErrors = r.errors ? '1' : '0';
    var hasWarnings = r.warnings ? '1' : '0';
    var statusText = '已处理';
    var statusClass = 'bg-success';
    var rowClass = 'import-row';

    var materialCell = '';
    if (r.errors) {
      statusText = '错误';
      statusClass = 'bg-danger';
      rowClass += ' table-danger';
      materialCell = '<span class="text-danger">' + r.errors + '</span>';
    } else if (matchStatus === 'matched') {
      materialCell =
        '<strong>无缝钢管</strong> Φ159×6 20 GB/T 8163-2018' +
        '<input type="hidden" name="select_' + r.excelRow + '" value="' + (r.materialPk || 1) + '" class="selection-input" data-row="' + r.excelRow + '">';
    } else if (matchStatus === 'needs_selection') {
      statusText = '需选择';
      statusClass = 'bg-warning text-dark';
      rowClass += ' table-warning';
      var selectedAttr = r.savedSelection ? ' selected' : '';
      materialCell =
        '<div class="needs-selection-container">' +
        '<select name="select_' + r.excelRow + '" class="form-select needs-selection" data-row="' + r.excelRow + '">' +
        '<option value="">请选择物资...</option>' +
        '<option value="100"' + selectedAttr + '>M000100 - 钢管 A</option>' +
        '<option value="101">M000101 - 钢管 B</option>' +
        '</select></div>';
    } else if (matchStatus === 'needs_unit_selection') {
      statusText = '需选择';
      statusClass = 'bg-warning text-dark';
      rowClass += ' table-warning';
      materialCell =
        '<strong>无缝钢管</strong> Φ159×6 20 GB/T 8163-2018' +
        '<input type="hidden" name="select_' + r.excelRow + '" value="' + (r.materialPk || 1) + '" class="selection-input" data-row="' + r.excelRow + '">';
    } else if (matchStatus === 'unmatched') {
      statusText = '未匹配';
      statusClass = 'bg-danger';
      rowClass += ' table-danger';
      var savedDisplay = r.savedSelection ? '' : 'display:none;';
      var searchDisplay = r.savedSelection ? 'display:none;' : '';
      materialCell =
        '<div class="unmatched-container" data-row="' + r.excelRow + '">' +
        '<em class="text-danger unmatched-hint">未匹配到物资</em>' +
        '<div class="unmatched-search-area" style="' + searchDisplay + '">' +
        '<input type="text" class="unmatched-search-input" data-row="' + r.excelRow + '" autocomplete="off">' +
        '<div class="unmatched-dropdown" data-row="' + r.excelRow + '" style="display:none;"></div>' +
        '</div>' +
        '<div class="unmatched-selected-area" style="' + savedDisplay + '">' +
        '<span class="text-success unmatched-selected-display" data-row="' + r.excelRow + '">已选择物资 #' + (r.savedSelection || '') + '</span>' +
        '<button type="button" class="unmatched-clear-btn" data-row="' + r.excelRow + '">&times;</button>' +
        '</div>' +
        '<input type="hidden" name="select_' + r.excelRow + '" value="' + (r.savedSelection || '') + '" class="selection-input unmatched-input" data-row="' + r.excelRow + '">' +
        '</div>';
    }

    var excludeChecked = r.excluded ? ' checked' : '';
    var unitCell = '';
    if (matchStatus === 'needs_unit_selection') {
      unitCell = '<select name="unit_' + r.excelRow + '" class="form-select form-select-sm unit-selection" data-row="' + r.excelRow + '">' +
        '<option value="">请选择单位...</option>' +
        '<option value="米">米</option>' +
        '<option value="千克">千克</option>' +
        '</select>' +
        '<small class="text-warning d-block">数量不会换算</small>';
    } else {
      unitCell = '米';
    }
    var needsQtyConfirm = r.needsQtyConfirm ? '1' : '0';
    var needsQtyFix = r.needsQtyFix ? '1' : '0';
    var needsDateFix = r.needsDateFix ? '1' : '0';
    var needsPpFix = r.needsPpFix ? '1' : '0';

    var qtyCell = '';
    if (r.needsQtyConfirm) {
      qtyCell = '<input type="number" name="qty_' + r.excelRow + '" class="form-control form-control-sm mt-1 qty-confirm-input" data-row="' + r.excelRow + '" step="0.0001" min="0.0001" placeholder="填写数量">';
    } else if (r.needsQtyFix) {
      qtyCell = '<small class="text-warning d-block">数量有误，请重新填写</small>' +
        '<input type="number" name="qty_' + r.excelRow + '" class="form-control form-control-sm mt-1 qty-fix-input" data-row="' + r.excelRow + '" step="0.0001" min="0.0001" placeholder="填写数量">';
    } else {
      qtyCell = '100';
    }

    var dateCell = '';
    if (r.needsDateFix) {
      dateCell = '<small class="text-warning d-block">原值：abc</small>' +
        '<input type="date" name="date_' + r.excelRow + '" class="form-control form-control-sm date-fix-input" data-row="' + r.excelRow + '">';
    } else {
      dateCell = '2026-12-01';
    }

    var ppCell = '';
    if (r.needsPpFix) {
      ppCell = '<div class="pp-fix-area" data-row="' + r.excelRow + '">' +
        '<small class="text-warning d-block">原值：压力管道=abc，等级=</small>' +
        '<div class="btn-group btn-group-sm mt-1" role="group">' +
        '<input type="radio" name="pp_' + r.excelRow + '" value="是" class="btn-check pp-radio" id="pp-yes-' + r.excelRow + '" data-row="' + r.excelRow + '" autocomplete="off">' +
        '<label class="btn btn-outline-danger" for="pp-yes-' + r.excelRow + '">是</label>' +
        '<input type="radio" name="pp_' + r.excelRow + '" value="否" class="btn-check pp-radio" id="pp-no-' + r.excelRow + '" data-row="' + r.excelRow + '" autocomplete="off">' +
        '<label class="btn btn-outline-secondary" for="pp-no-' + r.excelRow + '">否</label>' +
        '</div>' +
        '<select name="grade_' + r.excelRow + '" class="form-select form-select-sm mt-1 pp-grade-select" data-row="' + r.excelRow + '" disabled>' +
        '<option value="">请选择等级...</option>' +
        '<option value="GC1" data-docs="合格证">GC1</option>' +
        '<option value="GC2" data-docs="">GC2</option>' +
        '</select></div>';
    } else {
      ppCell = '否';
    }

    tbody +=
      '<tr class="' + rowClass + '" data-match-status="' + matchStatus + '" data-excel-row="' + r.excelRow + '" data-has-errors="' + hasErrors + '" data-has-warnings="' + hasWarnings + '" data-needs-qty-confirm="' + needsQtyConfirm + '" data-needs-qty-fix="' + needsQtyFix + '" data-needs-date-fix="' + needsDateFix + '" data-needs-pp-fix="' + needsPpFix + '" id="row-' + r.excelRow + '">' +
      '<td>' + r.excelRow + '</td>' +
      '<td class="material-cell">' + materialCell + '</td>' +
      '<td class="qty-cell">' + qtyCell + '</td><td class="unit-cell">' + unitCell + '</td><td class="date-cell">' + dateCell + '</td><td>' + ppCell + '</td>' +
      '<td><span class="badge status-badge ' + statusClass + '" id="status-' + r.excelRow + '" data-row="' + r.excelRow + '">' + statusText + '</span>' +
      (r.warnings ? '<br><small class="text-warning">' + r.warnings + '</small>' : '') +
      '</td>' +
      '<td><div class="form-check"><input type="checkbox" name="exclude_' + r.excelRow + '" value="1" class="form-check-input exclude-checkbox" data-row="' + r.excelRow + '"' + excludeChecked + '><label class="form-check-label">排除</label></div></td>' +
      '</tr>';
  });

  return (
    '<div id="import-error-container" style="display:none;"><div id="import-error-msg"></div></div>' +
    '<div id="summary">' +
    '<span class="badge summary-badge" data-filter="all">总行数: <span id="cnt-total">' + rows.length + '</span></span>' +
    '<span class="badge summary-badge" data-filter="processed">已匹配: <span id="cnt-matched">0</span></span>' +
    '<span class="badge summary-badge" data-filter="needs_selection">需选择: <span id="cnt-needs-selection">0</span></span>' +
    '<span class="badge summary-badge" data-filter="unmatched">未匹配: <span id="cnt-unmatched">0</span></span>' +
    '<span class="badge summary-badge" data-filter="error">错误: <span id="cnt-errors">0</span></span>' +
    '<span class="badge summary-badge" data-filter="warning">警告: <span id="cnt-warnings">0</span></span>' +
    '<span class="badge summary-badge" data-filter="excluded">排除: <span id="cnt-excluded">0</span></span>' +
    '<span class="badge summary-badge" data-filter="needs_qty_confirm">需确认数量: <span id="cnt-needs-qty-confirm">0</span></span>' +
    '<span class="badge summary-badge" data-filter="needs_fix">需修正: <span id="cnt-needs-fix">0</span></span>' +
    '</div>' +
    '<form id="import-confirm-form" method="post" action="/planning/import/confirm/test/">' +
    '<input type="hidden" name="csrfmiddlewaretoken" value="test-token">' +
    '<table id="preview-table"><thead><tr><th>行号</th></tr></thead><tbody>' + tbody + '</tbody></table>' +
    '<button type="submit" id="confirm-btn">确认导入</button>' +
    '<span id="confirm-hint" style="display:none;"></span>' +
    '</form>'
  );
}

function setupDOM(rows) {
  var dom = new JSDOM('<!DOCTYPE html><html><body>' + createPreviewDOM(rows) + '</body></html>', {
    url: 'http://localhost/',
    pretendToBeVisual: true,
    runScripts: 'dangerously',
  });
  var win = dom.window;

  // mock fetch
  win.fetch = function () {
    return Promise.resolve({
      ok: true,
      json: function () { return Promise.resolve([]); },
    });
  };

  // Inject JS
  var script = win.document.createElement('script');
  script.textContent = materialFormatSource + '\n' + jsSource;
  win.document.head.appendChild(script);

  // Set config
  win.IMPORT_PREVIEW_CONFIG = {
    confirmUrl: '/planning/import/confirm/test/',
    searchApiUrl: '/planning/api/material-search/',
    csrfToken: 'test-token',
  };

  // Initialize
  var IP = win.ImportPreview;
  assert(IP, 'ImportPreview should be defined');
  IP.initImportPreview(win.document);
  return { dom: dom, win: win, document: win.document };
}

// ===== 纯函数测试 =====

describe('纯函数', function () {
  var mod = eval(materialFormatSource + '\n' + jsSource + '; module.exports;');

  test('computeRowStatus: matched → processed', function () {
    assert.strictEqual(mod.computeRowStatus({ matchStatus: 'matched', hasErrors: false, hasWarnings: false, isExcluded: false, hasSelection: true }), 'processed');
  });

  test('computeRowStatus: needs_selection 无选择 → needs_selection', function () {
    assert.strictEqual(mod.computeRowStatus({ matchStatus: 'needs_selection', hasErrors: false, hasWarnings: false, isExcluded: false, hasSelection: false }), 'needs_selection');
  });

  test('computeRowStatus: needs_selection 有选择 → processed', function () {
    assert.strictEqual(mod.computeRowStatus({ matchStatus: 'needs_selection', hasErrors: false, hasWarnings: false, isExcluded: false, hasSelection: true }), 'processed');
  });

  test('computeRowStatus: unmatched 无选择 → unmatched', function () {
    assert.strictEqual(mod.computeRowStatus({ matchStatus: 'unmatched', hasErrors: false, hasWarnings: false, isExcluded: false, hasSelection: false }), 'unmatched');
  });

  test('computeRowStatus: unmatched 有选择 → processed', function () {
    assert.strictEqual(mod.computeRowStatus({ matchStatus: 'unmatched', hasErrors: false, hasWarnings: false, isExcluded: false, hasSelection: true }), 'processed');
  });

  test('computeRowStatus: error → error', function () {
    assert.strictEqual(mod.computeRowStatus({ matchStatus: '', hasErrors: true, hasWarnings: false, isExcluded: false, hasSelection: false }), 'error');
  });

  test('computeRowStatus: 排除优先', function () {
    assert.strictEqual(mod.computeRowStatus({ matchStatus: 'needs_selection', hasErrors: false, hasWarnings: false, isExcluded: true, hasSelection: false }), 'excluded');
  });

  test('computeRowStatus: 错误行排除 → excluded', function () {
    assert.strictEqual(mod.computeRowStatus({ matchStatus: '', hasErrors: true, hasWarnings: false, isExcluded: true, hasSelection: false }), 'excluded');
  });

  test('computeSummary: 混合状态正确计数', function () {
    var statuses = ['processed', 'processed', 'needs_selection', 'unmatched', 'error', 'excluded'];
    var warnings = [true, false, false, false, true, false];
    var s = mod.computeSummary(statuses, warnings);
    assert.strictEqual(s.total, 6);
    assert.strictEqual(s.matched, 2);
    assert.strictEqual(s.needsSelection, 1);
    assert.strictEqual(s.unmatched, 1);
    assert.strictEqual(s.errors, 1);
    assert.strictEqual(s.warnings, 2);
    assert.strictEqual(s.excluded, 1);
  });

  test('computeSummary: 无警告数组时 warnings=0', function () {
    var s = mod.computeSummary(['processed'], null);
    assert.strictEqual(s.warnings, 0);
  });

  test('canConfirm: 全部处理 → ok', function () {
    assert.deepStrictEqual(mod.canConfirm({ matched: 5, needsSelection: 0, unmatched: 0, errors: 0, excluded: 1, warnings: 0, total: 6 }), { ok: true, message: '' });
  });

  test('canConfirm: 有需选择 → not ok', function () {
    var r = mod.canConfirm({ matched: 3, needsSelection: 2, unmatched: 0, errors: 0, excluded: 0, warnings: 0, total: 5 });
    assert.strictEqual(r.ok, false);
    assert.ok(r.message.indexOf('2') !== -1);
    assert.ok(r.message.indexOf('需选择') !== -1);
  });

  test('canConfirm: 有未匹配 → not ok', function () {
    var r = mod.canConfirm({ matched: 3, needsSelection: 0, unmatched: 1, errors: 0, excluded: 0, warnings: 0, total: 4 });
    assert.strictEqual(r.ok, false);
    assert.ok(r.message.indexOf('未匹配') !== -1);
  });

  test('canConfirm: 有错误行未排除 → not ok', function () {
    var r = mod.canConfirm({ matched: 3, needsSelection: 0, unmatched: 0, errors: 2, excluded: 0, warnings: 0, total: 5 });
    assert.strictEqual(r.ok, false);
    assert.ok(r.message.indexOf('错误') !== -1);
  });

  test('canConfirm: 错误行已排除 → ok', function () {
    var r = mod.canConfirm({ matched: 3, needsSelection: 0, unmatched: 0, errors: 0, excluded: 2, warnings: 0, total: 5 });
    assert.strictEqual(r.ok, true);
  });

  test('formatMaterialDisplay: 正确拼接', function () {
    var s = mod.formatMaterialDisplay({ code: 'M000001', name: '无缝钢管', spec: 'Φ159×6', texture: '20', standard: 'GB/T 8163-2018' });
    assert.ok(s.indexOf('M000001') !== -1);
    assert.ok(s.indexOf('无缝钢管') !== -1);
    assert.ok(s.indexOf('Φ159×6') !== -1);
  });

  test('formatMaterialDisplay: 空字段不出现', function () {
    var s = mod.formatMaterialDisplay({ code: 'M000001', name: '钢管', spec: '', texture: '', standard: '' });
    assert.strictEqual(s, 'M000001 钢管');
  });
});

// ===== DOM 测试 =====

describe('DOM: 需选择下拉', function () {
  test('选择物资后状态变已处理，汇总更新', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'needs_selection' },
    ]);
    var sel = env.document.querySelector('.needs-selection');
    sel.value = '100';
    sel.dispatchEvent(new env.win.Event('change'));

    var badge = env.document.getElementById('status-3');
    assert.strictEqual(badge.textContent, '已处理');
    assert.ok(badge.classList.contains('bg-success'));

    var cnt = env.document.getElementById('cnt-needs-selection');
    assert.strictEqual(cnt.textContent, '0');
    var matched = env.document.getElementById('cnt-matched');
    assert.strictEqual(matched.textContent, '2');

    env.dom.window.close();
  });

  test('选回空白项恢复需选择状态', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'needs_selection', savedSelection: 100 },
    ]);
    var sel = env.document.querySelector('.needs-selection');
    assert.strictEqual(sel.value, '100');

    sel.value = '';
    sel.dispatchEvent(new env.win.Event('change'));

    var badge = env.document.getElementById('status-2');
    assert.strictEqual(badge.textContent, '需选择');

    env.dom.window.close();
  });
});

describe('DOM: 单位选择', function () {
  test('needs_unit_selection 选择单位后状态变已处理', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'needs_unit_selection' },
    ]);
    var sel = env.document.querySelector('.unit-selection');
    assert.ok(sel, 'unit selection dropdown should exist');
    
    sel.value = '米';
    sel.dispatchEvent(new env.win.Event('change'));

    var badge = env.document.getElementById('status-3');
    assert.strictEqual(badge.textContent, '已处理');
    assert.ok(badge.classList.contains('bg-success'));

    env.dom.window.close();
  });

  test('needs_unit_selection 未选择单位时确认按钮禁用', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'needs_unit_selection' },
    ]);
    var btn = env.document.getElementById('confirm-btn');
    assert.strictEqual(btn.disabled, true);

    var hint = env.document.getElementById('confirm-hint');
    assert.notStrictEqual(hint.style.display, 'none');
    assert.ok(hint.textContent.indexOf('需选择') !== -1);

    env.dom.window.close();
  });
});

describe('DOM: 重复文件确认', function () {
  test('有重复文件时未勾选确认则按钮禁用', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
    ]);
    env.win.IMPORT_PREVIEW_CONFIG.hasDuplicate = true;
    
    // Add duplicate banner and checkbox
    var banner = env.document.createElement('div');
    banner.id = 'duplicate-banner';
    banner.innerHTML = '<input type="checkbox" id="confirm-duplicate-checkbox">确认重复导入';
    env.document.body.insertBefore(banner, env.document.getElementById('import-confirm-form'));
    
    env.win.ImportPreview.initImportPreview(env.document);
    
    var btn = env.document.getElementById('confirm-btn');
    assert.strictEqual(btn.disabled, true);

    var hint = env.document.getElementById('confirm-hint');
    assert.ok(hint.textContent.indexOf('确认重复导入') !== -1);

    env.dom.window.close();
  });

  test('勾选确认重复后按钮启用', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
    ]);
    env.win.IMPORT_PREVIEW_CONFIG.hasDuplicate = true;
    
    // Add duplicate banner and checkbox
    var banner = env.document.createElement('div');
    banner.id = 'duplicate-banner';
    banner.innerHTML = '<input type="checkbox" id="confirm-duplicate-checkbox">确认重复导入';
    env.document.body.insertBefore(banner, env.document.getElementById('import-confirm-form'));
    
    env.win.ImportPreview.initImportPreview(env.document);
    
    var cb = env.document.getElementById('confirm-duplicate-checkbox');
    cb.checked = true;
    cb.dispatchEvent(new env.win.Event('change'));

    var btn = env.document.getElementById('confirm-btn');
    assert.strictEqual(btn.disabled, false);

    env.dom.window.close();
  });

  test('重复确认复选框有 name 属性，FormData 包含其值', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
    ]);
    env.win.IMPORT_PREVIEW_CONFIG.hasDuplicate = true;

    var form = env.document.getElementById('import-confirm-form');
    var banner = env.document.createElement('div');
    banner.id = 'duplicate-banner';
    banner.innerHTML = '<input type="checkbox" id="confirm-duplicate-checkbox" name="confirm_duplicate" value="1">确认重复导入';
    form.insertBefore(banner, form.firstChild);

    env.win.ImportPreview.initImportPreview(env.document);

    var cb = env.document.getElementById('confirm-duplicate-checkbox');
    assert.strictEqual(cb.getAttribute('name'), 'confirm_duplicate', 'checkbox 必须有 name="confirm_duplicate"');

    cb.checked = true;
    cb.dispatchEvent(new env.win.Event('change'));

    var fd = new env.win.FormData(form);
    assert.strictEqual(fd.get('confirm_duplicate'), '1', '勾选时 FormData 应包含 confirm_duplicate=1');

    cb.checked = false;
    fd = new env.win.FormData(form);
    assert.strictEqual(fd.get('confirm_duplicate'), null, '未勾选时 FormData 不应包含 confirm_duplicate');

    env.dom.window.close();
  });
});

describe('DOM: 排除复选框', function () {
  test('勾选排除后行置灰，状态变已排除', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'matched' },
    ]);
    var cb = env.document.querySelectorAll('.exclude-checkbox')[1];
    cb.checked = true;
    cb.dispatchEvent(new env.win.Event('change'));

    var tr = env.document.getElementById('row-3');
    assert.strictEqual(tr.classList.contains('row-excluded'), true);
    var badge = env.document.getElementById('status-3');
    assert.strictEqual(badge.textContent, '已排除');

    env.dom.window.close();
  });

  test('取消排除恢复', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched', excluded: true },
    ]);
    var cb = env.document.querySelector('.exclude-checkbox');
    assert.strictEqual(cb.checked, true);

    cb.checked = false;
    cb.dispatchEvent(new env.win.Event('change'));

    var tr = env.document.getElementById('row-2');
    assert.strictEqual(tr.classList.contains('row-excluded'), false);

    env.dom.window.close();
  });

  test('排除后汇总更新', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'matched' },
    ]);
    var cb = env.document.querySelectorAll('.exclude-checkbox')[0];
    cb.checked = true;
    cb.dispatchEvent(new env.win.Event('change'));

    var cnt = env.document.getElementById('cnt-excluded');
    assert.strictEqual(cnt.textContent, '1');
    var matched = env.document.getElementById('cnt-matched');
    assert.strictEqual(matched.textContent, '1');

    env.dom.window.close();
  });
});

describe('DOM: 未匹配搜索选择', function () {
  test('选中搜索结果后 hidden input 写入，状态变已处理', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'unmatched' },
    ]);
    var material = { id: 42, code: 'M000042', name: '钢板', spec: '10mm', texture: 'Q235B', standard: 'GB/T 3274-2017' };
    env.win.ImportPreview.applyUnmatchedSelection('2', material, env.document);

    var hiddenInput = env.document.querySelector('.unmatched-input');
    assert.strictEqual(hiddenInput.value, '42');

    var badge = env.document.getElementById('status-2');
    assert.strictEqual(badge.textContent, '已处理');

    var selectedArea = env.document.querySelector('.unmatched-selected-area');
    assert.notStrictEqual(selectedArea.style.display, 'none');

    env.dom.window.close();
  });

  test('清除选择后回到未匹配状态', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'unmatched', savedSelection: 42 },
    ]);
    env.win.ImportPreview.clearUnmatchedSelection('2', env.document);

    var hiddenInput = env.document.querySelector('.unmatched-input');
    assert.strictEqual(hiddenInput.value, '');

    var badge = env.document.getElementById('status-2');
    assert.strictEqual(badge.textContent, '未匹配');

    var searchArea = env.document.querySelector('.unmatched-search-area');
    assert.notStrictEqual(searchArea.style.display, 'none');

    env.dom.window.close();
  });

  test('清除按钮点击触发清除', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'unmatched', savedSelection: 42 },
    ]);
    var btn = env.document.querySelector('.unmatched-clear-btn');
    btn.click();

    var hiddenInput = env.document.querySelector('.unmatched-input');
    assert.strictEqual(hiddenInput.value, '');

    env.dom.window.close();
  });
});

describe('DOM: 汇总条点击筛选', function () {
  test('点击需选择只显示需选择行', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'needs_selection' },
      { excelRow: 4, matchStatus: 'matched' },
    ]);
    var badge = env.document.querySelector('[data-filter="needs_selection"]');
    badge.click();

    var row2 = env.document.getElementById('row-2');
    var row3 = env.document.getElementById('row-3');
    var row4 = env.document.getElementById('row-4');
    assert.strictEqual(row2.style.display, 'none');
    assert.notStrictEqual(row3.style.display, 'none');
    assert.strictEqual(row4.style.display, 'none');

    env.dom.window.close();
  });

  test('再点恢复全部', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'needs_selection' },
    ]);
    var badge = env.document.querySelector('[data-filter="needs_selection"]');
    badge.click();
    badge.click();

    var row2 = env.document.getElementById('row-2');
    var row3 = env.document.getElementById('row-3');
    assert.notStrictEqual(row2.style.display, 'none');
    assert.notStrictEqual(row3.style.display, 'none');

    env.dom.window.close();
  });
});

describe('DOM: 确认按钮状态', function () {
  test('有未处理行时 disabled', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'needs_selection' },
    ]);
    var btn = env.document.getElementById('confirm-btn');
    assert.strictEqual(btn.disabled, true);

    var hint = env.document.getElementById('confirm-hint');
    assert.notStrictEqual(hint.style.display, 'none');

    env.dom.window.close();
  });

  test('所有行处理完 enabled', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'needs_selection', savedSelection: 100 },
    ]);
    var btn = env.document.getElementById('confirm-btn');
    assert.strictEqual(btn.disabled, false);

    env.dom.window.close();
  });

  test('错误行未排除时 disabled', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: '', errors: '数量不是有效数字' },
    ]);
    var btn = env.document.getElementById('confirm-btn');
    assert.strictEqual(btn.disabled, true);

    env.dom.window.close();
  });

  test('错误行已排除后可以确认', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: '', errors: '数量不是有效数字', excluded: true },
    ]);
    var btn = env.document.getElementById('confirm-btn');
    assert.strictEqual(btn.disabled, false);

    env.dom.window.close();
  });
});

describe('DOM: 搜索下拉键盘操作', function () {
  test('↑↓ 选择，Enter 确认', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'unmatched' },
    ]);
    var input = env.document.querySelector('.unmatched-search-input');

    var results = [
      { id: 1, code: 'M001', name: 'A', spec: '', texture: '', standard: '' },
      { id: 2, code: 'M002', name: 'B', spec: '', texture: '', standard: '' },
    ];
    env.win.ImportPreview.showSearchDropdown(input, results);

    // ArrowDown
    input.dispatchEvent(new env.win.KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true }));
    input.dispatchEvent(new env.win.KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true }));
    // Enter should select the second item
    input.dispatchEvent(new env.win.KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));

    var hiddenInput = env.document.querySelector('.unmatched-input');
    assert.strictEqual(hiddenInput.value, '2');

    env.dom.window.close();
  });

  test('Escape 关闭下拉', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'unmatched' },
    ]);
    var input = env.document.querySelector('.unmatched-search-input');
    var results = [{ id: 1, code: 'M001', name: 'A', spec: '', texture: '', standard: '' }];
    env.win.ImportPreview.showSearchDropdown(input, results);

    input.dispatchEvent(new env.win.KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));

    var dd = env.document.querySelector('.unmatched-dropdown');
    assert.strictEqual(dd.style.display, 'none');

    env.dom.window.close();
  });
});

describe('DOM: 确认请求失败保留选择', function () {
  test('服务端返回 400 时页面显示原因，选择不丢失', async function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'needs_selection', savedSelection: 100 },
      { excelRow: 4, matchStatus: '', errors: '数量错误', excluded: true },
    ]);

    // Mock fetch to return error (all client checks pass since error row is excluded)
    env.win.fetch = function () {
      return Promise.resolve({
        ok: false,
        status: 400,
        json: function () {
          return Promise.resolve({ ok: false, error: '导入数据已过期，请重新上传' });
        },
      });
    };

    var form = env.document.getElementById('import-confirm-form');
    form.dispatchEvent(new env.win.Event('submit', { bubbles: true, cancelable: true }));

    await new Promise(function (resolve) { setTimeout(resolve, 200); });

    var errContainer = env.document.getElementById('import-error-container');
    assert.notStrictEqual(errContainer.style.display, 'none');
    var errMsg = env.document.getElementById('import-error-msg');
    assert.ok(errMsg.textContent.indexOf('过期') !== -1);

    // Selection still present
    var sel = env.document.querySelector('.needs-selection');
    assert.strictEqual(sel.value, '100');

    // Exclusion still present (third checkbox, for error row)
    var cb = env.document.querySelectorAll('.exclude-checkbox')[2];
    assert.strictEqual(cb.checked, true);

    // Button re-enabled
    var btn = env.document.getElementById('confirm-btn');
    assert.strictEqual(btn.disabled, false); // All rows are processed/excluded
    assert.strictEqual(btn.textContent, '确认导入');

    env.dom.window.close();
  });
});

describe('DOM: fetch 返回非 JSON（如 HTML 500）时友好提示', function () {
  test('页面显示友好错误信息，不显示 JSON 解析原始报错，选择不丢失', async function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'needs_selection', savedSelection: 100 },
      { excelRow: 4, matchStatus: '', errors: '数量错误', excluded: true },
    ]);

    // Mock fetch to return non-JSON HTML (like Django 500 error page)
    env.win.fetch = function () {
      return Promise.resolve({
        ok: false,
        status: 500,
        headers: { get: function () { return 'text/html'; } },
        text: function () {
          return Promise.resolve('<html><body><h1>Server Error (500)</h1></body></html>');
        },
        json: function () {
          return Promise.reject(new SyntaxError('Unexpected token \'<\', "<!DOCTYPE "... is not valid JSON'));
        },
      });
    };

    var form = env.document.getElementById('import-confirm-form');
    form.dispatchEvent(new env.win.Event('submit', { bubbles: true, cancelable: true }));

    await new Promise(function (resolve) { setTimeout(resolve, 300); });

    var errContainer = env.document.getElementById('import-error-container');
    assert.notStrictEqual(errContainer.style.display, 'none', '错误容器应显示');
    var errMsg = env.document.getElementById('import-error-msg');
    var msgText = errMsg.textContent;
    assert.ok(msgText.indexOf('HTTP 500') !== -1 || msgText.indexOf('服务器') !== -1,
      '错误消息应包含 HTTP 500 或"服务器"提示，实际: ' + msgText);
    assert.ok(msgText.indexOf('Unexpected token') === -1,
      '不应显示 JSON 解析原始报错，实际: ' + msgText);
    assert.ok(msgText.indexOf('网络错误') === -1,
      '不应显示"网络错误"，实际: ' + msgText);

    // Selection still present
    var sel = env.document.querySelector('.needs-selection');
    assert.strictEqual(sel.value, '100', '选择不丢失');

    // Exclusion still present
    var cb = env.document.querySelectorAll('.exclude-checkbox')[2];
    assert.strictEqual(cb.checked, true, '排除勾选不丢失');

    // Button re-enabled
    var btn = env.document.getElementById('confirm-btn');
    assert.strictEqual(btn.disabled, false, '确认按钮应恢复可用');
    assert.strictEqual(btn.textContent, '确认导入', '确认按钮文字应恢复');

    env.dom.window.close();
  });
});

describe('DOM: 搜索 API 失败', function () {
  test('API 返回错误时回调传入 err', async function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'unmatched' },
    ]);

    env.win.fetch = function () {
      return Promise.resolve({
        ok: false,
        status: 500,
        json: function () {
          return Promise.resolve({});
        },
      });
    };

    env.win.eval('fetchSearchResults("test", function(err, results) { window._searchCbResult = { hasErr: err !== null, len: results.length }; })');

    await new Promise(function (resolve) { setTimeout(resolve, 200); });

    var result = env.win._searchCbResult;
    assert.ok(result, 'callback should have been called');
    assert.strictEqual(result.hasErr, true);
    assert.strictEqual(result.len, 0);

    env.dom.window.close();
  });
});

describe('DOM: 警告计数', function () {
  test('有警告的行计入 warnings 汇总', function () {
    var env = setupDOM([
      { excelRow: 2, matchStatus: 'matched', warnings: '单位不一致' },
      { excelRow: 3, matchStatus: 'matched' },
    ]);
    var cnt = env.document.getElementById('cnt-warnings');
    assert.strictEqual(cnt.textContent, '1');

    env.dom.window.close();
  });
});

describe('DOM: showError', function () {
  test('显示错误信息', function () {
    var env = setupDOM([{ excelRow: 2, matchStatus: 'matched' }]);
    env.win.ImportPreview.showError('导入失败：第 3 行物资无效', env.document);

    var container = env.document.getElementById('import-error-container');
    assert.notStrictEqual(container.style.display, 'none');
    var msg = env.document.getElementById('import-error-msg');
    assert.ok(msg.textContent.indexOf('导入失败') !== -1);

    env.dom.window.close();
  });
});

describe('DOM: 数量确认（T4-4b2 红灯）', function () {
  function setupQtyConfirmDOM(rows) {
    var tbody = '';
    rows.forEach(function (r) {
      var needsQtyConfirm = r.needsQtyConfirm ? '1' : '0';
      var matchStatus = r.matchStatus || 'matched';
      var unitCell = '';
      if (r.needsQtyConfirm) {
        unitCell = '<small class="text-muted d-block">表格：100 米</small>' +
          '<strong class="text-primary">千克</strong>' +
          '<small class="text-info d-block">按理论重量折算约 2.264 千克</small>' +
          (r.suggestedQty ? '<small class="text-muted d-block suggest-qty" data-suggested="' + r.suggestedQty + '">建议数量：' + r.suggestedQty + '</small>' : '') +
          '<input type="number" name="qty_' + r.excelRow + '" class="form-control form-control-sm mt-1 qty-confirm-input" data-row="' + r.excelRow + '" step="0.0001" min="0.0001" placeholder="填写数量"' +
          (r.qtyValue ? ' value="' + r.qtyValue + '"' : '') + '>';
      } else {
        unitCell = '千克<input type="hidden" name="qty_' + r.excelRow + '" value="100">';
      }
      var materialCell = '<strong>无缝钢管</strong><input type="hidden" name="select_' + r.excelRow + '" value="1" class="selection-input" data-row="' + r.excelRow + '">';
      tbody +=
        '<tr class="import-row" data-match-status="' + matchStatus + '" data-excel-row="' + r.excelRow + '" data-has-errors="0" data-has-warnings="0" data-needs-qty-confirm="' + needsQtyConfirm + '" data-excel-unit="米" data-excel-qty="100" id="row-' + r.excelRow + '">' +
        '<td>' + r.excelRow + '</td>' +
        '<td class="material-cell">' + materialCell + '</td>' +
        '<td>100</td><td class="unit-cell">' + unitCell + '</td><td>2026-12-01</td><td>否</td>' +
        '<td><span class="badge status-badge bg-success" id="status-' + r.excelRow + '" data-row="' + r.excelRow + '">已处理</span></td>' +
        '<td><div class="form-check"><input type="checkbox" name="exclude_' + r.excelRow + '" value="1" class="form-check-input exclude-checkbox" data-row="' + r.excelRow + '"><label class="form-check-label">排除</label></div></td>' +
        '</tr>';
    });

    var html =
      '<div id="import-error-container" style="display:none;"><div id="import-error-msg"></div></div>' +
      '<div id="summary">' +
      '<span class="badge summary-badge" data-filter="all">总行数: <span id="cnt-total">' + rows.length + '</span></span>' +
      '<span class="badge summary-badge" data-filter="processed">已匹配: <span id="cnt-matched">0</span></span>' +
      '<span class="badge summary-badge" data-filter="needs_selection">需选择: <span id="cnt-needs-selection">0</span></span>' +
      '<span class="badge summary-badge" data-filter="unmatched">未匹配: <span id="cnt-unmatched">0</span></span>' +
      '<span class="badge summary-badge" data-filter="error">错误: <span id="cnt-errors">0</span></span>' +
      '<span class="badge summary-badge" data-filter="warning">警告: <span id="cnt-warnings">0</span></span>' +
      '<span class="badge summary-badge" data-filter="excluded">排除: <span id="cnt-excluded">0</span></span>' +
      '<span class="badge summary-badge" data-filter="needs_qty_confirm">需确认数量: <span id="cnt-needs-qty-confirm">0</span></span>' +
      '</div>' +
      '<form id="import-confirm-form" method="post" action="/planning/import/confirm/test/">' +
      '<input type="hidden" name="csrfmiddlewaretoken" value="test-token">' +
      '<table id="preview-table"><thead><tr><th>行号</th></tr></thead><tbody>' + tbody + '</tbody></table>' +
      '<button type="submit" id="confirm-btn">确认导入</button>' +
      '<span id="confirm-hint" style="display:none;"></span>' +
      '</form>';

    var dom = new JSDOM('<!DOCTYPE html><html><body>' + html + '</body></html>', {
      url: 'http://localhost/',
      pretendToBeVisual: true,
      runScripts: 'dangerously',
    });
    var win = dom.window;
    win.fetch = function () {
      return Promise.resolve({
        ok: true,
        json: function () { return Promise.resolve([]); },
      });
    };
    var script = win.document.createElement('script');
    script.textContent = materialFormatSource + '\n' + jsSource;
    win.document.head.appendChild(script);
    win.IMPORT_PREVIEW_CONFIG = {
      confirmUrl: '/planning/import/confirm/test/',
      searchApiUrl: '/planning/api/material-search/',
      unitHintUrl: '/planning/api/import-unit-hint/',
      csrfToken: 'test-token',
    };
    win.ImportPreview.initImportPreview(win.document);
    return { dom: dom, win: win, document: win.document };
  }

  test('computeRowStatus: needs_qty_confirm 未填数量 → needs_qty_confirm', function () {
    var mod = eval(materialFormatSource + '\n' + jsSource + '; module.exports;');
    var rd = {
      matchStatus: 'matched',
      hasErrors: false,
      hasWarnings: false,
      isExcluded: false,
      hasSelection: true,
      needsQtyConfirm: true,
      qtyFilled: false,
    };
    var status = mod.computeRowStatus(rd);
    assert.strictEqual(status, 'needs_qty_confirm',
      'needs_qty_confirm 未填数量时应返回 needs_qty_confirm，实际: ' + status);
  });

  test('computeRowStatus: needs_qty_confirm 已填数量 → processed', function () {
    var mod = eval(materialFormatSource + '\n' + jsSource + '; module.exports;');
    var rd = {
      matchStatus: 'matched',
      hasErrors: false,
      hasWarnings: false,
      isExcluded: false,
      hasSelection: true,
      needsQtyConfirm: true,
      qtyFilled: true,
    };
    assert.strictEqual(mod.computeRowStatus(rd), 'processed');
  });

  test('canConfirm: 有需确认数量行 → not ok', function () {
    var mod = eval(materialFormatSource + '\n' + jsSource + '; module.exports;');
    var r = mod.canConfirm({
      matched: 3,
      needsSelection: 0,
      unmatched: 0,
      errors: 0,
      excluded: 0,
      warnings: 0,
      needsQtyConfirm: 1,
      total: 4,
    });
    assert.strictEqual(r.ok, false, '有需确认数量行时 canConfirm 应返回 false');
    assert.ok(r.message.indexOf('需确认数量') !== -1,
      '提示消息应包含"需确认数量"，实际: ' + r.message);
  });

  test('confirm button 禁用当有需确认数量行未填', function () {
    var env = setupQtyConfirmDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'matched', needsQtyConfirm: true, suggestedQty: '2.264' },
    ]);
    var btn = env.document.getElementById('confirm-btn');
    assert.strictEqual(btn.disabled, true,
      '有需确认数量行未填数量时，确认按钮应禁用');
    var hint = env.document.getElementById('confirm-hint');
    assert.ok(hint.textContent.indexOf('需确认数量') !== -1,
      '提示应包含"需确认数量"，实际: ' + hint.textContent);
    env.dom.window.close();
  });

  test('填入数量后确认按钮启用', function () {
    var env = setupQtyConfirmDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'matched', needsQtyConfirm: true, suggestedQty: '2.264' },
    ]);
    var input = env.document.querySelector('.qty-confirm-input[data-row="3"]');
    assert.ok(input, '应有 qty-confirm-input');
    input.value = '2.264';
    input.dispatchEvent(new env.win.Event('input'));

    var btn = env.document.getElementById('confirm-btn');
    assert.strictEqual(btn.disabled, false,
      '填入有效数量后，确认按钮应启用');
    env.dom.window.close();
  });

  test('汇总条显示需确认数量计数', function () {
    var env = setupQtyConfirmDOM([
      { excelRow: 2, matchStatus: 'matched' },
      { excelRow: 3, matchStatus: 'matched', needsQtyConfirm: true },
    ]);
    var cnt = env.document.getElementById('cnt-needs-qty-confirm');
    assert.ok(cnt, '应有 cnt-needs-qty-confirm 元素');
    assert.strictEqual(cnt.textContent, '1',
      '需确认数量计数应为 1，实际: ' + cnt.textContent);
    env.dom.window.close();
  });
});

describe('第 13 节：预览页行状态判定规则（纯函数）', function () {
  var mod = eval(materialFormatSource + '\n' + jsSource + '; module.exports;');

  function baseRD(overrides) {
    var rd = {
      matchStatus: 'matched', hasErrors: false, hasWarnings: false,
      isExcluded: false, hasSelection: true, hasUnitSelection: false,
      needsQtyConfirm: false, qtyFilled: false,
      needsQtyFix: false, qtyFixFilled: false,
      needsDateFix: false, dateFilled: false,
      needsPpFix: false, ppFixFilled: false,
    };
    if (overrides) {
      for (var k in overrides) rd[k] = overrides[k];
    }
    return rd;
  }

  test('优先级 1：勾选排除 → excluded（覆盖错误）', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ isExcluded: true, hasErrors: true })), 'excluded');
  });

  test('优先级 1：勾选排除 → excluded（覆盖未匹配）', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ isExcluded: true, matchStatus: 'unmatched' })), 'excluded');
  });

  test('优先级 2：不可修正错误 → error', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ hasErrors: true })), 'error');
  });

  test('优先级 3：物资未选定（needs_selection）→ needs_selection', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ matchStatus: 'needs_selection', hasSelection: false })), 'needs_selection');
  });

  test('优先级 3：物资未选定（unmatched）→ unmatched', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ matchStatus: 'unmatched', hasSelection: false })), 'unmatched');
  });

  test('优先级 3：已选定物资 → 不返回 needs_selection', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ matchStatus: 'needs_selection', hasSelection: true })), 'processed');
  });

  test('优先级 4：数量当前值不合法 → needs_qty_fix', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ needsQtyFix: true, qtyFixFilled: false })), 'needs_qty_fix');
  });

  test('优先级 4：需用日期当前值不合法 → needs_date_fix', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ needsDateFix: true, dateFilled: false })), 'needs_date_fix');
  });

  test('优先级 4：压力管道当前值不合法 → needs_pp_fix', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ needsPpFix: true, ppFixFilled: false })), 'needs_pp_fix');
  });

  test('优先级 4：数量优先于日期（两者都需修正）', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ needsQtyFix: true, qtyFixFilled: false, needsDateFix: true, dateFilled: false })), 'needs_qty_fix');
  });

  test('优先级 4：日期优先于压力管道（两者都需修正）', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ needsDateFix: true, dateFilled: false, needsPpFix: true, ppFixFilled: false })), 'needs_date_fix');
  });

  test('优先级 5：单位不一致且数量未填 → needs_qty_confirm', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ needsQtyConfirm: true, qtyFilled: false })), 'needs_qty_confirm');
  });

  test('优先级 6：所有条件均满足 → processed', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({})), 'processed');
  });

  test('输入合法值后立刻变为已处理：qty-fix-input 填入有效数量', function () {
    var rd = baseRD({ needsQtyFix: true, qtyFixFilled: true });
    assert.strictEqual(mod.computeRowStatus(rd), 'processed');
  });

  test('清空后回到需修正：qty-fix-input 清空', function () {
    var rd = baseRD({ needsQtyFix: true, qtyFixFilled: false });
    assert.strictEqual(mod.computeRowStatus(rd), 'needs_qty_fix');
  });

  test('输入合法值后立刻变为已处理：date-fix-input 填入有效日期', function () {
    var rd = baseRD({ needsDateFix: true, dateFilled: true });
    assert.strictEqual(mod.computeRowStatus(rd), 'processed');
  });

  test('清空后回到需修正：date-fix-input 清空', function () {
    var rd = baseRD({ needsDateFix: true, dateFilled: false });
    assert.strictEqual(mod.computeRowStatus(rd), 'needs_date_fix');
  });

  test('输入合法值后立刻变为已处理：pp-fix 选择"否"', function () {
    var rd = baseRD({ needsPpFix: true, ppFixFilled: true });
    assert.strictEqual(mod.computeRowStatus(rd), 'processed');
  });

  test('清空后回到需修正：pp-fix 未选择', function () {
    var rd = baseRD({ needsPpFix: true, ppFixFilled: false });
    assert.strictEqual(mod.computeRowStatus(rd), 'needs_pp_fix');
  });

  test('数量框共用：needsQtyFix 和 needsQtyConfirm 同时为 true，填入大于 0 的数，两个条件同时解除', function () {
    var before = baseRD({ needsQtyConfirm: true, qtyFilled: false, needsQtyFix: true, qtyFixFilled: false });
    assert.strictEqual(mod.computeRowStatus(before), 'needs_qty_confirm');
    var after = baseRD({ needsQtyConfirm: true, qtyFilled: true, needsQtyFix: true, qtyFixFilled: true });
    assert.strictEqual(mod.computeRowStatus(after), 'processed');
  });

  test('数量框共用：只填 qtyFilled 但 qtyFixFilled 未填，仍为 needs_qty_fix', function () {
    var rd = baseRD({ needsQtyConfirm: true, qtyFilled: true, needsQtyFix: true, qtyFixFilled: false });
    assert.strictEqual(mod.computeRowStatus(rd), 'needs_qty_fix');
  });

  test('数量框共用：只填 qtyFixFilled 但 qtyFilled 未填，仍为 needs_qty_confirm', function () {
    var rd = baseRD({ needsQtyConfirm: true, qtyFilled: false, needsQtyFix: true, qtyFixFilled: true });
    assert.strictEqual(mod.computeRowStatus(rd), 'needs_qty_confirm');
  });

  test('排除优先于一切', function () {
    var rd = baseRD({
      isExcluded: true, hasErrors: true, matchStatus: 'unmatched',
      needsQtyFix: true, needsDateFix: true, needsPpFix: true,
    });
    assert.strictEqual(mod.computeRowStatus(rd), 'excluded');
  });
});

describe('第 13 节：jsdom 行内修正交互', function () {
  function setupFixDOM(rows) {
    var dom = new JSDOM('<!DOCTYPE html><html><body>' + createPreviewDOM(rows) + '</body></html>', {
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
    win.IMPORT_PREVIEW_CONFIG = {
      confirmUrl: '/planning/import/confirm/test/',
      searchApiUrl: '/planning/api/material-search/',
      unitHintUrl: '/planning/api/import-unit-hint/',
      csrfToken: 'test-token',
    };
    win.ImportPreview.initImportPreview(win.document);
    return { dom: dom, win: win, document: win.document };
  }

  test('qty-fix-input：输入合法值后状态立刻变为已处理', function () {
    var env = setupFixDOM([
      { excelRow: 2, matchStatus: 'matched', needsQtyFix: true },
    ]);
    var badge = env.document.getElementById('status-2');
    assert.strictEqual(badge.textContent, '需修正', '初始化后应为需修正');

    var inp = env.document.querySelector('.qty-fix-input');
    inp.value = '10';
    inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));

    assert.strictEqual(badge.textContent, '已处理', '填入有效数量后应变为已处理');
    env.dom.window.close();
  });

  test('qty-fix-input：清空后回到需修正', function () {
    var env = setupFixDOM([
      { excelRow: 2, matchStatus: 'matched', needsQtyFix: true },
    ]);
    var inp = env.document.querySelector('.qty-fix-input');
    inp.value = '10';
    inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));

    inp.value = '';
    inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));

    var badge = env.document.getElementById('status-2');
    assert.strictEqual(badge.textContent, '需修正', '清空后应回到需修正');
    env.dom.window.close();
  });

  test('qty-fix-input：输入 0 或负数仍为需修正', function () {
    var env = setupFixDOM([
      { excelRow: 2, matchStatus: 'matched', needsQtyFix: true },
    ]);
    var inp = env.document.querySelector('.qty-fix-input');

    inp.value = '0';
    inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));
    assert.strictEqual(env.document.getElementById('status-2').textContent, '需修正');

    inp.value = '-5';
    inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));
    assert.strictEqual(env.document.getElementById('status-2').textContent, '需修正');
    env.dom.window.close();
  });

  test('date-fix-input：填入日期后状态变为已处理', function () {
    var env = setupFixDOM([
      { excelRow: 3, matchStatus: 'matched', needsDateFix: true },
    ]);
    var inp = env.document.querySelector('.date-fix-input');
    inp.value = '2026-12-15';
    inp.dispatchEvent(new env.win.Event('change', { bubbles: true }));

    var badge = env.document.getElementById('status-3');
    assert.strictEqual(badge.textContent, '已处理', '填入有效日期后应变为已处理');
    env.dom.window.close();
  });

  test('date-fix-input：清空后回到需修正', function () {
    var env = setupFixDOM([
      { excelRow: 3, matchStatus: 'matched', needsDateFix: true },
    ]);
    var inp = env.document.querySelector('.date-fix-input');
    inp.value = '2026-12-15';
    inp.dispatchEvent(new env.win.Event('change', { bubbles: true }));

    inp.value = '';
    inp.dispatchEvent(new env.win.Event('change', { bubbles: true }));
    assert.strictEqual(env.document.getElementById('status-3').textContent, '需修正');
    env.dom.window.close();
  });

  test('pp-fix：选择"否"后状态变为已处理', function () {
    var env = setupFixDOM([
      { excelRow: 4, matchStatus: 'matched', needsPpFix: true },
    ]);
    var noRadio = env.document.querySelector('.pp-radio[value="否"]');
    noRadio.checked = true;
    noRadio.dispatchEvent(new env.win.Event('change', { bubbles: true }));

    var badge = env.document.getElementById('status-4');
    assert.strictEqual(badge.textContent, '已处理', '选择"否"后应变为已处理');
    env.dom.window.close();
  });

  test('pp-fix：选择"是"并选等级后状态变为已处理', function () {
    var env = setupFixDOM([
      { excelRow: 4, matchStatus: 'matched', needsPpFix: true },
    ]);
    var yesRadio = env.document.querySelector('.pp-radio[value="是"]');
    yesRadio.checked = true;
    yesRadio.dispatchEvent(new env.win.Event('change', { bubbles: true }));

    assert.strictEqual(env.document.getElementById('status-4').textContent, '需修正',
      '选"是"但没选等级时仍为需修正');

    var gradeSelect = env.document.querySelector('.pp-grade-select');
    gradeSelect.value = 'GC1';
    gradeSelect.dispatchEvent(new env.win.Event('change', { bubbles: true }));

    assert.strictEqual(env.document.getElementById('status-4').textContent, '已处理',
      '选"是"并选等级后应变为已处理');
    env.dom.window.close();
  });

  test('汇总条：需修正计数包含 needs_qty_fix、needs_date_fix、needs_pp_fix', function () {
    var env = setupFixDOM([
      { excelRow: 2, matchStatus: 'matched', needsQtyFix: true },
      { excelRow: 3, matchStatus: 'matched', needsDateFix: true },
      { excelRow: 4, matchStatus: 'matched', needsPpFix: true },
      { excelRow: 5, matchStatus: 'matched' },
    ]);
    var cnt = env.document.getElementById('cnt-needs-fix');
    assert.ok(cnt, '应有 cnt-needs-fix 元素');
    assert.strictEqual(cnt.textContent, '3',
      '需修正计数应为 3，实际: ' + cnt.textContent);
    env.dom.window.close();
  });

  test('汇总过滤：点击"需修正"显示所有 fix 类型的行', function () {
    var env = setupFixDOM([
      { excelRow: 2, matchStatus: 'matched', needsQtyFix: true },
      { excelRow: 3, matchStatus: 'matched', needsDateFix: true },
      { excelRow: 4, matchStatus: 'matched', needsPpFix: true },
      { excelRow: 5, matchStatus: 'matched' },
    ]);
    var badges = env.document.querySelectorAll('.summary-badge');
    var fixBadge = null;
    badges.forEach(function (b) {
      if (b.getAttribute('data-filter') === 'needs_fix') fixBadge = b;
    });
    assert.ok(fixBadge, '应有 data-filter=needs_fix 的汇总徽章');
    fixBadge.click();

    var row2 = env.document.getElementById('row-2');
    var row3 = env.document.getElementById('row-3');
    var row4 = env.document.getElementById('row-4');
    var row5 = env.document.getElementById('row-5');
    assert.strictEqual(row2.style.display, '', 'qty-fix 行应可见');
    assert.strictEqual(row3.style.display, '', 'date-fix 行应可见');
    assert.strictEqual(row4.style.display, '', 'pp-fix 行应可见');
    assert.strictEqual(row5.style.display, 'none', '已处理行应隐藏');
    env.dom.window.close();
  });

  test('确认按钮：有需修正行时禁用，全部修正后启用', function () {
    var env = setupFixDOM([
      { excelRow: 2, matchStatus: 'matched', needsQtyFix: true },
    ]);
    var btn = env.document.getElementById('confirm-btn');
    assert.strictEqual(btn.disabled, true, '有需修正行时确认按钮应禁用');

    var inp = env.document.querySelector('.qty-fix-input');
    inp.value = '5';
    inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));

    assert.strictEqual(btn.disabled, false, '全部修正后确认按钮应启用');
    env.dom.window.close();
  });
});
