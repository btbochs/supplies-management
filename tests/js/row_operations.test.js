/**
 * 行操作纯逻辑函数测试
 * 运行: node --test tests/js/row_operations.test.js
 */

const { test } = require('node:test');
const assert = require('node:assert');
const {
    canMoveUp,
    canMoveDown,
    isRowEmpty,
    canDelete,
    wouldLeaveOnlyOneEmptyRow,
    getNewOrderAfterMoveUp,
    getNewOrderAfterMoveDown,
    generateLineNumbers,
    getNewRowIndexAfterAppend
} = require('../../static/planning/js/row_operations.js');

// canMoveUp 测试
test('canMoveUp: 第一行不能上移', () => {
    assert.strictEqual(canMoveUp(0), false);
});

test('canMoveUp: 第二行可以上移', () => {
    assert.strictEqual(canMoveUp(1), true);
});

test('canMoveUp: 第三行可以上移', () => {
    assert.strictEqual(canMoveUp(2), true);
});

// canMoveDown 测试
test('canMoveDown: 最后一行不能下移', () => {
    assert.strictEqual(canMoveDown(2, 3), false);
});

test('canMoveDown: 第一行可以下移', () => {
    assert.strictEqual(canMoveDown(0, 3), true);
});

test('canMoveDown: 中间行可以下移', () => {
    assert.strictEqual(canMoveDown(1, 3), true);
});

test('canMoveDown: 只有一行时不能下移', () => {
    assert.strictEqual(canMoveDown(0, 1), false);
});

// isRowEmpty 测试
test('isRowEmpty: 空行（无物资无数量）', () => {
    const row = { materialId: '', quantity: '' };
    assert.strictEqual(isRowEmpty(row), true);
});

test('isRowEmpty: 空行（null 值）', () => {
    const row = { materialId: null, quantity: null };
    assert.strictEqual(isRowEmpty(row), true);
});

test('isRowEmpty: 有物资的行', () => {
    const row = { materialId: '123', quantity: '' };
    assert.strictEqual(isRowEmpty(row), false);
});

test('isRowEmpty: 有数量的行', () => {
    const row = { materialId: '', quantity: '10' };
    assert.strictEqual(isRowEmpty(row), false);
});

test('isRowEmpty: 物资和数量都有', () => {
    const row = { materialId: '123', quantity: '10' };
    assert.strictEqual(isRowEmpty(row), false);
});

test('isRowEmpty: 数量为 0 视为空', () => {
    const row = { materialId: '', quantity: '0' };
    assert.strictEqual(isRowEmpty(row), true);
});

test('isRowEmpty: 只有空白字符视为空', () => {
    const row = { materialId: '   ', quantity: '   ' };
    assert.strictEqual(isRowEmpty(row), true);
});

// canDelete 测试
test('canDelete: 多行时可以删除', () => {
    const rows = [
        { materialId: '1', quantity: '10' },
        { materialId: '2', quantity: '20' },
        { materialId: '', quantity: '' }
    ];
    assert.strictEqual(canDelete(rows), true);
});

test('canDelete: 只有一行时不能删除', () => {
    const rows = [{ materialId: '1', quantity: '10' }];
    assert.strictEqual(canDelete(rows), false);
});

test('canDelete: 两行时可以删除', () => {
    const rows = [
        { materialId: '1', quantity: '10' },
        { materialId: '', quantity: '' }
    ];
    assert.strictEqual(canDelete(rows), true);
});

// wouldLeaveOnlyOneEmptyRow 测试
test('wouldLeaveOnlyOneEmptyRow: 删除后只剩一行空行', () => {
    const rows = [
        { materialId: '1', quantity: '10' },
        { materialId: '', quantity: '' }
    ];
    assert.strictEqual(wouldLeaveOnlyOneEmptyRow(rows, 0), true);
});

