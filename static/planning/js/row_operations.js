/**
 * 行操作纯逻辑函数
 * 可在浏览器和 Node.js 环境中使用
 */

(function(global) {
    'use strict';

    /**
     * 检查行是否可以上移
     * @param {number} index - 当前行索引（从 0 开始）
     * @returns {boolean} 是否可以上移
     */
    function canMoveUp(index) {
        return index > 0;
    }

    /**
     * 检查行是否可以下移
     * @param {number} index - 当前行索引（从 0 开始）
     * @param {number} totalRows - 总行数
     * @returns {boolean} 是否可以下移
     */
    function canMoveDown(index, totalRows) {
        return index < totalRows - 1;
    }

    /**
     * 检查行是否为空
     * @param {Object} row - 行数据对象
     * @param {string} row.materialId - 物资 ID
     * @param {string|number} row.quantity - 数量
     * @returns {boolean} 是否为空行
     */
    function isRowEmpty(row) {
        const hasMaterial = row.materialId && row.materialId.toString().trim() !== '';
        const hasQuantity = row.quantity && row.quantity.toString().trim() !== '' && parseFloat(row.quantity) > 0;
        return !hasMaterial && !hasQuantity;
    }

    /**
     * 检查是否可以删除行
     * @param {Array<Object>} rows - 所有行的数据数组
     * @param {number} deleteIndex - 要删除的行索引
     * @returns {boolean} 是否可以删除
     */
    function canDelete(rows, deleteIndex) {
        // 多行时，任何行都可以删除
        if (rows.length > 1) {
            return true;
        }
        // 只剩一行时，如果该行有内容则允许删除（清空），如果是空行则不允许删除
        if (rows.length === 1) {
            return !isRowEmpty(rows[deleteIndex]);
        }
        return false;
    }

    /**
     * 计算上移后的新顺序
     * @param {number} index - 当前行索引
     * @returns {Array<number>|null} [原索引, 新索引]，如果不能上移则返回 null
     */
    function getNewOrderAfterMoveUp(index) {
        if (!canMoveUp(index)) {
            return null;
        }
        return [index, index - 1];
    }

    /**
     * 计算下移后的新顺序
     * @param {number} index - 当前行索引
     * @param {number} totalRows - 总行数
     * @returns {Array<number>|null} [原索引, 新索引]，如果不能下移则返回 null
     */
    function getNewOrderAfterMoveDown(index, totalRows) {
        if (!canMoveDown(index, totalRows)) {
            return null;
        }
        return [index, index + 1];
    }

    /**
     * 计算在当前行下方插入新行时新行的位置
     * @param {number} currentIndex - 当前行索引（从 0 开始）
     * @returns {number} 新行的索引（从 0 开始）
     */
    function getNewRowIndexAfterInsertBelow(currentIndex) {
        // 新行在当前行下方，索引等于当前行索引加 1
        return currentIndex + 1;
    }

    // 导出函数
    const rowOperations = {
        canMoveUp,
        canMoveDown,
        isRowEmpty,
        canDelete,
        getNewOrderAfterMoveUp,
        getNewOrderAfterMoveDown,
        getNewRowIndexAfterInsertBelow
    };

    // Node.js 环境
    if (typeof module !== 'undefined' && module.exports) {
        module.exports = rowOperations;
    }

    // 浏览器环境
    if (typeof window !== 'undefined') {
        window.RowOperations = rowOperations;
    }

})(typeof window !== 'undefined' ? window : global);
