/**
 * 压力管道联动纯逻辑函数测试
 * 运行: node --test tests/js/pressure_pipe.test.js
 */

const { test } = require('node:test');
const assert = require('node:assert');
const {
    shouldEnableGrade,
    shouldClearGrade
} = require('../../static/planning/js/pressure_pipe.js');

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
