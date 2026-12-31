/**
 * 缺陷修复测试：合同页无计划物资搜索（contract_new.js，jsdom）
 *
 * 1. 搜索结果包含带压力等级的物资时，下拉正确显示 "PN 16" 等文本。
 * 2. 搜索请求失败（HTTP 500 / 网络错误）时，下拉显示中文错误提示（原来完全无反应）。
 * 3. 没有匹配结果时，下拉显示"没有找到"（原来直接隐藏，没有任何反应）。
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

function buildPage() {
  return `<!DOCTYPE html><html lang="zh-hans"><head></head><body>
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
        <td id="totalPriceExcl">-</td><td id="totalExclTax">0.00</td>
        <td id="totalTax">0.00</td><td id="totalInclTax">0.00</td>
      </tr></tfoot>
    </table>
    <button type="button" id="addNoPlanRow">+ 添加无采购计划物资</button>
  </form>
  <div id="excessModal" style="display:none;"><table><tbody id="excessModalBody"></tbody></table>
    <button id="excessCancelBtn">取消</button><button id="excessConfirmBtn">确认保存</button>
  </div>
  <script>${decimalJsCode}</script>
  <script>window.__TAX_RATE_CHOICES = [{value: "13", label: "13%"}];</script>
  <script>${materialFormatCode}</script>
  <script>${contractNewCode}</script>
</body></html>`;
}

const ELBOW_RESULTS = {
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

describe('合同页无计划物资搜索', () => {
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

  it('搜索结果带压力等级时正确显示', async () => {
    window.fetch = async () => ({ ok: true, status: 200, json: async () => ELBOW_RESULTS });

    const resultsDiv = await addRowAndSearch(window, document, '弯头');
    const item = resultsDiv.querySelector('.search-item');
    assert.ok(item, '应渲染搜索结果项');
    assert.ok(item.textContent.includes('PN 16'), '应显示压力等级：' + item.textContent);
    assert.ok(item.textContent.includes('M00000034-001'));
    assert.ok(item.textContent.includes('弯头'));
  });

  it('点击结果后填入完整物资信息（含压力等级）', async () => {
    window.fetch = async () => ({ ok: true, status: 200, json: async () => ELBOW_RESULTS });

    const resultsDiv = await addRowAndSearch(window, document, '219');
    resultsDiv.querySelector('.search-item').dispatchEvent(new window.Event('click'));

    const input = document.querySelector('[data-field="material_search"]');
    assert.ok(input.value.includes('PN 16'), '输入框应包含压力等级：' + input.value);
    assert.ok(input.value.includes('弯头'));
    const row = document.getElementById('citem-0');
    assert.equal(row.querySelector('.unit-cell').textContent, '个');
  });

  it('搜索请求失败（HTTP 500）时显示中文错误提示', async () => {
    window.fetch = async () => ({ ok: false, status: 500, json: async () => ({}) });

    const resultsDiv = await addRowAndSearch(window, document, '弯头');
    const err = resultsDiv.querySelector('.search-error-msg');
    assert.ok(err, '失败时必须有错误提示，不能没有反应');
    assert.ok(err.textContent.includes('搜索请求失败'), err.textContent);
  });

  it('服务器返回非 JSON 时显示中文错误提示', async () => {
    window.fetch = async () => ({
      ok: true,
      status: 200,
      json: async () => {
        throw new Error('not json');
      },
    });

    const resultsDiv = await addRowAndSearch(window, document, '弯头');
    assert.ok(resultsDiv.querySelector('.search-error-msg'), '解析失败也要提示');
  });

  it('网络异常时显示中文错误提示', async () => {
    window.fetch = async () => {
      throw new Error('network down');
    };

    const resultsDiv = await addRowAndSearch(window, document, '弯头');
    assert.ok(resultsDiv.querySelector('.search-error-msg'), '网络异常也要提示');
  });

  it('没有匹配结果时显示"没有找到"', async () => {
    window.fetch = async () => ({ ok: true, status: 200, json: async () => ({ results: [] }) });

    const resultsDiv = await addRowAndSearch(window, document, '不存在的物资');
    const empty = resultsDiv.querySelector('.search-empty-msg');
    assert.ok(empty, '无匹配时必须有提示，不能直接隐藏');
    assert.ok(empty.textContent.includes('没有找到'), empty.textContent);
  });
});
