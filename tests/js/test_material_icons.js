/**
 * T3b: 物资三个图标按钮功能测试
 * 
 * 使用 Node.js 内置测试运行器：node --test tests/js/test_material_icons.js
 */

const test = require('node:test');
const assert = require('node:assert');

// 导入要测试的函数
const {
    createIcon,
    openMaterialAdmin,
    createMaterialIcons,
    updateMaterialIcons,
} = require('../../static/planning/js/material_icons.js');

// 模拟 DOM 环境
class MockElement {
    constructor(tagName) {
        this.tagName = tagName;
        this.innerHTML = '';
        this.className = '';
        this.style = {};
        this.children = [];
        this.parentNode = null;
        this.attributes = {};
        this.value = '';
        this.dataset = {};
        this.classList = {
            _classes: new Set(),
            add: (cls) => this.classList._classes.add(cls),
            remove: (cls) => this.classList._classes.delete(cls),
            contains: (cls) => this.classList._classes.has(cls),
        };
    }

    setAttribute(name, value) {
        this.attributes[name] = value;
    }

    getAttribute(name) {
        return this.attributes[name];
    }

    appendChild(child) {
        this.children.push(child);
        child.parentNode = this;
        return child;
    }

    querySelector(selector) {
        // 简化实现：根据 class 或 name 查找
        if (selector.startsWith('.')) {
            const className = selector.substring(1);
            // 递归搜索，支持多类名匹配
            const findInTree = (element) => {
                // 检查元素的 className 是否包含目标类名
                if (element.className && element.className.split(' ').includes(className)) {
                    return element;
                }
                for (const child of element.children) {
                    const found = findInTree(child);
                    if (found) return found;
                }
                return null;
            };
            return findInTree(this);
        }
        if (selector.startsWith('input[name="')) {
            const name = selector.match(/name="([^"]+)"/)[1];
            // 递归搜索
            const findInTree = (element) => {
                if (element.tagName === 'INPUT' && element.attributes.name === name) {
                    return element;
                }
                for (const child of element.children) {
                    const found = findInTree(child);
                    if (found) return found;
                }
                return null;
            };
            return findInTree(this);
        }
        if (selector.startsWith('select[name="')) {
            const name = selector.match(/name="([^"]+)"/)[1];
            // 递归搜索
            const findInTree = (element) => {
                if (element.tagName === 'SELECT' && element.attributes.name === name) {
                    return element;
                }
                for (const child of element.children) {
                    const found = findInTree(child);
                    if (found) return found;
                }
                return null;
            };
            return findInTree(this);
        }
        return this.children[0] || null;
    }

    querySelectorAll(selector) {
        return this.children;
    }

    addEventListener(event, handler) {
        this._eventHandlers = this._eventHandlers || {};
        this._eventHandlers[event] = this._eventHandlers[event] || [];
        this._eventHandlers[event].push(handler);
    }

    insertBefore(newNode, referenceNode) {
        const index = this.children.indexOf(referenceNode);
        if (index > -1) {
            this.children.splice(index, 0, newNode);
            newNode.parentNode = this;
        }
        return newNode;
    }
}

global.document = {
    createElement: (tag) => new MockElement(tag),
};

global.window = {
    open: (url, target) => {
        // 记录打开的 URL 用于测试
        global.lastOpenedUrl = url;
    },
};

// Mock alert 函数
global.alert = (message) => {
    global.lastAlertMessage = message;
};

test('createIcon - 创建编辑图标', (t) => {
    const svg = createIcon('edit');
    assert.ok(svg.includes('<svg'), '应该包含 SVG 标签');
    assert.ok(svg.includes('path'), '应该包含 path 元素');
});

test('createIcon - 创建新增图标', (t) => {
    const svg = createIcon('add');
    assert.ok(svg.includes('<svg'), '应该包含 SVG 标签');
    assert.ok(svg.includes('circle'), '应该包含 circle 元素');
});

test('createIcon - 创建查看图标', (t) => {
    const svg = createIcon('view');
    assert.ok(svg.includes('<svg'), '应该包含 SVG 标签');
    assert.ok(svg.includes('path'), '应该包含 path 元素');
});

test('createIcon - 未知类型返回空字符串', (t) => {
    const svg = createIcon('unknown');
    assert.strictEqual(svg, '', '未知类型应该返回空字符串');
});

test('openMaterialAdmin - 打开编辑页面', (t) => {
    openMaterialAdmin('edit', 123);
    assert.strictEqual(global.lastOpenedUrl, '/admin/core/materialmaster/123/change/', '应该打开编辑页面');
});

