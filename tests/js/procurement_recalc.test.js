/**
 * T5a 任务 C：纳入数量修改后，立即更新需求汇总数量和需采购数量。
 *
 * jsdom 测试：
 * - 每次输入（input 事件）立即重新计算
 * - 回车不提交表单
 * - 非法值、超上限、<=0 时显示红字提示，汇总只计合法数
 * - 勾选移除立即更新；全部移除显示"保存后将删除此明细"
 *
 * 纯函数测试 + DOM 集成测试。
 */

const assert = require('assert');
const { test, describe } = require('node:test');
const { JSDOM } = require('jsdom');
const path = require('path');
const fs = require('fs');

const recalcJsPath = path.join(
  __dirname,
  '../../static/procurement/js/procurement_recalc.js'
);
const recalcJsSource = fs.readFileSync(recalcJsPath, 'utf-8');

function buildEditHTML() {
  return `<!DOCTYPE html>
<html>
<head></head>
<body>
<form id="edit-form" method="post" action="/procurement/plan/1/edit/">
  <table>
    <tbody>
      <tr class="item-row" data-item-id="101">
        <td>1</td>
        <td>无缝钢管</td>
        <td>土建</td>
        <td>千克</td>
        <td class="text-right qty-needed-total">70</td>
        <td class="text-right qty-to-purchase">70</td>
        <td>
          <button type="button" class="toggle-sources-btn" data-item-id="101">2 条来源</button>
        </td>
      </tr>
      <tr class="source-section expanded" id="source-101">
        <td colspan="11">
          <table class="source-table">
            <tbody>
              <tr class="source-row">
                <td>XQ000101</td>
                <td>
                  <input type="hidden" class="demand-item-id" value="1001">
                </td>
                <td>
                  <input type="text" inputmode="decimal"
                         class="qty-input alloc-qty-input"
                         value="30"
                         data-max="50"
                         data-item-id="101">
                  <span class="validation-error" style="color:red;display:none;"></span>
                  <span class="max-hint">(最多 50)</span>
                </td>
                <td>
                  <input type="checkbox" class="alloc-remove-checkbox" data-item-id="101">
                </td>
              </tr>
              <tr class="source-row">
                <td>XQ000102</td>
                <td>
                  <input type="hidden" class="demand-item-id" value="1002">
                </td>
                <td>
                  <input type="text" inputmode="decimal"
                         class="qty-input alloc-qty-input"
                         value="40"
                         data-max="60"
                         data-item-id="101">
                  <span class="validation-error" style="color:red;display:none;"></span>
                  <span class="max-hint">(最多 60)</span>
                </td>
                <td>
                  <input type="checkbox" class="alloc-remove-checkbox" data-item-id="101">
                </td>
              </tr>
            </tbody>
          </table>
          <div class="all-removed-hint" style="display:none;color:red;font-weight:bold;">保存后将删除此明细</div>
        </td>
      </tr>
    </tbody>
  </table>
  <button type="submit">保存草稿</button>
</form>
</body>
</html>`;
}

function setupDOM(html) {
  const dom = new JSDOM(html, {
    url: 'http://localhost/procurement/plan/1/edit/',
    runScripts: 'dangerously',
  });
  dom.window.eval(recalcJsSource);
  const initFn = dom.window.initProcurementRecalc;
  if (typeof initFn === 'function') {
    initFn();
  }
  return dom;
}

function getInput(dom, index) {
  return dom.window.document.querySelectorAll('.alloc-qty-input')[index];
}

function getCheckbox(dom, index) {
  return dom.window.document.querySelectorAll('.alloc-remove-checkbox')[index];
}

function fireInput(input) {
  input.dispatchEvent(new input.ownerDocument.defaultView.Event('input', { bubbles: true }));
}

function fireChange(el) {
  el.dispatchEvent(new el.ownerDocument.defaultView.Event('change', { bubbles: true }));
}

function getSummaryCells(dom) {
  const row = dom.window.document.querySelector('.item-row');
  return {
    needed: row.querySelector('.qty-needed-total').textContent.trim(),
    purchase: row.querySelector('.qty-to-purchase').textContent.trim(),
  };
}

// ─── 纯函数测试（直接 require，不需要 DOM） ──────────────────────────

const { recalcProcurementItem } = require('../../static/procurement/js/procurement_recalc.js');

