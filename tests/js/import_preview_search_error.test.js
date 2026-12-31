/**
 * 缺陷修复测试：导入预览页未匹配行搜索下拉（import_preview.js，jsdom）
 *
 * 1. 搜索结果包含带压力等级的物资时，下拉正确显示 "PN 16" 等文本。
 * 2. 搜索请求失败时，下拉显示中文错误提示（原来把失败当成"无匹配结果"）。
 * 3. 没有匹配结果时，下拉显示"没有找到"。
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
const importPreviewCode = fs.readFileSync(
  path.join(__dirname, '../../static/planning/js/import_preview.js'),
  'utf-8'
);

const PAGE_HTML = `<!DOCTYPE html><html lang="zh-hans"><head></head><body>
  <table><tbody>
    <tr class="import-row" id="row-2" data-excel-row="2" data-match-status="unmatched"
        data-has-errors="0" data-has-warnings="0" data-needs-qty-confirm="0"
        data-excel-unit="个" data-excel-qty="100" data-original-remark="">
      <td>
        <div class="unmatched-container" data-row="2">
          <em class="text-danger unmatched-hint">未匹配到物资</em>
          <div class="unmatched-search-area">
            <input type="text" class="form-control form-control-sm unmatched-search-input"
                   placeholder="搜索物资..." data-row="2" autocomplete="off">
            <div class="unmatched-dropdown" data-row="2" style="display:none;"></div>
          </div>
          <div class="unmatched-selected-area" style="display:none;">
            <span class="text-success unmatched-selected-display" data-row="2"></span>
          </div>
          <input type="hidden" name="select_2" value="" class="selection-input unmatched-input" data-row="2">
        </div>
      </td>
    </tr>
  </tbody></table>
</body></html>`;

function buildDom() {
  const dom = new JSDOM(PAGE_HTML, {
    url: 'http://localhost:8000/planning/import/preview/abc/',
    runScripts: 'dangerously',
    pretendToBeVisual: true,
  });
  const { window } = dom;
  const s1 = window.document.createElement('script');
  s1.textContent = materialFormatCode;
  window.document.body.appendChild(s1);
  const s2 = window.document.createElement('script');
  s2.textContent = importPreviewCode;
  window.document.body.appendChild(s2);
  window.ImportPreview.initImportPreview(window.document);
  return dom;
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
    alias_hint: '',
  },
];

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function typeAndWait(window, text, waitMs = 450) {
  const input = window.document.querySelector('.unmatched-search-input');
  input.value = text;
  input.dispatchEvent(new window.Event('input', { bubbles: true }));
  await sleep(waitMs);
  return window.document.querySelector('.unmatched-dropdown[data-row="2"]');
}

describe('导入预览未匹配行搜索下拉', () => {
  let dom;

  beforeEach(() => {
    dom = buildDom();
  });

  afterEach(() => {
    dom.window.close();
  });

  it('搜索结果带压力等级时正确显示', async () => {
    const { window } = dom;
    window.fetch = async () => jsonResponse(ELBOW_RESULTS);

    const dd = await typeAndWait(window, '弯头');
    assert.equal(dd.style.display, 'block');
    const item = dd.querySelector('.ip-search-item');
    assert.ok(item, '应渲染搜索结果项');
    assert.ok(item.textContent.includes('PN 16'), '应显示压力等级：' + item.textContent);
    assert.ok(item.textContent.includes('弯头'));
  });

  it('搜索请求失败（HTTP 500）时显示中文错误提示', async () => {
    const { window } = dom;
    window.fetch = async () => jsonResponse({}, false, 500);

    const dd = await typeAndWait(window, '弯头');
    assert.equal(dd.style.display, 'block', '失败时下拉也要显示，不能没有反应');
    assert.ok(dd.textContent.includes('搜索请求失败'), '应显示错误提示：' + dd.textContent);
    assert.ok(dd.querySelector('.search-error-msg'));
  });

  it('网络异常时显示中文错误提示', async () => {
    const { window } = dom;
    window.fetch = async () => {
      throw new Error('network down');
    };

    const dd = await typeAndWait(window, '弯头');
    assert.ok(dd.textContent.includes('搜索请求失败'), '网络异常也应显示错误提示');
  });

  it('没有匹配结果时显示"没有找到"', async () => {
    const { window } = dom;
    window.fetch = async () => jsonResponse([]);

    const dd = await typeAndWait(window, '不存在');
    assert.equal(dd.style.display, 'block');
    assert.ok(dd.textContent.includes('没有找到'), '应显示"没有找到"：' + dd.textContent);
  });
});
