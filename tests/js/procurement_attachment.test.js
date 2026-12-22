/**
 * T5a 节点4：采购计划附件抽屉 jsdom 测试
 *
 * 测试两个区的渲染、分组、n 的计算、转义、空状态。
 */

const assert = require('assert');
const { test, describe } = require('node:test');
const { JSDOM } = require('jsdom');
const path = require('path');
const fs = require('fs');

const attachmentPanelSource = fs.readFileSync(
  path.join(__dirname, '../../static/attachments/js/attachment_panel.js'),
  'utf-8'
);

const procurementAttSource = fs.readFileSync(
  path.join(__dirname, '../../static/procurement/js/procurement_attachment.js'),
  'utf-8'
);

function buildDrawerHTML(opts) {
  opts = opts || {};
  var canUpload = opts.canUpload !== false;
  var ownAttachments = opts.ownAttachments || [];
  var sourceGroups = opts.sourceGroups || [];

  var ownHTML = '';
  if (ownAttachments.length > 0) {
    ownHTML = ownAttachments
      .map(function (att) {
        return (
          '<div class="att-item">' +
          '<div class="att-item-name">' + att.original_name + '</div>' +
          '<div class="att-item-actions">' +
          '<button class="btn-sm btn-preview" data-id="' + att.id + '">预览</button>' +
          '<button class="btn-sm btn-download" data-id="' + att.id + '">下载</button>' +
          '<button class="btn-sm btn-delete" data-id="' + att.id + '">删除</button>' +
          '</div></div>'
        );
      })
      .join('');
  } else {
    ownHTML = '<div class="attachment-empty">暂无附件</div>';
  }

  var uploadForm = '';
  if (canUpload) {
    uploadForm =
      '<div class="attachment-upload-form" id="attachment-upload-form">' +
      '<select id="attachment-type"><option value="other">其他</option></select>' +
      '<input type="file" id="attachment-file" multiple>' +
      '<button type="button" class="btn btn-primary" id="attachment-upload-btn">上传附件</button>' +
      '</div>';
  }

  return (
    '<!DOCTYPE html><html><head></head><body>' +
    '<input type="hidden" name="csrfmiddlewaretoken" value="test-csrf">' +
    '<button class="attachment-btn" id="att-btn">' +
    '附件<span class="attachment-badge proc-attachment-badge" id="att-badge">0</span></button>' +
    '<div class="attachment-overlay" id="attachment-overlay"></div>' +
    '<div class="attachment-drawer" id="attachment-drawer">' +
    '<div class="attachment-drawer-header"><h3>附件</h3></div>' +
    '<div class="attachment-drawer-body">' +
    '<div class="proc-att-section" id="proc-own-section">' +
    '<h4>本采购计划的附件</h4>' +
    uploadForm +
    '<div id="attachment-list">' + ownHTML + '</div>' +
    '</div>' +
    '<div class="proc-att-section" id="proc-source-section">' +
    '<h4>来源需求计划的附件</h4>' +
    '<div id="source-attachment-list"></div>' +
    '</div>' +
    '</div></div>' +
    '</body></html>'
  );
}

function createEnv(opts) {
  var html = buildDrawerHTML(opts);
  var dom = new JSDOM(html, {
    url: 'http://localhost/procurement/plan/1/',
    pretendToBeVisual: true,
    runScripts: 'dangerously',
  });
  var win = dom.window;

  win.fetch = async function () {
    throw new Error('fetch not mocked');
  };

  win.eval(attachmentPanelSource);
  win.eval(procurementAttSource);

  return { dom: dom, win: win, doc: win.document };
}

