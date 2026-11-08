// 需求计划列表页 - Excel风格筛选功能

// 当前激活的筛选面板
let activeFilterPanel = null;

// 初始化筛选功能
function initFilters() {
    // 绑定筛选按钮点击事件
    document.querySelectorAll('.filter-icon').forEach(btn => {
        btn.addEventListener('click', function(e) {
            e.stopPropagation();
            const field = this.dataset.field;
            toggleFilterPanel(field, this);
        });
    });

    // 点击页面其他地方关闭筛选面板
    document.addEventListener('click', function(e) {
        if (activeFilterPanel && !activeFilterPanel.contains(e.target)) {
            closeAllPanels();
        }
    });

    // 绑定应用和清除按钮
    document.querySelectorAll('.filter-apply').forEach(btn => {
        btn.addEventListener('click', applyFilters);
    });

    document.querySelectorAll('.filter-clear').forEach(btn => {
        btn.addEventListener('click', function() {
            const panel = this.closest('.filter-panel');
            clearPanelFilters(panel);
        });
    });
}

// 切换筛选面板显示/隐藏
function toggleFilterPanel(field, iconElement) {
    const panel = document.querySelector(`[data-filter-panel="${field}"]`);
    
    if (activeFilterPanel === panel) {
        panel.style.display = 'none';
        activeFilterPanel = null;
    } else {
        closeAllPanels();
        
        // 物资筛选面板需要更宽
        const panelWidth = field === 'material_id' ? 450 : 280;
        
        // 定位面板到图标下方
        const rect = iconElement.getBoundingClientRect();
        
        panel.style.position = 'fixed';
        // 计算左边界，确保面板不超出屏幕左侧
        let leftPos = rect.left;
        // 如果面板右边缘超出视口右边缘，则向左调整
        if (leftPos + panelWidth > window.innerWidth) {
            leftPos = window.innerWidth - panelWidth - 10;
        }
        // 确保不超出左边缘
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

// 关闭所有筛选面板
function closeAllPanels() {
    document.querySelectorAll('.filter-panel').forEach(panel => {
        panel.style.display = 'none';
    });
    activeFilterPanel = null;
}

// 应用筛选条件
function applyFilters() {
    const params = new URLSearchParams();
    
    // 收集所有筛选条件
    document.querySelectorAll('.filter-panel').forEach(panel => {
        const field = panel.dataset.filterPanel;
        // 对于提交时间面板，需要处理两个下拉框
        if (field === 'submit_date') {
            const monthSelect = panel.querySelector('select[name="submit_month"]');
            const dateSelect = panel.querySelector('select[name="submit_date"]');
            if (monthSelect && monthSelect.value) {
                params.set('submit_month', monthSelect.value);
            }
            if (dateSelect && dateSelect.value) {
                params.set('submit_date', dateSelect.value);
            }
        } else {
            // 其他字段只有一个下拉框
            const select = panel.querySelector('select');
            if (select && select.value) {
                params.set(field, select.value);
            }
        }
    });
    
    // 跳转到筛选后的页面
    window.location.href = '?' + params.toString();
}

// 清除面板内的筛选条件
function clearPanelFilters(panel) {
    // 清除面板中所有的 select 元素
    const selects = panel.querySelectorAll('select');
    selects.forEach(select => {
        select.value = '';
    });
}

// 显示当前激活的筛选条件
function showActiveFilters() {
    const params = new URLSearchParams(window.location.search);
    
    document.querySelectorAll('.filter-icon').forEach(icon => {
        const field = icon.dataset.field;
        // 对于提交时间，需要检查两个参数
        if (field === 'submit_date') {
            if ((params.has('submit_date') && params.get('submit_date')) || 
                (params.has('submit_month') && params.get('submit_month'))) {
                icon.classList.add('active');
            } else {
                icon.classList.remove('active');
            }
        } else {
            if (params.has(field) && params.get(field)) {
                icon.classList.add('active');
            } else {
                icon.classList.remove('active');
            }
        }
    });
}

// 页面加载完成后初始化
document.addEventListener('DOMContentLoaded', function() {
    initFilters();
    showActiveFilters();
});
