/**
 * T5a 任务 E：下拉多选组件 jsdom 测试。
 *
 * 测试纯函数 + DOM 集成：
 * - 搜索过滤选项
 * - 全选
 * - 清空
 * - 勾选后收起显示"已选 N 个"
 * - Esc 关闭面板
 * - 选项为空时的提示
 */

const assert = require('assert');
const { test, describe } = require('node:test');
const { JSDOM } = require('jsdom');
const path = require('path');
const fs = require('fs');

const multiselectJsPath = path.join(
  __dirname,
  '../../static/procurement/js/multiselect.js'
);

function getMultiselectSource() {
  return fs.readFileSync(multiselectJsPath, 'utf-8');
}

function buildHTML(options, selectedValues) {
  const optHTML = options.map(o =>
    `<div class="ms-option" data-value="${o}">${o}</div>`
  ).join('\n');
  const selectedHidden = (selectedValues || []).map(v =>
    `<input type="hidden" name="demand_plan_no" value="${v}">`
  ).join('');
  return `<!DOCTYPE html>
<html>
<head></head>
<body>
<form method="get">
  ${selectedHidden}
  <div class="ms-dropdown" data-name="demand_plan_no">
    <div class="ms-trigger">需求计划编号</div>
    <div class="ms-panel" style="display:none;">
      <input type="text" class="ms-search" placeholder="搜索编号...">
      <div class="ms-actions">
        <button type="button" class="ms-select-all">全选</button>
        <button type="button" class="ms-clear-all">清空</button>
      </div>
      <div class="ms-options">
        ${optHTML}
      </div>
      <div class="ms-empty" style="display:none;">没有可选项</div>
    </div>
  </div>
  <button type="submit">筛选</button>
</form>
</body>
</html>`;
}

function initJSDOM(options, selectedValues) {
  const html = buildHTML(options, selectedValues);
  const dom = new JSDOM(html, { runScripts: 'outside-only', url: 'http://localhost/' });
  const source = getMultiselectSource();
  dom.window.eval(source);
  const event = new dom.window.Event('DOMContentLoaded');
  dom.window.document.dispatchEvent(event);
  return dom;
}

describe('multiselect pure functions', () => {
  test('filterOptions returns matching options by substring', () => {
    const source = getMultiselectSource();
    const dom = new JSDOM('', { runScripts: 'outside-only' });
    dom.window.eval(source);
    const filterOptions = dom.window.Multiselect.filterOptions;
    const opts = ['XQ000001', 'XQ000002', 'XQ000003'];
    const toArr = (v) => Array.from(v);
    assert.strictEqual(JSON.stringify(toArr(filterOptions(opts, '001'))), JSON.stringify(['XQ000001']));
    assert.strictEqual(JSON.stringify(toArr(filterOptions(opts, 'XQ'))), JSON.stringify(opts));
    assert.strictEqual(JSON.stringify(toArr(filterOptions(opts, 'ZZZ'))), JSON.stringify([]));
  });

  test('getSummaryText returns correct summary', () => {
    const source = getMultiselectSource();
    const dom = new JSDOM('', { runScripts: 'outside-only' });
    dom.window.eval(source);
    const getSummaryText = dom.window.Multiselect.getSummaryText;
    assert.strictEqual(getSummaryText([]), '不限');
    assert.strictEqual(getSummaryText(['XQ000001']), 'XQ000001');
    assert.strictEqual(getSummaryText(['XQ000001', 'XQ000002']), '已选 2 个');
    assert.strictEqual(getSummaryText(['A', 'B', 'C']), '已选 3 个');
  });
});

describe('multiselect DOM interactions', () => {
  test('search filters options', () => {
    const dom = initJSDOM(['XQ000001', 'XQ000002', 'XQ000003'], []);
    const doc = dom.window.document;

    doc.querySelector('.ms-trigger').click();
    const panel = doc.querySelector('.ms-panel');
    assert.notStrictEqual(panel.style.display, 'none');

    const search = doc.querySelector('.ms-search');
    search.value = '001';
    search.dispatchEvent(new dom.window.Event('input'));

    const opts = doc.querySelectorAll('.ms-option');
    let visibleCount = 0;
    opts.forEach(o => {
      if (o.style.display !== 'none') visibleCount++;
    });
    assert.strictEqual(visibleCount, 1);
    dom.window.close();
  });

  test('select all checks all visible options', () => {
    const dom = initJSDOM(['XQ000001', 'XQ000002', 'XQ000003'], []);
    const doc = dom.window.document;

    doc.querySelector('.ms-trigger').click();
    doc.querySelector('.ms-select-all').click();

    const checkboxes = doc.querySelectorAll('.ms-option input[type="checkbox"]');
    let checkedCount = 0;
    checkboxes.forEach(cb => { if (cb.checked) checkedCount++; });
    assert.strictEqual(checkedCount, 3);
    dom.window.close();
  });

  test('clear all unchecks all options', () => {
    const dom = initJSDOM(['XQ000001', 'XQ000002'], ['XQ000001', 'XQ000002']);
    const doc = dom.window.document;

    doc.querySelector('.ms-trigger').click();
    doc.querySelector('.ms-clear-all').click();

    const checkboxes = doc.querySelectorAll('.ms-option input[type="checkbox"]');
    let checkedCount = 0;
    checkboxes.forEach(cb => { if (cb.checked) checkedCount++; });
    assert.strictEqual(checkedCount, 0);
    dom.window.close();
  });

  test('trigger shows "已选 N 个" after selecting', () => {
    const dom = initJSDOM(['XQ000001', 'XQ000002', 'XQ000003'], []);
    const doc = dom.window.document;

    doc.querySelector('.ms-trigger').click();
    doc.querySelector('.ms-select-all').click();

    doc.querySelector('.ms-trigger').click();

    const trigger = doc.querySelector('.ms-trigger');
    assert.ok(trigger.textContent.includes('已选 3 个'));
    dom.window.close();
  });

  test('Esc closes panel', () => {
    const dom = initJSDOM(['XQ000001'], []);
    const doc = dom.window.document;

    doc.querySelector('.ms-trigger').click();
    const panel = doc.querySelector('.ms-panel');
    assert.notStrictEqual(panel.style.display, 'none');

    doc.dispatchEvent(new dom.window.KeyboardEvent('keydown', { key: 'Escape' }));
    assert.strictEqual(panel.style.display, 'none');
    dom.window.close();
  });

  test('shows empty message when no options', () => {
    const dom = initJSDOM([], []);
    const doc = dom.window.document;

    doc.querySelector('.ms-trigger').click();
    const empty = doc.querySelector('.ms-empty');
    assert.notStrictEqual(empty.style.display, 'none');
    dom.window.close();
  });
});
