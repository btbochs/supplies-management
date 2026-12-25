const { describe, it, beforeEach, afterEach } = require("node:test");
const assert = require("node:assert/strict");
const { JSDOM } = require("jsdom");
const path = require("node:path");

const cascadingPath = path.resolve(
  __dirname,
  "../../static/js/cascading_filter.js"
);

function createDOM() {
  const html = `<!DOCTYPE html>
<html><body>
  <div class="filter-panel" data-filter-panel="team">
    <h4>班组</h4>
    <div class="filter-checkbox-list"></div>
    <div class="filter-panel-buttons">
      <button class="filter-apply" type="button">应用</button>
    </div>
  </div>
  <div class="filter-panel" data-filter-panel="drawing">
    <h4>图号</h4>
    <div class="filter-checkbox-list"></div>
    <div class="filter-panel-buttons">
      <button class="filter-apply" type="button">应用</button>
    </div>
  </div>
  <div class="filter-panel" data-filter-panel="submitted_by">
    <h4>申报人</h4>
    <div class="filter-checkbox-list"></div>
    <div class="filter-panel-buttons">
      <button class="filter-apply" type="button">应用</button>
    </div>
  </div>
  <div class="filter-panel" data-filter-panel="date_range">
    <h4>日期</h4>
    <input type="date" name="date_from">
    <input type="date" name="date_to">
    <div class="filter-panel-buttons">
      <button class="filter-apply" type="button">应用</button>
    </div>
  </div>
</body></html>`;
  const dom = new JSDOM(html, { url: "http://localhost/test/" });
  return dom;
}

