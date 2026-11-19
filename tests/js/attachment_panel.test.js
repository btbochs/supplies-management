// T10: 附件面板 JS 单元测试

const assert = require('assert');
const {
  formatFileSize,
  renderAttachmentList,
  processUploadResult,
  buildDuplicateMessage,
  filesToResubmit,
  validateCancelFiles,
} = require('../../static/attachments/js/attachment_panel.js');

// ===== formatFileSize =====

// 测试 0 字节
{
  const result = formatFileSize(0);
  assert.strictEqual(result, '0 B');
}

// 测试字节
{
  const result = formatFileSize(512);
  assert.strictEqual(result, '512 B');
}

// 测试 1 KB
{
  const result = formatFileSize(1024);
  assert.strictEqual(result, '1.0 KB');
}

// 测试 1.5 KB
{
  const result = formatFileSize(1536);
  assert.strictEqual(result, '1.5 KB');
}

// 测试 1 MB
{
  const result = formatFileSize(1024 * 1024);
  assert.strictEqual(result, '1.0 MB');
}

// 测试 1.4 MB
{
  const result = formatFileSize(1500000);
  assert.strictEqual(result, '1.4 MB');
}

// ===== renderAttachmentList =====

// 测试空列表
{
  const html = renderAttachmentList([]);
  assert.strictEqual(html, '<div class="attachment-empty">暂无附件</div>');
}

// 测试有数据但不可删除
{
  const attachments = [
    {
      id: 1,
      original_name: 'test.pdf',
      size: 1024,
      uploaded_by: '张三',
      uploaded_at: '2026-11-13T10:00:00Z',
      can_delete: false,
      can_preview: true,
    },
  ];
  const html = renderAttachmentList(attachments);
  assert(html.includes('test.pdf'));
  assert(html.includes('1.0 KB'));
  assert(html.includes('张三'));
  assert(html.includes('预览'));
  assert(html.includes('下载'));
  assert(!html.includes('删除')); // 不可删除时不显示删除按钮
}

// 测试可删除
{
  const attachments = [
    {
      id: 1,
      original_name: 'test.pdf',
      size: 1024,
      uploaded_by: '张三',
      uploaded_at: '2026-11-13T10:00:00Z',
      can_delete: true,
      can_preview: true,
    },
  ];
  const html = renderAttachmentList(attachments);
  assert(html.includes('删除'));
}

// T10b: 测试作废依据不显示删除按钮，显示"不可删除"
{
  const attachments = [
    {
      id: 1,
      original_name: 'evidence.pdf',
      size: 1024,
      uploaded_by: '张三',
      uploaded_at: '2026-11-13T10:00:00Z',
      can_delete: false,
      can_preview: true,
      is_cancellation_evidence: true,
      is_protected: true,
      cancellation_date: '2026-11-13 10:00',
      attachment_type: 'change_evidence',
      attachment_type_display: '变更依据',
    },
  ];
  const html = renderAttachmentList(attachments);
  assert(html.includes('作废依据'));
  assert(html.includes('不可删除'));
  assert(!html.includes('btn-delete'));
}

// T10b: 测试普通附件不显示"不可删除"
{
  const attachments = [
    {
      id: 1,
      original_name: 'normal.pdf',
      size: 1024,
      uploaded_by: '张三',
      uploaded_at: '2026-11-13T10:00:00Z',
      can_delete: true,
      can_preview: true,
      is_cancellation_evidence: false,
      is_protected: false,
      attachment_type: 'other',
      attachment_type_display: '其他',
    },
  ];
  const html = renderAttachmentList(attachments);
  assert(!html.includes('不可删除'));
  assert(html.includes('btn-delete'));
}

// 测试 HTML 转义 - script 标签
{
  const attachments = [
    {
      id: 1,
      original_name: '<script>alert(1)</script>',
      size: 1024,
      uploaded_by: '张三',
      uploaded_at: '2026-11-13T10:00:00Z',
      can_delete: false,
      can_preview: false,
    },
  ];
  const html = renderAttachmentList(attachments);
  assert(!html.includes('<script>'));
  assert(html.includes('&lt;script&gt;'));
}

// 测试 HTML 转义 - img onerror
{
  const attachments = [
    {
      id: 1,
      original_name: '"><img src=x onerror=alert(1)>',
      size: 1024,
      uploaded_by: '张三',
      uploaded_at: '2026-11-13T10:00:00Z',
      can_delete: false,
      can_preview: false,
    },
  ];
  const html = renderAttachmentList(attachments);
  // 关键是确保没有实际的 HTML 标签
  assert(!html.match(/<img[^>]*>/));
  assert(!html.match(/<script[^>]*>/));
  // 转义后的字符应该存在
  assert(html.includes('&lt;'));
  assert(html.includes('&gt;'));
}

// ===== processUploadResult =====

