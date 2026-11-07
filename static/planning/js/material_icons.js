/**
 * T3b: 物资三个图标按钮功能
 * 
 * 实现物资编码的修改、新增、查看图标按钮：
 * - 修改：打开 Django admin 编辑页面
 * - 新增：打开 Django admin 新增页面
 * - 查看：打开 Django admin 详情页面
 * - 权限控制：只有计划员和管理员可用
 * - 未选择物资时，修改和查看按钮禁用
 */

/**
 * 创建 SVG 图标
 * @param {string} type - 图标类型：edit, add, view
 * @returns {string} SVG HTML
 */
function createIcon(type) {
    const icons = {
        edit: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path>
            <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"></path>
        </svg>`,
        add: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <circle cx="12" cy="12" r="10"></circle>
            <line x1="12" y1="8" x2="12" y2="16"></line>
            <line x1="8" y1="12" x2="16" y2="12"></line>
        </svg>`,
        view: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
            <circle cx="12" cy="12" r="3"></circle>
        </svg>`,
    };
    return icons[type] || '';
}

/**
 * 打开 Django admin 页面
 * @param {string} action - 操作类型：edit, add, view
 * @param {number} materialId - 物资 ID（edit 和 view 需要）
 */
function openMaterialAdmin(action, materialId) {
    const baseUrl = '/admin/core/materialmaster';
    let url;

    switch (action) {
        case 'edit':
            if (!materialId) {
                alert('请先选择物资');
                return;
            }
            url = `${baseUrl}/${materialId}/change/`;
            break;
        case 'add':
            url = `${baseUrl}/add/`;
            break;
        case 'view':
            if (!materialId) {
                alert('请先选择物资');
                return;
            }
            url = `${baseUrl}/${materialId}/`;
            break;
        default:
            return;
    }

    window.open(url, '_blank');
}

/**
 * 创建三个图标按钮
 * @param {HTMLElement} row - 当前行元素
 * @param {boolean} canEdit - 是否有编辑权限
 * @returns {HTMLElement} 包含三个图标的容器
 */
function createMaterialIcons(row, canEdit) {
    const container = document.createElement('div');
    container.className = 'material-icons';
    container.style.display = 'inline-flex';
    container.style.gap = '4px';
    container.style.marginLeft = '8px';

    // 获取当前选中的物资 ID
    const getMaterialId = () => {
        const hiddenInput = row.querySelector('input[name="material_id"]');
        return hiddenInput ? hiddenInput.value : null;
    };

    // 修改按钮
    const editBtn = document.createElement('button');
    editBtn.type = 'button';
    editBtn.className = 'material-icon-btn edit-btn';
    editBtn.innerHTML = createIcon('edit');
    editBtn.title = '修改物资编码';
    editBtn.style.padding = '4px';
    editBtn.style.border = '1px solid #ccc';
    editBtn.style.borderRadius = '3px';
    editBtn.style.background = 'white';
    editBtn.style.cursor = canEdit ? 'pointer' : 'not-allowed';
    editBtn.style.opacity = canEdit ? '1' : '0.5';
    editBtn.addEventListener('click', () => {
        if (!canEdit) {
            alert('您没有权限修改物资编码');
            return;
        }
        const materialId = getMaterialId();
        if (!materialId) {
            alert('请先选择物资');
            return;
        }
        openMaterialAdmin('edit', materialId);
    });

    // 新增按钮
    const addBtn = document.createElement('button');
    addBtn.type = 'button';
    addBtn.className = 'material-icon-btn add-btn';
    addBtn.innerHTML = createIcon('add');
    addBtn.title = '新增物资编码';
    addBtn.style.padding = '4px';
    addBtn.style.border = '1px solid #ccc';
    addBtn.style.borderRadius = '3px';
    addBtn.style.background = 'white';
    addBtn.style.cursor = canEdit ? 'pointer' : 'not-allowed';
    addBtn.style.opacity = canEdit ? '1' : '0.5';
    addBtn.addEventListener('click', () => {
        if (!canEdit) {
            alert('您没有权限新增物资编码');
            return;
        }
        openMaterialAdmin('add', null);
    });

    // 查看按钮
    const viewBtn = document.createElement('button');
    viewBtn.type = 'button';
    viewBtn.className = 'material-icon-btn view-btn';
    viewBtn.innerHTML = createIcon('view');
    viewBtn.title = '查看物资编码';
    viewBtn.style.padding = '4px';
    viewBtn.style.border = '1px solid #ccc';
    viewBtn.style.borderRadius = '3px';
    viewBtn.style.background = 'white';
    viewBtn.style.cursor = 'pointer';
    viewBtn.style.opacity = '1';
    viewBtn.addEventListener('click', () => {
        const materialId = getMaterialId();
        if (!materialId) {
            alert('请先选择物资');
            return;
        }
        openMaterialAdmin('view', materialId);
    });

    container.appendChild(editBtn);
    container.appendChild(addBtn);
    container.appendChild(viewBtn);

    return container;
}

/**
 * 更新图标按钮状态
 * @param {HTMLElement} row - 当前行元素
 * @param {boolean} canEdit - 是否有编辑权限
 */
function updateMaterialIcons(row, canEdit) {
    const materialId = row.querySelector('input[name="material_id"]')?.value;
    const editBtn = row.querySelector('.edit-btn');
    const viewBtn = row.querySelector('.view-btn');

    if (editBtn) {
        const hasMaterial = !!materialId;
        editBtn.style.opacity = (canEdit && hasMaterial) ? '1' : '0.5';
        editBtn.style.cursor = (canEdit && hasMaterial) ? 'pointer' : 'not-allowed';
    }

    if (viewBtn) {
        const hasMaterial = !!materialId;
        viewBtn.style.opacity = hasMaterial ? '1' : '0.5';
        viewBtn.style.cursor = hasMaterial ? 'pointer' : 'not-allowed';
    }
}

/**
 * 初始化物资图标功能
 * @param {HTMLElement} row - 当前行元素
 * @param {boolean} canEdit - 是否有编辑权限
 */
function initMaterialIcons(row, canEdit) {
    const selectElement = row.querySelector('select[name="material_id"]');
    if (!selectElement) return;

    // 创建图标容器
    const icons = createMaterialIcons(row, canEdit);
    
    // 插入到 select 后面
    selectElement.parentNode.insertBefore(icons, selectElement.nextSibling);

    // 监听 select 变化，更新图标状态
    selectElement.addEventListener('change', () => {
        updateMaterialIcons(row, canEdit);
    });

    // 初始更新状态
    updateMaterialIcons(row, canEdit);
}

// 导出函数供测试使用
if (typeof module !== 'undefined' && module.exports) {
    module.exports = {
        createIcon,
        openMaterialAdmin,
        createMaterialIcons,
        updateMaterialIcons,
        initMaterialIcons,
    };
}
