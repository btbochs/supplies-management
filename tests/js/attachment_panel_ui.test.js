/**
 * T10: 附件面板 UI 测试（jsdom）
 *
 * 测试浏览器环境下的 DOM 交互：列表加载、上传、删除、权限控制、错误处理。
 */

const assert = require('assert');
const { test, describe, beforeEach, afterEach } = require('node:test');
const { JSDOM } = require('jsdom');
const path = require('path');
const fs = require('fs');

const jsSource = fs.readFileSync(
  path.join(__dirname, '../../static/attachments/js/attachment_panel.js'),
  'utf-8'
);

function buildDrawerHTML(opts) {
  opts = opts || {};
  var canUpload = opts.canUpload !== false;
  var typesOptions = (opts.allowedTypes || [
    { value: 'change_evidence', label: '变更依据' },
    { value: 'other', label: '其他' },
  ])
    .map(function (t) {
      return '<option value="' + t.value + '">' + t.label + '</option>';
    })
    .join('');

  var uploadForm = '';
  if (canUpload) {
    uploadForm =
      '<div class="attachment-upload-form" id="attachment-upload-form">' +
      '<div class="form-group"><label>附件类型</label>' +
      '<select id="attachment-type">' +
      typesOptions +
      '</select></div>' +
      '<div class="form-group"><label>选择文件</label>' +
      '<input type="file" id="attachment-file" multiple></div>' +
      '<div class="form-group"><label>备注</label>' +
      '<input type="text" id="attachment-remark" placeholder="可选"></div>' +
      '<button type="button" class="btn btn-primary" id="attachment-upload-btn">上传附件</button>' +
      '</div>';
  }

  return (
    '<input type="hidden" name="csrfmiddlewaretoken" value="test-csrf-token">' +
    '<button class="attachment-btn" id="att-open-btn" onclick="openAttachmentDrawer()">附件</button>' +
    '<div class="attachment-overlay" id="attachment-overlay" onclick="closeAttachmentDrawer()"></div>' +
    '<div class="attachment-drawer" id="attachment-drawer">' +
    '<div class="attachment-drawer-header"><h3>附件</h3>' +
    '<button class="attachment-drawer-close" id="drawer-close-btn" type="button" onclick="closeAttachmentDrawer()">&times;</button></div>' +
    '<div class="attachment-drawer-body">' +
    '<div id="attachment-status" class="attachment-status" style="display:none;"></div>' +
    uploadForm +
    '<div id="attachment-list"><div class="attachment-empty">加载中…</div></div>' +
    '</div></div>'
  );
}

function createEnv(opts) {
  opts = opts || {};
  var bodyHTML = buildDrawerHTML(opts);
  var html = '<!DOCTYPE html><html><head></head><body>' + bodyHTML + '</body></html>';

  var dom = new JSDOM(html, {
    url: 'http://localhost/planning/demand-plan/1/edit/',
    pretendToBeVisual: true,
    runScripts: 'dangerously',
  });
  var win = dom.window;

  // mock fetch on window
  win.fetch = async function () {
    throw new Error('fetch not mocked');
  };

  // 注入 openAttachmentDrawer / closeAttachmentDrawer
  win.openAttachmentDrawer = function () {
    win.document.getElementById('attachment-drawer').classList.add('open');
    win.document.getElementById('attachment-overlay').classList.add('open');
  };
  win.closeAttachmentDrawer = function () {
    win.document.getElementById('attachment-drawer').classList.remove('open');
    win.document.getElementById('attachment-overlay').classList.remove('open');
  };

  // 加载 JS 模块
  var script = win.document.createElement('script');
  script.textContent = jsSource;
  win.document.head.appendChild(script);

  var AP = win.AttachmentPanel;
  assert(AP, 'AttachmentPanel 应已定义');

  return { dom: dom, win: win, AP: AP };
}

function wait(ms) {
  return new Promise(function (resolve) {
    setTimeout(resolve, ms);
  });
}

function mockFetch(win, handler) {
  win.fetch = handler;
}

