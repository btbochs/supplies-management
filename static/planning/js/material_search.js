/**
 * T3b: 物资搜索功能
 * 
 * 实现物资快速搜索下拉框，支持：
 * - 防抖 200ms
 * - 多关键词搜索（空格分隔，AND 逻辑）
 * - Φ/φ/Ø、×/x/* 等价匹配
 * - 键盘导航（↑↓选择、Enter确认、Esc关闭）
 * - 高亮匹配文本
 */

// 全局状态
let searchTimeout = null;
let searchResults = [];
let selectedIndex = -1;
let dropdownElement = null;
let currentInputElement = null;
let currentRowElement = null;

/**
 * 防抖函数
 * @param {Function} func - 要执行的函数
 * @param {number} wait - 延迟毫秒数
 * @returns {Function} 防抖后的函数
 */
function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
}

/**
 * 规范化关键词（与后端 normalize_for_lineage 一致）
 * @param {string} keyword - 原始关键词
 * @returns {string} 规范化后的关键词
 */
function normalizeKeyword(keyword) {
    let normalized = keyword.toLowerCase();
    normalized = normalized.replace(/ø/g, 'φ');
    normalized = normalized.replace(/[*x]/g, '×');
    return normalized;
}

/**
 * 解析多关键词（空格分隔）
 * @param {string} query - 查询字符串
 * @returns {string[]} 关键词数组
 */
function parseKeywords(query) {
    return query.trim().split(/\s+/).filter(k => k.length > 0);
}

/**
 * 高亮匹配文本
 * @param {string} text - 原始文本
 * @param {string[]} keywords - 关键词数组
 * @returns {string} 包含 <mark> 标签的 HTML
 */
function highlightMatches(text, keywords) {
    if (!keywords || keywords.length === 0) return text;
    
    let result = text;
    keywords.forEach(keyword => {
        const normalizedKw = normalizeKeyword(keyword);
        const normalizedText = normalizeKeyword(text);
        
        // 在规范化文本中查找位置
        const index = normalizedText.indexOf(normalizedKw);
        if (index !== -1) {
            // 在原始文本中高亮对应位置
            const before = text.substring(0, index);
            const match = text.substring(index, index + keyword.length);
            const after = text.substring(index + keyword.length);
            result = before + '<mark>' + match + '</mark>' + after;
        }
    });
    return result;
}

/**
 * 调用搜索 API
 * @param {string} query - 查询字符串
 * @returns {Promise<Array|null>} 搜索结果；请求失败时返回 null
 */
async function searchMaterials(query) {
    if (!query || query.trim().length === 0) {
        return [];
    }

    try {
        const response = await fetch(`/planning/api/material-search/?q=${encodeURIComponent(query)}`);
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        return await response.json();
    } catch (error) {
        console.error('搜索物资失败:', error);
        return null;
    }
}

/**
 * 创建下拉框元素
 * @returns {HTMLElement} 下拉框元素
 */
function createDropdown() {
    const dropdown = document.createElement('div');
    dropdown.className = 'material-search-dropdown';
    dropdown.style.cssText = `
        position: absolute;
        background: white;
        border: 1px solid #ccc;
        border-radius: 4px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.15);
        max-height: 400px;
        overflow-y: auto;
        z-index: 1000;
        min-width: 600px;
    `;
    dropdown.style.display = 'none';
    return dropdown;
}

/**
 * 是否可以"从品种生成具体物资"（T5d 第 6 条）。
 */
function canGenerateMaterial() {
    return !!(typeof window !== 'undefined' && window.MATERIAL_GENERATE_CONFIG && window.MATERIAL_GENERATE_CONFIG.canGenerate);
}

/**
 * 生成入口那一行的 HTML（下拉底部固定项）。
 */
function generateEntryHtml() {
    return '<div class="search-generate-entry" style="padding:8px 12px;cursor:pointer;color:#1a5490;border-top:1px solid #ddd;background:#f8fbff;">＋ 从品种生成新物资…</div>';
}

/**
 * 把"从品种生成"得到的物资应用到当前行（与选中搜索结果一致）。
 */
function applyGeneratedMaterial(material) {
    if (!currentInputElement || !currentRowElement || !material) return;
    const displayText = material.display || formatMaterialDisplay({ code: material.code, name: material.name, spec: material.spec, texture: material.texture, pressure: material.pressure, standard: material.standard });
    currentInputElement.value = displayText;
    const hiddenInput = currentRowElement.querySelector('input[name="material_id"]');
    if (hiddenInput) hiddenInput.value = material.id;
    const unitInput = currentRowElement.querySelector('input[name="item_unit"]');
    if (unitInput && material.unit) unitInput.value = material.unit;
    if (typeof updateMaterialIcons === 'function') {
        var container = document.getElementById('demand-plan-edit');
        var canEdit = container && container.dataset.canEdit === 'true';
        updateMaterialIcons(currentRowElement, canEdit);
    }
}

