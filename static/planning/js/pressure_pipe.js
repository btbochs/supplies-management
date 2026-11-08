/**
 * 压力管道联动纯逻辑函数
 * 可在浏览器和 Node.js 环境中使用
 */

(function(global) {
    'use strict';

    /**
     * 验证压力管道设置
     * @param {boolean|string} isPressurePipe - 是否为压力管道
     * @param {string|number|null} gradeId - 等级 ID
     * @returns {Object} { valid: boolean, error?: string }
     */
    function validatePressurePipe(isPressurePipe, gradeId) {
        const isYes = isPressurePipe === true || isPressurePipe === 'true';
        
        if (isYes && !gradeId) {
            return { 
                valid: false, 
                error: '压力管道选"是"时必须选择等级' 
            };
        }
        
        return { valid: true };
    }

    /**
     * 检查等级下拉框是否应该启用
     * @param {boolean|string} isPressurePipe - 是否为压力管道
     * @returns {boolean} 是否应该启用
     */
    function shouldEnableGrade(isPressurePipe) {
        return isPressurePipe === true || isPressurePipe === 'true';
    }

    /**
     * 检查是否应该清空等级
     * @param {boolean|string} isPressurePipe - 是否为压力管道
     * @param {string|number|null} currentGrade - 当前等级 ID
     * @returns {Object} { shouldClear: boolean, newGrade?: string }
     */
    function shouldClearGrade(isPressurePipe, currentGrade) {
        const isYes = isPressurePipe === true || isPressurePipe === 'true';
        
        if (!isYes && currentGrade) {
            return { shouldClear: true, newGrade: '' };
        }
        
        return { shouldClear: false };
    }

    /**
     * 获取压力管道的显示文本
     * @param {boolean|string} isPressurePipe - 是否为压力管道
     * @returns {string} 显示文本
     */
    function getDisplayText(isPressurePipe) {
        const isYes = isPressurePipe === true || isPressurePipe === 'true';
        return isYes ? '是' : '否';
    }

    // 导出函数
    const pressurePipe = {
        validatePressurePipe,
        shouldEnableGrade,
        shouldClearGrade,
        getDisplayText
    };

    // Node.js 环境
    if (typeof module !== 'undefined' && module.exports) {
        module.exports = pressurePipe;
    }

    // 浏览器环境
    if (typeof window !== 'undefined') {
        window.PressurePipe = pressurePipe;
    }

})(typeof window !== 'undefined' ? window : global);
