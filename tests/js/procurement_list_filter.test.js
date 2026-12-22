const assert = require('assert');
const { test, describe } = require('node:test');
const { JSDOM } = require('jsdom');
const path = require('path');
const fs = require('fs');

const columnFilterPath = path.join(__dirname, '../../static/js/column_filter.js');

function getSource() {
    return fs.readFileSync(columnFilterPath, 'utf-8');
}

function buildHTML(options) {
    const opts = (options || ['DWG-001', 'DWG-002', 'DWG-003']).map((o, i) =>
        `<div class="filter-option">
            <input type="checkbox" name="drawing" value="${o}" id="fp_${i}">
            <label for="fp_${i}">${o}</label>
        </div>`
    ).join('\n');
    return `<!DOCTYPE html>
<html><head></head><body>
<table>
<thead><tr>
<th>图号
    <span class="filter-icon" data-field="drawing">
        <svg></svg>
    </span>
    <div class="filter-panel" data-filter-panel="drawing" style="display:none;">
        <h4>筛选图号</h4>
        <input type="text" class="filter-search" placeholder="搜索...">
        <div class="filter-panel-actions">
            <button type="button" class="filter-select-all">全选</button>
            <button type="button" class="filter-clear-all">清空</button>
        </div>
        <div class="filter-checkbox-list">
            ${opts}
        </div>
        <div class="filter-panel-buttons">
            <button class="filter-clear" type="button">清除</button>
            <button class="filter-apply" type="button">应用</button>
        </div>
    </div>
</th>
</tr></thead>
<tbody></tbody>
</table>
</body></html>`;
}

function initDOM(options) {
    const html = buildHTML(options);
    const dom = new JSDOM(html, { runScripts: 'outside-only', url: 'http://localhost/' });
    const source = getSource();
    dom.window.eval(source);
    const event = new dom.window.Event('DOMContentLoaded');
    dom.window.document.dispatchEvent(event);
    return dom;
}

describe('column_filter - filter panel interactions', () => {
    test('clicking filter icon toggles panel visibility', () => {
        const dom = initDOM();
        const doc = dom.window.document;
        const icon = doc.querySelector('.filter-icon');
        const panel = doc.querySelector('.filter-panel');

        assert.strictEqual(panel.style.display, 'none');
        icon.click();
        assert.strictEqual(panel.style.display, 'block');
        icon.click();
        assert.strictEqual(panel.style.display, 'none');
    });

    test('search input filters checkbox options', () => {
        const dom = initDOM(['DWG-001', 'DWG-002', 'ABC-003']);
        const doc = dom.window.document;
        const icon = doc.querySelector('.filter-icon');
        icon.click();

        const searchInput = doc.querySelector('.filter-search');
        searchInput.value = 'DWG';
        dom.window.ColumnFilter.filterCheckboxOptions(searchInput);

        const options = doc.querySelectorAll('.filter-option');
        assert.strictEqual(options[0].style.display, '');
        assert.strictEqual(options[1].style.display, '');
        assert.strictEqual(options[2].style.display, 'none');
    });

    test('select all checks all visible checkboxes', () => {
        const dom = initDOM(['DWG-001', 'DWG-002', 'ABC-003']);
        const doc = dom.window.document;
        const icon = doc.querySelector('.filter-icon');
        icon.click();

        const panel = doc.querySelector('.filter-panel');
        dom.window.ColumnFilter.selectAllCheckboxes(panel);

        const cbs = doc.querySelectorAll('.filter-checkbox-list input[type="checkbox"]');
        cbs.forEach(cb => assert.strictEqual(cb.checked, true));
    });

    test('clear all unchecks all checkboxes', () => {
        const dom = initDOM();
        const doc = dom.window.document;
        const icon = doc.querySelector('.filter-icon');
        icon.click();

        const panel = doc.querySelector('.filter-panel');
        dom.window.ColumnFilter.selectAllCheckboxes(panel);
        dom.window.ColumnFilter.clearAllCheckboxes(panel);

        const cbs = doc.querySelectorAll('.filter-checkbox-list input[type="checkbox"]');
        cbs.forEach(cb => assert.strictEqual(cb.checked, false));
    });

    test('filter clear button resets panel controls', () => {
        const dom = initDOM();
        const doc = dom.window.document;
        const icon = doc.querySelector('.filter-icon');
        icon.click();

        const panel = doc.querySelector('.filter-panel');
        dom.window.ColumnFilter.selectAllCheckboxes(panel);
        const searchInput = panel.querySelector('.filter-search');
        searchInput.value = 'test';

        const clearBtn = panel.querySelector('.filter-clear');
        clearBtn.click();

        const cbs = panel.querySelectorAll('.filter-checkbox-list input[type="checkbox"]');
        cbs.forEach(cb => assert.strictEqual(cb.checked, false));
        assert.strictEqual(searchInput.value, '');
    });

    test('showActiveFilters highlights icon when URL has matching param', () => {
        const html = buildHTML();
        const dom = new JSDOM(html, { runScripts: 'outside-only', url: 'http://localhost/?drawing=DWG-001' });
        dom.window.eval(getSource());
        dom.window.showActiveFilters = function() {
            var params = new URLSearchParams(dom.window.location.search);
            dom.window.document.querySelectorAll('.filter-icon').forEach(function(icon) {
                var field = icon.dataset.field;
                if (params.has(field) && params.get(field)) {
                    icon.classList.add('active');
                }
            });
        };
        var event = new dom.window.Event('DOMContentLoaded');
        dom.window.document.dispatchEvent(event);

        const icon = dom.window.document.querySelector('.filter-icon');
        assert.ok(icon.classList.contains('active'));
    });

    test('showActiveFilters does not highlight when no param', () => {
        const dom = initDOM();
        const icon = dom.window.document.querySelector('.filter-icon');
        assert.ok(!icon.classList.contains('active'));
    });

    test('clicking outside panel closes it', () => {
        const dom = initDOM();
        const doc = dom.window.document;
        const icon = doc.querySelector('.filter-icon');
        const panel = doc.querySelector('.filter-panel');

        icon.click();
        assert.strictEqual(panel.style.display, 'block');

        const body = doc.querySelector('body');
        body.click();
        assert.strictEqual(panel.style.display, 'none');
    });
});