describe('recalcProcurementItem 纯函数', function () {
  test('模块可以加载', function () {
    assert.strictEqual(typeof recalcProcurementItem, 'function');
  });

  test('两个合法来源，汇总 = 30 + 40 = 70', function () {
    const result = recalcProcurementItem([
      { value: '30', max: 50, removed: false },
      { value: '40', max: 60, removed: false },
    ]);
    assert.strictEqual(result.qtyNeededTotal, 70);
    assert.strictEqual(result.qtyToPurchase, 70);
    assert.strictEqual(result.allRemoved, false);
    assert.deepStrictEqual(result.errors, [null, null]);
  });

  test('空字符串：不计入汇总，显示错误', function () {
    const result = recalcProcurementItem([
      { value: '', max: 50, removed: false },
      { value: '40', max: 60, removed: false },
    ]);
    assert.strictEqual(result.qtyNeededTotal, 40);
    assert.ok(result.errors[0] !== null, '空值应有错误');
    assert.strictEqual(result.errors[1], null);
  });

  test('非数字（abc）：不计入汇总，显示错误', function () {
    const result = recalcProcurementItem([
      { value: 'abc', max: 50, removed: false },
      { value: '40', max: 60, removed: false },
    ]);
    assert.strictEqual(result.qtyNeededTotal, 40);
    assert.ok(result.errors[0] !== null);
  });

  test('超过上限（55 > 50）：不计入汇总，显示错误', function () {
    const result = recalcProcurementItem([
      { value: '55', max: 50, removed: false },
      { value: '40', max: 60, removed: false },
    ]);
    assert.strictEqual(result.qtyNeededTotal, 40);
    assert.ok(result.errors[0] !== null);
  });

  test('小于等于 0（-5 和 0）：不计入汇总，显示错误', function () {
    const resultNeg = recalcProcurementItem([{ value: '-5', max: 50, removed: false }]);
    assert.strictEqual(resultNeg.qtyNeededTotal, 0);
    assert.ok(resultNeg.errors[0] !== null);

    const resultZero = recalcProcurementItem([{ value: '0', max: 50, removed: false }]);
    assert.strictEqual(resultZero.qtyNeededTotal, 0);
    assert.ok(resultZero.errors[0] !== null);
  });

  test('勾选移除的来源不计入汇总', function () {
    const result = recalcProcurementItem([
      { value: '30', max: 50, removed: true },
      { value: '40', max: 60, removed: false },
    ]);
    assert.strictEqual(result.qtyNeededTotal, 40);
    assert.strictEqual(result.allRemoved, false);
  });

  test('全部勾选移除：allRemoved = true，汇总为 0', function () {
    const result = recalcProcurementItem([
      { value: '30', max: 50, removed: true },
      { value: '40', max: 60, removed: true },
    ]);
    assert.strictEqual(result.qtyNeededTotal, 0);
    assert.strictEqual(result.qtyToPurchase, 0);
    assert.strictEqual(result.allRemoved, true);
  });

  test('需采购数量 = 需求汇总数量（库存平衡恒为 0）', function () {
    const result = recalcProcurementItem([
      { value: '25.5', max: 100, removed: false },
    ]);
    assert.strictEqual(result.qtyNeededTotal, 25.5);
    assert.strictEqual(result.qtyToPurchase, 25.5);
  });
});

// ─── DOM 集成测试：逐字输入后立即更新 ──────────────────

describe('编辑页逐字输入后汇总数立即更新', function () {
  test('修改第二个来源 40→10，汇总从 70 变为 40', function () {
    const dom = setupDOM(buildEditHTML());
    const input2 = getInput(dom, 1);

    input2.value = '10';
    fireInput(input2);

    const { needed, purchase } = getSummaryCells(dom);
    assert.strictEqual(needed, '40', '需求汇总数量应为 30+10=40');
    assert.strictEqual(purchase, '40', '需采购数量应为 40');
  });

  test('修改第一个来源 30→5，汇总从 70 变为 45', function () {
    const dom = setupDOM(buildEditHTML());
    const input1 = getInput(dom, 0);

    input1.value = '5';
    fireInput(input1);

    const { needed } = getSummaryCells(dom);
    assert.strictEqual(needed, '45', '需求汇总数量应为 5+40=45');
  });

  test('清空输入框：汇总只计另一个，并显示错误', function () {
    const dom = setupDOM(buildEditHTML());
    const input1 = getInput(dom, 0);

    input1.value = '';
    fireInput(input1);

    const { needed } = getSummaryCells(dom);
    assert.strictEqual(needed, '40', '清空后只计另一个来源 40');

    const errSpan = input1.parentElement.querySelector('.validation-error');
    assert.ok(errSpan, '应有错误提示元素');
    assert.notStrictEqual(errSpan.style.display, 'none', '错误提示应可见');
    assert.ok(errSpan.textContent.length > 0, '错误提示应有内容');
  });

  test('输入非数字 abc：显示红字错误', function () {
    const dom = setupDOM(buildEditHTML());
    const input1 = getInput(dom, 0);

    input1.value = 'abc';
    fireInput(input1);

    const errSpan = input1.parentElement.querySelector('.validation-error');
    assert.notStrictEqual(errSpan.style.display, 'none', '错误提示应可见');
    assert.ok(errSpan.textContent.includes('数字'), '错误提示应提到数字');
  });

  test('输入超过上限 55（max=50）：显示红字错误，不计入汇总', function () {
    const dom = setupDOM(buildEditHTML());
    const input1 = getInput(dom, 0);

    input1.value = '55';
    fireInput(input1);

    const errSpan = input1.parentElement.querySelector('.validation-error');
    assert.notStrictEqual(errSpan.style.display, 'none', '超上限错误应可见');

    const { needed } = getSummaryCells(dom);
    assert.strictEqual(needed, '40', '超上限不计入，只剩 40');
  });

  test('输入 0 或负数：显示错误，不计入汇总', function () {
    const dom = setupDOM(buildEditHTML());
    const input1 = getInput(dom, 0);

    input1.value = '0';
    fireInput(input1);
    const { needed: neededZero } = getSummaryCells(dom);
    assert.strictEqual(neededZero, '40', '0 不计入汇总');

    input1.value = '-5';
    fireInput(input1);
    const { needed: neededNeg } = getSummaryCells(dom);
    assert.strictEqual(neededNeg, '40', '负数不计入汇总');
  });

  test('从非法值改为合法值后，错误提示消失', function () {
    const dom = setupDOM(buildEditHTML());
    const input1 = getInput(dom, 0);

    input1.value = 'abc';
    fireInput(input1);
    const errSpan = input1.parentElement.querySelector('.validation-error');
    assert.notStrictEqual(errSpan.style.display, 'none', '错误应可见');

    input1.value = '20';
    fireInput(input1);
    assert.strictEqual(errSpan.style.display, 'none', '修正后错误应隐藏');

    const { needed } = getSummaryCells(dom);
    assert.strictEqual(needed, '60', '20+40=60');
  });
});

