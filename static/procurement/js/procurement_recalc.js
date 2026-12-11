/**
 * T5a 任务 C：采购计划纳入数量实时汇总纯函数模块。
 *
 * 提供两个导出：
 * - recalcProcurementItem(sources): 纯函数，根据来源数组计算汇总数。
 * - initProcurementRecalc(): 在 DOMContentLoaded 后绑定事件监听，
 *   监听纳入数量输入框的 input 事件和移除复选框的 change 事件，
 *   阻止在纳入数量输入框中按回车提交表单。
 *
 * 浏览器：window.recalcProcurementItem / window.initProcurementRecalc
 * Node：module.exports = { recalcProcurementItem, initProcurementRecalc }
 */

(function (global) {
    'use strict';

    function recalcProcurementItem(sources) {
        var qtyNeededTotal = 0;
        var errors = [];
        var allRemoved = true;
        var i, src, num, err;

        for (i = 0; i < sources.length; i++) {
            src = sources[i];
            if (src.removed) {
                errors.push(null);
                continue;
            }
            allRemoved = false;

            if (src.value === '' || src.value === null || src.value === undefined) {
                errors.push('请输入纳入数量');
                continue;
            }

            num = Number(src.value);

            if (isNaN(num)) {
                errors.push('请输入有效数字');
                continue;
            }

            if (num <= 0) {
                errors.push('纳入数量必须大于 0');
                continue;
            }

            if (num > src.max) {
                errors.push('不可超过上限 ' + src.max);
                continue;
            }

            qtyNeededTotal += num;
            errors.push(null);
        }

        if (sources.length === 0) {
            allRemoved = false;
        }

        var rounded = Math.round(qtyNeededTotal * 1000) / 1000;

        return {
            qtyNeededTotal: rounded,
            qtyToPurchase: rounded,
            allRemoved: allRemoved,
            errors: errors
        };
    }

    function gatherSources(itemId) {
        var inputs = document.querySelectorAll(
            '.alloc-qty-input[data-item-id="' + itemId + '"]'
        );
        var checkboxes = document.querySelectorAll(
            '.alloc-remove-checkbox[data-item-id="' + itemId + '"]'
        );
        var sources = [];
        for (var i = 0; i < inputs.length; i++) {
            var maxVal = parseFloat(inputs[i].getAttribute('data-max'));
            sources.push({
                value: inputs[i].value,
                max: isNaN(maxVal) ? Infinity : maxVal,
                removed: checkboxes[i] ? checkboxes[i].checked : false
            });
        }
        return sources;
    }

    function updateSummaryCells(itemId, result) {
        var itemRow = document.querySelector(
            '.item-row[data-item-id="' + itemId + '"]'
        );
        if (!itemRow) return;

        var neededCell = itemRow.querySelector('.qty-needed-total');
        var purchaseCell = itemRow.querySelector('.qty-to-purchase');
        if (neededCell) neededCell.textContent = result.qtyNeededTotal;
        if (purchaseCell) purchaseCell.textContent = result.qtyToPurchase;
    }

    function updateValidationErrors(itemId, result) {
        var inputs = document.querySelectorAll(
            '.alloc-qty-input[data-item-id="' + itemId + '"]'
        );
        for (var i = 0; i < inputs.length; i++) {
            var errSpan = inputs[i].parentElement
                ? inputs[i].parentElement.querySelector('.validation-error')
                : null;
            if (!errSpan) continue;
            var err = result.errors[i];
            if (err) {
                errSpan.textContent = err;
                errSpan.style.display = 'inline';
            } else {
                errSpan.textContent = '';
                errSpan.style.display = 'none';
            }
        }
    }

    function updateAllRemovedHint(itemId, result) {
        var sourceSection = document.getElementById('source-' + itemId);
        if (!sourceSection) return;
        var hint = sourceSection.querySelector('.all-removed-hint');
        if (!hint) return;
        if (result.allRemoved) {
            hint.style.display = 'block';
        } else {
            hint.style.display = 'none';
        }
    }

    function recalcItem(itemId) {
        var sources = gatherSources(itemId);
        var result = recalcProcurementItem(sources);
        updateSummaryCells(itemId, result);
        updateValidationErrors(itemId, result);
        updateAllRemovedHint(itemId, result);
    }

    function onAllocQtyInput(e) {
        var itemId = e.target.getAttribute('data-item-id');
        if (!itemId) return;
        recalcItem(itemId);
    }

    function onAllocRemoveChange(e) {
        var itemId = e.target.getAttribute('data-item-id');
        if (!itemId) return;
        recalcItem(itemId);
    }

    function onKeyDownPreventSubmit(e) {
        if (e.key === 'Enter' && e.target.classList.contains('alloc-qty-input')) {
            e.preventDefault();
            e.stopPropagation();
        }
    }

    function onKeyPressPreventSubmit(e) {
        if (e.key === 'Enter' && e.target.classList.contains('alloc-qty-input')) {
            e.preventDefault();
            e.stopPropagation();
        }
    }

    function initProcurementRecalc() {
        document.addEventListener('input', function (e) {
            if (e.target.classList.contains('alloc-qty-input')) {
                onAllocQtyInput(e);
            }
        });

        document.addEventListener('change', function (e) {
            if (e.target.classList.contains('alloc-remove-checkbox')) {
                onAllocRemoveChange(e);
            }
        });

        document.addEventListener('keydown', onKeyDownPreventSubmit);
        document.addEventListener('keypress', onKeyPressPreventSubmit);
    }

    var recalcModule = {
        recalcProcurementItem: recalcProcurementItem,
        initProcurementRecalc: initProcurementRecalc
    };

    if (typeof module !== 'undefined' && module.exports) {
        module.exports = recalcModule;
    }

    if (typeof window !== 'undefined') {
        window.recalcProcurementItem = recalcProcurementItem;
        window.initProcurementRecalc = initProcurementRecalc;
    }

})(typeof window !== 'undefined' ? window : global);
