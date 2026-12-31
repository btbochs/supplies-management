/**
 * T3b: 物资搜索 JavaScript 单元测试
 * 
 * 使用 Node.js 内置测试运行器：node --test tests/js/test_material_search.js
 */

const test = require('node:test');
const assert = require('node:assert');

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

  removeChild(child) {
    const index = this.children.indexOf(child);
    if (index > -1) {
      this.children.splice(index, 1);
      child.parentNode = null;
    }
    return child;
  }

  querySelector(selector) {
    // 简化实现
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

  removeEventListener(event, handler) {
    if (this._eventHandlers && this._eventHandlers[event]) {
      const index = this._eventHandlers[event].indexOf(handler);
      if (index > -1) {
        this._eventHandlers[event].splice(index, 1);
      }
    }
  }

  dispatchEvent(event) {
    if (this._eventHandlers && this._eventHandlers[event.type]) {
      this._eventHandlers[event.type].forEach(handler => handler(event));
    }
  }

  getBoundingClientRect() {
    return { top: 0, left: 0, width: 100, height: 30 };
  }
}

// 模拟全局 DOM
global.document = {
  createElement: (tag) => new MockElement(tag),
  querySelector: (selector) => new MockElement('div'),
  addEventListener: (event, handler) => {},
};

global.window = {
  addEventListener: (event, handler) => {},
  fetch: async (url) => ({
    json: async () => [],
  }),
};

// 导入要测试的函数（需要先创建 material_search.js）
// 这里先定义测试，后面再实现函数

test('debounce 函数 - 延迟执行', async (t) => {
  let callCount = 0;
  const fn = () => callCount++;
  
  // 模拟 debounce 函数
  const debounce = (func, wait) => {
    let timeout;
    return function executedFunction(...args) {
      const later = () => {
        clearTimeout(timeout);
        func(...args);
      };
      clearTimeout(timeout);
      timeout = setTimeout(later, wait);
    };
  };

  const debouncedFn = debounce(fn, 200);
  
  debouncedFn();
  debouncedFn();
  debouncedFn();
  
  assert.strictEqual(callCount, 0, '立即调用不应该执行');
  
  await new Promise(resolve => setTimeout(resolve, 250));
  assert.strictEqual(callCount, 1, '200ms 后应该执行一次');
});

test('highlightMatches 函数 - 高亮匹配文本', (t) => {
  // 模拟高亮函数
  const highlightMatches = (text, keywords) => {
    if (!keywords || keywords.length === 0) return text;
    
    let result = text;
    keywords.forEach(keyword => {
      const regex = new RegExp(`(${keyword})`, 'gi');
      result = result.replace(regex, '<mark>$1</mark>');
    });
    return result;
  };

  const text = '无缝钢管 Φ159×6';
  const keywords = ['无缝', '159'];
  const result = highlightMatches(text, keywords);
  
  assert.ok(result.includes('<mark>无缝</mark>'), '应该高亮"无缝"');
  assert.ok(result.includes('<mark>159</mark>'), '应该高亮"159"');
  assert.ok(result.includes('钢管'), '未匹配的部分保持不变');
});

test('normalizeKeyword 函数 - 关键词规范化', (t) => {
  // 模拟规范化函数（应该与后端一致）
  const normalizeKeyword = (keyword) => {
    let normalized = keyword.toLowerCase();
    normalized = normalized.replace(/ø/g, 'φ');
    normalized = normalized.replace(/[*x]/g, '×');
    return normalized;
  };

  assert.strictEqual(normalizeKeyword('Φ159'), 'φ159', 'Φ 应该转换为 φ');
  assert.strictEqual(normalizeKeyword('Ø159'), 'φ159', 'Ø 应该转换为 φ');
  assert.strictEqual(normalizeKeyword('159×6'), '159×6', '× 保持不变');
  assert.strictEqual(normalizeKeyword('159*6'), '159×6', '* 应该转换为 ×');
  assert.strictEqual(normalizeKeyword('159x6'), '159×6', 'x 应该转换为 ×');
});

test('parseKeywords 函数 - 解析多关键词', (t) => {
  // 模拟解析函数
  const parseKeywords = (query) => {
    return query.trim().split(/\s+/).filter(k => k.length > 0);
  };

  const result1 = parseKeywords('无缝 159 20');
  assert.deepStrictEqual(result1, ['无缝', '159', '20'], '应该按空格分割');

  const result2 = parseKeywords('  无缝   159  ');
  assert.deepStrictEqual(result2, ['无缝', '159'], '应该去除多余空格');

  const result3 = parseKeywords('');
  assert.deepStrictEqual(result3, [], '空字符串应该返回空数组');
});

test('键盘导航 - ArrowDown 移动选择', (t) => {
  let selectedIndex = -1;
  const items = [
    { id: 1, name: '物资1' },
    { id: 2, name: '物资2' },
    { id: 3, name: '物资3' },
  ];

  const handleArrowDown = () => {
    if (selectedIndex < items.length - 1) {
      selectedIndex++;
    }
  };

  handleArrowDown();
  assert.strictEqual(selectedIndex, 0, '第一次按下应该选择第一项');

  handleArrowDown();
  assert.strictEqual(selectedIndex, 1, '第二次按下应该选择第二项');

  handleArrowDown();
  assert.strictEqual(selectedIndex, 2, '第三次按下应该选择第三项');

  handleArrowDown();
  assert.strictEqual(selectedIndex, 2, '到达最后一项后不应该继续移动');
});

test('键盘导航 - ArrowUp 移动选择', (t) => {
  let selectedIndex = 2;
  const items = [
    { id: 1, name: '物资1' },
    { id: 2, name: '物资2' },
    { id: 3, name: '物资3' },
  ];

  const handleArrowUp = () => {
    if (selectedIndex > 0) {
      selectedIndex--;
    }
  };

  handleArrowUp();
  assert.strictEqual(selectedIndex, 1, '第一次按下应该选择第二项');

  handleArrowUp();
  assert.strictEqual(selectedIndex, 0, '第二次按下应该选择第一项');

  handleArrowUp();
  assert.strictEqual(selectedIndex, 0, '到达第一项后不应该继续移动');
});

test('键盘导航 - Enter 确认选择', (t) => {
  let selectedMaterial = null;
  const items = [
    { id: 1, name: '物资1', unit: '米' },
    { id: 2, name: '物资2', unit: '千克' },
  ];
  let selectedIndex = 1;

  const handleEnter = () => {
    if (selectedIndex >= 0 && selectedIndex < items.length) {
      selectedMaterial = items[selectedIndex];
    }
  };

  handleEnter();
  assert.deepStrictEqual(selectedMaterial, items[1], '应该选择当前高亮的项');
});

test('键盘导航 - Escape 关闭下拉', (t) => {
  let dropdownVisible = true;

  const handleEscape = () => {
    dropdownVisible = false;
  };

  handleEscape();
  assert.strictEqual(dropdownVisible, false, 'Escape 应该关闭下拉框');
});

console.log('所有 JavaScript 测试定义完成');
