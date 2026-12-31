/**
 * 缺陷修复测试：点筛选图标时页面滚动，不能把刚打开的筛选面板关掉。
 *
 * 背景：表格很宽时，点最右侧列的筛选图标会先把图标滚进视口，浏览器在这次点击
 * 之后才派发 scroll 事件；ColumnFilter 的"滚动即关闭面板"于是把刚打开的面板关掉，
 * 使用者看到的现象是"点了一下筛选，面板一闪就没了"。
 * 修复：滚动监听延到下一帧再挂（scroll 事件在动画帧回调之前派发），
 * 面板打开之后用户真的滚动页面，仍然关闭。
 */

const { describe, it, beforeEach, afterEach } = require("node:test");
const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");
const fs = require("fs");
const path = require("path");

const columnFilterCode = fs.readFileSync(path.join(__dirname, "../../static/js/column_filter.js"), "utf8");

function buildPage() {
  return `<!DOCTYPE html><html lang="zh-hans"><head>
<style>
.filter-panel{position:absolute;display:none;}
</style>
</head><body>
<table><thead><tr>
  <th>
    集团编号
    <span class="filter-icon" data-field="group_system_no"></span>
    <div class="filter-panel" data-filter-panel="group_system_no">
      <h4>筛选集团编号</h4>
      <div class="filter-checkbox-list">
        <div class="filter-option"><input type="checkbox" name="group_system_no" value="JT-001"><label>JT-001</label></div>
      </div>
      <div class="filter-panel-buttons">
        <button class="filter-clear" type="button">清除</button>
        <button class="filter-apply" type="button">应用</button>
      </div>
    </div>
  </th>
</tr></thead><tbody><tr><td>JT-001</td></tr></tbody></table>
<script>${columnFilterCode}</script>
<script>
window.applyFilters = function() {};
window.showActiveFilters = function() {};
</script>
</body></html>`;
}

function nextFrames(window, count) {
  return new Promise((resolve) => {
    let left = count;
    function step() {
      left -= 1;
      if (left <= 0) {
        resolve();
      } else {
        window.requestAnimationFrame(step);
      }
    }
    window.requestAnimationFrame(step);
  });
}

function firePageScroll(window) {
  window.document.dispatchEvent(new window.Event("scroll"));
}

describe("列筛选面板 - 点击引起的滚动不关闭面板", () => {
  let dom, window, document, panel;

  beforeEach(() => {
    dom = new JSDOM(buildPage(), {
      url: "http://localhost:8000/procurement/summary/",
      runScripts: "dangerously",
      pretendToBeVisual: true,
    });
    window = dom.window;
    document = window.document;
    panel = document.querySelector('.filter-panel[data-filter-panel="group_system_no"]');
  });

  afterEach(() => {
    dom.window.close();
  });

  it("点击图标后面板打开", () => {
    document.querySelector('.filter-icon[data-field="group_system_no"]').click();
    assert.equal(panel.style.display, "block");
  });

  it("点击紧接着派发的 scroll 事件不关闭面板", () => {
    document.querySelector('.filter-icon[data-field="group_system_no"]').click();
    assert.equal(panel.style.display, "block");

    firePageScroll(window);
    assert.equal(panel.style.display, "block", "点击自身引起的滚动不应把面板关掉");
  });

  it("面板打开后用户滚动页面仍然关闭", async () => {
    document.querySelector('.filter-icon[data-field="group_system_no"]').click();
    await nextFrames(window, 3);

    firePageScroll(window);
    assert.equal(panel.style.display, "none", "面板打开之后的页面滚动应该关闭面板");
  });

  it("面板内滚动不关闭", async () => {
    document.querySelector('.filter-icon[data-field="group_system_no"]').click();
    await nextFrames(window, 3);

    panel.querySelector(".filter-checkbox-list").dispatchEvent(new window.Event("scroll"));
    assert.equal(panel.style.display, "block");
  });

  it("关闭后不再残留滚动监听（再开一次仍正常）", async () => {
    const icon = document.querySelector('.filter-icon[data-field="group_system_no"]');
    icon.click();
    await nextFrames(window, 3);
    firePageScroll(window);
    assert.equal(panel.style.display, "none");

    icon.click();
    assert.equal(panel.style.display, "block");
    firePageScroll(window);
    assert.equal(panel.style.display, "block", "第二次打开时，点击引起的滚动同样不应关闭");

    await nextFrames(window, 3);
    firePageScroll(window);
    assert.equal(panel.style.display, "none");
  });
});
