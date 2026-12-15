/**
 * T5a 节点3：采购计划弹窗行为 jsdom 测试。
 *
 * 测试确认弹窗：标记已上报、删除草稿、作废、标记已完成。
 */

const assert = require('assert');
const { test, describe } = require('node:test');
const { JSDOM } = require('jsdom');
const path = require('path');
const fs = require('fs');

const jsSource = fs.readFileSync(
  path.join(__dirname, '../../static/procurement/js/procurement_plan_actions.js'),
  'utf-8'
);

function buildTestHTML(options) {
  options = options || {};
  return `<!DOCTYPE html>
<html>
<head></head>
<body>
<div id="report-modal" class="modal-overlay" style="display:none;">
  <div class="modal-box">
    <h3>标记已上报</h3>
    <p>上报后业务内容将锁定，只有集团系统采购计划编号和状态可以修改</p>
    <input type="text" id="report-group-no" value="${options.groupNo || ''}">
    <button id="report-confirm-btn">确认</button>
    <button id="report-cancel-btn" data-close-modal="report-modal">取消</button>
  </div>
</div>
<div id="delete-modal" class="modal-overlay" style="display:none;">
  <div class="modal-box">
    <h3>删除草稿</h3>
    <p>删除后不可恢复，请填写删除原因</p>
    <textarea id="delete-reason" class="modal-reason-input"></textarea>
    <button id="delete-confirm-btn" disabled>确认</button>
    <button id="delete-cancel-btn" data-close-modal="delete-modal">取消</button>
  </div>
</div>
<div id="void-modal" class="modal-overlay" style="display:none;">
  <div class="modal-box">
    <h3>作废采购计划</h3>
    <p>作废后不可恢复，被占用的需求数量将释放。请填写作废原因</p>
    <textarea id="void-reason" class="modal-reason-input"></textarea>
    <button id="void-confirm-btn" disabled>确认</button>
    <button id="void-cancel-btn" data-close-modal="void-modal">取消</button>
  </div>
</div>
<div id="complete-modal" class="modal-overlay" style="display:none;">
  <div class="modal-box">
    <h3>标记已完成</h3>
    <p>确认标记此采购计划为已完成？</p>
    <button id="complete-confirm-btn">确认</button>
    <button id="complete-cancel-btn" data-close-modal="complete-modal">取消</button>
  </div>
</div>
<button id="open-report-btn" data-modal-id="report-modal">标记已上报</button>
<button id="open-delete-btn" data-modal-id="delete-modal">删除草稿</button>
<button id="open-void-btn" data-modal-id="void-modal">作废</button>
<button id="open-complete-btn" data-modal-id="complete-modal">标记已完成</button>
</body>
</html>`;
}

function createDOM(options) {
  const dom = new JSDOM(buildTestHTML(options), {
    url: 'http://localhost/procurement/plan/1/',
    runScripts: 'dangerously',
  });
  dom.window.eval(jsSource);
  dom.window.initProcurementActions();
  return dom;
}