// 测试全部成功
{
  const result = processUploadResult({
    saved: [{ id: 1 }, { id: 2 }],
    errors: [],
    duplicates: [],
  });
  assert.strictEqual(result.successCount, 2);
  assert.strictEqual(result.errorMessages.length, 0);
  assert.strictEqual(result.duplicateFilenames.length, 0);
}

// 测试有错误
{
  const result = processUploadResult({
    saved: [{ id: 1 }],
    errors: [
      { filename: 'bad.exe', error: '不允许的文件类型' },
      { filename: 'big.pdf', error: '文件大小超过限制' },
    ],
    duplicates: [],
  });
  assert.strictEqual(result.successCount, 1);
  assert.strictEqual(result.errorMessages.length, 2);
  assert(result.errorMessages[0].includes('bad.exe'));
  assert(result.errorMessages[0].includes('不允许的文件类型'));
  assert.strictEqual(result.duplicateFilenames.length, 0);
}

// 测试有重复
{
  const result = processUploadResult({
    saved: [],
    errors: [],
    duplicates: ['dup1.pdf', 'dup2.pdf'],
  });
  assert.strictEqual(result.successCount, 0);
  assert.strictEqual(result.errorMessages.length, 0);
  assert.strictEqual(result.duplicateFilenames.length, 2);
  assert(result.duplicateFilenames.includes('dup1.pdf'));
}

// ===== buildDuplicateMessage =====

{
  const msg = buildDuplicateMessage(['dup1.pdf', 'dup2.pdf']);
  assert(msg.includes('以下文件已存在'));
  assert(msg.includes('dup1.pdf'));
  assert(msg.includes('dup2.pdf'));
  assert(msg.includes('是否仍然保存'));
}

// ===== filesToResubmit =====

{
  const allFiles = [
    { name: 'new.pdf' },
    { name: 'dup1.pdf' },
    { name: 'dup2.pdf' },
    { name: 'another.pdf' },
  ];
  const duplicateNames = ['dup1.pdf', 'dup2.pdf'];
  const confirmedNames = ['dup1.pdf'];
  const result = filesToResubmit(allFiles, duplicateNames, confirmedNames);
  assert.strictEqual(result.length, 3);
  assert(result.some((f) => f.name === 'new.pdf'));
  assert(result.some((f) => f.name === 'dup1.pdf'));
  assert(result.some((f) => f.name === 'another.pdf'));
  assert(!result.some((f) => f.name === 'dup2.pdf'));
}

// ===== validateCancelFiles =====
// 注意：此函数仅作前端预检提示，服务端仍是最终校验

const ALLOWED_EXTENSIONS = ['pdf', 'jpg', 'jpeg', 'png', 'gif', 'doc', 'docx', 'xls', 'xlsx'];
const MAX_FILE_SIZE = 20 * 1024 * 1024; // 20MB

// 测试全部合法
{
  const files = [
    { name: 'test.pdf', size: 1024 },
    { name: 'photo.jpg', size: 2048 },
  ];
  const result = validateCancelFiles(files, ALLOWED_EXTENSIONS, MAX_FILE_SIZE);
  assert.strictEqual(result.valid.length, 2);
  assert.strictEqual(result.invalid.length, 0);
  assert.strictEqual(result.allValid, true);
}

// 测试扩展名非法
{
  const files = [
    { name: 'test.pdf', size: 1024 },
    { name: 'virus.exe', size: 2048 },
  ];
  const result = validateCancelFiles(files, ALLOWED_EXTENSIONS, MAX_FILE_SIZE);
  assert.strictEqual(result.valid.length, 1);
  assert.strictEqual(result.invalid.length, 1);
  assert(result.invalid[0].name === 'virus.exe');
  assert(result.invalid[0].reason.includes('文件类型'));
  assert.strictEqual(result.allValid, false);
}

// 测试文件过大
{
  const files = [
    { name: 'big.pdf', size: 30 * 1024 * 1024 },
  ];
  const result = validateCancelFiles(files, ALLOWED_EXTENSIONS, MAX_FILE_SIZE);
  assert.strictEqual(result.valid.length, 0);
  assert.strictEqual(result.invalid.length, 1);
  assert(result.invalid[0].reason.includes('文件大小'));
  assert.strictEqual(result.allValid, false);
}

// 测试混合错误
{
  const files = [
    { name: 'test.pdf', size: 1024 },
    { name: 'virus.exe', size: 2048 },
    { name: 'big.pdf', size: 30 * 1024 * 1024 },
  ];
  const result = validateCancelFiles(files, ALLOWED_EXTENSIONS, MAX_FILE_SIZE);
  assert.strictEqual(result.valid.length, 1);
  assert.strictEqual(result.invalid.length, 2);
  assert.strictEqual(result.allValid, false);
}

console.log('All attachment_panel tests passed!');
