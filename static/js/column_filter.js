// 共用 Excel 风格列筛选 - 面板管理（初始化、打开/关闭、定位）
// 需求计划列表和采购计划列表共用此文件。
// 每个页面自行定义 applyFilters / showActiveFilters / removeFilter / clearAllFilters。

var ColumnFilter = (function () {
    let activeFilterPanel = null;

    function initFilters() {
        document.querySelectorAll('.filter-icon').forEach(function (btn) {
            btn.addEventListener('click', function (e) {
                e.stopPropagation();
                var field = this.dataset.field;
                toggleFilterPanel(field, this);
            });
        });

        document.addEventListener('click', function (e) {
            if (activeFilterPanel && !activeFilterPanel.contains(e.target)) {
                closeAllPanels();
            }
        });

        document.querySelectorAll('.filter-apply').forEach(function (btn) {
            btn.addEventListener('click', function (e) {
                e.stopPropagation();
                if (typeof applyFilters === 'function') {
                    applyFilters();
                }
                closeAllPanels();
            });
        });

        document.querySelectorAll('.filter-clear').forEach(function (btn) {
            btn.addEventListener('click', function (e) {
                e.stopPropagation();
                var panel = this.closest('.filter-panel');
                clearPanelFilters(panel);
            });
        });
    }

    function toggleFilterPanel(field, iconElement) {
        var panel = document.querySelector('[data-filter-panel="' + field + '"]');
        if (!panel) return;

        if (activeFilterPanel === panel) {
            panel.style.display = 'none';
            activeFilterPanel = null;
        } else {
            closeAllPanels();

            if (typeof window.onFilterPanelOpening === 'function') {
                window.onFilterPanelOpening(field, panel);
            }

            var panelWidth = parseInt(panel.dataset.panelWidth, 10) || 280;

            var rect = iconElement.getBoundingClientRect();
            panel.style.position = 'fixed';
            var leftPos = rect.left;
            if (leftPos + panelWidth > window.innerWidth) {
                leftPos = window.innerWidth - panelWidth - 10;
            }
            if (leftPos < 10) {
                leftPos = 10;
            }
            panel.style.left = leftPos + 'px';
            panel.style.top = (rect.bottom + 5) + 'px';
            panel.style.width = panelWidth + 'px';
            panel.style.display = 'block';
            activeFilterPanel = panel;
        }
    }

    function closeAllPanels() {
        document.querySelectorAll('.filter-panel').forEach(function (p) {
            p.style.display = 'none';
        });
        activeFilterPanel = null;
    }

    function clearPanelFilters(panel) {
        if (!panel) return;
        panel.querySelectorAll('select').forEach(function (s) { s.value = ''; });
        panel.querySelectorAll('input[type="text"]').forEach(function (i) { i.value = ''; });
        panel.querySelectorAll('input[type="checkbox"]').forEach(function (c) { c.checked = false; });
        panel.querySelectorAll('input[type="date"]').forEach(function (d) { d.value = ''; });
    }

    function filterCheckboxOptions(searchInput) {
        var keyword = searchInput.value.toLowerCase();
        var container = searchInput.closest('.filter-panel').querySelector('.filter-checkbox-list');
        if (!container) return;
        container.querySelectorAll('.filter-option').forEach(function (opt) {
            var label = opt.textContent.toLowerCase();
            opt.style.display = label.indexOf(keyword) !== -1 ? '' : 'none';
        });
    }

    function selectAllCheckboxes(panel) {
        panel.querySelectorAll('.filter-checkbox-list .filter-option').forEach(function (opt) {
            if (opt.style.display !== 'none') {
                var cb = opt.querySelector('input[type="checkbox"]');
                if (cb) cb.checked = true;
            }
        });
    }

    function clearAllCheckboxes(panel) {
        panel.querySelectorAll('.filter-checkbox-list input[type="checkbox"]').forEach(function (cb) {
            cb.checked = false;
        });
    }

    return {
        initFilters: initFilters,
        toggleFilterPanel: toggleFilterPanel,
        closeAllPanels: closeAllPanels,
        clearPanelFilters: clearPanelFilters,
        filterCheckboxOptions: filterCheckboxOptions,
        selectAllCheckboxes: selectAllCheckboxes,
        clearAllCheckboxes: clearAllCheckboxes,
    };
})();

document.addEventListener('DOMContentLoaded', function () {
    ColumnFilter.initFilters();
    if (typeof showActiveFilters === 'function') {
        showActiveFilters();
    }
});
