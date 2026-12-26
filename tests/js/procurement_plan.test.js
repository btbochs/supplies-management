/**
 * T5a: 采购计划 JS 测试（jsdom）
 *
 * 测试展开/收起来源行的交互。
 */

const assert = require('assert');
const { test, describe } = require('node:test');
const { JSDOM } = require('jsdom');
const path = require('path');
const fs = require('fs');

const jsSource = fs.readFileSync(
  path.join(__dirname, '../../static/procurement/js/procurement_plan.js'),
  'utf-8'
);

function buildTestHTML() {
  return `<!DOCTYPE html>
<html>
<head></head>
<body>
<table>
  <tbody>
    <tr>
      <td>1</td>
      <td><span class="toggle-btn" onclick="toggleSources('sources-1')">2 条来源</span></td>
    </tr>
    <tr class="source-row" id="sources-1">
      <td colspan="2">来源详情</td>
    </tr>
    <tr>
      <td>2</td>
      <td><span class="toggle-btn" onclick="toggleSources('sources-2')">1 条来源</span></td>
    </tr>
    <tr class="source-row" id="sources-2">
      <td colspan="2">来源详情</td>
    </tr>
  </tbody>
</table>
</body>
</html>`;
}

describe('采购计划展开/收起功能', function () {
  test('点击展开按钮显示来源行', function () {
    const dom = new JSDOM(buildTestHTML(), {
      url: 'http://localhost/procurement/plan/1/',
      runScripts: 'dangerously',
    });
    const win = dom.window;

    win.eval(jsSource);

    const sourceRow = win.document.getElementById('sources-1');
    assert.strictEqual(sourceRow.classList.contains('expanded'), false, '初始状态应该未展开');

    win.toggleSources('sources-1');
    assert.strictEqual(sourceRow.classList.contains('expanded'), true, '点击后应该展开');
  });

  test('再次点击收起来源行', function () {
    const dom = new JSDOM(buildTestHTML(), {
      url: 'http://localhost/procurement/plan/1/',
      runScripts: 'dangerously',
    });
    const win = dom.window;

    win.eval(jsSource);

    const sourceRow = win.document.getElementById('sources-1');

    win.toggleSources('sources-1');
    assert.strictEqual(sourceRow.classList.contains('expanded'), true, '第一次点击应该展开');

    win.toggleSources('sources-1');
    assert.strictEqual(sourceRow.classList.contains('expanded'), false, '第二次点击应该收起');
  });

  test('不同项目的展开互不影响', function () {
    const dom = new JSDOM(buildTestHTML(), {
      url: 'http://localhost/procurement/plan/1/',
      runScripts: 'dangerously',
    });
    const win = dom.window;

    win.eval(jsSource);

    const sourceRow1 = win.document.getElementById('sources-1');
    const sourceRow2 = win.document.getElementById('sources-2');

    win.toggleSources('sources-1');
    assert.strictEqual(sourceRow1.classList.contains('expanded'), true, '项目1应该展开');
    assert.strictEqual(sourceRow2.classList.contains('expanded'), false, '项目2应该保持收起');
  });
});