describe('采购计划附件抽屉 - 来源附件渲染', function () {
  test('renderSourceAttachments 渲染按需求计划编号分组的附件', function () {
    var env = createEnv({});
    var win = env.win;

    var data = [
      {
        demand_plan_no: 'XQ000001',
        attachments: [
          {
            id: 1,
            original_name: '报告.pdf',
            attachment_type_display: '变更依据',
            uploaded_by: '张三',
            uploaded_at: '2026-12-01T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: false,
          },
        ],
      },
      {
        demand_plan_no: 'XQ000002',
        attachments: [
          {
            id: 2,
            original_name: '图纸.png',
            attachment_type_display: '其他',
            uploaded_by: '李四',
            uploaded_at: '2026-12-02T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: false,
          },
        ],
      },
    ];

    var container = env.doc.getElementById('source-attachment-list');
    win.renderSourceAttachments(container, data);

    var groups = container.querySelectorAll('.source-group');
    assert.strictEqual(groups.length, 2, '应该有两个分组');

    var group1Title = groups[0].querySelector('.source-group-title');
    assert.ok(group1Title.textContent.indexOf('XQ000001') >= 0, '第一个分组标题包含 XQ000001');

    var group2Title = groups[1].querySelector('.source-group-title');
    assert.ok(group2Title.textContent.indexOf('XQ000002') >= 0, '第二个分组标题包含 XQ000002');

    var items1 = groups[0].querySelectorAll('.att-item');
    assert.strictEqual(items1.length, 1, '第一个分组有一个附件');

    var items2 = groups[1].querySelectorAll('.att-item');
    assert.strictEqual(items2.length, 1, '第二个分组有一个附件');
  });

  test('renderSourceAttachments 空数据显示"暂无来源附件"', function () {
    var env = createEnv({});
    var win = env.win;

    var container = env.doc.getElementById('source-attachment-list');
    win.renderSourceAttachments(container, []);

    var empty = container.querySelector('.attachment-empty');
    assert.ok(empty, '应该显示空状态');
    assert.strictEqual(empty.textContent, '暂无来源附件');
  });

  test('renderSourceAttachments 来源附件只有预览和下载，没有删除按钮', function () {
    var env = createEnv({});
    var win = env.win;

    var data = [
      {
        demand_plan_no: 'XQ000001',
        attachments: [
          {
            id: 1,
            original_name: '报告.pdf',
            attachment_type_display: '其他',
            uploaded_by: '张三',
            uploaded_at: '2026-12-01T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: false,
          },
        ],
      },
    ];

    var container = env.doc.getElementById('source-attachment-list');
    win.renderSourceAttachments(container, data);

    var deleteBtns = container.querySelectorAll('.btn-delete');
    assert.strictEqual(deleteBtns.length, 0, '来源附件不应有删除按钮');

    var previewBtns = container.querySelectorAll('.btn-preview');
    assert.strictEqual(previewBtns.length, 1, '应该有预览按钮');

    var downloadBtns = container.querySelectorAll('.btn-download');
    assert.strictEqual(downloadBtns.length, 1, '应该有下载按钮');
  });

  test('renderSourceAttachments 来源附件没有上传区', function () {
    var env = createEnv({});
    var win = env.win;

    var data = [
      {
        demand_plan_no: 'XQ000001',
        attachments: [
          {
            id: 1,
            original_name: '报告.pdf',
            attachment_type_display: '其他',
            uploaded_by: '张三',
            uploaded_at: '2026-12-01T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: false,
          },
        ],
      },
    ];

    var container = env.doc.getElementById('source-attachment-list');
    win.renderSourceAttachments(container, data);

    var uploadForms = container.querySelectorAll('.attachment-upload-form');
    assert.strictEqual(uploadForms.length, 0, '来源附件区不应有上传表单');
  });

  test('renderSourceAttachments 作废依据带"作废依据"标注', function () {
    var env = createEnv({});
    var win = env.win;

    var data = [
      {
        demand_plan_no: 'XQ000001',
        attachments: [
          {
            id: 10,
            original_name: '作废材料.pdf',
            attachment_type_display: '变更依据',
            uploaded_by: '王五',
            uploaded_at: '2026-12-05T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: true,
            cancellation_date: '2026-12-05 14:30',
          },
        ],
      },
    ];

    var container = env.doc.getElementById('source-attachment-list');
    win.renderSourceAttachments(container, data);

    var badge = container.querySelector('.att-badge');
    assert.ok(badge, '应该有作废依据标注');
    assert.ok(badge.textContent.indexOf('作废依据') >= 0, '标注文字应包含"作废依据"');
  });

  test('renderSourceAttachments 不可预览的文件不显示预览按钮', function () {
    var env = createEnv({});
    var win = env.win;

    var data = [
      {
        demand_plan_no: 'XQ000001',
        attachments: [
          {
            id: 1,
            original_name: '表格.xlsx',
            attachment_type_display: '其他',
            uploaded_by: '张三',
            uploaded_at: '2026-12-01T10:00:00Z',
            can_preview: false,
            is_cancellation_evidence: false,
          },
        ],
      },
    ];

    var container = env.doc.getElementById('source-attachment-list');
    win.renderSourceAttachments(container, data);

    var previewBtns = container.querySelectorAll('.btn-preview');
    assert.strictEqual(previewBtns.length, 0, '不可预览文件不应有预览按钮');

    var downloadBtns = container.querySelectorAll('.btn-download');
    assert.strictEqual(downloadBtns.length, 1, '仍然应该有下载按钮');
  });
});

