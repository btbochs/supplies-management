/**
 * T5a 节点4：采购计划附件抽屉 JS 模块
 *
 * 处理来源需求计划附件的渲染、分组和计数。
 */

var _sourceCount = 0;
var _procBadgeObserver = null;

function escapeHtmlProc(text) {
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

function renderSourceAttachments(container, groups) {
  if (!container) return;

  if (!groups || groups.length === 0) {
    container.innerHTML = '<div class="attachment-empty">暂无来源附件</div>';
    return;
  }

  var html = '';
  groups.forEach(function (group) {
    html += '<div class="source-group">';
    html += '<div class="source-group-title">' + escapeHtmlProc(group.demand_plan_no) + '</div>';

    if (group.attachments && group.attachments.length > 0) {
      group.attachments.forEach(function (att) {
        var name = escapeHtmlProc(att.original_name);
        var typeLabel = escapeHtmlProc(att.attachment_type_display || '');
        var uploader = escapeHtmlProc(att.uploaded_by || '');
        var dateStr = '';
        try {
          dateStr = new Date(att.uploaded_at).toLocaleString('zh-CN');
        } catch (e) {
          dateStr = escapeHtmlProc(att.uploaded_at || '');
        }

        var badge = '';
        if (att.is_cancellation_evidence) {
          var cancelDate = att.cancellation_date ? ' (' + escapeHtmlProc(att.cancellation_date) + ')' : '';
          badge = '<span class="att-badge">作废依据' + cancelDate + '</span>';
        }

        var remark = '';
        if (att.remark) {
          remark = '<div class="att-item-remark">' + escapeHtmlProc(att.remark) + '</div>';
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

        html +=
          '<div class="att-item">' +
          '<div class="att-item-header">' +
          '<span class="att-type">' + typeLabel + '</span>' +
          badge +
          '</div>' +
          '<div class="att-item-name" title="' + name + '">' + name + '</div>' +
          '<div class="att-item-meta">' + uploader + ' · ' + dateStr + '</div>' +
          remark +
          '<div class="att-item-actions">' + actions + '</div>' +
          '</div>';
      });
    }

    html += '</div>';
  });

  container.innerHTML = html;
}

function updateProcAttachmentCount(ownCount, sourceCount) {
  var total = (ownCount || 0) + (sourceCount || 0);
  var badges = document.querySelectorAll('.proc-attachment-badge');
  badges.forEach(function (badge) {
    badge.textContent = total;
    badge.style.display = total > 0 ? 'inline' : 'none';
  });
}

function refreshOwnCount() {
  var list = document.getElementById('attachment-list');
  if (!list) return;
  var items = list.querySelectorAll('.att-item');
  updateProcAttachmentCount(items.length, _sourceCount);
}

function setupOwnListObserver() {
  var list = document.getElementById('attachment-list');
  if (!list) return;
  if (_procBadgeObserver) _procBadgeObserver.disconnect();
  _procBadgeObserver = new MutationObserver(function () {
    refreshOwnCount();
  });
  _procBadgeObserver.observe(list, { childList: true, subtree: true });
}

function loadSourceAttachments(config) {
  if (!config.sourceListUrl) return;

  var sourceContainer = document.getElementById('source-attachment-list');
  if (!sourceContainer) return;

  fetch(config.sourceListUrl, { credentials: 'same-origin' })
    .then(function (resp) {
      if (!resp.ok) throw new Error('请求失败');
      return resp.json();
    })
    .then(function (data) {
      var groups = data.groups || [];
      renderSourceAttachments(sourceContainer, groups);

      _sourceCount = data.total_count || 0;
      refreshOwnCount();

      setupOwnListObserver();

      if (sourceContainer.parentElement) {
        sourceContainer.parentElement.addEventListener('click', function (e) {
          var btn = e.target.closest ? e.target.closest('button') : null;
          if (!btn && e.target.tagName === 'BUTTON') btn = e.target;
          if (!btn) return;
          var id = btn.getAttribute('data-id');
          if (!id) return;
          if (btn.classList.contains('btn-download')) {
            window.open('/attachments/' + id + '/download/', '_blank');
          } else if (btn.classList.contains('btn-preview')) {
            window.open('/attachments/' + id + '/preview/', '_blank');
          }
        });
      }
    })
    .catch(function () {
      sourceContainer.innerHTML = '<div class="attachment-empty">加载来源附件失败</div>';
    });
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    renderSourceAttachments: renderSourceAttachments,
    updateProcAttachmentCount: updateProcAttachmentCount,
    refreshOwnCount: refreshOwnCount,
    loadSourceAttachments: loadSourceAttachments,
    escapeHtmlProc: escapeHtmlProc,
  };
}

if (typeof window !== 'undefined') {
  window.ProcurementAttachment = {
    renderSourceAttachments: renderSourceAttachments,
    updateProcAttachmentCount: updateProcAttachmentCount,
    refreshOwnCount: refreshOwnCount,
    loadSourceAttachments: loadSourceAttachments,
    escapeHtmlProc: escapeHtmlProc,
  };
}