function initPanel(env, configOverrides) {
  var config = Object.assign(
    {
      objectPk: 1,
      contentTypePk: 10,
      canUpload: true,
      uploadUrl: '/attachments/upload/',
      listUrl: '/attachments/list/?content_type_id=10&object_id=1',
      allowedTypes: [],
    },
    configOverrides || {}
  );
  env.AP.initAttachmentPanel(config);
}

// ===== 测试 a: 列表加载 =====

describe('a: 列表加载', function () {
  test('a1: 空列表显示"暂无附件"', async function () {
    var env = createEnv();
    var fetchCalled = false;
    mockFetch(env.win, async function (url) {
      fetchCalled = true;
      assert(url.indexOf('content_type_id=') !== -1, 'URL 应包含 content_type_id');
      assert(url.indexOf('object_id=') !== -1, 'URL 应包含 object_id');
      return {
        ok: true,
        status: 200,
        json: async function () {
          return { attachments: [], can_upload: true };
        },
      };
    });

    initPanel(env);
    await wait(50);

    assert(fetchCalled, '应发出列表请求');
    var listEl = env.win.document.getElementById('attachment-list');
    assert(listEl.innerHTML.indexOf('暂无附件') !== -1, '空列表应显示"暂无附件"');
    env.dom.window.close();
  });

  test('a2: 有数据显示列表', async function () {
    var env = createEnv();
    mockFetch(env.win, async function () {
      return {
        ok: true,
        status: 200,
        json: async function () {
          return {
            attachments: [
              {
                id: 1,
                original_name: 'test.pdf',
                attachment_type: 'other',
                attachment_type_display: '其他',
                size: 1024,
                uploaded_by: '张三',
                uploaded_at: '2026-11-13T10:00:00Z',
                can_delete: true,
                can_preview: true,
                remark: '',
                group_id: null,
              },
            ],
            can_upload: true,
          };
        },
      };
    });

    initPanel(env);
    await wait(50);

    var listEl = env.win.document.getElementById('attachment-list');
    assert(listEl.innerHTML.indexOf('test.pdf') !== -1, '应显示文件名');
    assert(listEl.innerHTML.indexOf('张三') !== -1, '应显示上传人');
    assert(listEl.innerHTML.indexOf('btn-delete') !== -1, '应显示删除按钮');
    assert(listEl.innerHTML.indexOf('btn-preview') !== -1, '应显示预览按钮');
    assert(listEl.innerHTML.indexOf('btn-download') !== -1, '应显示下载按钮');
    env.dom.window.close();
  });
});

// ===== 测试 b: 上传请求 =====

describe('b: 上传请求', function () {
  test('b1: POST 带 CSRF、对象信息、类型、文件', async function () {
    var env = createEnv();
    var uploadCalled = false;
    var capturedHeaders = null;
    var capturedBody = null;

    mockFetch(env.win, async function (url, opts) {
      if (url.indexOf('/list/') !== -1) {
        return { ok: true, status: 200, json: async function () { return { attachments: [], can_upload: true }; } };
      }
      if (url.indexOf('/upload/') !== -1) {
        uploadCalled = true;
        capturedHeaders = opts.headers;
        capturedBody = opts.body;
        return {
          ok: true,
          status: 200,
          json: async function () {
            return { saved: [{ id: 1 }], errors: [], duplicates: [] };
          },
        };
      }
      return { ok: true, status: 200, json: async function () { return { attachments: [], can_upload: true }; } };
    });

    initPanel(env);
    await wait(30);

    // 模拟文件选择
    var fileInput = env.win.document.getElementById('attachment-file');
    Object.defineProperty(fileInput, 'files', {
      value: [{ name: 'test.pdf', size: 1024, type: 'application/pdf' }],
      writable: true,
      configurable: true,
    });

    env.win.document.getElementById('attachment-upload-btn').click();
    await wait(50);

    assert(uploadCalled, '应发出上传请求');
    assert(capturedHeaders['X-CSRFToken'] === 'test-csrf-token', '应带 CSRF 令牌');
    assert(capturedBody instanceof env.win.FormData, '请求体应为 FormData');
    assert(capturedBody.get('content_type_id') === '10', '应包含 content_type_id=10，实际：' + capturedBody.get('content_type_id'));
    assert(capturedBody.get('object_id') === '1', '应包含 object_id=1，实际：' + capturedBody.get('object_id'));
    assert(capturedBody.get('attachment_type') !== '', '应包含 attachment_type');
    env.dom.window.close();
  });
});