describe("CascadingFilter module tests", () => {
  let dom, window, CascadingFilter;

  beforeEach(() => {
    delete require.cache[cascadingPath];
    dom = createDOM();
    window = dom.window;
    global.document = window.document;
    global.window = window;
    global.fetch = undefined;
    CascadingFilter = require(cascadingPath);
  });

  afterEach(() => {
    delete global.document;
    delete global.window;
  });

  it("collectOtherFilters gathers checked values from other panels", () => {
    const teamList = dom.window.document.querySelector(
      '[data-filter-panel="team"] .filter-checkbox-list'
    );
    teamList.innerHTML =
      '<div class="filter-option"><input type="checkbox" name="team" value="1" checked><label>A</label></div>' +
      '<div class="filter-option"><input type="checkbox" name="team" value="2"><label>B</label></div>';

    const result = CascadingFilter.collectOtherFilters("drawing");
    assert.deepEqual(result.team, ["1"]);
    assert.equal(result.drawing, undefined);
  });

  it("collectOtherFilters excludes date_fields", () => {
    CascadingFilter.init({
      apiUrl: "/api/test/",
      dateFields: ["date_range"],
    });
    const datePanel = dom.window.document.querySelector(
      '[data-filter-panel="date_range"]'
    );
    datePanel.querySelector('input[name="date_from"]').value = "2026-01-01";

    const result = CascadingFilter.collectOtherFilters("team");
    assert.equal(result.date_range, undefined);
  });

  it("init sets window.onFilterPanelOpening hook", () => {
    CascadingFilter.init({
      apiUrl: "/api/test/",
      dateFields: ["date_range"],
    });
    assert.equal(typeof global.window.onFilterPanelOpening, "function");
  });

  it("loadOptions calls fetch with correct URL", async () => {
    let fetchUrl = "";
    global.fetch = function (url) {
      fetchUrl = url;
      return Promise.resolve({
        ok: true,
        json: () =>
          Promise.resolve({
            values: [{ value: "1", label: "土建A班" }],
          }),
      });
    };

    CascadingFilter.init({ apiUrl: "/api/test/", dateFields: [] });

    const panel = dom.window.document.querySelector(
      '[data-filter-panel="team"]'
    );
    CascadingFilter.loadOptions("team", panel);

    await new Promise((r) => setTimeout(r, 100));

    assert.ok(fetchUrl.includes("column=team"));
    assert.ok(fetchUrl.startsWith("/api/test/"));

    const options = panel.querySelectorAll(".filter-checkbox-list .filter-option");
    assert.equal(options.length, 1);
    assert.ok(options[0].textContent.includes("土建A班"));
  });

  it("loadOptions preserves already-checked values", async () => {
    global.fetch = function () {
      return Promise.resolve({
        ok: true,
        json: () =>
          Promise.resolve({
            values: [
              { value: "1", label: "土建A班" },
              { value: "2", label: "安装B班" },
            ],
          }),
      });
    };

    CascadingFilter.init({ apiUrl: "/api/test/", dateFields: [] });

    const panel = dom.window.document.querySelector(
      '[data-filter-panel="team"]'
    );
    const list = panel.querySelector(".filter-checkbox-list");
    list.innerHTML =
      '<div class="filter-option"><input type="checkbox" name="team" value="1" checked><label>土建A班</label></div>';

    CascadingFilter.clearCache();
    CascadingFilter.loadOptions("team", panel);

    await new Promise((r) => setTimeout(r, 100));

    const cb1 = panel.querySelector('input[value="1"]');
    assert.ok(cb1 && cb1.checked, "previously checked value should remain");
  });

  it("loadOptions shows loading then hides it", async () => {
    let resolveFetch;
    global.fetch = function () {
      return new Promise((resolve) => {
        resolveFetch = resolve;
      });
    };

    CascadingFilter.init({ apiUrl: "/api/test/", dateFields: [] });

    const panel = dom.window.document.querySelector(
      '[data-filter-panel="team"]'
    );
    CascadingFilter.clearCache();
    CascadingFilter.loadOptions("team", panel);

    await new Promise((r) => setTimeout(r, 50));
    const loading = panel.querySelector(".filter-loading");
    assert.ok(loading, "loading indicator should appear");

    resolveFetch({
      ok: true,
      json: () => Promise.resolve({ values: [] }),
    });
    await new Promise((r) => setTimeout(r, 50));

    const loadingAfter = panel.querySelector(".filter-loading");
    assert.equal(loadingAfter, null, "loading should disappear after resolve");
  });

  it("loadOptions shows error on failure", async () => {
    global.fetch = function () {
      return Promise.resolve({ ok: false, status: 500 });
    };

    CascadingFilter.init({ apiUrl: "/api/test/", dateFields: [] });

    const panel = dom.window.document.querySelector(
      '[data-filter-panel="team"]'
    );
    CascadingFilter.clearCache();
    CascadingFilter.loadOptions("team", panel);

    await new Promise((r) => setTimeout(r, 100));

    const errorEl = panel.querySelector(".filter-error");
    assert.ok(errorEl, "error element should appear");
    assert.ok(errorEl.textContent.includes("加载失败"));
  });

  it("caches results - second call with same params does not refetch", async () => {
    let fetchCount = 0;
    global.fetch = function () {
      fetchCount++;
      return Promise.resolve({
        ok: true,
        json: () =>
          Promise.resolve({ values: [{ value: "1", label: "A" }] }),
      });
    };

    CascadingFilter.init({ apiUrl: "/api/test/", dateFields: [] });

    const panel = dom.window.document.querySelector(
      '[data-filter-panel="team"]'
    );
    CascadingFilter.clearCache();
    CascadingFilter.loadOptions("team", panel);
    await new Promise((r) => setTimeout(r, 100));

    CascadingFilter.loadOptions("team", panel);
    await new Promise((r) => setTimeout(r, 100));

    assert.equal(fetchCount, 1, "should only fetch once");
  });

  it("sends other panel filters in URL", async () => {
    let fetchUrl = "";
    global.fetch = function (url) {
      fetchUrl = url;
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve({ values: [] }),
      });
    };

    CascadingFilter.init({ apiUrl: "/api/test/", dateFields: [] });

    const teamList = dom.window.document.querySelector(
      '[data-filter-panel="team"] .filter-checkbox-list'
    );
    teamList.innerHTML =
      '<div class="filter-option"><input type="checkbox" name="team" value="5" checked><label>A</label></div>';

    const panel = dom.window.document.querySelector(
      '[data-filter-panel="submitted_by"]'
    );
    CascadingFilter.clearCache();
    CascadingFilter.loadOptions("submitted_by", panel);

    await new Promise((r) => setTimeout(r, 100));

    assert.ok(fetchUrl.includes("column=submitted_by"));
    assert.ok(fetchUrl.includes("team=5"));
  });

  it("updateSelectPanel works for select elements", async () => {
    const html = `<!DOCTYPE html>
<html><body>
  <div class="filter-panel" data-filter-panel="team_select">
    <h4>班组</h4>
    <select name="team_select">
      <option value="">全部</option>
    </select>
    <div class="filter-panel-buttons">
      <button class="filter-apply" type="button">应用</button>
    </div>
  </div>
</body></html>`;
    const selectDom = new JSDOM(html, { url: "http://localhost/test/" });
    global.document = selectDom.window.document;
    global.window = selectDom.window;

    delete require.cache[cascadingPath];
    const CF = require(cascadingPath);

    global.fetch = function () {
      return Promise.resolve({
        ok: true,
        json: () =>
          Promise.resolve({
            values: [
              { value: "1", label: "A班" },
              { value: "2", label: "B班" },
            ],
          }),
      });
    };

    CF.init({ apiUrl: "/api/test/", dateFields: [] });
    const panel = selectDom.window.document.querySelector(
      '[data-filter-panel="team_select"]'
    );
    CF.loadOptions("team_select", panel);

    await new Promise((r) => setTimeout(r, 100));

    const select = panel.querySelector("select");
    const options = select.querySelectorAll("option");
    assert.equal(options.length, 3);
    assert.equal(options[0].textContent, "全部");
    assert.equal(options[1].value, "1");
    assert.equal(options[2].value, "2");

    global.document = dom.window.document;
    global.window = dom.window;
  });
});
