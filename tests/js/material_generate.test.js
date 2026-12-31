/**
 * T5d 第 6 条：从品种生成具体物资弹窗（jsdom）。
 * 覆盖：纯函数、打开/关闭、加载字典、品种远程搜索、可输入过滤、
 * 立即生成成功回调、组合已存在提示、停用报错、无权限不打开。
 */

const { describe, it, beforeEach } = require('node:test');
const assert = require('node:assert/strict');
const { JSDOM } = require('jsdom');
const fs = require('fs');
const path = require('path');

const mgSource = fs.readFileSync(path.join(__dirname, '../../static/js/material_generate.js'), 'utf-8');
const MG = require('../../static/js/material_generate.js');

function sleep(ms) {
    return new Promise((r) => setTimeout(r, ms));
}

// ===== 纯函数 =====

describe('material_generate 纯函数', () => {
    it('filterOptions 按标签子串过滤', () => {
        const opts = [
            { value: '1', label: '20' },
            { value: '2', label: 'Q235B' },
        ];
        assert.equal(MG.filterOptions(opts, 'q2').length, 1);
        assert.equal(MG.filterOptions(opts, 'q2')[0].label, 'Q235B');
        assert.equal(MG.filterOptions(opts, '').length, 2);
    });

    it('buildComboPreview 省略空项', () => {
        assert.equal(MG.buildComboPreview('无缝钢管 Φ159×6', '20', '', 'GB/T 8163-2018'),
            '无缝钢管 Φ159×6 20 GB/T 8163-2018');
        assert.equal(MG.buildComboPreview('', '', '', ''), '');
    });
});

// ===== DOM 交互 =====

function buildDom({ canGenerate = true } = {}) {
    const dom = new JSDOM('<!DOCTYPE html><html><head></head><body></body></html>', {
        runScripts: 'dangerously',
        url: 'http://localhost/',
    });
    const { window } = dom;
    window.MATERIAL_GENERATE_CONFIG = {
        canGenerate,
        varietySearchUrl: '/core/api/variety-search/',
        optionsUrl: '/core/api/generate-options/',
        generateUrl: '/core/api/materials/generate-from-variety/',
    };
    const calls = { post: null };
    window.fetch = function (url, opts) {
        opts = opts || {};
        if (url.indexOf('generate-options') !== -1) {
            return Promise.resolve({
                ok: true, status: 200,
                json: () => Promise.resolve({
                    textures: [{ id: 1, name: '20' }, { id: 2, name: 'Q235B' }],
                    grades: [{ id: 3, display: 'PN 16', system: 'PN', grade: '16' }],
                    standards: [{ id: 4, standard_no: 'GB/T 8163-2018' }],
                }),
            });
        }
        if (url.indexOf('variety-search') !== -1) {
            return Promise.resolve({
                ok: true, status: 200,
                json: () => Promise.resolve({
                    results: [{ id: 55, variety_code: 'M00000012', name: '无缝钢管', spec_model: 'Φ159×6', unit: '米', display: 'M00000012 无缝钢管 Φ159×6' }],
                }),
            });
        }
        if (url.indexOf('generate-from-variety') !== -1) {
            calls.post = { url, body: JSON.parse(opts.body || '{}') };
            const resp = window.__generateResponse || {
                ok: true, status: 200,
                json: () => Promise.resolve({
                    ok: true, created: true,
                    material: { id: 999, code: 'M00000012-001', name: '无缝钢管', spec: 'Φ159×6', texture: '20', pressure: 'PN 16', standard: 'GB/T 8163-2018', unit: '米', display: 'M00000012-001 无缝钢管 Φ159×6 20 PN 16 GB/T 8163-2018' },
                }),
            };
            return Promise.resolve(resp);
        }
        return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) });
    };
    // 注入脚本
    const script = window.document.createElement('script');
    script.textContent = mgSource;
    window.document.body.appendChild(script);
    return { window, document: window.document, calls };
}

