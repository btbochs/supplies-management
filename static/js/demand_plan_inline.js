/* T3a: 需求计划明细行内交互 */

(function() {
    'use strict';

    // 存储每行的压力管道等级详细信息
    const pressureGradeData = new Map();

    document.addEventListener('DOMContentLoaded', function() {
        initInlineInteractions();
    });

    function initInlineInteractions() {
        const inlineGroup = document.querySelector('.inline-group[data-inline-type="tabular"]');
        if (!inlineGroup) return;

        setupPressurePipeDialog(inlineGroup);
        initializeExistingRows(inlineGroup);
        initExistingPressureGradeSummaries(inlineGroup);
        fixDateShortcuts(inlineGroup);
        monitorNewRows(inlineGroup);
    }

    /* ================================================================
     *  压力管道对话框
     * ================================================================ */

    function setupPressurePipeDialog(inlineGroup) {
        // 选择"是"时弹出对话框
        inlineGroup.addEventListener('change', function(e) {
            if (e.target.matches('input[type="radio"][name$="-is_pressure_pipe"]')) {
                const row = e.target.closest('tr');
                if (!row) return;

                if (e.target.checked && e.target.value === 'True') {
                    showPressurePipeDialog(row);
                } else {
                    hideGradeSummary(row);
                }
            }
        });

        // 点击等级摘要文本重新打开对话框
        inlineGroup.addEventListener('click', function(e) {
            if (e.target.matches('.pressure-grade-summary')) {
                const row = e.target.closest('tr');
                if (row) {
                    showPressurePipeDialog(row);
                }
            }
        });
    }

    function showPressurePipeDialog(row) {
        const rowId = getRowId(row);
        const existingData = pressureGradeData.get(rowId) || {};

        const dialog = document.createElement('div');
        dialog.className = 'pressure-pipe-dialog-overlay';
        dialog.innerHTML =
            '<div class="pressure-pipe-dialog">' +
                '<h3>压力管道材料详细信息</h3>' +
                '<div class="form-row">' +
                    '<label>压力管道等级：</label>' +
                    '<div class="field-wrapper">' +
                        '<select class="grade-select"><option value="">请选择等级</option></select>' +
                    '</div>' +
                '</div>' +
                '<div class="form-row">' +
                    '<label>所需资料说明：</label>' +
                    '<div class="field-wrapper">' +
                        '<textarea class="docs-textarea" rows="3" placeholder="选择等级后将自动填充"></textarea>' +
                    '</div>' +
                '</div>' +
                '<div class="form-row">' +
                    '<label>品牌或特殊要求：</label>' +
                    '<div class="field-wrapper">' +
                        '<textarea class="brand-textarea" rows="3" placeholder="请输入品牌或特殊要求"></textarea>' +
                    '</div>' +
                '</div>' +
                '<div class="button-row">' +
                    '<button type="button" class="button cancel-btn">取消</button>' +
                    '<button type="button" class="button default confirm-btn">确定</button>' +
                '</div>' +
            '</div>';

        document.body.appendChild(dialog);

        var gradeSelectElem = dialog.querySelector('.grade-select');
        var docsTextareaElem = dialog.querySelector('.docs-textarea');
        var brandTextareaElem = dialog.querySelector('.brand-textarea');

        // 填充现有值
        if (existingData.docs) docsTextareaElem.value = existingData.docs;
        if (existingData.brand) brandTextareaElem.value = existingData.brand;

        // 从 API 获取压力管道等级
        fetch('/admin/planning/demandplan/api/pressure-pipe-grades/')
            .then(function(response) { return response.json(); })
            .then(function(grades) {
                grades.forEach(function(grade) {
                    var option = document.createElement('option');
                    option.value = grade.id;
                    option.textContent = grade.grade_name;
                    option.dataset.docs = grade.default_required_documents || '';
                    option.dataset.gradeName = grade.grade_name;
                    gradeSelectElem.appendChild(option);
                });
                if (existingData.gradeId) {
                    gradeSelectElem.value = existingData.gradeId;
                }
            })
            .catch(function(error) {
                console.error('获取压力管道等级失败:', error);
            });

        // 等级变化时自动填充所需资料
        gradeSelectElem.addEventListener('change', function() {
            var sel = this.options[this.selectedIndex];
            if (sel && sel.dataset.docs) {
                docsTextareaElem.value = sel.dataset.docs;
            }
        });

        var cancelBtn = dialog.querySelector('.cancel-btn');
        var confirmBtn = dialog.querySelector('.confirm-btn');

        cancelBtn.addEventListener('click', function() {
            if (!existingData.gradeId) {
                var noRadio = row.querySelector('input[type="radio"][name$="-is_pressure_pipe"][value="False"]');
                if (noRadio) noRadio.checked = true;
            }
            dialog.remove();
        });

        confirmBtn.addEventListener('click', function() {
            var sel = gradeSelectElem.options[gradeSelectElem.selectedIndex];
            var gradeId = gradeSelectElem.value;
            var gradeName = (sel && sel.dataset.gradeName) ? sel.dataset.gradeName : '';
            var docs = docsTextareaElem.value;
            var brand = brandTextareaElem.value;

            pressureGradeData.set(rowId, {
                gradeId: gradeId,
                gradeName: gradeName,
                docs: docs,
                brand: brand
            });

            if (gradeName && gradeName !== '请选择等级') {
                showGradeSummary(row, gradeName);
            } else {
                hideGradeSummary(row);
            }

            dialog.remove();
        });

        dialog.addEventListener('click', function(e) {
            if (e.target === dialog) cancelBtn.click();
        });
    }

    function getRowId(row) {
        var idInput = row.querySelector('input[name$="-id"]');
        if (idInput && idInput.value) return 'id-' + idInput.value;
        var allInputs = row.querySelectorAll('input[name]');
        if (allInputs.length > 0) {
            var match = allInputs[0].name.match(/items-(\d+)-/);
            if (match) return 'index-' + match[1];
        }
        return 'row-' + Math.random().toString(36).substr(2, 9);
    }

    function showGradeSummary(row, gradeName) {
        var gradeCell = row.querySelector('td.field-pressure_grade_display');
        if (!gradeCell) return;

        var summary = gradeCell.querySelector('.pressure-grade-summary');
        if (!summary) {
            summary = document.createElement('span');
            summary.className = 'pressure-grade-summary';
            summary.title = '点击编辑压力管道详细信息';
            gradeCell.appendChild(summary);
        }
        summary.textContent = gradeName;
        summary.style.display = 'inline-block';
    }

    function hideGradeSummary(row) {
        var gradeCell = row.querySelector('td.field-pressure_grade_display');
        if (gradeCell) {
            var summary = gradeCell.querySelector('.pressure-grade-summary');
            if (summary) summary.style.display = 'none';
        }
        var rowId = getRowId(row);
        pressureGradeData.delete(rowId);
    }

    function initExistingPressureGradeSummaries(inlineGroup) {
        var tbody = inlineGroup.querySelector('tbody');
        if (!tbody) return;

        var rows = tbody.querySelectorAll('tr.has_original');
        rows.forEach(function(row) {
            // 从只读显示字段读取等级名称
            var gradeCell = row.querySelector('td.field-pressure_grade_display');
            if (!gradeCell) return;
            var gradeText = gradeCell.textContent.trim();
            if (!gradeText) return;

            // 检查是否选了"是"
            var yesRadio = row.querySelector('input[type="radio"][name$="-is_pressure_pipe"][value="True"]');
            if (yesRadio && yesRadio.checked) {
                var rowId = getRowId(row);
                pressureGradeData.set(rowId, {
                    gradeId: '',
                    gradeName: gradeText,
                    docs: '',
                    brand: ''
                });
                showGradeSummary(row, gradeText);
            }
        });
    }

    /* ================================================================
     *  行排序
     * ================================================================ */

    function moveRowUp(row, inlineGroup) {
        var tbody = inlineGroup.querySelector('tbody');
        var prevRow = row.previousElementSibling;
        if (prevRow && prevRow.tagName === 'TR' && !prevRow.classList.contains('empty-form')) {
            tbody.insertBefore(row, prevRow);
        }
    }

    function moveRowDown(row, inlineGroup) {
        var tbody = inlineGroup.querySelector('tbody');
        var nextRow = row.nextElementSibling;
        if (nextRow && nextRow.tagName === 'TR' && !nextRow.classList.contains('empty-form')) {
            tbody.insertBefore(nextRow, row);
        }
    }

    /* ================================================================
     *  初始化行按钮
     * ================================================================ */

    function initializeExistingRows(inlineGroup) {
        var tbody = inlineGroup.querySelector('tbody');
        if (!tbody) return;
        var rows = tbody.querySelectorAll('tr.has_original, tr.dynamic-form');
        rows.forEach(function(row) {
            initializeRowButtons(row, inlineGroup);
        });
    }

    function monitorNewRows(inlineGroup) {
        var addAnotherBtn = inlineGroup.querySelector('.add-row a, a.add-row');
        if (addAnotherBtn) {
            addAnotherBtn.addEventListener('click', function() {
                setTimeout(function() {
                    var tbody = inlineGroup.querySelector('tbody');
                    var rows = tbody.querySelectorAll('tr.dynamic-form');
                    var lastRow = rows[rows.length - 1];
                    if (lastRow && !lastRow.querySelector('.action-buttons-container')) {
                        initializeRowButtons(lastRow, inlineGroup);
                        fixDateShortcutsForRow(lastRow);
                    }
                }, 100);
            });
        }
    }

    function initializeRowButtons(row, inlineGroup) {
        // 使用 class 选择器定位操作列和删除列
        var actionCell = row.querySelector('td.field-edit_link');
        var deleteCell = row.querySelector('td.delete, td.field-DELETE');

        if (!actionCell) return;

        // 清空操作列
        actionCell.innerHTML = '';

        // 操作按钮容器（横排）
        var actionContainer = document.createElement('div');
        actionContainer.className = 'action-buttons-container';

        // 编辑按钮（仅已保存行）
        if (row.classList.contains('has_original')) {
            var editBtn = document.createElement('a');
            editBtn.className = 'button edit-row-btn';
            editBtn.textContent = '编辑';
            editBtn.target = '_blank';

            var idInput = row.querySelector('input[name$="-id"]');
            if (idInput && idInput.value) {
                editBtn.href = '/admin/planning/demandplan/item/' + idInput.value + '/edit/';
            } else {
                editBtn.href = '#';
                editBtn.style.display = 'none';
            }
            actionContainer.appendChild(editBtn);
        }

        // 上移按钮
        var moveUpBtn = document.createElement('button');
        moveUpBtn.type = 'button';
        moveUpBtn.className = 'button move-up-btn';
        moveUpBtn.textContent = '上移';
        moveUpBtn.addEventListener('click', function() { moveRowUp(row, inlineGroup); });
        actionContainer.appendChild(moveUpBtn);

        // 下移按钮
        var moveDownBtn = document.createElement('button');
        moveDownBtn.type = 'button';
        moveDownBtn.className = 'button move-down-btn';
        moveDownBtn.textContent = '下移';
        moveDownBtn.addEventListener('click', function() { moveRowDown(row, inlineGroup); });
        actionContainer.appendChild(moveDownBtn);

        actionCell.appendChild(actionContainer);

        // 删除列：替换复选框为圆形 X 按钮
        if (deleteCell) {
            var deleteCheckbox = deleteCell.querySelector('input[type="checkbox"][name$="-DELETE"]');
            if (deleteCheckbox) {
                deleteCheckbox.style.display = 'none';
                // 隐藏 label
                var labels = deleteCell.querySelectorAll('label');
                labels.forEach(function(lbl) { lbl.style.display = 'none'; });

                var deleteBtn = deleteCell.querySelector('.delete-row-btn');
                if (!deleteBtn) {
                    deleteBtn = document.createElement('button');
                    deleteBtn.type = 'button';
                    deleteBtn.className = 'delete-row-btn';
                    deleteBtn.innerHTML = '×';
                    deleteBtn.title = '删除此行';
                    deleteCell.appendChild(deleteBtn);
                }

                if (deleteCheckbox.checked) {
                    row.classList.add('row-deleted');
                    deleteBtn.innerHTML = '↺';
                    deleteBtn.title = '撤销删除';
                }

                deleteBtn.onclick = function(e) {
                    e.preventDefault();
                    e.stopPropagation();
                    if (row.classList.contains('row-deleted')) {
                        deleteCheckbox.checked = false;
                        row.classList.remove('row-deleted');
                        deleteBtn.innerHTML = '×';
                        deleteBtn.title = '删除此行';
                    } else {
                        if (confirm('确定要删除这一行吗？')) {
                            deleteCheckbox.checked = true;
                            row.classList.add('row-deleted');
                            deleteBtn.innerHTML = '↺';
                            deleteBtn.title = '撤销删除';
                        }
                    }
                };
            }
        }
    }

    /* ================================================================
     *  日期快捷按钮布局修复
     * ================================================================ */

    function fixDateShortcuts(inlineGroup) {
        var dateCells = inlineGroup.querySelectorAll('td.field-need_date');
        dateCells.forEach(function(cell) {
            var shortcuts = cell.querySelectorAll('.datetimeshortcuts');
            shortcuts.forEach(function(s) {
                s.style.display = 'inline';
                s.style.whiteSpace = 'nowrap';
            });
        });
    }

    function fixDateShortcutsForRow(row) {
        var cell = row.querySelector('td.field-need_date');
        if (cell) {
            var shortcuts = cell.querySelectorAll('.datetimeshortcuts');
            shortcuts.forEach(function(s) {
                s.style.display = 'inline';
                s.style.whiteSpace = 'nowrap';
            });
        }
    }

})();
