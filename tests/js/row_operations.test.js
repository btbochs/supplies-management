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
    getNewOrderAfterMoveUp,
    getNewOrderAfterMoveDown,
    getNewRowIndexAfterInsertBelow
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
    assert.strictEqual(canDelete(rows, 0), true);
    assert.strictEqual(canDelete(rows, 1), true);
    assert.strictEqual(canDelete(rows, 2), true);
});

test('canDelete: 只有一行空行时不能删除', () => {
    const rows = [{ materialId: '', quantity: '' }];
    assert.strictEqual(canDelete(rows, 0), false);
});

test('canDelete: 只有一行有内容时可以删除（会清空该行）', () => {
    const rows = [{ materialId: '1', quantity: '10' }];
    assert.strictEqual(canDelete(rows, 0), true);
});

test('canDelete: 两行时可以删除任意行', () => {
    const rows = [
        { materialId: '1', quantity: '10' },
        { materialId: '', quantity: '' }
    ];
    assert.strictEqual(canDelete(rows, 0), true);
    assert.strictEqual(canDelete(rows, 1), true);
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

// getNewRowIndexAfterInsertBelow 测试
test('getNewRowIndexAfterInsertBelow: 当前是第一行时，新行索引为 1', () => {
    assert.strictEqual(getNewRowIndexAfterInsertBelow(0), 1);
});

test('getNewRowIndexAfterInsertBelow: 当前是第二行时，新行索引为 2', () => {
    assert.strictEqual(getNewRowIndexAfterInsertBelow(1), 2);
});

test('getNewRowIndexAfterInsertBelow: 当前是中间行（索引 2）时，新行索引为 3', () => {
    assert.strictEqual(getNewRowIndexAfterInsertBelow(2), 3);
});

test('getNewRowIndexAfterInsertBelow: 当前是最后一行（索引 4）时，新行索引为 5', () => {
    assert.strictEqual(getNewRowIndexAfterInsertBelow(4), 5);
});

test('getNewRowIndexAfterInsertBelow: 新行是空行（不带物资和数量）', () => {
    // 这个函数只返回位置，不关心行是否为空
    // 空行的创建由 DOM 操作层负责
    const currentIndex = 2;
    const newRowIndex = getNewRowIndexAfterInsertBelow(currentIndex);
    assert.strictEqual(newRowIndex, 3);
    
    // 验证新行位置在当前行的下方
    assert.strictEqual(newRowIndex, currentIndex + 1);
});