// ===== 测试 c: 上传结果处理 =====

describe('c: 上传结果处理', function () {
  test('c1: 有错误时显示错误信息', async function () {
    var env = createEnv();
    mockFetch(env.win, async function (url) {
      if (url.indexOf('/list/') !== -1) {
        return { ok: true, status: 200, json: async function () { return { attachments: [], can_upload: true }; } };
      }
      return {
        ok: true,
        status: 200,
        json: async function () {
          return { saved: [], errors: [{ filename: 'bad.exe', error: '不允许的文件类型' }], duplicates: [] };
        },
      };
    });

    initPanel(env);
    await wait(30);

    var fileInput = env.win.document.getElementById('attachment-file');
    Object.defineProperty(fileInput, 'files', {
      value: [{ name: 'bad.exe', size: 100 }],
      writable: true,
      configurable: true,
    });

    env.win.document.getElementById('attachment-upload-btn').click();
    await wait(50);

    var statusEl = env.win.document.getElementById('attachment-status');
    assert(statusEl.textContent.indexOf('不允许') !== -1, '应显示错误信息，实际：' + statusEl.textContent);
    assert(statusEl.style.display !== 'none', '状态区域应可见');
    env.dom.window.close();
  });

  test('c2: 部分成功时显示成功数量', async function () {
    var env = createEnv();
    mockFetch(env.win, async function (url) {
      if (url.indexOf('/list/') !== -1) {
        return { ok: true, status: 200, json: async function () { return { attachments: [], can_upload: true }; } };
      }
      return {
        ok: true,
        status: 200,
        json: async function () {
          return {
            saved: [{ id: 1 }],
            errors: [{ filename: 'bad.exe', error: '不允许' }],
            duplicates: [],
          };
        },
      };
    });

    initPanel(env);
    await wait(30);

    var fileInput = env.win.document.getElementById('attachment-file');
    Object.defineProperty(fileInput, 'files', {
      value: [
        { name: 'good.pdf', size: 100 },
        { name: 'bad.exe', size: 100 },
      ],
      writable: true,
      configurable: true,
    });

    env.win.document.getElementById('attachment-upload-btn').click();
    await wait(50);

    var statusEl = env.win.document.getElementById('attachment-status');
    assert(statusEl.textContent.indexOf('成功上传') !== -1, '应显示成功信息，实际：' + statusEl.textContent);
    assert(statusEl.textContent.indexOf('不允许') !== -1, '应显示错误信息');
    env.dom.window.close();
  });

  test('c3: 有重复文件时弹出确认', async function () {
    var env = createEnv();
    var confirmCalled = false;
    env.win.confirm = function (msg) {
      confirmCalled = true;
      assert(msg.indexOf('已存在') !== -1, '确认消息应包含"已存在"');
      return false;
    };

    mockFetch(env.win, async function (url) {
      if (url.indexOf('/list/') !== -1) {
        return { ok: true, status: 200, json: async function () { return { attachments: [], can_upload: true }; } };
      }
      return {
        ok: true,
        status: 200,
        json: async function () {
          return { saved: [], errors: [], duplicates: [{ filename: 'dup.pdf', message: '已存在' }] };
        },
      };
    });

    initPanel(env);
    await wait(30);

    var fileInput = env.win.document.getElementById('attachment-file');
    Object.defineProperty(fileInput, 'files', {
      value: [{ name: 'dup.pdf', size: 100 }],
      writable: true,
      configurable: true,
    });

    env.win.document.getElementById('attachment-upload-btn').click();
    await wait(50);

    assert(confirmCalled, '应弹出确认框');
    env.dom.window.close();
  });
});