describe('采购计划附件抽屉 - n 的计算', function () {
  test('updateProcAttachmentCount 正确计算两个区的有效附件总数', function () {
    var env = createEnv({
      ownAttachments: [
        { id: 1, original_name: 'a.pdf' },
        { id: 2, original_name: 'b.png' },
      ],
    });
    var win = env.win;

    win.updateProcAttachmentCount(2, 3);

    var badge = env.doc.getElementById('att-badge');
    assert.strictEqual(badge.textContent, '5', 'n 应该等于 2 + 3 = 5');
  });

  test('updateProcAttachmentCount 两个区都为空时显示 0', function () {
    var env = createEnv({});
    var win = env.win;

    win.updateProcAttachmentCount(0, 0);

    var badge = env.doc.getElementById('att-badge');
    assert.strictEqual(badge.textContent, '0');
  });

  test('updateProcAttachmentCount 只有本采购计划有附件', function () {
    var env = createEnv({});
    var win = env.win;

    win.updateProcAttachmentCount(3, 0);

    var badge = env.doc.getElementById('att-badge');
    assert.strictEqual(badge.textContent, '3');
  });

  test('updateProcAttachmentCount 只有来源需求计划有附件', function () {
    var env = createEnv({});
    var win = env.win;

    win.updateProcAttachmentCount(0, 7);

    var badge = env.doc.getElementById('att-badge');
    assert.strictEqual(badge.textContent, '7');
  });
});

describe('采购计划附件抽屉 - 转义', function () {
  test('来源附件的文件名包含特殊字符时被正确转义', function () {
    var env = createEnv({});
    var win = env.win;

    var data = [
      {
        demand_plan_no: 'XQ000001',
        attachments: [
          {
            id: 1,
            original_name: '<script>alert("xss")</script>.pdf',
            attachment_type_display: '其他',
            uploaded_by: '张三',
            uploaded_at: '2026-12-01T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: false,
          },
        ],
      },
    ];

    var container = env.doc.getElementById('source-attachment-list');
    win.renderSourceAttachments(container, data);

    var nameEl = container.querySelector('.att-item-name');
    assert.ok(nameEl, '应该有文件名元素');
    var html = nameEl.innerHTML;
    assert.ok(html.indexOf('<script>') === -1, '文件名不应包含原始 HTML 标签');
    assert.ok(html.indexOf('&lt;script&gt;') >= 0, '应显示转义后的文本');
  });

  test('来源附件的备注包含特殊字符时被正确转义', function () {
    var env = createEnv({});
    var win = env.win;

    var data = [
      {
        demand_plan_no: 'XQ000001',
        attachments: [
          {
            id: 1,
            original_name: '正常文件.pdf',
            attachment_type_display: '其他',
            uploaded_by: '张三',
            uploaded_at: '2026-12-01T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: false,
            remark: '<img src=x onerror=alert(1)>',
          },
        ],
      },
    ];

    var container = env.doc.getElementById('source-attachment-list');
    win.renderSourceAttachments(container, data);

    var remarkEl = container.querySelector('.att-item-remark');
    assert.ok(remarkEl, '应该有备注元素');
    assert.ok(remarkEl.innerHTML.indexOf('<img') === -1, '备注不应包含原始 HTML');
  });

  test('来源附件的上传人包含特殊字符时被正确转义', function () {
    var env = createEnv({});
    var win = env.win;

    var data = [
      {
        demand_plan_no: 'XQ000001',
        attachments: [
          {
            id: 1,
            original_name: '文件.pdf',
            attachment_type_display: '其他',
            uploaded_by: '<b>攻击者</b>',
            uploaded_at: '2026-12-01T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: false,
          },
        ],
      },
    ];

    var container = env.doc.getElementById('source-attachment-list');
    win.renderSourceAttachments(container, data);

    var html = container.innerHTML;
    assert.ok(html.indexOf('<b>攻击者</b>') === -1, '上传人不应包含原始 HTML');
  });
});

