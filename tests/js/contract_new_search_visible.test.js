/**
 * 缺陷修复测试：合同页"无采购计划"物资搜索下拉在真实浏览器里必须真的看得见。
 *
 * 背景：.material-search-results 是被 CSS 类规则 display:none 隐藏的，
 * JS 里用 resultsDiv.style.display = "" 只是清掉行内样式，样式表的 display:none
 * 仍然生效，所以浏览器里点了搜索毫无反应（jsdom 不加载页面 CSS，测不出来）。
 * 本测试把 templates/procurement/partials/_contract_form_styles.html 的真实 CSS
 * 注入 jsdom，用 getComputedStyle 断言下拉确实可见。
 */

const { describe, it, beforeEach, afterEach } = require('node:test');
const assert = require('node:assert/strict');
const { JSDOM } = require('jsdom');
const fs = require('fs');
const path = require('path');

const decimalJsCode = fs.readFileSync(path.join(__dirname, '../../static/vendor/decimal.js'), 'utf-8');
const materialFormatCode = fs.readFileSync(path.join(__dirname, '../../static/js/material_format.js'), 'utf-8');
const contractNewCode = fs.readFileSync(
  path.join(__dirname, '../../static/procurement/js/contract_new.js'),
  'utf-8'
);
const contractCss = fs.readFileSync(
  path.join(__dirname, '../../templates/procurement/partials/_contract_form_styles.html'),
  'utf-8'
);

function buildPage() {
  return `<!DOCTYPE html><html lang="zh-hans"><head><style>${contractCss}</style></head><body>
  <form method="post" id="contractForm">
    <input type="hidden" name="items_json" id="itemsJson" value="[]">
    <input type="hidden" name="confirmed" id="confirmedField" value="0">
    <select name="procurement_source" id="procurementSource">
      <option value="project_self">项目自采</option>
    </select>
    <select name="supplier_id" id="supplierId">
      <option value="1" data-contact="张三" data-phone="138">测试供应商</option>
    </select>
    <select name="contract_type" id="contractType"><option value="normal">普通采购合同</option></select>
    <select name="pricing_method" id="pricingMethod"><option value="fixed_unit">固定单价</option></select>
    <div id="entrustField" style="display:none;"></div>
    <div id="amountDiffHint" style="display:none;"></div>
    <table><tbody id="planItemsBody"></tbody></table>
    <table><tbody id="contractItemsBody"></tbody>
      <tfoot><tr>
        <td id="totalPriceExcl">-</td><td id="totalExclTax">0.00</td><td id="totalTax">0.00</td><td id="totalInclTax">0.00</td>
      </tr></tfoot>
    </table>
    <button type="button" id="addNoPlanRow">+ 添加无采购计划物资</button>
  </form>
  <script>${decimalJsCode}</script>
  <script>window.__TAX_RATE_CHOICES = [{value: "13", label: "13%"}];</script>
  <script>${materialFormatCode}</script>
  <script>${contractNewCode}</script>
</body></html>`;
}

const PN16_RESULTS = {
  results: [
    {
      id: 11,
      material_code: 'M00000034-001',
      name: '弯头',
      spec_model: 'Φ219×8',
      material_texture: '20',
      pressure: 'PN 16',
      standard_no: 'GB/T 12459-2017',
      unit: '个',
      alias_hint: '',
    },
  ],
};

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function addRowAndSearch(window, document, text, waitMs = 500) {
  document.getElementById('addNoPlanRow').dispatchEvent(new window.Event('click'));
  const input = document.querySelector('[data-field="material_search"]');
  assert.ok(input, '应生成无计划物资行和搜索框');
  input.value = text;
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(waitMs);
  return document.querySelector('.material-search-results');
}

function assertVisible(window, element, what) {
  const display = window.getComputedStyle(element).display;
  assert.notEqual(display, 'none', `${what}在浏览器里必须可见（computed display=${display}）`);
}

describe('合同页无计划物资搜索下拉可见性', () => {
  let dom, window, document;

  beforeEach(() => {
    dom = new JSDOM(buildPage(), {
      url: 'http://localhost:8000/procurement/contract/new/',
      runScripts: 'dangerously',
      pretendToBeVisual: true,
    });
    window = dom.window;
    document = window.document;
    document.dispatchEvent(new window.Event('DOMContentLoaded'));
  });

  afterEach(() => {
    dom.window.close();
  });

  it('搜到结果时下拉可见', async () => {
    window.fetch = async () => ({ ok: true, status: 200, json: async () => PN16_RESULTS });

    const resultsDiv = await addRowAndSearch(window, document, 'PN16');
    assert.ok(resultsDiv.querySelector('.search-item'), '应渲染搜索结果项');
    assertVisible(window, resultsDiv, '搜索结果下拉');
    assert.ok(resultsDiv.querySelector('.search-item').textContent.includes('PN 16'));
  });

  it('没有匹配结果时提示可见', async () => {
    window.fetch = async () => ({ ok: true, status: 200, json: async () => ({ results: [] }) });

    const resultsDiv = await addRowAndSearch(window, document, '不存在的物资');
    assert.ok(resultsDiv.querySelector('.search-empty-msg'), '应有"没有找到"提示');
    assertVisible(window, resultsDiv, '无匹配提示');
  });

  it('请求失败时错误提示可见', async () => {
    window.fetch = async () => ({ ok: false, status: 500, json: async () => ({}) });

    const resultsDiv = await addRowAndSearch(window, document, '弯头');
    assert.ok(resultsDiv.querySelector('.search-error-msg'), '应有错误提示');
    assertVisible(window, resultsDiv, '错误提示');
  });

  it('清空关键词后下拉隐藏', async () => {
    window.fetch = async () => ({ ok: true, status: 200, json: async () => PN16_RESULTS });

    const resultsDiv = await addRowAndSearch(window, document, 'PN16');
    assertVisible(window, resultsDiv, '搜索结果下拉');

    const input = document.querySelector('[data-field="material_search"]');
    input.value = '';
    input.dispatchEvent(new window.Event('input', { bubbles: true }));
    await sleep(50);
    assert.equal(window.getComputedStyle(resultsDiv).display, 'none', '清空后应隐藏');
  });
});
