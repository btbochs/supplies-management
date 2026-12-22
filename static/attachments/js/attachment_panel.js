/**
 * T10: 附件面板 JS 模块
 * 提供纯函数和浏览器交互函数
 */

// ===== 纯函数（可单元测试）=====

function formatFileSize(bytes) {
  if (bytes === 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(1024));
  const size = bytes / Math.pow(1024, i);
  return i === 0 ? `${size} ${units[i]}` : `${size.toFixed(1)} ${units[i]}`;
}

function escapeHtml(text) {
  var map = {
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#039;',
  };
  return String(text).replace(/[&<>"']/g, function (m) {
    return map[m];
  });
}

/**
 * 渲染附件列表（卡片式布局，适配 480px 抽屉）
 * @param {Array} attachments - 附件数组
 * @returns {string} HTML 字符串
 */
function renderAttachmentList(attachments) {
  if (!attachments || attachments.length === 0) {
    return '<div class="attachment-empty">暂无附件</div>';
  }

  return attachments
    .map(function (att) {
      var name = escapeHtml(att.original_name);
      var size = att.size_display || formatFileSize(att.size);
      var uploader = escapeHtml(att.uploaded_by);
      var dateStr = '';
      try {
        dateStr = new Date(att.uploaded_at).toLocaleString('zh-CN');
      } catch (e) {
        dateStr = escapeHtml(att.uploaded_at || '');
      }
      var typeLabel = escapeHtml(att.attachment_type_display || att.attachment_type);

      var badge = '';
      if (att.is_cancellation_evidence) {
        var cancelDate = att.cancellation_date ? ' (' + escapeHtml(att.cancellation_date) + ')' : '';
        badge = '<span class="att-badge">作废依据' + cancelDate + '</span>';
      } else if (att.is_import_source) {
        badge = '<span class="att-badge">导入原始文件</span>';
      }

      var actions = '';
      if (att.can_preview) {
        actions +=
          '<button class="btn-sm btn-preview" data-id="' +
          att.id +
          '" title="预览">预览</button>';
      }
      actions +=
        '<button class="btn-sm btn-download" data-id="' +
        att.id +
        '" title="下载">下载</button>';
      if (att.is_protected) {
        actions += '<span class="att-no-delete">不可删除</span>';
      } else if (att.can_delete) {
        actions +=
          '<button class="btn-sm btn-delete" data-id="' +
          att.id +
          '" title="删除">删除</button>';
      }

      var remark = att.remark ? '<div class="att-item-remark">' + escapeHtml(att.remark) + '</div>' : '';

      return (
        '<div class="att-item">' +
        '<div class="att-item-header">' +
        '<span class="att-type">' +
        typeLabel +
        '</span>' +
        badge +
        '<span class="att-size">' +
        size +
        '</span>' +
        '</div>' +
        '<div class="att-item-name" title="' +
        name +
        '">' +
        name +
        '</div>' +
        '<div class="att-item-meta">' +
        uploader +
        ' · ' +
        dateStr +
        '</div>' +
        remark +
        '<div class="att-item-actions">' +
        actions +
        '</div>' +
        '</div>'
      );
    })
    .join('');
}

function processUploadResult(result) {
  var successCount = result.saved ? result.saved.length : 0;
  var errorMessages = (result.errors || []).map(function (e) {
    return e.filename + ': ' + e.error;
  });
  var duplicateFilenames = (result.duplicates || []).map(function (d) {
    return typeof d === 'string' ? d : d.filename;
  });
  return { successCount: successCount, errorMessages: errorMessages, duplicateFilenames: duplicateFilenames };
}

function buildDuplicateMessage(duplicates) {
  if (!duplicates || duplicates.length === 0) return '';
  var list = duplicates
    .map(function (name) {
      return '• ' + escapeHtml(name);
    })
    .join('\n');
  return '以下文件已存在：\n' + list + '\n\n是否仍然保存？';
}

function filesToResubmit(allFiles, duplicateNames, confirmedNames) {
  var duplicateSet = new Set(duplicateNames);
  var confirmedSet = new Set(confirmedNames);
  return allFiles.filter(function (f) {
    if (!duplicateSet.has(f.name)) return true;
    return confirmedSet.has(f.name);
  });
}

/**
 * 作废页面文件预检（仅作前端提示，服务端仍是最终校验）
 */