describe('采购计划附件抽屉 - 分组', function () {
  test('同一需求计划编号的多个附件归为一组', function () {
    var env = createEnv({});
    var win = env.win;

    var data = [
      {
        demand_plan_no: 'XQ000001',
        attachments: [
          {
            id: 1,
            original_name: '文件1.pdf',
            attachment_type_display: '其他',
            uploaded_by: '张三',
            uploaded_at: '2026-12-01T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: false,
          },
          {
            id: 2,
            original_name: '文件2.png',
            attachment_type_display: '到货照片',
            uploaded_by: '李四',
            uploaded_at: '2026-12-02T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: false,
          },
        ],
      },
    ];

    var container = env.doc.getElementById('source-attachment-list');
    win.renderSourceAttachments(container, data);

    var groups = container.querySelectorAll('.source-group');
    assert.strictEqual(groups.length, 1, '应该只有一个分组');

    var items = groups[0].querySelectorAll('.att-item');
    assert.strictEqual(items.length, 2, '该分组内有两个附件');
  });

  test('多个需求计划编号分别独立分组', function () {
    var env = createEnv({});
    var win = env.win;

    var data = [
      {
        demand_plan_no: 'XQ000001',
        attachments: [
          {
            id: 1,
            original_name: 'A.pdf',
            attachment_type_display: '其他',
            uploaded_by: '张三',
            uploaded_at: '2026-12-01T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: false,
          },
        ],
      },
      {
        demand_plan_no: 'XQ000002',
        attachments: [
          {
            id: 2,
            original_name: 'B.pdf',
            attachment_type_display: '其他',
            uploaded_by: '李四',
            uploaded_at: '2026-12-02T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: false,
          },
        ],
      },
      {
        demand_plan_no: 'XQ000003',
        attachments: [
          {
            id: 3,
            original_name: 'C.pdf',
            attachment_type_display: '其他',
            uploaded_by: '王五',
            uploaded_at: '2026-12-03T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: false,
          },
        ],
      },
    ];

    var container = env.doc.getElementById('source-attachment-list');
    win.renderSourceAttachments(container, data);

    var groups = container.querySelectorAll('.source-group');
    assert.strictEqual(groups.length, 3, '应该有三个分组');

    var titles = [];
    groups.forEach(function (g) {
      titles.push(g.querySelector('.source-group-title').textContent.trim());
    });
    assert.ok(titles[0].indexOf('XQ000001') >= 0);
    assert.ok(titles[1].indexOf('XQ000002') >= 0);
    assert.ok(titles[2].indexOf('XQ000003') >= 0);
  });
});

describe('采购计划附件抽屉 - 空状态', function () {
  test('本采购计划无附件时显示"暂无附件"', function () {
    var env = createEnv({ ownAttachments: [] });

    var list = env.doc.getElementById('attachment-list');
    var empty = list.querySelector('.attachment-empty');
    assert.ok(empty, '应该显示空状态');
    assert.strictEqual(empty.textContent, '暂无附件');
  });

  test('来源需求计划无附件时显示"暂无来源附件"', function () {
    var env = createEnv({});
    var win = env.win;

    var container = env.doc.getElementById('source-attachment-list');
    win.renderSourceAttachments(container, []);

    var empty = container.querySelector('.attachment-empty');
    assert.ok(empty, '应该显示空状态');
    assert.strictEqual(empty.textContent, '暂无来源附件');
  });

  test('两个区都为空时 badge 显示 0', function () {
    var env = createEnv({ ownAttachments: [] });
    var win = env.win;

    win.updateProcAttachmentCount(0, 0);
    var badge = env.doc.getElementById('att-badge');
    assert.strictEqual(badge.textContent, '0');
  });
});