// ─── 勾选移除 ──────────────────────────────────────────

describe('勾选移除立即更新汇总', function () {
  test('勾选第一个来源的移除，汇总从 70 变为 40', function () {
    const dom = setupDOM(buildEditHTML());
    const cb1 = getCheckbox(dom, 0);

    cb1.checked = true;
    fireChange(cb1);

    const { needed } = getSummaryCells(dom);
    assert.strictEqual(needed, '40', '移除第一个来源后，只剩 40');
  });

  test('取消勾选后恢复', function () {
    const dom = setupDOM(buildEditHTML());
    const cb1 = getCheckbox(dom, 0);

    cb1.checked = true;
    fireChange(cb1);
    assert.strictEqual(getSummaryCells(dom).needed, '40');

    cb1.checked = false;
    fireChange(cb1);
    assert.strictEqual(getSummaryCells(dom).needed, '70', '取消移除后恢复 70');
  });

  test('全部勾选移除：显示"保存后将删除此明细"', function () {
    const dom = setupDOM(buildEditHTML());
    const cb1 = getCheckbox(dom, 0);
    const cb2 = getCheckbox(dom, 1);

    cb1.checked = true;
    fireChange(cb1);
    cb2.checked = true;
    fireChange(cb2);

    const hint = dom.window.document.querySelector('.all-removed-hint');
    assert.ok(hint, '应有 all-removed-hint 元素');
    assert.notStrictEqual(hint.style.display, 'none', '全部移除提示应可见');
    assert.ok(hint.textContent.includes('删除此明细'), '提示文字应包含删除信息');
  });

  test('全部移除后再取消一个：提示消失，汇总更新', function () {
    const dom = setupDOM(buildEditHTML());
    const cb1 = getCheckbox(dom, 0);
    const cb2 = getCheckbox(dom, 1);

    cb1.checked = true;
    fireChange(cb1);
    cb2.checked = true;
    fireChange(cb2);

    cb1.checked = false;
    fireChange(cb1);

    const hint = dom.window.document.querySelector('.all-removed-hint');
    assert.strictEqual(hint.style.display, 'none', '取消一个后提示应隐藏');
    assert.strictEqual(getSummaryCells(dom).needed, '30', '只剩第一个来源 30');
  });
});

// ─── Bug 1：浮点精度 ──────────────────────────────────────

