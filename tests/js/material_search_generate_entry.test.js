/**
 * T5d 第 6 条：需求计划录入页搜索下拉里的"从品种生成"入口（jsdom）。
 */

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const { JSDOM } = require('jsdom');
const fs = require('fs');
const path = require('path');

const materialFormatSource = fs.readFileSync(path.join(__dirname, '../../static/js/material_format.js'), 'utf-8');
const searchSource = fs.readFileSync(path.join(__dirname, '../../static/planning/js/material_search.js'), 'utf-8');

function setup(canGenerate) {
    const dom = new JSDOM(
        '<!DOCTYPE html><html><body>' +
        '<div id="demand-plan-edit" data-can-edit="true">' +
        '<table><tbody><tr id="r"><td><input type="hidden" name="material_id"><input type="text" name="material_search" class="material-search-input">' +
        '<input type="text" name="item_unit"></td></tr></tbody></table>' +
        '</div></body></html>',
        { url: 'http://localhost/', runScripts: 'dangerously', pretendToBeVisual: true }
    );
    const win = dom.window;
    win.MATERIAL_GENERATE_CONFIG = { canGenerate };
    let opened = 0;
    win.MaterialGenerate = { open: function () { opened++; } };
    const script = win.document.createElement('script');
    script.textContent = materialFormatSource + '\n' + searchSource;
    win.document.head.appendChild(script);
    return { win, document: win.document, openedCount: () => opened };
}

describe('录入页搜索"从品种生成"入口', () => {
    it('有权限时无结果也显示入口并可打开弹窗', () => {
        const { win, document, openedCount } = setup(true);
        const input = document.querySelector('.material-search-input');
        const row = document.querySelector('#r');
        win.initMaterialSearch(input, row);
        win.renderResults([], []);
        const entry = document.querySelector('.search-generate-entry');
        assert.ok(entry, '应显示从品种生成入口');
        entry.dispatchEvent(new win.Event('click', { bubbles: true }));
        assert.equal(openedCount(), 1, '点击应打开弹窗');
    });

    it('有权限时有结果也在底部显示入口', () => {
        const { win, document } = setup(true);
        const input = document.querySelector('.material-search-input');
        const row = document.querySelector('#r');
        win.initMaterialSearch(input, row);
        win.renderResults(
            [{ id: 1, code: 'M1', name: '无缝钢管', spec: 'Φ159×6', texture: '20', pressure: '', standard: '', unit: '米' }],
            ['无缝']
        );
        assert.ok(document.querySelector('.search-result-item'), '应有搜索结果');
        assert.ok(document.querySelector('.search-generate-entry'), '底部应有生成入口');
    });

    it('无权限时不显示入口', () => {
        const { win, document } = setup(false);
        const input = document.querySelector('.material-search-input');
        const row = document.querySelector('#r');
        win.initMaterialSearch(input, row);
        win.renderResults([], []);
        assert.equal(document.querySelector('.search-generate-entry'), null);
    });
});
