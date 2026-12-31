/**
 * T5d 第 7 条：导入预览"将生成新物资"（will_generate）交互（jsdom）。
 * 覆盖：纯函数状态、确认生成勾选、全部确认生成、弹窗选中转已处理、canConfirm 拦截。
 */

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const { JSDOM } = require('jsdom');
const fs = require('fs');
const path = require('path');

const materialFormatSource = fs.readFileSync(path.join(__dirname, '../../static/js/material_format.js'), 'utf-8');
const jsSource = fs.readFileSync(path.join(__dirname, '../../static/planning/js/import_preview.js'), 'utf-8');

const mod = eval(materialFormatSource + '\n' + jsSource + '; module.exports;');

describe('will_generate 纯函数', () => {
    it('未确认生成 → will_generate', () => {
        assert.equal(
            mod.computeRowStatus({ matchStatus: 'will_generate', hasErrors: false, isExcluded: false, hasSelection: false, genConfirmed: false }),
            'will_generate'
        );
    });
    it('勾选确认生成 → processed', () => {
        assert.equal(
            mod.computeRowStatus({ matchStatus: 'will_generate', hasErrors: false, isExcluded: false, hasSelection: false, genConfirmed: true }),
            'processed'
        );
    });
    it('弹窗已选中（hasSelection）→ processed', () => {
        assert.equal(
            mod.computeRowStatus({ matchStatus: 'will_generate', hasErrors: false, isExcluded: false, hasSelection: true, genConfirmed: false }),
            'processed'
        );
    });
    it('确认生成但需确认数量 → needs_qty_confirm', () => {
        assert.equal(
            mod.computeRowStatus({ matchStatus: 'will_generate', hasErrors: false, isExcluded: false, hasSelection: false, genConfirmed: true, needsQtyConfirm: true, qtyFilled: false }),
            'needs_qty_confirm'
        );
    });
    it('computeSummary 统计 willGenerate', () => {
        const s = mod.computeSummary(['will_generate', 'processed', 'will_generate'], [false, false, false]);
        assert.equal(s.willGenerate, 2);
        assert.equal(s.matched, 1);
    });
    it('canConfirm 有未确认生成时拦截', () => {
        const r = mod.canConfirm({ needsSelection: 0, unmatched: 0, willGenerate: 1, errors: 0, needsQtyConfirm: 0, needsFix: 0 }, {});
        assert.equal(r.ok, false);
        assert.ok(r.message.indexOf('将生成') !== -1);
    });
    it('canConfirm 无将生成时放行', () => {
        const r = mod.canConfirm({ needsSelection: 0, unmatched: 0, willGenerate: 0, errors: 0, needsQtyConfirm: 0, needsFix: 0 }, {});
        assert.equal(r.ok, true);
    });
});

function willGenRow(excelRow) {
    return (
        '<tr class="import-row row-needs-action" data-match-status="will_generate" data-excel-row="' + excelRow + '" ' +
        'data-has-errors="0" data-has-warnings="0" data-needs-qty-confirm="0" data-needs-qty-fix="0" ' +
        'data-needs-date-fix="0" data-needs-pp-fix="0" id="row-' + excelRow + '">' +
        '<td>' + excelRow + '</td>' +
        '<td class="material-cell"><div class="will-generate-container" data-row="' + excelRow + '">' +
        '<span class="badge bg-info text-dark">将生成新物资</span>' +
        '<div class="gen-confirm-area"><input type="checkbox" name="gen_' + excelRow + '" value="1" class="gen-confirm-checkbox" data-row="' + excelRow + '">' +
        '<button type="button" class="open-generate-btn" data-row="' + excelRow + '">改用弹窗生成…</button></div>' +
        '<div class="gen-selected-area" style="display:none;"><span class="gen-selected-display" data-row="' + excelRow + '"></span></div>' +
        '<input type="hidden" name="select_' + excelRow + '" value="" class="selection-input gen-selection-input" data-row="' + excelRow + '">' +
        '</div></td>' +
        '<td class="qty-cell">100</td><td class="unit-cell">米</td><td class="date-cell">2026-12-01</td><td>否</td>' +
        '<td><span class="badge status-badge" id="status-' + excelRow + '" data-row="' + excelRow + '">将生成</span></td>' +
        '<td><input type="checkbox" name="exclude_' + excelRow + '" value="1" class="exclude-checkbox" data-row="' + excelRow + '"></td>' +
        '</tr>'
    );
}

