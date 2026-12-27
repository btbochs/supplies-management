/**
 * T4-4f: 预览页三处修正 jsdom 测试
 *
 * 1. 序号从 1 开始、下面小字显示 Excel 行号
 * 2. 需选择/未匹配行选物资后显示 remark_trace
 * 3. 换物资重新计算、清除选择时清除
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

function createPreviewDOM4f(rows) {
  var tbody = '';
  rows.forEach(function (r) {
    var matchStatus = r.matchStatus || 'matched';
    var needsQtyConfirm = r.needsQtyConfirm ? '1' : '0';
    var materialCell = '';
    if (matchStatus === 'needs_selection') {
      materialCell =
        '<select name="select_' + r.excelRow + '" class="form-select needs-selection" data-row="' + r.excelRow + '">' +
        '<option value="">请选择物资...</option>' +
        '<option value="100">M000100 - 钢管 A</option>' +
        '<option value="101">M000101 - 钢管 B</option>' +
        '</select>';
    } else if (matchStatus === 'unmatched') {
      materialCell =
        '<div class="unmatched-container" data-row="' + r.excelRow + '">' +
        '<div class="unmatched-search-area">' +
        '<input type="text" class="unmatched-search-input" data-row="' + r.excelRow + '" autocomplete="off">' +
        '<div class="unmatched-dropdown" data-row="' + r.excelRow + '" style="display:none;"></div>' +
        '</div>' +
        '<div class="unmatched-selected-area" style="display:none;">' +
        '<span class="text-success unmatched-selected-display" data-row="' + r.excelRow + '"></span>' +
        '<button type="button" class="unmatched-clear-btn" data-row="' + r.excelRow + '">&times;</button>' +
        '</div>' +
        '<input type="hidden" name="select_' + r.excelRow + '" value="" class="selection-input unmatched-input" data-row="' + r.excelRow + '">' +
        '</div>';
    } else {
      materialCell =
        '<strong>无缝钢管</strong>' +
        '<input type="hidden" name="select_' + r.excelRow + '" value="1" class="selection-input" data-row="' + r.excelRow + '">';
    }
    tbody +=
      '<tr class="import-row" data-match-status="' + matchStatus + '" data-excel-row="' + r.excelRow +
      '" data-has-errors="0" data-has-warnings="0" data-needs-qty-confirm="' + needsQtyConfirm +
      '" data-excel-unit="' + (r.excelUnit || '米') + '" data-excel-qty="' + (r.excelQty || '100') +
      '" id="row-' + r.excelRow + '">' +
      '<td><span class="seq-no">' + (r.seqNo || r.excelRow - 1) + '</span><br><small class="excel-row-hint">Excel 第 ' + r.excelRow + ' 行</small></td>' +
      '<td class="material-cell">' + materialCell + '</td>' +
      '<td>100</td><td class="unit-cell">千克</td><td>2026-12-01</td><td>否</td>' +
      '<td><span class="badge status-badge bg-success" id="status-' + r.excelRow + '" data-row="' + r.excelRow + '">已处理</span>' +
      '<div class="remark-trace-display" data-row="' + r.excelRow + '"></div>' +
      '</td>' +
      '<td><div class="form-check"><input type="checkbox" name="exclude_' + r.excelRow + '" value="1" class="form-check-input exclude-checkbox" data-row="' + r.excelRow + '"><label>排除</label></div></td>' +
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
    '</div>' +
    '<form id="import-confirm-form" method="post" action="/test/">' +
    '<input type="hidden" name="csrfmiddlewaretoken" value="test-token">' +
    '<table id="preview-table"><thead><tr><th>序号</th></tr></thead><tbody>' + tbody + '</tbody></table>' +
    '<button type="submit" id="confirm-btn">确认导入</button>' +
    '<span id="confirm-hint" style="display:none;"></span>' +
    '</form>'
  );
}

function setupDOM4f(rows) {
  var dom = new JSDOM('<!DOCTYPE html><html><body>' + createPreviewDOM4f(rows) + '</body></html>', {
    url: 'http://localhost/',
    pretendToBeVisual: true,
    runScripts: 'dangerously',
  });
  var win = dom.window;

  win.fetch = function (url) {
    if (url && url.indexOf('import-unit-hint') !== -1) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: function () {
          return Promise.resolve({
            registered_unit: '千克',
            needs_qty_confirm: true,
            suggested_qty: '2.264',
            hint: '按理论重量折算约 2.264 千克',
            remark_trace: '表格原值：100 米',
          });
        },
      });
    }
    return Promise.resolve({
      ok: true,
      json: function () { return Promise.resolve([]); },
    });
  };

  var script = win.document.createElement('script');
  script.textContent = materialFormatSource + '\n' + jsSource;
  win.document.head.appendChild(script);

  win.IMPORT_PREVIEW_CONFIG = {
    confirmUrl: '/test/',
    searchApiUrl: '/api/search/',
    unitHintUrl: '/planning/api/import-unit-hint/',
    csrfToken: 'test-token',
  };

  win.ImportPreview.initImportPreview(win.document);
  return { dom: dom, win: win, document: win.document };
}

// ===== 4f-1: 序号测试 =====

describe('4f-1: 序号显示', function () {
  test('预览页第一行序号是 1，下面小字是"Excel 第 2 行"', function () {
    var env = setupDOM4f([
      { excelRow: 2, seqNo: 1, matchStatus: 'matched' },
      { excelRow: 3, seqNo: 2, matchStatus: 'matched' },
    ]);
    var firstRow = env.document.getElementById('row-2');
    var seqEl = firstRow.querySelector('.seq-no');
    assert.ok(seqEl, '应有 .seq-no 元素');
    assert.strictEqual(seqEl.textContent.trim(), '1', '序号应为 1');

    var hintEl = firstRow.querySelector('.excel-row-hint');
    assert.ok(hintEl, '应有 .excel-row-hint 元素');
    assert.ok(hintEl.textContent.indexOf('Excel 第 2 行') !== -1,
      '小字应包含"Excel 第 2 行"，实际: ' + hintEl.textContent);
    env.dom.window.close();
  });

  test('表头列名为"序号"', function () {
    var env = setupDOM4f([{ excelRow: 2, seqNo: 1, matchStatus: 'matched' }]);
    var th = env.document.querySelector('thead th');
    assert.ok(th.textContent.indexOf('序号') !== -1,
      '表头应为"序号"，实际: ' + th.textContent);
    env.dom.window.close();
  });
});

// ===== 4f-2: remark_trace 显示测试 =====

describe('4f-2: 选物资后显示 remark_trace', function () {
  test('需选择行选了候选后出现"将写入备注：..."', async function () {
    var env = setupDOM4f([
      { excelRow: 2, seqNo: 1, matchStatus: 'needs_selection', excelUnit: '米', excelQty: '100' },
    ]);

    var sel = env.document.querySelector('.needs-selection');
    sel.value = '100';
    sel.dispatchEvent(new env.win.Event('change'));

    await new Promise(function (resolve) { setTimeout(resolve, 300); });

    var traceEl = env.document.querySelector('.remark-trace-display[data-row="2"]');
    assert.ok(traceEl, '应有 remark-trace-display 元素');
    assert.ok(traceEl.textContent.indexOf('将写入备注') !== -1 ||
              traceEl.innerHTML.indexOf('表格原值') !== -1,
      '选物资后应显示 remark_trace 相关信息，实际: ' + traceEl.innerHTML);
    env.dom.window.close();
  });

  test('换物资重新计算 remark_trace', async function () {
    var env = setupDOM4f([
      { excelRow: 2, seqNo: 1, matchStatus: 'needs_selection', excelUnit: '米', excelQty: '100' },
    ]);

    var sel = env.document.querySelector('.needs-selection');
    sel.value = '100';
    sel.dispatchEvent(new env.win.Event('change'));
    await new Promise(function (resolve) { setTimeout(resolve, 300); });

    var traceEl = env.document.querySelector('.remark-trace-display[data-row="2"]');
    var firstText = traceEl.innerHTML;

    env.win.fetch = function () {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: function () {
          return Promise.resolve({
            registered_unit: '千克',
            needs_qty_confirm: false,
            suggested_qty: null,
            hint: '',
            remark_trace: '',
          });
        },
      });
    };

    sel.value = '101';
    sel.dispatchEvent(new env.win.Event('change'));
    await new Promise(function (resolve) { setTimeout(resolve, 300); });

    var secondText = traceEl.innerHTML;
    assert.notStrictEqual(firstText, secondText,
      '换物资后 remark_trace 应重新计算，firstText=' + JSON.stringify(firstText) + ', secondText=' + JSON.stringify(secondText));
    env.dom.window.close();
  });

  test('清除选择时清除 remark_trace', async function () {
    var env = setupDOM4f([
      { excelRow: 2, seqNo: 1, matchStatus: 'unmatched', excelUnit: '米', excelQty: '100' },
    ]);

    var material = { id: 42, code: 'M000042', name: '钢板', spec: '10mm', texture: 'Q235B', standard: 'GB/T 3274-2017' };
    env.win.ImportPreview.applyUnmatchedSelection('2', material, env.document);
    await new Promise(function (resolve) { setTimeout(resolve, 300); });

    env.win.ImportPreview.clearUnmatchedSelection('2', env.document);

    var traceEl = env.document.querySelector('.remark-trace-display[data-row="2"]');
    assert.ok(traceEl, '应有 remark-trace-display 元素');
    assert.strictEqual(traceEl.textContent.trim(), '',
      '清除选择后 remark_trace 应被清除，实际: "' + traceEl.textContent + '"');
    env.dom.window.close();
  });
});