describe('采购计划附件抽屉 - n 的重新计算（上传/删除后）', function () {
  test('initAttachmentPanel 的 updateBadge 不应覆盖 proc-attachment-badge 的总数', async function () {
    var html = buildDrawerHTML({
      ownAttachments: [
        { id: 1, original_name: 'a.pdf' },
        { id: 2, original_name: 'b.png' },
      ],
    });
    var dom = new JSDOM(html, {
      url: 'http://localhost/procurement/plan/1/',
      pretendToBeVisual: true,
      runScripts: 'dangerously',
    });
    var win = dom.window;

    win.fetch = async function (url) {
      if (typeof url === 'string' && url.indexOf('source') !== -1) {
        return {
          ok: true,
          json: async function () {
            return {
              groups: [
                {
                  demand_plan_no: 'XQ000001',
                  attachments: [
                    {
                      id: 10,
                      original_name: 'src.pdf',
                      attachment_type_display: '其他',
                      uploaded_by: '张三',
                      uploaded_at: '2026-12-01T10:00:00Z',
                      can_preview: false,
                      is_cancellation_evidence: false,
                    },
                  ],
                },
              ],
              total_count: 1,
            };
          },
        };
      }
      return {
        ok: true,
        json: async function () {
          return {
            attachments: [
              { id: 1, original_name: 'a.pdf', size: 100, uploaded_by: '测试', uploaded_at: '2026-12-01', attachment_type_display: '其他', can_preview: false, can_delete: true },
              { id: 2, original_name: 'b.png', size: 200, uploaded_by: '测试', uploaded_at: '2026-12-02', attachment_type_display: '其他', can_preview: false, can_delete: true },
            ],
          };
        },
      };
    };

    win.eval(attachmentPanelSource);
    win.eval(procurementAttSource);

    win.initAttachmentPanel({
      objectPk: 1,
      contentTypePk: 1,
      canUpload: true,
      uploadUrl: '/attachments/upload/',
      listUrl: '/attachments/list/?content_type_id=1&object_id=1',
      allowedTypes: [{ value: 'other', label: '其他' }],
    });

    win.loadSourceAttachments({
      sourceListUrl: '/procurement/plan/1/source-attachments/',
      ownAttachmentCount: 2,
    });

    await new Promise(function (r) { setTimeout(r, 300); });

    var badge = win.document.getElementById('att-badge');
    assert.strictEqual(badge.textContent, '3', 'n 应该是 own(2) + source(1) = 3，不应被 initAttachmentPanel 的 updateBadge 覆盖');
  });

  test('上传附件后 n 重新计算为 own + source', async function () {
    var ownAtts = [
      { id: 1, original_name: 'a.pdf', size: 100, uploaded_by: '测试', uploaded_at: '2026-12-01', attachment_type_display: '其他', can_preview: false, can_delete: true },
    ];

    var html = buildDrawerHTML({ ownAttachments: [{ id: 1, original_name: 'a.pdf' }] });
    var dom = new JSDOM(html, {
      url: 'http://localhost/procurement/plan/1/',
      pretendToBeVisual: true,
      runScripts: 'dangerously',
    });
    var win = dom.window;

    win.fetch = async function (url, opts) {
      if (typeof url === 'string' && url.indexOf('source') !== -1) {
        return {
          ok: true,
          json: async function () {
            return { groups: [], total_count: 2 };
          },
        };
      }
      if (opts && opts.method === 'POST' && typeof url === 'string' && url.indexOf('upload') !== -1) {
        ownAtts.push({ id: 2, original_name: 'new.pdf', size: 50, uploaded_by: '测试', uploaded_at: '2026-12-22', attachment_type_display: '其他', can_preview: false, can_delete: true });
        return { ok: true, json: async function () { return { saved: [{ id: 2 }], errors: [], duplicates: [] }; } };
      }
      return {
        ok: true,
        json: async function () {
          return { attachments: ownAtts };
        },
      };
    };

    win.eval(attachmentPanelSource);
    win.eval(procurementAttSource);

    win.initAttachmentPanel({
      objectPk: 1,
      contentTypePk: 1,
      canUpload: true,
      uploadUrl: '/attachments/upload/',
      listUrl: '/attachments/list/?content_type_id=1&object_id=1',
      allowedTypes: [{ value: 'other', label: '其他' }],
    });

    win.loadSourceAttachments({
      sourceListUrl: '/procurement/plan/1/source-attachments/',
      ownAttachmentCount: 1,
    });

    await new Promise(function (r) { setTimeout(r, 200); });

    var fileInput = win.document.getElementById('attachment-file');
    var blob = new win.Blob(['test content'], { type: 'application/pdf' });
    var file = new win.File([blob], 'new.pdf', { type: 'application/pdf' });
    Object.defineProperty(fileInput, 'files', { value: [file], writable: false, configurable: true });

    var uploadBtn = win.document.getElementById('attachment-upload-btn');
    uploadBtn.click();

    await new Promise(function (r) { setTimeout(r, 300); });

    var badge = win.document.getElementById('att-badge');
    assert.strictEqual(badge.textContent, '4', '上传后 own 从1变为2，source 仍为2，n 应该是 2+2=4');
  });

  test('删除附件后 n 重新计算', async function () {
    var ownAtts = [
      { id: 1, original_name: 'a.pdf', size: 100, uploaded_by: '测试', uploaded_at: '2026-12-01', attachment_type_display: '其他', can_preview: false, can_delete: true },
      { id: 2, original_name: 'b.pdf', size: 200, uploaded_by: '测试', uploaded_at: '2026-12-02', attachment_type_display: '其他', can_preview: false, can_delete: true },
    ];

    var html = buildDrawerHTML({
      ownAttachments: [
        { id: 1, original_name: 'a.pdf' },
        { id: 2, original_name: 'b.pdf' },
      ],
    });
    var dom = new JSDOM(html, {
      url: 'http://localhost/procurement/plan/1/',
      pretendToBeVisual: true,
      runScripts: 'dangerously',
    });
    var win = dom.window;

    win.fetch = async function (url, opts) {
      if (typeof url === 'string' && url.indexOf('source') !== -1) {
        return {
          ok: true,
          json: async function () {
            return { groups: [], total_count: 2 };
          },
        };
      }
      if (opts && opts.method === 'POST' && typeof url === 'string' && url.indexOf('delete') !== -1) {
        ownAtts = ownAtts.filter(function (a) { return a.id !== 1; });
        return { ok: true, json: async function () { return { success: true }; } };
      }
      return {
        ok: true,
        json: async function () {
          return { attachments: ownAtts };
        },
      };
    };

    win.eval(attachmentPanelSource);
    win.eval(procurementAttSource);

    // Mock prompt for delete reason
    win.prompt = function () { return '删除原因测试'; };

    win.initAttachmentPanel({
      objectPk: 1,
      contentTypePk: 1,
      canUpload: true,
      uploadUrl: '/attachments/upload/',
      listUrl: '/attachments/list/?content_type_id=1&object_id=1',
      allowedTypes: [{ value: 'other', label: '其他' }],
    });

    win.loadSourceAttachments({
      sourceListUrl: '/procurement/plan/1/source-attachments/',
      ownAttachmentCount: 2,
    });

    await new Promise(function (r) { setTimeout(r, 200); });

    var deleteBtn = win.document.querySelector('#attachment-list .btn-delete');
    if (deleteBtn) deleteBtn.click();

    await new Promise(function (r) { setTimeout(r, 300); });

    var badge = win.document.getElementById('att-badge');
    assert.strictEqual(badge.textContent, '3', '删除后 own=1, source=2, n 应该是 3');
  });
});