function buildFiveSourceHTML() {
  const vals = ['2.2640', '1.8110', '2.6580', '0.4530', '0.4530'];
  const maxes = ['10', '10', '10', '10', '10'];
  const rows = vals.map(
    (v, i) => `
    <tr class="source-row">
      <td>XQ00020${i}</td>
      <td><input type="hidden" class="demand-item-id" value="${2000 + i}"></td>
      <td>
        <input type="text" inputmode="decimal"
               class="qty-input alloc-qty-input"
               value="${v}"
               data-max="${maxes[i]}"
               data-item-id="201">
        <span class="validation-error" style="color:red;display:none;"></span>
        <span class="max-hint">(最多 ${maxes[i]})</span>
      </td>
      <td>
        <input type="checkbox" class="alloc-remove-checkbox" data-item-id="201">
      </td>
    </tr>`
  );
  return `<!DOCTYPE html>
<html><head></head><body>
<form id="edit-form" method="post">
  <table><tbody>
    <tr class="item-row" data-item-id="201">
      <td>1</td>
      <td class="text-right qty-needed-total">7.6390</td>
      <td class="text-right qty-to-purchase">7.6390</td>
    </tr>
    <tr class="source-section expanded" id="source-201">
      <td colspan="11">
        <table class="source-table"><tbody>${rows.join('')}</tbody></table>
        <div class="all-removed-hint" style="display:none;color:red;font-weight:bold;">保存后将删除此明细</div>
      </td>
    </tr>
  </tbody></table>
</form>
</body></html>`;
}

describe('Bug 1：浮点精度（5 个来源勾选后汇总应为 7.639）', function () {
  test('纯函数：5 个含小数的来源汇总，最多三位小数', function () {
    const result = recalcProcurementItem([
      { value: '2.264', max: 10, removed: false },
      { value: '1.811', max: 10, removed: false },
      { value: '2.658', max: 10, removed: false },
      { value: '0.453', max: 10, removed: false },
      { value: '0.453', max: 10, removed: false },
    ]);
    assert.strictEqual(result.qtyNeededTotal, 7.639);
    assert.strictEqual(result.qtyToPurchase, 7.639);
  });

  test('DOM：勾选再取消全部勾选后，汇总不出现 7.638999999999999', function () {
    const dom = setupDOM(buildFiveSourceHTML());
    const cbs = dom.window.document.querySelectorAll('.alloc-remove-checkbox');

    for (let i = 0; i < cbs.length; i++) {
      cbs[i].checked = true;
      fireChange(cbs[i]);
    }

    for (let i = 0; i < cbs.length; i++) {
      cbs[i].checked = false;
      fireChange(cbs[i]);
    }

    const row = dom.window.document.querySelector('.item-row');
    const needed = row.querySelector('.qty-needed-total').textContent.trim();
    const purchase = row.querySelector('.qty-to-purchase').textContent.trim();
    assert.ok(
      !needed.includes('999999'),
      '需求汇总数量不应出现浮点误差：' + needed
    );
    assert.ok(
      !purchase.includes('999999'),
      '需采购数量不应出现浮点误差：' + purchase
    );
  });
});

// ─── Bug 2：多行来源全部勾选后提示不显示 ─────────────────

describe('Bug 2：多行来源全部勾选后"保存后将删除此明细"应显示', function () {
  test('5 个来源全部勾选：提示可见', function () {
    const dom = setupDOM(buildFiveSourceHTML());
    const cbs = dom.window.document.querySelectorAll('.alloc-remove-checkbox');

    for (let i = 0; i < cbs.length; i++) {
      cbs[i].checked = true;
      fireChange(cbs[i]);
    }

    const hint = dom.window.document.querySelector('.all-removed-hint');
    assert.ok(hint, '应有 all-removed-hint 元素');
    assert.notStrictEqual(
      hint.style.display,
      'none',
      '5 个来源全部勾选后，提示应可见'
    );
  });

  test('5 个来源全部勾选后再取消一个：提示隐藏', function () {
    const dom = setupDOM(buildFiveSourceHTML());
    const cbs = dom.window.document.querySelectorAll('.alloc-remove-checkbox');

    for (let i = 0; i < cbs.length; i++) {
      cbs[i].checked = true;
      fireChange(cbs[i]);
    }
    cbs[0].checked = false;
    fireChange(cbs[0]);

    const hint = dom.window.document.querySelector('.all-removed-hint');
    assert.strictEqual(hint.style.display, 'none', '取消一个后提示应隐藏');
  });
});

// ─── 回车不提交表单 ──────────────────────────────────────

describe('回车不提交表单', function () {
  test('在纳入数量框里按回车，表单不提交，输入内容还在', function () {
    const dom = setupDOM(buildEditHTML());
    const win = dom.window;
    const input1 = getInput(dom, 0);

    let submitted = false;
    const form = win.document.getElementById('edit-form');
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      submitted = true;
    });

    input1.value = '25';
    fireInput(input1);

    input1.dispatchEvent(
      new win.KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true })
    );
    input1.dispatchEvent(
      new win.KeyboardEvent('keypress', { key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true })
    );
    input1.dispatchEvent(
      new win.KeyboardEvent('keyup', { key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true })
    );

    assert.strictEqual(submitted, false, '按回车后表单不应提交');
    assert.strictEqual(input1.value, '25', '输入框内容应保留');
    assert.strictEqual(getSummaryCells(dom).needed, '65', '25+40=65，汇总应更新');
  });
});