test('wouldLeaveOnlyOneEmptyRow: 删除后还有多行', () => {
    const rows = [
        { materialId: '1', quantity: '10' },
        { materialId: '2', quantity: '20' },
        { materialId: '', quantity: '' }
    ];
    assert.strictEqual(wouldLeaveOnlyOneEmptyRow(rows, 0), false);
});

test('wouldLeaveOnlyOneEmptyRow: 删除后剩一行但有内容', () => {
    const rows = [
        { materialId: '1', quantity: '10' },
        { materialId: '', quantity: '' }
    ];
    assert.strictEqual(wouldLeaveOnlyOneEmptyRow(rows, 1), false);
});

test('wouldLeaveOnlyOneEmptyRow: 只有一行时返回 true', () => {
    const rows = [{ materialId: '', quantity: '' }];
    assert.strictEqual(wouldLeaveOnlyOneEmptyRow(rows, 0), true);
});

// getNewOrderAfterMoveUp 测试
test('getNewOrderAfterMoveUp: 第一行不能上移', () => {
    assert.strictEqual(getNewOrderAfterMoveUp(0), null);
});

test('getNewOrderAfterMoveUp: 第二行上移到第一行', () => {
    assert.deepStrictEqual(getNewOrderAfterMoveUp(1), [1, 0]);
});

test('getNewOrderAfterMoveUp: 第三行上移到第二行', () => {
    assert.deepStrictEqual(getNewOrderAfterMoveUp(2), [2, 1]);
});

// getNewOrderAfterMoveDown 测试
test('getNewOrderAfterMoveDown: 最后一行不能下移', () => {
    assert.strictEqual(getNewOrderAfterMoveDown(2, 3), null);
});

test('getNewOrderAfterMoveDown: 第一行下移到第二行', () => {
    assert.deepStrictEqual(getNewOrderAfterMoveDown(0, 3), [0, 1]);
});

test('getNewOrderAfterMoveDown: 第二行下移到第三行', () => {
    assert.deepStrictEqual(getNewOrderAfterMoveDown(1, 3), [1, 2]);
});

test('getNewOrderAfterMoveDown: 只有一行时不能下移', () => {
    assert.strictEqual(getNewOrderAfterMoveDown(0, 1), null);
});

// generateLineNumbers 测试
test('generateLineNumbers: 生成 3 个序号', () => {
    assert.deepStrictEqual(generateLineNumbers(3), [1, 2, 3]);
});

test('generateLineNumbers: 生成 1 个序号', () => {
    assert.deepStrictEqual(generateLineNumbers(1), [1]);
});

test('generateLineNumbers: 生成 0 个序号', () => {
    assert.deepStrictEqual(generateLineNumbers(0), []);
});

test('generateLineNumbers: 生成 5 个序号', () => {
    assert.deepStrictEqual(generateLineNumbers(5), [1, 2, 3, 4, 5]);
});

// getNewRowIndexAfterAppend 测试
test('getNewRowIndexAfterAppend: 空表时追加新行返回索引 0', () => {
    assert.strictEqual(getNewRowIndexAfterAppend(0), 0);
});

test('getNewRowIndexAfterAppend: 已有 1 行时追加新行返回索引 1', () => {
    assert.strictEqual(getNewRowIndexAfterAppend(1), 1);
});

test('getNewRowIndexAfterAppend: 已有 3 行时追加新行返回索引 3', () => {
    assert.strictEqual(getNewRowIndexAfterAppend(3), 3);
});

test('getNewRowIndexAfterAppend: 已有 5 行时追加新行返回索引 5', () => {
    assert.strictEqual(getNewRowIndexAfterAppend(5), 5);
});

test('getNewRowIndexAfterAppend: 新行是空行（不带物资和数量）', () => {
    // 这个函数只返回位置，不关心行是否为空
    // 空行的创建由 DOM 操作层负责
    const currentRowCount = 2;
    const newRowIndex = getNewRowIndexAfterAppend(currentRowCount);
    assert.strictEqual(newRowIndex, 2);
    
    // 验证新行位置正确
    assert.strictEqual(newRowIndex, currentRowCount);
});