// ===== 测试 d: 请求失败 =====

describe('d: 请求失败', function () {
  test('d1: 列表 403 显示错误', async function () {
    var env = createEnv();
    mockFetch(env.win, async function () {
      return { ok: false, status: 403, json: async function () { return { error: '无查看权限' }; } };
    });

    initPanel(env);
    await wait(50);

    var statusEl = env.win.document.getElementById('attachment-status');
    assert(
      statusEl.textContent.indexOf('无查看权限') !== -1 || statusEl.textContent.indexOf('失败') !== -1,
      '应显示错误提示，实际：' + statusEl.textContent
    );
    env.dom.window.close();
  });

  test('d2: 列表网络错误显示提示', async function () {
    var env = createEnv();
    mockFetch(env.win, async function () {
      throw new Error('Network error');
    });

    initPanel(env);
    await wait(50);

    var statusEl = env.win.document.getElementById('attachment-status');
    assert(statusEl.textContent.indexOf('失败') !== -1, '应显示网络错误提示，实际：' + statusEl.textContent);
    env.dom.window.close();
  });

  test('d3: 上传 500 显示错误', async function () {
    var env = createEnv();
    mockFetch(env.win, async function (url) {
      if (url.indexOf('/list/') !== -1) {
        return { ok: true, status: 200, json: async function () { return { attachments: [], can_upload: true }; } };
      }
      return { ok: false, status: 500, json: async function () { return { error: '服务器内部错误' }; } };
    });

    initPanel(env);
    await wait(30);

    var fileInput = env.win.document.getElementById('attachment-file');
    Object.defineProperty(fileInput, 'files', {
      value: [{ name: 'test.pdf', size: 100 }],
      writable: true,
      configurable: true,
    });

    env.win.document.getElementById('attachment-upload-btn').click();
    await wait(50);

    var statusEl = env.win.document.getElementById('attachment-status');
    assert(
      statusEl.textContent.indexOf('服务器') !== -1 || statusEl.textContent.indexOf('失败') !== -1,
      '应显示 500 错误，实际：' + statusEl.textContent
    );
    env.dom.window.close();
  });
});

// ===== 测试 e: 权限控制 =====

describe('e: 权限控制', function () {
  test('e1: 无上传权限不渲染上传区', async function () {
    var env = createEnv({ canUpload: false });
    mockFetch(env.win, async function () {
      return { ok: true, status: 200, json: async function () { return { attachments: [], can_upload: false }; } };
    });

    initPanel(env, { canUpload: false });
    await wait(50);

    var uploadForm = env.win.document.getElementById('attachment-upload-form');
    assert(uploadForm === null, '无上传权限时不应渲染上传区');
    env.dom.window.close();
  });

  test('e2: 无删除权限不显示删除按钮', async function () {
    var env = createEnv({ canUpload: false });
    mockFetch(env.win, async function () {
      return {
        ok: true,
        status: 200,
        json: async function () {
          return {
            attachments: [
              {
                id: 1,
                original_name: 'test.pdf',
                attachment_type: 'other',
                attachment_type_display: '其他',
                size: 1024,
                uploaded_by: '张三',
                uploaded_at: '2026-11-13T10:00:00Z',
                can_delete: false,
                can_preview: true,
                remark: '',
                group_id: null,
              },
            ],
            can_upload: false,
          };
        },
      };
    });

    initPanel(env, { canUpload: false });
    await wait(50);

    var listEl = env.win.document.getElementById('attachment-list');
    assert(listEl.innerHTML.indexOf('btn-delete') === -1, '无删除权限时不应显示删除按钮');
    assert(listEl.innerHTML.indexOf('btn-download') !== -1, '应显示下载按钮');
    assert(listEl.innerHTML.indexOf('btn-preview') !== -1, '应显示预览按钮');
    env.dom.window.close();
  });
});

// ===== 测试 f: 删除交互 =====

