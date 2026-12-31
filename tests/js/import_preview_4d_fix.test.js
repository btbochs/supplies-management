/**
 * T4-4d-fix: 行状态必须由当前值计算
 *
 * 修复"填了数量状态仍是需修正"：当一行同时有 needsQtyConfirm 和 needsQtyFix 时，
 * 模板只渲染 qty-confirm-input，getRowData 找不到 qty-fix-input 导致 qtyFixFilled 永远为 false。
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

var mod = eval(materialFormatSource + '\n' + jsSource + '; module.exports;');

// ===== 3a: "abc 行"场景：excel_qty="abc", excel_unit="米", registered_unit="千克", needs_qty_confirm + needs_qty_fix =====

describe('3a: 纯函数 — abc 行场景（数量非法 + 单位不一致，共用数量框）', function () {
  function abcRow(qtyValue) {
    return {
      matchStatus: 'matched',
      hasErrors: false,
      hasWarnings: false,
      isExcluded: false,
      hasSelection: true,
      hasUnitSelection: false,
      needsQtyConfirm: true,
      qtyFilled: (qtyValue !== null && qtyValue !== '' && parseFloat(qtyValue) > 0),
      needsQtyFix: true,
      qtyFixFilled: (qtyValue !== null && qtyValue !== '' && parseFloat(qtyValue) > 0),
      needsDateFix: false,
      dateFilled: false,
      needsPpFix: false,
      ppFixFilled: false,
    };
  }

  test('空 → 需修正或需确认数量（不是已处理）', function () {
    var status = mod.computeRowStatus(abcRow(''));
    assert.notStrictEqual(status, 'processed', '空值时不应为已处理，实际: ' + status);
  });

  test('"abc" → 不是已处理', function () {
    var rd = abcRow('abc');
    rd.qtyFilled = false;
    rd.qtyFixFilled = false;
    var status = mod.computeRowStatus(rd);
    assert.notStrictEqual(status, 'processed', '"abc"时不应为已处理，实际: ' + status);
  });

  test('"0" → 不是已处理', function () {
    var status = mod.computeRowStatus(abcRow('0'));
    assert.notStrictEqual(status, 'processed', '"0"时不应为已处理，实际: ' + status);
  });

  test('"-1" → 不是已处理', function () {
    var status = mod.computeRowStatus(abcRow('-1'));
    assert.notStrictEqual(status, 'processed', '"-1"时不应为已处理，实际: ' + status);
  });

  test('"2.264" → 已处理', function () {
    var status = mod.computeRowStatus(abcRow('2.264'));
    assert.strictEqual(status, 'processed', '填入 2.264 后应为已处理，实际: ' + status);
  });

  test('清空后回到需修正或需确认数量', function () {
    var filled = abcRow('2.264');
    assert.strictEqual(mod.computeRowStatus(filled), 'processed');
    var empty = abcRow('');
    var status = mod.computeRowStatus(empty);
    assert.notStrictEqual(status, 'processed', '清空后应回到未处理状态，实际: ' + status);
  });
});

// ===== 3b: jsdom DOM 测试 — 逐字输入 input 事件 =====

describe('3b: jsdom DOM — 数量框共用（needsQtyConfirm + needsQtyFix），input 事件同步更新', function () {
  function setupSharedQtyDOM() {
    var row = {
      excelRow: 2,
      matchStatus: 'matched',
      needsQtyConfirm: true,
      needsQtyFix: true,
    };
    var tbody =
      '<tr class="import-row" data-match-status="matched" data-excel-row="2" ' +
      'data-has-errors="0" data-has-warnings="0" ' +
      'data-needs-qty-confirm="1" data-needs-qty-fix="1" ' +
      'data-needs-date-fix="0" data-needs-pp-fix="0" ' +
      'data-excel-unit="米" data-excel-qty="abc" id="row-2">' +
      '<td>2</td>' +
      '<td class="material-cell"><strong>无缝钢管</strong>' +
      '<input type="hidden" name="select_2" value="1" class="selection-input" data-row="2"></td>' +
      '<td class="qty-cell"><small class="text-warning d-block">数量有误，请重新填写</small>' +
      '<input type="number" name="qty_2" class="form-control form-control-sm mt-1 qty-confirm-input" data-row="2" step="0.0001" min="0.0001" placeholder="填写数量"></td>' +
      '<td class="unit-cell">千克</td><td class="date-cell">2026-12-01</td><td>否</td>' +
      '<td><span class="badge status-badge bg-warning text-dark" id="status-2" data-row="2">需修正</span></td>' +
      '<td><div class="form-check"><input type="checkbox" name="exclude_2" value="1" class="form-check-input exclude-checkbox" data-row="2"><label>排除</label></div></td>' +
      '</tr>';

    var html =
      '<div id="import-error-container" style="display:none;"><div id="import-error-msg"></div></div>' +
      '<div id="summary">' +
      '<span class="badge summary-badge" data-filter="all">总行数: <span id="cnt-total">1</span></span>' +
      '<span class="badge summary-badge" data-filter="processed">已匹配: <span id="cnt-matched">0</span></span>' +
      '<span class="badge summary-badge" data-filter="needs_selection">需选择: <span id="cnt-needs-selection">0</span></span>' +
      '<span class="badge summary-badge" data-filter="unmatched">未匹配: <span id="cnt-unmatched">0</span></span>' +
      '<span class="badge summary-badge" data-filter="error">错误: <span id="cnt-errors">0</span></span>' +
      '<span class="badge summary-badge" data-filter="warning">警告: <span id="cnt-warnings">0</span></span>' +
      '<span class="badge summary-badge" data-filter="excluded">排除: <span id="cnt-excluded">0</span></span>' +
      '<span class="badge summary-badge" data-filter="needs_qty_confirm">需确认数量: <span id="cnt-needs-qty-confirm">0</span></span>' +
      '<span class="badge summary-badge" data-filter="needs_fix">需修正: <span id="cnt-needs-fix">0</span></span>' +
      '</div>' +
      '<form id="import-confirm-form" method="post" action="/test/">' +
      '<input type="hidden" name="csrfmiddlewaretoken" value="test">' +
      '<table id="preview-table"><thead><tr><th>行号</th></tr></thead><tbody>' + tbody + '</tbody></table>' +
      '<div id="pending-list"></div>' +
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
      return Promise.resolve({ ok: true, json: function () { return Promise.resolve([]); } });
    };
    var script = win.document.createElement('script');
    script.textContent = materialFormatSource + '\n' + jsSource;
    win.document.head.appendChild(script);
    win.IMPORT_PREVIEW_CONFIG = { confirmUrl: '/test/', searchApiUrl: '/api/', csrfToken: 'test' };
    win.ImportPreview.initImportPreview(win.document);
    return { dom: dom, win: win, document: win.document };
  }

  test('初始化时状态为需修正（needsQtyFix + needsQtyConfirm 同时存在）', function () {
    var env = setupSharedQtyDOM();
    var badge = env.document.getElementById('status-2');
    assert.ok(
      badge.textContent === '需修正' || badge.textContent === '需确认数量',
      '初始状态应为需修正或需确认数量，实际: ' + badge.textContent
    );
    env.dom.window.close();
  });

  test('逐字符输入"2.264"：每输入一个字符都重新计算状态，输入完整数字后变为已处理', function () {
    var env = setupSharedQtyDOM();
    var inp = env.document.querySelector('.qty-confirm-input');
    var badge = env.document.getElementById('status-2');

    var chars = '2.264';
    for (var i = 0; i < chars.length; i++) {
      inp.value = chars.substring(0, i + 1);
      inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));
    }

    assert.strictEqual(badge.textContent, '已处理',
      '逐字符输入 2.264 后状态应变为已处理，实际: ' + badge.textContent);
    env.dom.window.close();
  });

  test('输入合法数字后汇总条更新：需修正/需确认数量 -1，已匹配 +1', function () {
    var env = setupSharedQtyDOM();
    var inp = env.document.querySelector('.qty-confirm-input');

    inp.value = '2.264';
    inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));

    var matched = env.document.getElementById('cnt-matched');
    assert.strictEqual(matched.textContent, '1', '已匹配应为 1，实际: ' + matched.textContent);

    var needsFix = env.document.getElementById('cnt-needs-fix');
    assert.strictEqual(needsFix.textContent, '0', '需修正应为 0，实际: ' + needsFix.textContent);

    var needsQtyConfirm = env.document.getElementById('cnt-needs-qty-confirm');
    assert.strictEqual(needsQtyConfirm.textContent, '0', '需确认数量应为 0，实际: ' + needsQtyConfirm.textContent);
    env.dom.window.close();
  });

  test('输入合法数字后确认按钮启用', function () {
    var env = setupSharedQtyDOM();
    var inp = env.document.querySelector('.qty-confirm-input');
    var btn = env.document.getElementById('confirm-btn');

    assert.strictEqual(btn.disabled, true, '初始时确认按钮应禁用');

    inp.value = '2.264';
    inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));

    assert.strictEqual(btn.disabled, false, '填入有效数量后确认按钮应启用');
    env.dom.window.close();
  });

  test('按 Backspace 清空后回到需修正', function () {
    var env = setupSharedQtyDOM();
    var inp = env.document.querySelector('.qty-confirm-input');
    var badge = env.document.getElementById('status-2');

    inp.value = '2.264';
    inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));
    assert.strictEqual(badge.textContent, '已处理');

    inp.value = '';
    inp.dispatchEvent(new env.win.Event('input', { bubbles: true }));
    assert.ok(
      badge.textContent === '需修正' || badge.textContent === '需确认数量',
      '清空后应回到需修正或需确认数量，实际: ' + badge.textContent
    );
    env.dom.window.close();
  });
});

// ===== 3d: 状态函数真值表 =====

describe('3d: computeRowStatus 真值表（第 13 节 6 条规则 + 组合）', function () {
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

  test('规则 1：排除 → excluded', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ isExcluded: true })), 'excluded');
  });

  test('规则 2：不可修正错误 → error', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ hasErrors: true })), 'error');
  });

  test('规则 3：物资未选定（needs_selection）→ needs_selection', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ matchStatus: 'needs_selection', hasSelection: false })), 'needs_selection');
  });

  test('规则 3：物资未选定（unmatched）→ unmatched', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ matchStatus: 'unmatched', hasSelection: false })), 'unmatched');
  });

  test('规则 4：数量不合法 → needs_qty_fix', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ needsQtyFix: true, qtyFixFilled: false })), 'needs_qty_fix');
  });

  test('规则 4：日期不合法 → needs_date_fix', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ needsDateFix: true, dateFilled: false })), 'needs_date_fix');
  });

  test('规则 4：压力管道不合法 → needs_pp_fix', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ needsPpFix: true, ppFixFilled: false })), 'needs_pp_fix');
  });

  test('规则 5：单位不一致且数量未填 → needs_qty_confirm', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({ needsQtyConfirm: true, qtyFilled: false })), 'needs_qty_confirm');
  });

  test('规则 6：全部合法 → processed', function () {
    assert.strictEqual(mod.computeRowStatus(baseRD({})), 'processed');
  });

  test('组合：只有数量非法、单位一致 → needs_qty_fix，填后 processed', function () {
    var before = baseRD({ needsQtyFix: true, qtyFixFilled: false });
    assert.strictEqual(mod.computeRowStatus(before), 'needs_qty_fix');
    var after = baseRD({ needsQtyFix: true, qtyFixFilled: true });
    assert.strictEqual(mod.computeRowStatus(after), 'processed');
  });

  test('组合：只有单位不一致、数量合法 → processed', function () {
    var rd = baseRD({ needsQtyConfirm: true, qtyFilled: true });
    assert.strictEqual(mod.computeRowStatus(rd), 'processed');
  });

  test('组合：数量非法 + 单位不一致（共用数量框），填后两个条件同时解除', function () {
    var before = baseRD({ needsQtyConfirm: true, qtyFilled: false, needsQtyFix: true, qtyFixFilled: false });
    var statusBefore = mod.computeRowStatus(before);
    assert.ok(statusBefore === 'needs_qty_confirm' || statusBefore === 'needs_qty_fix',
      '填前应为需修正或需确认数量，实际: ' + statusBefore);
    var after = baseRD({ needsQtyConfirm: true, qtyFilled: true, needsQtyFix: true, qtyFixFilled: true });
    assert.strictEqual(mod.computeRowStatus(after), 'processed',
      '两个条件共享数量框，填后应同时解除，实际: ' + mod.computeRowStatus(after));
  });

  test('组合：日期非法 + 数量合法 → needs_date_fix', function () {
    var rd = baseRD({ needsDateFix: true, dateFilled: false });
    assert.strictEqual(mod.computeRowStatus(rd), 'needs_date_fix');
  });
});