test('openMaterialAdmin - 打开新增页面', (t) => {
    openMaterialAdmin('add', null);
    assert.strictEqual(global.lastOpenedUrl, '/admin/core/materialmaster/add/', '应该打开新增页面');
});

test('openMaterialAdmin - 打开查看页面', (t) => {
    openMaterialAdmin('view', 456);
    assert.strictEqual(global.lastOpenedUrl, '/admin/core/materialmaster/456/', '应该打开查看页面');
});

test('openMaterialAdmin - 编辑时无物资 ID 不打开', (t) => {
    global.lastOpenedUrl = null;
    openMaterialAdmin('edit', null);
    assert.strictEqual(global.lastOpenedUrl, null, '无物资 ID 时不应该打开页面');
});

test('openMaterialAdmin - 查看时无物资 ID 不打开', (t) => {
    global.lastOpenedUrl = null;
    openMaterialAdmin('view', null);
    assert.strictEqual(global.lastOpenedUrl, null, '无物资 ID 时不应该打开页面');
});

test('createMaterialIcons - 创建三个图标', (t) => {
    const row = new MockElement('div');
    const container = createMaterialIcons(row, true);
    
    assert.strictEqual(container.className, 'material-icons', '应该有正确的 class');
    assert.strictEqual(container.children.length, 3, '应该包含 3 个图标');
    assert.ok(container.children[0].className.includes('edit-btn'), '第一个应该是编辑按钮');
    assert.ok(container.children[1].className.includes('add-btn'), '第二个应该是新增按钮');
    assert.ok(container.children[2].className.includes('view-btn'), '第三个应该是查看按钮');
});

test('createMaterialIcons - 有权限时按钮可用', (t) => {
    const row = new MockElement('div');
    const container = createMaterialIcons(row, true);
    
    const editBtn = container.children[0];
    const addBtn = container.children[1];
    
    assert.strictEqual(editBtn.style.cursor, 'pointer', '编辑按钮应该有 pointer 光标');
    assert.strictEqual(editBtn.style.opacity, '1', '编辑按钮应该完全不透明');
    assert.strictEqual(addBtn.style.cursor, 'pointer', '新增按钮应该有 pointer 光标');
    assert.strictEqual(addBtn.style.opacity, '1', '新增按钮应该完全不透明');
});

test('createMaterialIcons - 无权限时按钮禁用', (t) => {
    const row = new MockElement('div');
    const container = createMaterialIcons(row, false);
    
    const editBtn = container.children[0];
    const addBtn = container.children[1];
    
    assert.strictEqual(editBtn.style.cursor, 'not-allowed', '编辑按钮应该有 not-allowed 光标');
    assert.strictEqual(editBtn.style.opacity, '0.5', '编辑按钮应该半透明');
    assert.strictEqual(addBtn.style.cursor, 'not-allowed', '新增按钮应该有 not-allowed 光标');
    assert.strictEqual(addBtn.style.opacity, '0.5', '新增按钮应该半透明');
});

test('updateMaterialIcons - 有物资时启用编辑和查看', (t) => {
    const row = new MockElement('div');
    
    // 添加隐藏的 material_id 输入框
    const hiddenInput = new MockElement('input');
    hiddenInput.tagName = 'INPUT';
    hiddenInput.attributes.name = 'material_id';
    hiddenInput.value = '123';
    row.appendChild(hiddenInput);
    
    // 添加图标容器
    const container = createMaterialIcons(row, true);
    row.appendChild(container);
    
    updateMaterialIcons(row, true);
    
    const editBtn = container.children[0];
    const viewBtn = container.children[2];
    
    assert.strictEqual(editBtn.style.opacity, '1', '有物资时编辑按钮应该启用');
    assert.strictEqual(viewBtn.style.opacity, '1', '有物资时查看按钮应该启用');
});

test('updateMaterialIcons - 无物资时禁用编辑和查看', (t) => {
    const row = new MockElement('div');
    
    // 添加空的 material_id 输入框
    const hiddenInput = new MockElement('input');
    hiddenInput.tagName = 'INPUT';
    hiddenInput.attributes.name = 'material_id';
    hiddenInput.value = '';
    row.appendChild(hiddenInput);
    
    // 添加图标容器
    const container = createMaterialIcons(row, true);
    row.appendChild(container);
    
    updateMaterialIcons(row, true);
    
    const editBtn = container.children[0];
    const viewBtn = container.children[2];
    
    assert.strictEqual(editBtn.style.opacity, '0.5', '无物资时编辑按钮应该禁用');
    assert.strictEqual(viewBtn.style.opacity, '0.5', '无物资时查看按钮应该禁用');
});

console.log('所有物资图标测试完成');