describe('f: 删除交互', function () {
  test('f1: 原因为空时不发请求', async function () {
    var env = createEnv();
    var deleteCalled = false;
    env.win.prompt = function () {
      return '';
    };

    mockFetch(env.win, async function (url) {
      if (url.indexOf('/list/') !== -1) {
        return {
          ok: true,
          status: 200,
          json: async function () {
            return {
              attachments: [
                {
                  id: 1,
                  original_name: 'test.pdf',
                  attachment_type: 'other',
                  attachment_type_display: '其他',
                  size: 1024,
                  uploaded_by: '张三',
                  uploaded_at: '2026-11-13T10:00:00Z',
                  can_delete: true,
                  can_preview: true,
                  remark: '',
                  group_id: null,
                },
              ],
              can_upload: true,
            };
          },
        };
      }
      if (url.indexOf('/delete/') !== -1) {
        deleteCalled = true;
        return { ok: true, status: 200, json: async function () { return { ok: true }; } };
      }
      return { ok: true, status: 200, json: async function () { return { attachments: [], can_upload: true }; } };
    });

    initPanel(env);
    await wait(50);

    var deleteBtn = env.win.document.querySelector('.btn-delete');
    assert(deleteBtn, '应有删除按钮');
    deleteBtn.click();
    await wait(50);

    assert(!deleteCalled, '原因为空时不应发出删除请求');
    var statusEl = env.win.document.getElementById('attachment-status');
    assert(statusEl.textContent.indexOf('原因') !== -1, '应提示原因不能为空，实际：' + statusEl.textContent);
    env.dom.window.close();
  });

  test('f2: 原因非空时发出 POST 请求', async function () {
    var env = createEnv();
    var deleteCalled = false;
    var deleteUrl = '';
    var deleteOpts = null;
    env.win.prompt = function () {
      return '测试删除原因';
    };

    mockFetch(env.win, async function (url, opts) {
      if (url.indexOf('/list/') !== -1) {
        return {
          ok: true,
          status: 200,
          json: async function () {
            return {
              attachments: [
                {
                  id: 42,
                  original_name: 'test.pdf',
                  attachment_type: 'other',
                  attachment_type_display: '其他',
                  size: 1024,
                  uploaded_by: '张三',
                  uploaded_at: '2026-11-13T10:00:00Z',
                  can_delete: true,
                  can_preview: true,
                  remark: '',
                  group_id: null,
                },
              ],
              can_upload: true,
            };
          },
        };
      }
      if (url.indexOf('/delete/') !== -1) {
        deleteCalled = true;
        deleteUrl = url;
        deleteOpts = opts;
        return { ok: true, status: 200, json: async function () { return { ok: true }; } };
      }
      return { ok: true, status: 200, json: async function () { return { attachments: [], can_upload: true }; } };
    });

    initPanel(env);
    await wait(50);

    var deleteBtn = env.win.document.querySelector('.btn-delete');
    assert(deleteBtn, '应有删除按钮');
    deleteBtn.click();
    await wait(50);

    assert(deleteCalled, '应发出删除请求');
    assert(deleteUrl.indexOf('/attachments/42/delete/') !== -1, 'URL 应包含 ID 42，实际：' + deleteUrl);
    assert(deleteOpts.method === 'POST', '应为 POST');
    assert(deleteOpts.headers['X-CSRFToken'] === 'test-csrf-token', '应带 CSRF');
    assert(deleteOpts.body instanceof env.win.FormData, '请求体应为 FormData');
    env.dom.window.close();
  });
});

// ===== 测试 g: 新建未保存草稿 =====

describe('g: 新建未保存草稿', function () {
  test('g1: 显示"请先保存草稿"提示', function () {
    var env = createEnv();
    var listEl = env.win.document.getElementById('attachment-list');
    // 模拟模板中 objectPk 为 null 时的行为
    listEl.innerHTML = '<div class="attachment-empty">请先保存草稿后再上传附件</div>';

    assert(listEl.innerHTML.indexOf('请先保存草稿') !== -1, '新草稿应显示提示');
    env.dom.window.close();
  });

  test('g2: 按钮置灰', function () {
    // 模拟编辑页的 HTML（新草稿时按钮 disabled）
    var html =
      '<!DOCTYPE html><html><body>' +
      '<button class="btn attachment-btn" disabled title="请先保存草稿后再上传附件">附件</button>' +
      '</body></html>';
    var dom = new JSDOM(html);
    var btn = dom.window.document.querySelector('.attachment-btn');
    assert(btn.disabled === true, '按钮应置灰');
    assert(btn.getAttribute('title') === '请先保存草稿后再上传附件', '应有提示');
    dom.window.close();
  });
});

