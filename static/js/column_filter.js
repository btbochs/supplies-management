var ColumnFilter = (function () {
    let activeFilterPanel = null;
    let originalParent = null;
    let scrollHandler = null;
    let scrollHandlerRafId = null;
    let resizeHandler = null;
    let keydownHandler = null;

    function initFilters() {
        document.querySelectorAll('.filter-icon').forEach(function (btn) {
            btn.addEventListener('click', function (e) {
                e.stopPropagation();
                var field = this.dataset.field;
                toggleFilterPanel(field, this);
            });
        });

        document.addEventListener('click', function (e) {
            if (activeFilterPanel && !activeFilterPanel.contains(e.target) && !e.target.closest('.filter-icon')) {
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
            closeAllPanels();
        } else {
            closeAllPanels();

            if (typeof window.onFilterPanelOpening === 'function') {
                window.onFilterPanelOpening(field, panel);
            }

            originalParent = panel.parentNode;
            document.body.appendChild(panel);

            var panelWidth = parseInt(panel.dataset.panelWidth, 10) || 280;
            var rect = iconElement.getBoundingClientRect();

            panel.style.position = 'fixed';
            panel.style.zIndex = '10000';
            panel.style.width = panelWidth + 'px';
            panel.style.maxHeight = 'none';
            panel.style.display = 'block';

            var leftPos = rect.left;
            if (leftPos + panelWidth > window.innerWidth - 10) {
                leftPos = rect.right - panelWidth;
            }
            if (leftPos < 10) {
                leftPos = 10;
            }
            panel.style.left = leftPos + 'px';

            var panelHeight = panel.offsetHeight;
            var spaceBelow = window.innerHeight - rect.bottom - 10;
            var spaceAbove = rect.top - 10;

            if (panelHeight > spaceBelow && spaceAbove > spaceBelow) {
                panel.style.top = 'auto';
                panel.style.bottom = (window.innerHeight - rect.top + 5) + 'px';
            } else {
                panel.style.top = (rect.bottom + 5) + 'px';
                panel.style.bottom = 'auto';
            }

            if (panel.offsetHeight > window.innerHeight - 20) {
                panel.style.maxHeight = (window.innerHeight - 20) + 'px';
                panel.style.overflowY = 'auto';
            }

            activeFilterPanel = panel;

            scrollHandler = function (e) {
                if (activeFilterPanel && activeFilterPanel.contains(e.target)) {
                    return;
                }
                closeAllPanels();
            };
            resizeHandler = function () { closeAllPanels(); };
            keydownHandler = function (e) {
                if (e.key === 'Escape') {
                    closeAllPanels();
                }
            };
            // 表格很宽时，点筛选图标会先把图标滚进视口，浏览器在这次点击之后才派发
            // scroll 事件；立刻监听会把刚打开的面板关掉（现象是"面板一闪就没了"）。
            // 滚动事件在动画帧回调之前派发，所以延到下一帧再挂监听就能跳过这次滚动，
            // 面板打开之后用户真的滚动页面仍然会关闭。
            scrollHandlerRafId = window.requestAnimationFrame(function () {
                scrollHandlerRafId = null;
                if (activeFilterPanel === panel && scrollHandler) {
                    window.addEventListener('scroll', scrollHandler, true);
                }
            });
            window.addEventListener('resize', resizeHandler);
            document.addEventListener('keydown', keydownHandler);
        }
    }

    function closeAllPanels() {
        if (scrollHandlerRafId !== null) {
            window.cancelAnimationFrame(scrollHandlerRafId);
            scrollHandlerRafId = null;
        }
        if (scrollHandler) {
            window.removeEventListener('scroll', scrollHandler, true);
            scrollHandler = null;
        }
        if (resizeHandler) {
            window.removeEventListener('resize', resizeHandler);
            resizeHandler = null;
        }
        if (keydownHandler) {
            document.removeEventListener('keydown', keydownHandler);
            keydownHandler = null;
        }
        document.querySelectorAll('.filter-panel').forEach(function (p) {
            p.style.display = 'none';
        });
        if (activeFilterPanel && originalParent) {
            try {
                originalParent.appendChild(activeFilterPanel);
            } catch (e) {}
        }
        activeFilterPanel = null;
        originalParent = null;
    }

    function clearPanelFilters(panel) {
        if (!panel) return;
        panel.querySelectorAll('select').forEach(function (s) { s.value = ''; });
        panel.querySelectorAll('input[type="text"]').forEach(function (i) { i.value = ''; });
        panel.querySelectorAll('input[type="checkbox"]').forEach(function (c) { c.checked = false });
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