describe('material_generate 弹窗', () => {
    it('无权限时不打开', () => {
        const { window, document } = buildDom({ canGenerate: false });
        let forbidden = false;
        const handle = window.MaterialGenerate.open({ onForbidden: () => { forbidden = true; } });
        assert.equal(handle, null);
        assert.equal(forbidden, true);
        assert.equal(document.querySelector('.mg-overlay'), null);
    });

    it('打开后加载字典选项并可输入过滤', async () => {
        const { window, document } = buildDom();
        window.MaterialGenerate.open({ onSelected: () => {} });
        await sleep(30);
        assert.ok(document.querySelector('.mg-overlay'), '应有遮罩层');
        assert.ok(document.querySelector('.mg-variety-input'));
        // 材质输入过滤应能命中已加载选项
        const textureInput = document.querySelector('.mg-texture-input');
        textureInput.value = 'Q235';
        textureInput.dispatchEvent(new window.Event('focus'));
        textureInput.dispatchEvent(new window.Event('input', { bubbles: true }));
        await sleep(10);
        const dd = textureInput.parentNode.querySelector('.mg-dropdown');
        const labels = Array.from(dd.querySelectorAll('.mg-option')).map((el) => el.textContent);
        assert.ok(labels.includes('Q235B'), '过滤后应包含 Q235B');
        assert.ok(!labels.includes('20'), '过滤后不应包含 20');
    });

    it('品种远程搜索并选择，立即生成回调选中', async () => {
        const { window, document, calls } = buildDom();
        let selected = null;
        window.MaterialGenerate.open({ onSelected: (m) => { selected = m; } });
        await sleep(30);

        const varietyInput = document.querySelector('.mg-variety-input');
        varietyInput.value = '无缝';
        varietyInput.dispatchEvent(new window.Event('input', { bubbles: true }));
        await sleep(260); // 超过 200ms 防抖
        const varietyOptions = document.querySelectorAll('.mg-variety-dropdown .mg-option');
        assert.ok(varietyOptions.length >= 1, '品种搜索应有结果');
        varietyOptions[0].dispatchEvent(new window.Event('mousedown', { bubbles: true }));
        await sleep(10);

        // 选材质：聚焦材质输入 → 渲染全部选项 → 点"20"
        const textureInput = document.querySelector('.mg-texture-input');
        textureInput.dispatchEvent(new window.Event('focus'));
        await sleep(10);
        const texField = textureInput.parentNode;
        const tex20 = Array.from(texField.querySelectorAll('.mg-dropdown .mg-option')).find((el) => el.textContent === '20');
        assert.ok(tex20, '材质下拉应有 20');
        tex20.dispatchEvent(new window.Event('mousedown', { bubbles: true }));
        await sleep(10);

        document.querySelector('.mg-submit').dispatchEvent(new window.Event('click', { bubbles: true }));
        await sleep(400); // 生成后有 300ms 延时再回调

        assert.ok(calls.post, '应发出生成请求');
        assert.equal(calls.post.body.variety_id, '55');
        assert.equal(calls.post.body.material_texture_id, '1');
        assert.equal(selected && selected.id, 999);
        assert.equal(document.querySelector('.mg-overlay'), null, '生成后应关闭弹窗');
    });

    it('组合已存在时提示已选中且回调', async () => {
        const { window, document } = buildDom();
        window.__generateResponse = {
            ok: true, status: 200,
            json: () => Promise.resolve({
                ok: true, created: false,
                material: { id: 500, code: 'M00000012-002', display: 'M00000012-002 无缝钢管', unit: '米' },
            }),
        };
        let selected = null;
        window.MaterialGenerate.open({ onSelected: (m) => { selected = m; } });
        await sleep(30);
        const varietyInput = document.querySelector('.mg-variety-input');
        varietyInput.value = '无缝';
        varietyInput.dispatchEvent(new window.Event('input', { bubbles: true }));
        await sleep(260);
        document.querySelector('.mg-variety-dropdown .mg-option').dispatchEvent(new window.Event('mousedown', { bubbles: true }));
        await sleep(10);
        document.querySelector('.mg-submit').dispatchEvent(new window.Event('click', { bubbles: true }));
        await sleep(50);
        assert.ok(document.querySelector('.mg-msg').textContent.indexOf('已存在') !== -1);
        await sleep(350);
        assert.equal(selected && selected.id, 500);
    });

    it('停用组合返回错误且不回调', async () => {
        const { window, document } = buildDom();
        window.__generateResponse = {
            ok: false, status: 400,
            json: () => Promise.resolve({ ok: false, error: '该物资已停用：M00000012-003' }),
        };
        let selected = null;
        window.MaterialGenerate.open({ onSelected: (m) => { selected = m; } });
        await sleep(30);
        const varietyInput = document.querySelector('.mg-variety-input');
        varietyInput.value = '无缝';
        varietyInput.dispatchEvent(new window.Event('input', { bubbles: true }));
        await sleep(260);
        document.querySelector('.mg-variety-dropdown .mg-option').dispatchEvent(new window.Event('mousedown', { bubbles: true }));
        await sleep(10);
        document.querySelector('.mg-submit').dispatchEvent(new window.Event('click', { bubbles: true }));
        await sleep(60);
        assert.ok(document.querySelector('.mg-error').textContent.indexOf('该物资已停用') !== -1);
        assert.equal(selected, null);
        assert.ok(document.querySelector('.mg-overlay'), '出错时弹窗应保持打开');
    });

    it('未选品种时点击生成给出提示', async () => {
        const { window, document } = buildDom();
        window.MaterialGenerate.open({ onSelected: () => {} });
        await sleep(30);
        document.querySelector('.mg-submit').dispatchEvent(new window.Event('click', { bubbles: true }));
        await sleep(10);
        assert.ok(document.querySelector('.mg-error').textContent.indexOf('品种') !== -1);
    });
});