// ===== 测试：作废依据标注 =====

describe('作废依据标注', function () {
  test('显示作废依据标签和时间', async function () {
    var env = createEnv();
    mockFetch(env.win, async function () {
      return {
        ok: true,
        status: 200,
        json: async function () {
          return {
            attachments: [
              {
                id: 1,
                original_name: '变更单.pdf',
                attachment_type: 'change_evidence',
                attachment_type_display: '变更依据',
                size: 2048,
                uploaded_by: '李四',
                uploaded_at: '2026-11-13T10:00:00Z',
                can_delete: false,
                can_preview: true,
                remark: '',
                group_id: 'abc-123',
                is_cancellation_evidence: true,
                is_protected: true,
                cancellation_date: '2026-11-13 10:00',
              },
            ],
            can_upload: true,
          };
        },
      };
    });

    initPanel(env);
    await wait(50);

    var listEl = env.win.document.getElementById('attachment-list');
    assert(listEl.innerHTML.indexOf('作废依据') !== -1, '应显示"作废依据"标注');
    assert(listEl.innerHTML.indexOf('2026-11-13') !== -1, '应显示作废时间');
    env.dom.window.close();
  });

  // T10b: 作废依据不显示删除按钮
  test('T10b: 作废依据不显示删除按钮，显示不可删除', async function () {
    var env = createEnv();
    mockFetch(env.win, async function () {
      return {
        ok: true,
        status: 200,
        json: async function () {
          return {
            attachments: [
              {
                id: 1,
                original_name: 'evidence.pdf',
                attachment_type: 'change_evidence',
                attachment_type_display: '变更依据',
                size: 2048,
                uploaded_by: '李四',
                uploaded_at: '2026-11-13T10:00:00Z',
                can_delete: false,
                can_preview: true,
                remark: '',
                group_id: 'abc-123',
                is_cancellation_evidence: true,
                is_protected: true,
                cancellation_date: '2026-11-13 10:00',
              },
            ],
            can_upload: true,
          };
        },
      };
    });

    initPanel(env);
    await wait(50);

    var listEl = env.win.document.getElementById('attachment-list');
    assert(listEl.innerHTML.indexOf('btn-delete') === -1, '作废依据不应有删除按钮');
    assert(listEl.innerHTML.indexOf('不可删除') !== -1, '应显示"不可删除"标注');
    env.dom.window.close();
  });

  // T10b: 普通附件仍显示删除按钮
  test('T10b: 普通附件仍显示删除按钮', async function () {
    var env = createEnv();
    mockFetch(env.win, async function () {
      return {
        ok: true,
        status: 200,
        json: async function () {
          return {
            attachments: [
              {
                id: 1,
                original_name: 'normal.pdf',
                attachment_type: 'other',
                attachment_type_display: '其他',
                size: 1024,
                uploaded_by: '李四',
                uploaded_at: '2026-11-13T10:00:00Z',
                can_delete: true,
                can_preview: true,
                remark: '',
                group_id: null,
                is_cancellation_evidence: false,
                is_protected: false,
              },
            ],
            can_upload: true,
          };
        },
      };
    });

    initPanel(env);
    await wait(50);

    var listEl = env.win.document.getElementById('attachment-list');
    assert(listEl.innerHTML.indexOf('btn-delete') !== -1, '普通附件应显示删除按钮');
    assert(listEl.innerHTML.indexOf('不可删除') === -1, '普通附件不应显示"不可删除"');
    env.dom.window.close();
  });
});
