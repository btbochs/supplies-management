/**
 * T5a 任务 E：需求计划编号下拉多选组件。
 *
 * 浏览器：window.Multiselect / window.initMultiselect
 * Node：module.exports = { filterOptions, getSummaryText, initMultiselect }
 */

(function (global) {
    'use strict';

    function filterOptions(options, query) {
        if (!query) return options.slice();
        var q = query.toLowerCase();
        var result = [];
        for (var i = 0; i < options.length; i++) {
            if (options[i].toLowerCase().indexOf(q) !== -1) {
                result.push(options[i]);
            }
        }
        return result;
    }

    function getSummaryText(selected) {
        if (!selected || selected.length === 0) return '不限';
        if (selected.length === 1) return selected[0];
        return '已选 ' + selected.length + ' 个';
    }

    function initMultiselect(container) {
        if (!container) return;

        var trigger = container.querySelector('.ms-trigger');
        var panel = container.querySelector('.ms-panel');
        var search = container.querySelector('.ms-search');
        var selectAllBtn = container.querySelector('.ms-select-all');
        var clearAllBtn = container.querySelector('.ms-clear-all');
        var emptyMsg = container.querySelector('.ms-empty');
        var optionsContainer = container.querySelector('.ms-options');
        var name = container.dataset.name || container.getAttribute('data-name');

        if (!trigger || !panel || !optionsContainer) return;

        var allOptions = [];
        var optionEls = optionsContainer.querySelectorAll('.ms-option');
        for (var i = 0; i < optionEls.length; i++) {
            allOptions.push(optionEls[i]);
        }

        function ensureCheckboxes() {
            for (var i = 0; i < allOptions.length; i++) {
                var opt = allOptions[i];
                if (!opt.querySelector('input[type="checkbox"]')) {
                    var cb = document.createElement('input');
                    cb.type = 'checkbox';
                    cb.value = opt.dataset.value;
                    cb.style.marginRight = '6px';
                    opt.insertBefore(cb, opt.firstChild);
                }
            }
        }
        ensureCheckboxes();

        function getSelectedValues() {
            var values = [];
            var cbs = optionsContainer.querySelectorAll('.ms-option input[type="checkbox"]');
            for (var i = 0; i < cbs.length; i++) {
                if (cbs[i].checked && cbs[i].closest('.ms-option').style.display !== 'none') {
                    values.push(cbs[i].value);
                }
            }
            return values;
        }

        function syncHiddenInputs() {
            var form = container.closest('form');
            if (!form) return;
            var existing = form.querySelectorAll('input[type="hidden"][name="' + name + '"]');
            for (var i = existing.length - 1; i >= 0; i--) {
                existing[i].parentNode.removeChild(existing[i]);
            }
            var selected = getSelectedValues();
            for (var j = 0; j < selected.length; j++) {
                var input = document.createElement('input');
                input.type = 'hidden';
                input.name = name;
                input.value = selected[j];
                form.appendChild(input);
            }
        }

        function updateTrigger() {
            var selected = getSelectedValues();
            trigger.textContent = getSummaryText(selected);
        }

        function updateEmptyState() {
            var visibleCount = 0;
            for (var i = 0; i < allOptions.length; i++) {
                if (allOptions[i].style.display !== 'none') visibleCount++;
            }
            if (emptyMsg) {
                emptyMsg.style.display = visibleCount === 0 ? '' : 'none';
            }
        }

        function openPanel() {
            panel.style.display = '';
            if (search) search.focus();
        }

        function closePanel() {
            panel.style.display = 'none';
            if (search) search.value = '';
            for (var i = 0; i < allOptions.length; i++) {
                allOptions[i].style.display = '';
            }
            updateEmptyState();
            updateTrigger();
        }

        function isOpen() {
            return panel.style.display !== 'none';
        }

        trigger.addEventListener('click', function (e) {
            e.stopPropagation();
            if (isOpen()) {
                closePanel();
            } else {
                openPanel();
            }
        });

        if (search) {
            search.addEventListener('input', function () {
                var q = search.value.toLowerCase().trim();
                for (var i = 0; i < allOptions.length; i++) {
                    var val = allOptions[i].dataset.value.toLowerCase();
                    allOptions[i].style.display = (val.indexOf(q) !== -1) ? '' : 'none';
                }
                updateEmptyState();
            });
        }

        if (selectAllBtn) {
            selectAllBtn.addEventListener('click', function () {
                var cbs = optionsContainer.querySelectorAll('.ms-option input[type="checkbox"]');
                for (var i = 0; i < cbs.length; i++) {
                    if (cbs[i].closest('.ms-option').style.display !== 'none') {
                        cbs[i].checked = true;
                    }
                }
                syncHiddenInputs();
                updateTrigger();
            });
        }

        if (clearAllBtn) {
            clearAllBtn.addEventListener('click', function () {
                var cbs = optionsContainer.querySelectorAll('.ms-option input[type="checkbox"]');
                for (var i = 0; i < cbs.length; i++) {
                    cbs[i].checked = false;
                }
                syncHiddenInputs();
                updateTrigger();
            });
        }

        optionsContainer.addEventListener('change', function (e) {
            if (e.target && e.target.type === 'checkbox') {
                syncHiddenInputs();
                updateTrigger();
            }
        });

        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && isOpen()) {
                closePanel();
            }
        });

        document.addEventListener('click', function (e) {
            if (isOpen() && !container.contains(e.target)) {
                closePanel();
            }
        });

        panel.addEventListener('click', function (e) {
            e.stopPropagation();
        });

        updateEmptyState();
        updateTrigger();
        syncHiddenInputs();
    }

    function initAll() {
        var containers = document.querySelectorAll('.ms-dropdown');
        for (var i = 0; i < containers.length; i++) {
            initMultiselect(containers[i]);
        }
    }

    if (typeof document !== 'undefined') {
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', initAll);
        } else {
            initAll();
        }
    }

    var api = {
        filterOptions: filterOptions,
        getSummaryText: getSummaryText,
        initMultiselect: initMultiselect,
    };

    if (typeof module !== 'undefined' && module.exports) {
        module.exports = api;
    }
    if (typeof global !== 'undefined') {
        global.Multiselect = api;
        global.initMultiselect = initAll;
    }

})(typeof window !== 'undefined' ? window : typeof global !== 'undefined' ? global : this);
