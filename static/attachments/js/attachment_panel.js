/**
 * T10: 附件面板 JS 模块
 * 提供纯函数和浏览器交互函数
 */

// ===== 纯函数（可单元测试）=====

/**
 * 格式化文件大小
 * @param {number} bytes - 字节数
 * @returns {string} 格式化后的文件大小（如 "1.5 MB"）
 */
function formatFileSize(bytes) {
  if (bytes === 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(1024));
  const size = bytes / Math.pow(1024, i);
  return i === 0 ? `${size} ${units[i]}` : `${size.toFixed(1)} ${units[i]}`;
}

/**
 * HTML 转义（防止 XSS）
 * @param {string} text - 原始文本
 * @returns {string} 转义后的 HTML 安全文本
 */
function escapeHtml(text) {
  const map = {
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#039;',
  };
  return String(text).replace(/[&<>"']/g, (m) => map[m]);
}

/**
 * 渲染附件列表
 * @param {Array} attachments - 附件数组
 * @returns {string} HTML 字符串
 */
function renderAttachmentList(attachments) {
  if (!attachments || attachments.length === 0) {
    return '<div class="attachment-empty">暂无附件</div>';
  }

  const rows = attachments.map((att) => {
    const size = formatFileSize(att.size);
    const date = new Date(att.uploaded_at).toLocaleString('zh-CN');
    const name = escapeHtml(att.original_name);
    const uploader = escapeHtml(att.uploaded_by);

    let actions = '';
    if (att.can_preview) {
      actions += `<button class="btn-preview" data-id="${att.id}">预览</button>`;
    }
    actions += `<button class="btn-download" data-id="${att.id}">下载</button>`;
    if (att.can_delete) {
      actions += `<button class="btn-delete" data-id="${att.id}">删除</button>`;
    }

    return `
      <tr>
        <td>${name}</td>
        <td>${size}</td>
        <td>${uploader}</td>
        <td>${date}</td>
        <td>${actions}</td>
      </tr>
    `;
  });

  return `
    <table class="attachment-table">
      <thead>
        <tr>
          <th>文件名</th>
          <th>大小</th>
          <th>上传人</th>
          <th>上传时间</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        ${rows.join('')}
      </tbody>
    </table>
  `;
}

/**
 * 处理上传结果
 * @param {Object} result - 上传响应 { saved: [], errors: [], duplicates: [] }
 * @returns {Object} { successCount, errorMessages, duplicateFilenames }
 */
function processUploadResult(result) {
  const successCount = result.saved ? result.saved.length : 0;
  const errorMessages = (result.errors || []).map(
    (e) => `${e.filename}: ${e.error}`
  );
  const duplicateFilenames = result.duplicates || [];
  return { successCount, errorMessages, duplicateFilenames };
}

/**
 * 构建重复文件提示消息
 * @param {Array} duplicates - 重复文件名数组
 * @returns {string} 提示消息
 */
function buildDuplicateMessage(duplicates) {
  if (!duplicates || duplicates.length === 0) return '';
  const list = duplicates.map((name) => `• ${escapeHtml(name)}`).join('\n');
  return `以下文件已存在：\n${list}\n\n是否仍然保存？`;
}

/**
 * 计算确认后要重新提交的文件
 * @param {Array} allFiles - 所有文件对象
 * @param {Array} duplicateNames - 所有重复文件名
 * @param {Array} confirmedNames - 确认要重新提交的重复文件名
 * @returns {Array} 要重新提交的文件（非重复文件 + 已确认的重复文件）
 */
function filesToResubmit(allFiles, duplicateNames, confirmedNames) {
  const duplicateSet = new Set(duplicateNames);
  const confirmedSet = new Set(confirmedNames);
  return allFiles.filter((f) => {
    if (!duplicateSet.has(f.name)) return true;
    return confirmedSet.has(f.name);
  });
}

/**
 * 作废页面文件预检（仅作前端提示，服务端仍是最终校验）
 * @param {Array} files - 文件对象数组 [{ name, size }]
 * @param {Array} allowedExtensions - 允许的扩展名（小写）
 * @param {number} maxSize - 最大文件大小（字节）
 * @returns {Object} { valid: [], invalid: [{ name, reason }], allValid: bool }
 */
function validateCancelFiles(files, allowedExtensions, maxSize) {
  const valid = [];
  const invalid = [];

  files.forEach((file) => {
    const ext = file.name.split('.').pop().toLowerCase();
    if (!allowedExtensions.includes(ext)) {
      invalid.push({ name: file.name, reason: `不允许的文件类型：.${ext}` });
    } else if (file.size > maxSize) {
      invalid.push({
        name: file.name,
        reason: `文件大小超过限制（最大 ${formatFileSize(maxSize)}）`,
      });
    } else {
      valid.push(file);
    }
  });

  return { valid, invalid, allValid: invalid.length === 0 };
}

// ===== 浏览器交互函数（不可单元测试）=====

/**
 * 初始化附件面板
 */
function initAttachmentPanel(config) {
  const {
    objectPk,
    canUpload,
    uploadUrl,
    listUrl,
    deleteUrl,
    allowedTypes,
  } = config;

  const panel = document.getElementById('attachment-panel');
  if (!panel) return;

  // 加载附件列表
  loadAttachments();

  // 上传按钮
  const uploadBtn = document.getElementById('attachment-upload-btn');
  if (uploadBtn && canUpload) {
    uploadBtn.addEventListener('click', handleUpload);
  }

  // 删除按钮（事件委托）
  panel.addEventListener('click', (e) => {
    if (e.target.classList.contains('btn-delete')) {
      const id = e.target.dataset.id;
      handleDelete(id);
    }
    if (e.target.classList.contains('btn-download')) {
      const id = e.target.dataset.id;
      window.open(`/attachments/${id}/download/`, '_blank');
    }
    if (e.target.classList.contains('btn-preview')) {
      const id = e.target.dataset.id;
      window.open(`/attachments/${id}/preview/`, '_blank');
    }
  });

  async function loadAttachments() {
    try {
      const resp = await fetch(listUrl);
      const data = await resp.json();
      const html = renderAttachmentList(data.attachments);
      panel.querySelector('.attachment-list').innerHTML = html;
      updateBadge(data.attachments.length);
    } catch (err) {
      console.error('加载附件列表失败', err);
    }
  }

  async function handleUpload() {
    const typeSelect = document.getElementById('attachment-type');
    const fileInput = document.getElementById('attachment-file');
    const remarkInput = document.getElementById('attachment-remark');

    if (!fileInput.files.length) {
      alert('请选择文件');
      return;
    }

    const formData = new FormData();
    formData.append('file', fileInput.files[0]);
    formData.append('attachment_type', typeSelect.value);
    formData.append('remark', remarkInput.value);

    try {
      const resp = await fetch(uploadUrl, {
        method: 'POST',
        body: formData,
        headers: {
          'X-CSRFToken': getCsrfToken(),
        },
      });
      const data = await resp.json();
      const result = processUploadResult(data);

      if (result.errorMessages.length > 0) {
        alert('上传失败：\n' + result.errorMessages.join('\n'));
        return;
      }

      if (result.duplicateFilenames.length > 0) {
        const msg = buildDuplicateMessage(result.duplicateFilenames);
        if (confirm(msg)) {
          // 重新提交并确认
          formData.append('confirm_duplicate', 'true');
          await fetch(uploadUrl, {
            method: 'POST',
            body: formData,
            headers: { 'X-CSRFToken': getCsrfToken() },
          });
        }
      }

      if (result.successCount > 0) {
        fileInput.value = '';
        remarkInput.value = '';
        loadAttachments();
      }
    } catch (err) {
      console.error('上传失败', err);
      alert('上传失败，请重试');
    }
  }

  async function handleDelete(id) {
    const reason = prompt('请输入删除原因：');
    if (!reason) return;

    try {
      const resp = await fetch(deleteUrl.replace('0', id), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCsrfToken(),
        },
        body: JSON.stringify({ reason }),
      });
      const data = await resp.json();
      if (data.error) {
        alert(data.error);
        return;
      }
      loadAttachments();
    } catch (err) {
      console.error('删除失败', err);
      alert('删除失败，请重试');
    }
  }

  function updateBadge(count) {
    const badge = document.getElementById('attachment-badge');
    if (badge) {
      badge.textContent = count > 0 ? `附件(${count})` : '附件';
    }
  }
}

/**
 * 获取 CSRF token
 */
function getCsrfToken() {
  const cookie = document.cookie.match(/csrftoken=([^;]+)/);
  return cookie ? cookie[1] : '';
}

// ===== 模块导出 =====

// Node.js 环境
if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    formatFileSize,
    renderAttachmentList,
    processUploadResult,
    buildDuplicateMessage,
    filesToResubmit,
    validateCancelFiles,
    initAttachmentPanel,
    escapeHtml,
  };
}

// 浏览器环境
if (typeof window !== 'undefined') {
  window.AttachmentPanel = {
    formatFileSize,
    renderAttachmentList,
    processUploadResult,
    buildDuplicateMessage,
    filesToResubmit,
    validateCancelFiles,
    initAttachmentPanel,
    escapeHtml,
  };
}
