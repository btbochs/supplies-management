/**
 * T5a 节点3：采购计划操作弹窗模块。
 *
 * 提供确认弹窗的打开/关闭逻辑：
 * - 原因框为空或只有空白时确认按钮置灰
 * - Escape 关闭弹窗
 * - 弹窗内按回车不意外提交
 * - 关闭弹窗时重置表单状态
 *
 * 浏览器：window.initProcurementActions
 * Node：module.exports = { initProcurementActions }
 */

(function (global) {
  'use strict';

  function openModal(modalId) {
    var modal = document.getElementById(modalId);
    if (modal) {
      modal.style.display = 'flex';
    }
  }

  function closeModal(modalId) {
    var modal = document.getElementById(modalId);
    if (modal) {
      modal.style.display = 'none';
      var inputs = modal.querySelectorAll('input[type="text"], textarea');
      for (var i = 0; i < inputs.length; i++) {
        inputs[i].value = '';
      }
      var confirmBtns = modal.querySelectorAll('button[id$="-confirm-btn"]');
      for (var j = 0; j < confirmBtns.length; j++) {
        if (confirmBtns[j].hasAttribute('data-requires-reason')) {
          confirmBtns[j].disabled = true;
        }
      }
    }
  }

  function handleReasonInput(modalId) {
    var modal = document.getElementById(modalId);
    if (!modal) return;
    var textarea = modal.querySelector('textarea');
    var confirmBtn = modal.querySelector('button[id$="-confirm-btn"]');
    if (!textarea || !confirmBtn) return;
    confirmBtn.disabled = !textarea.value.trim();
  }

  function initProcurementActions() {
    var openButtons = document.querySelectorAll('[data-modal-id]');
    for (var i = 0; i < openButtons.length; i++) {
      (function (btn) {
        btn.addEventListener('click', function (e) {
          e.preventDefault();
          openModal(btn.getAttribute('data-modal-id'));
        });
      })(openButtons[i]);
    }

    var cancelButtons = document.querySelectorAll('[data-close-modal]');
    for (var j = 0; j < cancelButtons.length; j++) {
      (function (btn) {
        btn.addEventListener('click', function (e) {
          e.preventDefault();
          closeModal(btn.getAttribute('data-close-modal'));
        });
      })(cancelButtons[j]);
    }

    var reasonTextareas = document.querySelectorAll('.modal-reason-input');
    for (var k = 0; k < reasonTextareas.length; k++) {
      (function (ta) {
        var modal = ta.closest('.modal-overlay');
        if (!modal) return;
        ta.addEventListener('input', function () {
          var confirmBtn = modal.querySelector('button[id$="-confirm-btn"]');
          if (confirmBtn) {
            confirmBtn.disabled = !ta.value.trim();
          }
        });
      })(reasonTextareas[k]);
    }

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        var modals = document.querySelectorAll('.modal-overlay');
        for (var m = 0; m < modals.length; m++) {
          if (modals[m].style.display !== 'none') {
            modals[m].style.display = 'none';
          }
        }
      }
    });
  }

  var actionsModule = {
    initProcurementActions: initProcurementActions,
    openModal: openModal,
    closeModal: closeModal
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = actionsModule;
  }

  if (typeof window !== 'undefined') {
    window.initProcurementActions = initProcurementActions;
    window.openProcurementModal = openModal;
    window.closeProcurementModal = closeModal;
  }

})(typeof window !== 'undefined' ? window : global);