describe('采购计划弹窗行为', function () {
  test('点击打开按钮显示对应弹窗', function () {
    const dom = createDOM();
    const doc = dom.window.document;

    const modal = doc.getElementById('report-modal');
    assert.strictEqual(modal.style.display, 'none', '初始状态弹窗隐藏');

    doc.getElementById('open-report-btn').click();
    assert.notStrictEqual(modal.style.display, 'none', '点击后弹窗显示');
  });

  test('点击取消按钮关闭弹窗', function () {
    const dom = createDOM();
    const doc = dom.window.document;

    doc.getElementById('open-report-btn').click();
    const modal = doc.getElementById('report-modal');
    assert.notStrictEqual(modal.style.display, 'none');

    doc.getElementById('report-cancel-btn').click();
    assert.strictEqual(modal.style.display, 'none', '取消后弹窗关闭');
  });

  test('按 Escape 关闭弹窗', function () {
    const dom = createDOM();
    const doc = dom.window.document;

    doc.getElementById('open-report-btn').click();
    const modal = doc.getElementById('report-modal');
    assert.notStrictEqual(modal.style.display, 'none');

    doc.dispatchEvent(new dom.window.KeyboardEvent('keydown', { key: 'Escape' }));
    assert.strictEqual(modal.style.display, 'none', 'Escape 后弹窗关闭');
  });

  test('删除草稿弹窗：原因框为空时确认按钮置灰', function () {
    const dom = createDOM();
    const doc = dom.window.document;

    doc.getElementById('open-delete-btn').click();
    const confirmBtn = doc.getElementById('delete-confirm-btn');
    assert.strictEqual(confirmBtn.disabled, true, '空原因时确认按钮应该置灰');
  });

  test('删除草稿弹窗：输入原因后确认按钮可点击', function () {
    const dom = createDOM();
    const doc = dom.window.document;

    doc.getElementById('open-delete-btn').click();
    const reasonInput = doc.getElementById('delete-reason');
    const confirmBtn = doc.getElementById('delete-confirm-btn');

    reasonInput.value = '测试原因';
    reasonInput.dispatchEvent(new dom.window.Event('input'));
    assert.strictEqual(confirmBtn.disabled, false, '有原因时确认按钮应该可用');
  });

  test('删除草稿弹窗：只有空白时确认按钮仍然置灰', function () {
    const dom = createDOM();
    const doc = dom.window.document;

    doc.getElementById('open-delete-btn').click();
    const reasonInput = doc.getElementById('delete-reason');
    const confirmBtn = doc.getElementById('delete-confirm-btn');

    reasonInput.value = '   ';
    reasonInput.dispatchEvent(new dom.window.Event('input'));
    assert.strictEqual(confirmBtn.disabled, true, '空白原因时确认按钮应该置灰');
  });

  test('作废弹窗：原因框为空时确认按钮置灰', function () {
    const dom = createDOM();
    const doc = dom.window.document;

    doc.getElementById('open-void-btn').click();
    const confirmBtn = doc.getElementById('void-confirm-btn');
    assert.strictEqual(confirmBtn.disabled, true, '空原因时确认按钮应该置灰');
  });

  test('作废弹窗：输入原因后确认按钮可点击', function () {
    const dom = createDOM();
    const doc = dom.window.document;

    doc.getElementById('open-void-btn').click();
    const reasonInput = doc.getElementById('void-reason');
    const confirmBtn = doc.getElementById('void-confirm-btn');

    reasonInput.value = '采购取消';
    reasonInput.dispatchEvent(new dom.window.Event('input'));
    assert.strictEqual(confirmBtn.disabled, false, '有原因时确认按钮应该可用');
  });

  test('作废弹窗：只有空白时确认按钮仍然置灰', function () {
    const dom = createDOM();
    const doc = dom.window.document;

    doc.getElementById('open-void-btn').click();
    const reasonInput = doc.getElementById('void-reason');
    const confirmBtn = doc.getElementById('void-confirm-btn');

    reasonInput.value = '   ';
    reasonInput.dispatchEvent(new dom.window.Event('input'));
    assert.strictEqual(confirmBtn.disabled, true, '空白原因时确认按钮应该置灰');
  });

  test('弹窗里按回车不意外提交', function () {
    const dom = createDOM();
    const doc = dom.window.document;

    doc.getElementById('open-delete-btn').click();
    const reasonInput = doc.getElementById('delete-reason');
    reasonInput.value = '测试';

    const event = new dom.window.KeyboardEvent('keydown', { key: 'Enter', bubbles: true });
    reasonInput.dispatchEvent(event);

    assert.strictEqual(doc.getElementById('delete-modal').style.display !== 'none', true, '弹窗仍然显示');
  });

  test('关闭弹窗不改变页面状态', function () {
    const dom = createDOM();
    const doc = dom.window.document;

    doc.getElementById('open-delete-btn').click();
    const reasonInput = doc.getElementById('delete-reason');
    reasonInput.value = '测试';
    reasonInput.dispatchEvent(new dom.window.Event('input'));

    doc.getElementById('delete-cancel-btn').click();
    assert.strictEqual(doc.getElementById('delete-modal').style.display, 'none', '弹窗关闭');

    doc.getElementById('open-delete-btn').click();
    const newReason = doc.getElementById('delete-reason').value;
    assert.strictEqual(newReason, '', '重新打开弹窗时原因框被清空');
  });

  test('标记已上报弹窗：集团编号输入框预填值', function () {
    const dom = createDOM({ groupNo: 'JT-001' });
    const doc = dom.window.document;

    doc.getElementById('open-report-btn').click();
    const input = doc.getElementById('report-group-no');
    assert.strictEqual(input.value, 'JT-001', '集团编号应该预填');
  });

  test('标记已完成弹窗：点击取消关闭弹窗', function () {
    const dom = createDOM();
    const doc = dom.window.document;

    doc.getElementById('open-complete-btn').click();
    const modal = doc.getElementById('complete-modal');
    assert.notStrictEqual(modal.style.display, 'none', '弹窗应该显示');

    doc.getElementById('complete-cancel-btn').click();
    assert.strictEqual(modal.style.display, 'none', '取消后弹窗关闭');
  });
});