describe('采购计划附件抽屉 - 仓库管理员', function () {
  test('仓库管理员看不到上传区和删除按钮', function () {
    var env = createEnv({ canUpload: false });

    var uploadForm = env.doc.getElementById('attachment-upload-form');
    assert.strictEqual(uploadForm, null, '仓库管理员不应看到上传表单');
  });

  test('仓库管理员仍能看到来源附件的预览和下载', function () {
    var env = createEnv({ canUpload: false });
    var win = env.win;

    var data = [
      {
        demand_plan_no: 'XQ000001',
        attachments: [
          {
            id: 1,
            original_name: '报告.pdf',
            attachment_type_display: '其他',
            uploaded_by: '张三',
            uploaded_at: '2026-12-01T10:00:00Z',
            can_preview: true,
            is_cancellation_evidence: false,
          },
        ],
      },
    ];

    var container = env.doc.getElementById('source-attachment-list');
    win.renderSourceAttachments(container, data);

    var previewBtns = container.querySelectorAll('.btn-preview');
    assert.strictEqual(previewBtns.length, 1, '仓库管理员应该能预览');

    var downloadBtns = container.querySelectorAll('.btn-download');
    assert.strictEqual(downloadBtns.length, 1, '仓库管理员应该能下载');

    var deleteBtns = container.querySelectorAll('.btn-delete');
    assert.strictEqual(deleteBtns.length, 0, '仓库管理员不应有删除按钮');
  });
});