/**
 * 打开"从品种生成"弹窗，生成后应用到当前行。
 */
function openGenerateModal() {
    if (typeof window.MaterialGenerate === 'undefined') return;
    hideDropdown();
    window.MaterialGenerate.open({ onSelected: applyGeneratedMaterial });
}

/**
 * 渲染搜索结果
 * @param {Array} results - 搜索结果
 * @param {string[]} keywords - 关键词数组（用于高亮）
 */
function renderResults(results, keywords) {
    if (!dropdownElement) return;

    if (results.length === 0) {
        dropdownElement.innerHTML = '<div style="padding: 8px 12px; color: #999;">没有找到匹配的物资</div>'
            + (canGenerateMaterial() ? generateEntryHtml() : '');
        dropdownElement.style.display = 'block';
        bindGenerateEntry();
        return;
    }

    const html = results.map((item, index) => {
        const isSelected = index === selectedIndex;
        const bgColor = isSelected ? '#e3f2fd' : 'white';
        const displayText = formatMaterialDisplay({ code: item.code, name: item.name, spec: item.spec, texture: item.texture, pressure: item.pressure, standard: item.standard });
        const aliasPart = item.alias_hint ? ' <span style="color:#e67e22;font-size:0.85em;">' + item.alias_hint + '</span>' : '';
        
        return `
            <div class="search-result-item" 
                 data-index="${index}" 
                 data-id="${item.id}"
                 data-unit="${item.unit}"
                 style="padding: 8px 12px; cursor: pointer; background: ${bgColor}; border-bottom: 1px solid #eee;">
                <div>
                    ${highlightMatches(displayText, keywords)}${aliasPart}
                    <span style="font-size: 0.85em; color: #999; margin-left: 8px;">单位: ${item.unit}</span>
                </div>
            </div>
        `;
    }).join('');

    dropdownElement.innerHTML = html + (canGenerateMaterial() ? generateEntryHtml() : '');
    dropdownElement.style.display = 'block';

    // 绑定点击事件
    const items = dropdownElement.querySelectorAll('.search-result-item');
    items.forEach((item, index) => {
        item.addEventListener('click', () => selectItem(index));
        item.addEventListener('mouseenter', () => {
            selectedIndex = index;
            updateSelection();
        });
    });
    bindGenerateEntry();
}

/**
 * 给下拉底部的"从品种生成"入口绑定点击。
 */
function bindGenerateEntry() {
    if (!dropdownElement) return;
    const entry = dropdownElement.querySelector('.search-generate-entry');
    if (entry) entry.addEventListener('click', () => openGenerateModal());
}

/**
 * 更新选中项的视觉状态
 */
function updateSelection() {
    if (!dropdownElement) return;
    
    const items = dropdownElement.querySelectorAll('.search-result-item');
    items.forEach((item, index) => {
        if (index === selectedIndex) {
            item.style.background = '#e3f2fd';
            item.scrollIntoView({ block: 'nearest' });
        } else {
            item.style.background = 'white';
        }
    });
}

/**
 * 选择某一项
 * @param {number} index - 项索引
 */
function selectItem(index) {
    if (index < 0 || index >= searchResults.length) return;

    const item = searchResults[index];
    
    // 更新输入框显示
    if (currentInputElement) {
        const displayText = formatMaterialDisplay({ code: item.code, name: item.name, spec: item.spec, texture: item.texture, pressure: item.pressure, standard: item.standard });
        currentInputElement.value = displayText;
        
        // 存储选中的物资 ID
        const hiddenInput = currentRowElement.querySelector('input[name="material_id"]');
        if (hiddenInput) {
            hiddenInput.value = item.id;
        }
        
        // 自动填充单位
        const unitInput = currentRowElement.querySelector('input[name="item_unit"]');
        if (unitInput && item.unit) {
            unitInput.value = item.unit;
        }
        
        // 更新图标状态
        if (typeof updateMaterialIcons === 'function') {
            var container = document.getElementById('demand-plan-edit');
            var canEdit = container && container.dataset.canEdit === 'true';
            updateMaterialIcons(currentRowElement, canEdit);
        }
    }

    // 关闭下拉框
    hideDropdown();
}

/**
 * 隐藏下拉框
 */
function hideDropdown() {
    if (dropdownElement) {
        dropdownElement.style.display = 'none';
    }
    selectedIndex = -1;
}

