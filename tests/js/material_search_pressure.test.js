/**
 * 缺陷修复测试：物资搜索下拉（material_search.js，jsdom）
 *
 * 1. 搜索结果包含带压力等级的物资时，下拉正确显示 "PN 16" 等文本。
 * 2. 搜索请求失败（HTTP 500 / 网络错误）时，下拉显示中文错误提示。
 * 3. 没有匹配结果时，下拉显示"没有找到"，不能没有反应。
 * 4. 点击结果后，输入框显示完整物资信息（含压力等级），隐藏域写入物资 id。
 */

const { describe, it, beforeEach, afterEach } = require('node:test');
const assert = require('node:assert/strict');
const { JSDOM } = require('jsdom');
const fs = require('fs');
const path = require('path');

const materialFormatCode = fs.readFileSync(
  path.join(__dirname, '../../static/js/material_format.js'),
  'utf-8'
);
const materialSearchCode = fs.readFileSync(
  path.join(__dirname, '../../static/planning/js/material_search.js'),
  'utf-8'
);

const PAGE_HTML = `<!DOCTYPE html><html lang="zh-hans"><head></head><body>
  <div class="item-row" id="row1">
    <input type="hidden" name="material_id" value="">
    <input type="text" name="material_search" class="material-search-input">
    <input type="text" name="item_unit" value="">
  </div>
</body></html>`;

function buildDom() {
  const dom = new JSDOM(PAGE_HTML, {
    url: 'http://localhost:8000/planning/demand-plan/new/',
    runScripts: 'dangerously',
    pretendToBeVisual: true,
  });
  const { window } = dom;
  const script1 = window.document.createElement('script');
  script1.textContent = materialFormatCode;
  window.document.body.appendChild(script1);
  const script2 = window.document.createElement('script');
  script2.textContent = materialSearchCode;
  window.document.body.appendChild(script2);
  return dom;
}

function stubFetch(window, handler) {
  window.fetch = async (url) => handler(url);
}

function jsonResponse(data, ok = true, status = 200) {
  return { ok, status, json: async () => data };
}

const ELBOW_RESULTS = [
  {
    id: 11,
    code: 'M00000034-001',
    name: '弯头',
    spec: 'Φ219×8',
    texture: '20',
    pressure: 'PN 16',
    standard: 'GB/T 12459-2017',
    unit: '个',
    siteUnit: '',
    alias_hint: '',
  },
  {
    id: 12,
    code: 'M00000034-002',
    name: '弯头',
    spec: 'Φ219×8',
    texture: '20',
    pressure: 'PN 25',
    standard: 'GB/T 12459-2017',
    unit: '个',
    siteUnit: '',
    alias_hint: '',
  },
];

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function typeAndWait(window, text, waitMs = 450) {
  const input = window.document.querySelector('.material-search-input');
  input.value = text;
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(waitMs);
  return window.document.querySelector('.material-search-dropdown');
}

describe('物资搜索下拉（录入页）', () => {
  let dom;

  beforeEach(() => {
    dom = buildDom();
    const row = dom.window.document.getElementById('row1');
    const input = dom.window.document.querySelector('.material-search-input');
    dom.window.initMaterialSearch(input, row);
  });

  afterEach(() => {
    dom.window.close();
  });

  it('搜索 219 命中带压力等级的弯头，下拉显示 PN 16 / PN 25', async () => {
    const { window } = dom;
    stubFetch(window, () => jsonResponse(ELBOW_RESULTS));

    const dropdown = await typeAndWait(window, '219');
    assert.ok(dropdown, '应创建下拉框');
    assert.equal(dropdown.style.display, 'block');
    const items = dropdown.querySelectorAll('.search-result-item');
    assert.equal(items.length, 2);
    assert.ok(items[0].textContent.includes('PN 16'), '第一条应显示压力等级 PN 16');
    assert.ok(items[1].textContent.includes('PN 25'), '第二条应显示压力等级 PN 25');
    assert.ok(items[0].textContent.includes('弯头'));
    assert.ok(items[0].textContent.includes('Φ219×8'));
    assert.ok(items[0].textContent.includes('个'));
  });

  it('搜索请求失败（HTTP 500）时显示中文错误提示', async () => {
    const { window } = dom;
    stubFetch(window, () => jsonResponse({}, false, 500));

    const dropdown = await typeAndWait(window, '219');
    assert.ok(dropdown, '失败时也要有下拉提示，不能没有反应');
    assert.equal(dropdown.style.display, 'block');
    assert.ok(dropdown.textContent.includes('搜索请求失败'), '应显示搜索失败提示：' + dropdown.textContent);
    assert.ok(dropdown.querySelector('.search-error-msg'), '错误提示应有 search-error-msg 标记');
  });

  it('网络异常时显示中文错误提示', async () => {
    const { window } = dom;
    window.fetch = async () => {
      throw new Error('network down');
    };

    const dropdown = await typeAndWait(window, '弯头');
    assert.ok(dropdown);
    assert.ok(dropdown.textContent.includes('搜索请求失败'), '网络异常也应显示错误提示');
  });

  it('没有匹配结果时显示"没有找到"', async () => {
    const { window } = dom;
    stubFetch(window, () => jsonResponse([]));

    const dropdown = await typeAndWait(window, '不存在的物资');
    assert.ok(dropdown);
    assert.equal(dropdown.style.display, 'block');
    assert.ok(dropdown.textContent.includes('没有找到'), '应显示"没有找到"：' + dropdown.textContent);
  });

  it('点击搜索结果后输入框显示完整信息（含压力等级）并写入物资 id', async () => {
    const { window } = dom;
    stubFetch(window, () => jsonResponse(ELBOW_RESULTS));

    const dropdown = await typeAndWait(window, '弯头');
    dropdown.querySelectorAll('.search-result-item')[0].dispatchEvent(new window.Event('click'));

    const doc = window.document;
    const input = doc.querySelector('.material-search-input');
    assert.ok(input.value.includes('M00000034-001'), '输入框应包含物资编码：' + input.value);
    assert.ok(input.value.includes('弯头'));
    assert.ok(input.value.includes('PN 16'), '输入框应包含压力等级：' + input.value);
    assert.ok(input.value.includes('GB/T 12459-2017'));
    assert.equal(doc.querySelector('input[name="material_id"]').value, '11');
    assert.equal(doc.querySelector('input[name="item_unit"]').value, '个');
  });
});