function validateCancelFiles(files, allowedExtensions, maxSize) {
  var valid = [];
  var invalid = [];

  files.forEach(function (file) {
    var ext = file.name.split('.').pop().toLowerCase();
    if (!allowedExtensions.includes(ext)) {
      invalid.push({ name: file.name, reason: '不允许的文件类型：.' + ext });
    } else if (file.size > maxSize) {
      invalid.push({
        name: file.name,
        reason: '文件大小超过限制（最大 ' + formatFileSize(maxSize) + '）',
      });
    } else {
      valid.push(file);
    }
  });

  return { valid: valid, invalid: invalid, allValid: invalid.length === 0 };
}

// ===== 浏览器交互函数 =====

function getCsrfToken() {
  var input = document.querySelector('[name=csrfmiddlewaretoken]');
  if (input) return input.value;
  var match = document.cookie.match(/csrftoken=([^;]+)/);
  return match ? match[1] : '';
}

/**
 * 初始化附件面板
 * @param {Object} config
 * @param {number} config.objectPk
 * @param {number} config.contentTypePk
 * @param {boolean} config.canUpload
 * @param {string} config.uploadUrl
 * @param {string} config.listUrl
 */
function initAttachmentPanel(config) {
  var drawer = document.getElementById('attachment-drawer');
  if (!drawer) return;

  var listEl = document.getElementById('attachment-list');
  var statusEl = document.getElementById('attachment-status');
  var uploadBtn = document.getElementById('attachment-upload-btn');
  var fileInput = document.getElementById('attachment-file');
  var typeSelect = document.getElementById('attachment-type');
  var remarkInput = document.getElementById('attachment-remark');

  if (uploadBtn && config.canUpload) {
    uploadBtn.addEventListener('click', handleUpload);
  }

  if (listEl) {
    listEl.addEventListener('click', handleListClick);
  }

  loadList();

  function showStatus(msg, isError) {
    if (!statusEl) return;
    statusEl.textContent = msg;
    statusEl.className = 'attachment-status ' + (isError ? 'attachment-status-error' : 'attachment-status-info');
    statusEl.style.display = msg ? 'block' : 'none';
  }

  function clearStatus() {
    if (!statusEl) return;
    statusEl.textContent = '';
    statusEl.style.display = 'none';
  }

  function updateBadge(count) {
    var badges = document.querySelectorAll('.attachment-badge:not(.proc-attachment-badge)');
    badges.forEach(function (badge) {
      badge.textContent = count;
      badge.style.display = count > 0 ? 'inline' : 'none';
    });
    var noAttBtn = document.querySelectorAll('.attachment-btn');
    noAttBtn.forEach(function (btn) {
      if (count === 0) {
        var existing = btn.querySelector('.attachment-badge');
        if (!existing) {
          var span = document.createElement('span');
          span.className = 'attachment-badge';
          span.textContent = '0';
          span.style.display = 'none';
          btn.appendChild(span);
        }
      }
    });
  }

  async function loadList(silent) {
    if (!listEl) return;
    if (!silent) showStatus('正在加载…', false);
    try {
      var resp = await fetch(config.listUrl, { credentials: 'same-origin' });
      if (!resp.ok) {
        var errData;
        try {
          errData = await resp.json();
        } catch (e) {
          errData = { error: '请求失败 (' + resp.status + ')' };
        }
        if (!silent) showStatus('加载附件失败：' + (errData.error || '请刷新重试'), true);
        listEl.innerHTML = '';
        return;
      }
      var data = await resp.json();
      var html = renderAttachmentList(data.attachments);
      listEl.innerHTML = html;
      updateBadge(data.attachments.length);
      if (!silent) clearStatus();
    } catch (err) {
      if (!silent) showStatus('加载附件失败，请刷新重试', true);
      listEl.innerHTML = '';
    }
  }

  async function handleUpload() {
    if (!fileInput || !fileInput.files || !fileInput.files.length) {
      showStatus('请选择至少一个文件', true);
      return;
    }

    var files = fileInput.files;
    var formData = new FormData();
    for (var i = 0; i < files.length; i++) {
      formData.append('files', files[i]);
    }
    formData.append('content_type_id', String(config.contentTypePk));
    formData.append('object_id', String(config.objectPk));
    formData.append('attachment_type', typeSelect ? typeSelect.value : '');
    formData.append('remark', remarkInput ? remarkInput.value : '');

    showStatus('正在上传…', false);

    try {
      var resp = await fetch(config.uploadUrl, {
        method: 'POST',
        body: formData,
        headers: { 'X-CSRFToken': getCsrfToken() },
        credentials: 'same-origin',
      });

      if (!resp.ok) {
        var errData;
        try {
          errData = await resp.json();
        } catch (e) {
          errData = { error: '上传失败 (' + resp.status + ')' };
        }
        showStatus(errData.error || '上传失败，请重试', true);
        return;
      }

      var data = await resp.json();
      var result = processUploadResult(data);

      if (result.duplicateFilenames.length > 0 && result.successCount === 0 && result.errorMessages.length === 0) {
        var msg = buildDuplicateMessage(result.duplicateFilenames);
        if (confirm(msg)) {
          var dupFormData = new FormData();
          for (var j = 0; j < files.length; j++) {
            if (result.duplicateFilenames.indexOf(files[j].name) !== -1) {
              dupFormData.append('files', files[j]);
            }
          }
          dupFormData.append('content_type_id', String(config.contentTypePk));
          dupFormData.append('object_id', String(config.objectPk));
          dupFormData.append('attachment_type', typeSelect ? typeSelect.value : '');
          dupFormData.append('remark', remarkInput ? remarkInput.value : '');
          dupFormData.append('confirm_duplicate', '1');

          var resp2 = await fetch(config.uploadUrl, {
            method: 'POST',
            body: dupFormData,
            headers: { 'X-CSRFToken': getCsrfToken() },
            credentials: 'same-origin',
          });
          if (resp2.ok) {
            var data2 = await resp2.json();
            var result2 = processUploadResult(data2);
            fileInput.value = '';
            if (remarkInput) remarkInput.value = '';
            await loadList(true);
            showResultMessages(result2);
          } else {
            showStatus('确认上传失败，请重试', true);
          }
        } else {
          showStatus('已取消上传重复文件', false);
        }
      } else {
        if (result.successCount > 0) {
          fileInput.value = '';
          if (remarkInput) remarkInput.value = '';
        }
        await loadList(true);
        showResultMessages(result);
      }
    } catch (err) {
      showStatus('上传失败，请刷新重试', true);
    }
  }

  function showResultMessages(result) {
    var msgs = [];
    if (result.successCount > 0) msgs.push('成功上传 ' + result.successCount + ' 个文件');
    if (result.errorMessages.length > 0) msgs.push(result.errorMessages.join('；'));
    if (msgs.length === 0) return;
    showStatus(msgs.join('。'), result.errorMessages.length > 0);
  }

  function handleListClick(e) {
    var btn = e.target.closest ? e.target.closest('button') : null;
    if (!btn) {
      if (e.target.tagName === 'BUTTON') btn = e.target;
    }
    if (!btn) return;
    var id = btn.getAttribute('data-id');
    if (!id) return;

    if (btn.classList.contains('btn-delete')) {
      handleDelete(id);
    } else if (btn.classList.contains('btn-download')) {
      window.open('/attachments/' + id + '/download/', '_blank');
    } else if (btn.classList.contains('btn-preview')) {
      window.open('/attachments/' + id + '/preview/', '_blank');
    }
  }

  async function handleDelete(id) {
    var reason = prompt('请输入删除原因：');
    if (!reason || !reason.trim()) {
      showStatus('删除原因不能为空', true);
      return;
    }

    var formData = new FormData();
    formData.append('reason', reason.trim());

    try {
      var resp = await fetch('/attachments/' + id + '/delete/', {
        method: 'POST',
        body: formData,
        headers: { 'X-CSRFToken': getCsrfToken() },
        credentials: 'same-origin',
      });
      var data = await resp.json();
      if (data.error) {
        showStatus(data.error, true);
        return;
      }
      showStatus('删除成功', false);
      await loadList(true);
    } catch (err) {
      showStatus('删除失败，请刷新重试', true);
    }
  }
}

// ===== 模块导出 =====

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    formatFileSize: formatFileSize,
    renderAttachmentList: renderAttachmentList,
    processUploadResult: processUploadResult,
    buildDuplicateMessage: buildDuplicateMessage,
    filesToResubmit: filesToResubmit,
    validateCancelFiles: validateCancelFiles,
    initAttachmentPanel: initAttachmentPanel,
    escapeHtml: escapeHtml,
  };
}

if (typeof window !== 'undefined') {
  window.AttachmentPanel = {
    formatFileSize: formatFileSize,
    renderAttachmentList: renderAttachmentList,
    processUploadResult: processUploadResult,
    buildDuplicateMessage: buildDuplicateMessage,
    filesToResubmit: filesToResubmit,
    validateCancelFiles: validateCancelFiles,
    initAttachmentPanel: initAttachmentPanel,
    escapeHtml: escapeHtml,
  };
}
