/**
 * 压力管道联动纯逻辑函数测试
 * 运行: node --test tests/js/pressure_pipe.test.js
 */

const { test } = require('node:test');
const assert = require('node:assert');
const {
    validatePressurePipe,
    shouldEnableGrade,
    shouldClearGrade,
    getDisplayText
} = require('../../static/planning/js/pressure_pipe.js');

// validatePressurePipe 测试
test('validatePressurePipe: 选择"是"且有等级时验证通过', () => {
    const result = validatePressurePipe(true, '1');
    assert.strictEqual(result.valid, true);
    assert.strictEqual(result.error, undefined);
});

test('validatePressurePipe: 选择"是"但无等级时验证失败', () => {
    const result = validatePressurePipe(true, '');
    assert.strictEqual(result.valid, false);
    assert.strictEqual(result.error, '压力管道选"是"时必须选择等级');
});

test('validatePressurePipe: 选择"是"但等级为 null 时验证失败', () => {
    const result = validatePressurePipe(true, null);
    assert.strictEqual(result.valid, false);
    assert.strictEqual(result.error, '压力管道选"是"时必须选择等级');
});

test('validatePressurePipe: 选择"否"时无需等级', () => {
    const result = validatePressurePipe(false, '');
    assert.strictEqual(result.valid, true);
    assert.strictEqual(result.error, undefined);
});

test('validatePressurePipe: 字符串 "true" 等同于 true', () => {
    const result = validatePressurePipe('true', '1');
    assert.strictEqual(result.valid, true);
});

test('validatePressurePipe: 字符串 "true" 无等级时验证失败', () => {
    const result = validatePressurePipe('true', '');
    assert.strictEqual(result.valid, false);
    assert.strictEqual(result.error, '压力管道选"是"时必须选择等级');
});

test('validatePressurePipe: 字符串 "false" 等同于 false', () => {
    const result = validatePressurePipe('false', '');
    assert.strictEqual(result.valid, true);
});

// shouldEnableGrade 测试
test('shouldEnableGrade: 选择"是"时启用等级', () => {
    assert.strictEqual(shouldEnableGrade(true), true);
});

test('shouldEnableGrade: 选择"否"时禁用等级', () => {
    assert.strictEqual(shouldEnableGrade(false), false);
});

test('shouldEnableGrade: 字符串 "true" 启用等级', () => {
    assert.strictEqual(shouldEnableGrade('true'), true);
});

test('shouldEnableGrade: 字符串 "false" 禁用等级', () => {
    assert.strictEqual(shouldEnableGrade('false'), false);
});

test('shouldEnableGrade: null 禁用等级', () => {
    assert.strictEqual(shouldEnableGrade(null), false);
});

test('shouldEnableGrade: undefined 禁用等级', () => {
    assert.strictEqual(shouldEnableGrade(undefined), false);
});

// shouldClearGrade 测试
test('shouldClearGrade: 选择"否"且有等级时清空', () => {
    const result = shouldClearGrade(false, '1');
    assert.strictEqual(result.shouldClear, true);
    assert.strictEqual(result.newGrade, '');
});

test('shouldClearGrade: 选择"否"且无等级时不清空', () => {
    const result = shouldClearGrade(false, '');
    assert.strictEqual(result.shouldClear, false);
    assert.strictEqual(result.newGrade, undefined);
});

test('shouldClearGrade: 选择"是"时不清空', () => {
    const result = shouldClearGrade(true, '1');
    assert.strictEqual(result.shouldClear, false);
    assert.strictEqual(result.newGrade, undefined);
});

test('shouldClearGrade: 字符串 "false" 且有等级时清空', () => {
    const result = shouldClearGrade('false', '1');
    assert.strictEqual(result.shouldClear, true);
    assert.strictEqual(result.newGrade, '');
});

test('shouldClearGrade: 字符串 "true" 时不清空', () => {
    const result = shouldClearGrade('true', '1');
    assert.strictEqual(result.shouldClear, false);
    assert.strictEqual(result.newGrade, undefined);
});

test('shouldClearGrade: 选择"否"且等级为 null 时不清空', () => {
    const result = shouldClearGrade(false, null);
    assert.strictEqual(result.shouldClear, false);
});

// getDisplayText 测试
test('getDisplayText: true 返回"是"', () => {
    assert.strictEqual(getDisplayText(true), '是');
});

test('getDisplayText: false 返回"否"', () => {
    assert.strictEqual(getDisplayText(false), '否');
});

test('getDisplayText: 字符串 "true" 返回"是"', () => {
    assert.strictEqual(getDisplayText('true'), '是');
});

test('getDisplayText: 字符串 "false" 返回"否"', () => {
    assert.strictEqual(getDisplayText('false'), '否');
});

test('getDisplayText: null 返回"否"', () => {
    assert.strictEqual(getDisplayText(null), '否');
});

test('getDisplayText: undefined 返回"否"', () => {
    assert.strictEqual(getDisplayText(undefined), '否');
});