/**
 * 显示下拉框
 */
function showDropdown() {
    if (dropdownElement) {
        dropdownElement.style.display = 'block';
    }
}

/**
 * 显示搜索失败提示
 */
function renderSearchError() {
    if (!dropdownElement) return;
    dropdownElement.innerHTML = '<div class="search-error-msg" style="padding: 8px 12px; color: #c0392b;">搜索请求失败，请稍后重试</div>';
    dropdownElement.style.display = 'block';
}

/**
 * 执行搜索
 * @param {string} query - 查询字符串
 */
async function performSearch(query) {
    const keywords = parseKeywords(query);
    
    if (keywords.length === 0) {
        hideDropdown();
        return;
    }

    const results = await searchMaterials(query);
    if (results === null) {
        searchResults = [];
        selectedIndex = -1;
        renderSearchError();
        return;
    }
    searchResults = results;
    selectedIndex = -1;
    renderResults(searchResults, keywords);
}

/**
 * 处理键盘事件
 * @param {KeyboardEvent} event - 键盘事件
 */
function handleKeydown(event) {
    if (!dropdownElement || dropdownElement.style.display === 'none') {
        return;
    }

    switch (event.key) {
        case 'ArrowDown':
            event.preventDefault();
            if (selectedIndex < searchResults.length - 1) {
                selectedIndex++;
                updateSelection();
            }
            break;

        case 'ArrowUp':
            event.preventDefault();
            if (selectedIndex > 0) {
                selectedIndex--;
                updateSelection();
            }
            break;

        case 'Enter':
            event.preventDefault();
            if (selectedIndex >= 0) {
                selectItem(selectedIndex);
            }
            break;

        case 'Escape':
            event.preventDefault();
            hideDropdown();
            break;

        case 'Tab':
            if (selectedIndex >= 0) {
                event.preventDefault();
                selectItem(selectedIndex);
            }
            break;
    }
}

/**
 * 初始化物资搜索功能
 * @param {HTMLElement} input - 输入框元素
 * @param {HTMLElement} row - 当前行元素
 */
function initMaterialSearch(input, row) {
    // 检查是否已经初始化过
    if (input.dataset.searchInitialized === 'true') {
        return;
    }
    
    // 创建下拉框（全局唯一）
    if (!dropdownElement) {
        dropdownElement = createDropdown();
        document.body.appendChild(dropdownElement);
    }

    // 绑定焦点事件，设置当前输入框和行
    input.addEventListener('focus', () => {
        currentInputElement = input;
        currentRowElement = row;
        
        // 定位下拉框
        const rect = input.getBoundingClientRect();
        dropdownElement.style.left = rect.left + window.scrollX + 'px';
        dropdownElement.style.top = (rect.bottom + window.scrollY) + 'px';
        dropdownElement.style.width = Math.max(rect.width, 600) + 'px';
    });

    // 绑定输入事件（防抖 200ms）
    const debouncedSearch = debounce((query) => performSearch(query), 200);
    
    input.addEventListener('input', (e) => {
        currentInputElement = input;
        currentRowElement = row;
        debouncedSearch(e.target.value);
    });

    // 绑定键盘事件
    input.addEventListener('keydown', handleKeydown);
    
    // 标记已初始化
    input.dataset.searchInitialized = 'true';
}

// 初始化全局事件监听（只执行一次）
if (typeof document !== 'undefined') {
    document.addEventListener('click', (e) => {
        if (dropdownElement && 
            currentInputElement && 
            !currentInputElement.contains(e.target) && 
            !dropdownElement.contains(e.target)) {
            hideDropdown();
        }
    });

    window.addEventListener('scroll', () => {
        if (dropdownElement && 
            dropdownElement.style.display === 'block' && 
            currentInputElement) {
            const rect = currentInputElement.getBoundingClientRect();
            dropdownElement.style.left = rect.left + window.scrollX + 'px';
            dropdownElement.style.top = (rect.bottom + window.scrollY) + 'px';
        }
    });

    window.addEventListener('resize', () => {
        if (dropdownElement && 
            dropdownElement.style.display === 'block' && 
            currentInputElement) {
            const rect = currentInputElement.getBoundingClientRect();
            dropdownElement.style.left = rect.left + window.scrollX + 'px';
            dropdownElement.style.top = (rect.bottom + window.scrollY) + 'px';
        }
    });
}

// 导出函数供测试使用
if (typeof module !== 'undefined' && module.exports) {
    module.exports = {
        debounce,
        normalizeKeyword,
        parseKeywords,
        highlightMatches,
        canGenerateMaterial,
        generateEntryHtml,
        applyGeneratedMaterial,
        renderResults,
    };
}