function setupDOM(rowsHtml) {
    const dom = new JSDOM(
        '<!DOCTYPE html><html><body>' +
        '<div id="import-error-container" style="display:none;"><div id="import-error-msg"></div></div>' +
        '<div id="summary">' +
        '<span id="cnt-total"></span><span id="cnt-matched"></span><span id="cnt-needs-selection"></span>' +
        '<span id="cnt-unmatched"></span><span id="cnt-will-generate"></span><span id="cnt-errors"></span>' +
        '<span id="cnt-warnings"></span><span id="cnt-excluded"></span><span id="cnt-needs-qty-confirm"></span><span id="cnt-needs-fix"></span>' +
        '</div>' +
        '<button id="apply-all-suggested-btn"></button><button id="confirm-all-generate-btn">全部确认生成</button>' +
        '<form id="import-confirm-form" method="post" action="/planning/import/confirm/t/">' +
        '<input type="hidden" name="csrfmiddlewaretoken" value="tok">' +
        '<table id="preview-table"><tbody>' + rowsHtml + '</tbody></table>' +
        '<button type="submit" id="confirm-btn">确认导入</button><span id="confirm-hint" style="display:none;"></span>' +
        '</form></body></html>',
        { url: 'http://localhost/', pretendToBeVisual: true, runScripts: 'dangerously' }
    );
    const win = dom.window;
    win.fetch = function () {
        return Promise.resolve({ ok: true, json: () => Promise.resolve({ registered_unit: '米', needs_qty_confirm: false, suggested_qty: null, hint: '', remark_trace: '' }) });
    };
    const script = win.document.createElement('script');
    script.textContent = materialFormatSource + '\n' + jsSource;
    win.document.head.appendChild(script);
    win.IMPORT_PREVIEW_CONFIG = { confirmUrl: '/planning/import/confirm/t/', searchApiUrl: '/planning/api/material-search/', csrfToken: 'tok' };
    win.ImportPreview.initImportPreview(win.document);
    return { win, document: win.document };
}

function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
}

describe('will_generate DOM 交互', () => {
    it('初始未确认：计数与确认按钮禁用', () => {
        const { document } = setupDOM(willGenRow(2));
        assert.equal(document.getElementById('cnt-will-generate').textContent, '1');
        assert.equal(document.getElementById('confirm-btn').disabled, true);
        assert.ok(document.getElementById('confirm-hint').textContent.indexOf('将生成') !== -1);
    });

    it('勾选确认生成后可确认', () => {
        const { win, document } = setupDOM(willGenRow(2));
        const cb = document.querySelector('.gen-confirm-checkbox');
        cb.checked = true;
        cb.dispatchEvent(new win.Event('change', { bubbles: true }));
        assert.equal(document.getElementById('cnt-will-generate').textContent, '0');
        assert.equal(document.getElementById('confirm-btn').disabled, false);
    });

    it('全部确认生成按钮勾选所有行', () => {
        const { win, document } = setupDOM(willGenRow(2) + willGenRow(3));
        assert.equal(document.getElementById('cnt-will-generate').textContent, '2');
        document.getElementById('confirm-all-generate-btn').dispatchEvent(new win.Event('click', { bubbles: true }));
        assert.equal(document.querySelectorAll('.gen-confirm-checkbox:checked').length, 2);
        assert.equal(document.getElementById('cnt-will-generate').textContent, '0');
        assert.equal(document.getElementById('confirm-btn').disabled, false);
    });

    it('弹窗选中后该行转为已处理并写入选择', async () => {
        const { win, document } = setupDOM(willGenRow(2));
        win.ImportPreview.applyGeneratedToRow('2', { id: 777, code: 'M1-001', name: '无缝钢管', spec: 'Φ159×6', texture: '20', pressure: '', standard: '', unit: '米', display: 'M1-001 无缝钢管 Φ159×6 20' }, document);
        await sleep(20);
        assert.equal(document.querySelector('.gen-selection-input').value, '777');
        assert.equal(document.getElementById('cnt-will-generate').textContent, '0');
    });
});
