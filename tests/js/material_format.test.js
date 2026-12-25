/**
 * 共用物资显示格式测试（jsdom）
 */

const assert = require('assert');
const { test, describe } = require('node:test');
const path = require('path');
const fs = require('fs');

const jsSource = fs.readFileSync(
  path.join(__dirname, '../../static/js/material_format.js'),
  'utf-8'
);

const mod = eval(jsSource + '; module.exports;');

describe('formatMaterialDisplay', function () {
  test('五项都有 → 全部拼接', function () {
    var s = mod.formatMaterialDisplay({
      code: 'M000001',
      name: '无缝钢管',
      spec: 'Φ159×6',
      texture: '20',
      standard: 'GB/T 8163-2018',
    });
    assert.ok(s.indexOf('M000001') !== -1, '应有编码');
    assert.ok(s.indexOf('无缝钢管') !== -1, '应有名称');
    assert.ok(s.indexOf('Φ159×6') !== -1, '应有规格');
    assert.ok(s.indexOf('20') !== -1, '应有材质');
    assert.ok(s.indexOf('GB/T 8163-2018') !== -1, '应有标准号');
  });

  test('空字段不出现', function () {
    var s = mod.formatMaterialDisplay({
      code: 'M000001',
      name: '钢管',
      spec: '',
      texture: '',
      standard: '',
    });
    assert.strictEqual(s, 'M000001 钢管');
  });

  test('只有名称 → 只显示名称', function () {
    var s = mod.formatMaterialDisplay({
      code: '',
      name: '钢管',
      spec: '',
      texture: '',
      standard: '',
    });
    assert.strictEqual(s, '钢管');
  });

  test('材质不为空 → 应出现', function () {
    var s = mod.formatMaterialDisplay({
      code: 'M000123',
      name: '螺纹钢',
      spec: 'HRB400E Φ25',
      texture: 'HRB400E',
      standard: 'GB 1499.2-2024',
    });
    assert.ok(s.indexOf('HRB400E') !== -1, '应有材质');
  });
});
