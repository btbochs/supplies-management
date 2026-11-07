/* T3a: 需求计划明细行内交互 - 完整重写 */
(function() {
    'use strict';

    document.addEventListener('DOMContentLoaded', function() {
        var inlineGroup = document.querySelector('.inline-group[data-inline-type="tabular"]');
        if (!inlineGroup) return;

        initAllRows(inlineGroup);
        monitorNewRows(inlineGroup);
        setupPressurePipeListener(inlineGroup);
        fixDateShortcuts(inlineGroup);
    });

    /* ============================
     * 初始化所有行
     * ============================ */
    function initAllRows(inlineGroup) {
        var rows = inlineGroup.querySelectorAll('tbody tr.has_original, tbody tr.dynamic-form');
        for (var i = 0; i < rows.length; i++) {
            initRow(rows[i], inlineGroup);
        }
    }

    function initRow(row, inlineGroup) {
        if (row.dataset.initialized) return;
        row.dataset.initialized = '1';

        setupActionButtons(row, inlineGroup);
        setupDeleteButton(row);
        setupPressureGradeTag(row);
    }

    /* ============================
     * 操作列：编辑 + 上移 + 下移（横排）
     * ============================ */
    function setupActionButtons(row, inlineGroup) {
        var actionCell = row.querySelector('td.field-edit_link');
        if (!actionCell) return;

        // 保存原始编辑链接
        var editLink = actionCell.querySelector('a');
        var editHref = editLink ? editLink.href : null;

        // 清空并重建
        actionCell.innerHTML = '';
        var container = document.createElement('div');
        container.className = 'action-buttons-container';

        // 编辑按钮（仅已保存行）
        if (editHref) {
            var editBtn = document.createElement('a');
            editBtn.href = editHref;
            editBtn.target = '_blank';
            editBtn.className = 'button';
            editBtn.textContent = '编辑';
            container.appendChild(editBtn);
        }

        // 上移按钮
        var upBtn = document.createElement('button');
        upBtn.type = 'button';
        upBtn.className = 'button';
        upBtn.textContent = '上移';
        upBtn.onclick = function(e) {
            e.preventDefault();
            var prev = row.previousElementSibling;
            while (prev && (prev.classList.contains('empty-form') || prev.tagName !== 'TR')) {
                prev = prev.previousElementSibling;
            }
            if (prev && prev.tagName === 'TR') {
                row.parentNode.insertBefore(row, prev);
            }
        };
        container.appendChild(upBtn);

        // 下移按钮
        var downBtn = document.createElement('button');
        downBtn.type = 'button';
        downBtn.className = 'button';
        downBtn.textContent = '下移';
        downBtn.onclick = function(e) {
            e.preventDefault();
            var next = row.nextElementSibling;
            while (next && (next.classList.contains('empty-form') || next.tagName !== 'TR')) {
                next = next.nextElementSibling;
            }
            if (next && next.tagName === 'TR') {
                row.parentNode.insertBefore(next, row);
            }
        };
        container.appendChild(downBtn);

        actionCell.appendChild(container);
    }

    /* ============================
     * 删除列：圆形 × 按钮，点击直接隐藏行
     * ============================ */
    function setupDeleteButton(row) {
        var deleteCell = row.querySelector('td.delete');
        if (!deleteCell) return;

        // 找到 Django 的 DELETE 复选框
        var checkbox = deleteCell.querySelector('input[name$="-DELETE"]');
        if (!checkbox) return;

        // 隐藏原始复选框和 label
        checkbox.style.display = 'none';
        var labels = deleteCell.querySelectorAll('label');
        for (var i = 0; i < labels.length; i++) {
            labels[i].style.display = 'none';
        }

        // 创建圆形 × 按钮
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'delete-row-btn';
        btn.innerHTML = '&times;';
        btn.title = '删除此行';

        btn.onclick = function(e) {
            e.preventDefault();
            e.stopPropagation();

            if (row.classList.contains('row-deleted')) {
                // 撤销删除：恢复行，取消勾选
                row.classList.remove('row-deleted');
                checkbox.checked = false;
                btn.innerHTML = '&times;';
                btn.title = '删除此行';
            } else {
                // 删除行：隐藏行，勾选 DELETE
                checkbox.checked = true;
                row.classList.add('row-deleted');
                btn.innerHTML = '&#8634;';
                btn.title = '撤销删除';
            }
        };

        deleteCell.appendChild(btn);

        // 如果已经勾选了 DELETE（页面刷新后），显示已删除状态
        if (checkbox.checked) {
            row.classList.add('row-deleted');
            btn.innerHTML = '&#8634;';
            btn.title = '撤销删除';
        }
    }

    /* ============================
     * 压力管道：选"是"弹对话框，确认后显示等级标签
     * ============================ */
    function setupPressurePipeListener(inlineGroup) {
        // 监听单选框变化
        inlineGroup.addEventListener('change', function(e) {
            if (!e.target.matches('input[type="radio"]')) return;
            if (e.target.name.indexOf('is_pressure_pipe') === -1) return;

            var row = e.target.closest('tr');
            if (!row) return;

            if (e.target.value === 'True' && e.target.checked) {
                showPressureDialog(row);
            } else {
                // 选"否"：清除等级标签和隐藏字段
                clearPressureData(row);
            }
        });

        // 点击等级标签重新打开对话框
        inlineGroup.addEventListener('click', function(e) {
            if (e.target.classList.contains('pressure-grade-tag')) {
                var row = e.target.closest('tr');
                if (row) showPressureDialog(row);
            }
        });
    }

    function showPressureDialog(row) {
        // 读取当前隐藏字段的值
        var gradeInput = row.querySelector('select[name$="-pressure_pipe_grade"], input[name$="-pressure_pipe_grade"]');
        var docsInput = row.querySelector('textarea[name$="-required_documents_note"], input[name$="-required_documents_note"]');
        var brandInput = row.querySelector('textarea[name$="-brand_or_special_requirement"], input[name$="-brand_or_special_requirement"]');

        var currentGradeId = gradeInput ? gradeInput.value : '';
        var currentDocs = docsInput ? docsInput.value : '';
        var currentBrand = brandInput ? brandInput.value : '';

        // 创建对话框
        var overlay = document.createElement('div');
        overlay.className = 'pressure-pipe-dialog-overlay';

        var dialog = document.createElement('div');
        dialog.className = 'pressure-pipe-dialog';
        dialog.innerHTML =
            '<h3>压力管道材料详细信息</h3>' +
            '<div class="form-row"><label>压力管道等级：</label>' +
            '<select id="dlg-grade"><option value="">请选择等级</option></select></div>' +
            '<div class="form-row"><label>所需资料说明：</label>' +
            '<textarea id="dlg-docs" rows="3"></textarea></div>' +
            '<div class="form-row"><label>品牌或特殊要求：</label>' +
            '<textarea id="dlg-brand" rows="3"></textarea></div>' +
            '<div class="button-row">' +
            '<button type="button" class="button cancel-btn">取消</button>' +
            '<button type="button" class="button confirm-btn">确定</button>' +
            '</div>';

        overlay.appendChild(dialog);
        document.body.appendChild(overlay);

        var gradeSelect = dialog.querySelector('#dlg-grade');
        var docsTextarea = dialog.querySelector('#dlg-docs');
        var brandTextarea = dialog.querySelector('#dlg-brand');

        // 填充当前值
        docsTextarea.value = currentDocs;
        brandTextarea.value = currentBrand;

        // 从 API 加载等级选项
        fetch('/admin/planning/demandplan/api/pressure-pipe-grades/')
            .then(function(r) { return r.json(); })
            .then(function(grades) {
                for (var i = 0; i < grades.length; i++) {
                    var opt = document.createElement('option');
                    opt.value = grades[i].id;
                    opt.textContent = grades[i].grade_name;
                    opt.setAttribute('data-docs', grades[i].default_required_documents || '');
                    gradeSelect.appendChild(opt);
                }
                if (currentGradeId) {
                    gradeSelect.value = currentGradeId;
                }
            });

        // 选择等级时自动填充资料说明
        gradeSelect.onchange = function() {
            var sel = this.options[this.selectedIndex];
            if (sel && sel.getAttribute('data-docs')) {
                docsTextarea.value = sel.getAttribute('data-docs');
            }
        };

        // 取消
        dialog.querySelector('.cancel-btn').onclick = function() {
            // 如果之前没有等级数据，把单选框改回"否"
            if (!currentGradeId) {
                var noRadio = row.querySelector('input[type="radio"][name$="-is_pressure_pipe"][value="False"]');
                if (noRadio) noRadio.checked = true;
            }
            overlay.remove();
        };

        // 确定：保存数据到隐藏字段，显示等级标签
        dialog.querySelector('.confirm-btn').onclick = function() {
            var sel = gradeSelect.options[gradeSelect.selectedIndex];
            var gradeId = gradeSelect.value;
            var gradeName = sel ? sel.textContent : '';
            var docs = docsTextarea.value;
            var brand = brandTextarea.value;

            // 写入隐藏字段
            if (gradeInput) gradeInput.value = gradeId;
            if (docsInput) docsInput.value = docs;
            if (brandInput) brandInput.value = brand;

            // 显示等级标签
            if (gradeName && gradeName !== '请选择等级') {
                showGradeTag(row, gradeName);
            } else {
                clearGradeTag(row);
            }

            overlay.remove();
        };

        // 点击遮罩关闭
        overlay.onclick = function(e) {
            if (e.target === overlay) {
                dialog.querySelector('.cancel-btn').click();
            }
        };
    }

    function showGradeTag(row, gradeName) {
        var cell = row.querySelector('td.field-pressure_grade_display');
        if (!cell) return;

        var tag = cell.querySelector('.pressure-grade-tag');
        if (!tag) {
            tag = document.createElement('span');
            tag.className = 'pressure-grade-tag';
            tag.title = '点击编辑压力管道详细信息';
            cell.appendChild(tag);
        }
        tag.textContent = gradeName;
    }

    function clearGradeTag(row) {
        var cell = row.querySelector('td.field-pressure_grade_display');
        if (!cell) return;
        var tag = cell.querySelector('.pressure-grade-tag');
        if (tag) tag.remove();
    }

    function clearPressureData(row) {
        var gradeInput = row.querySelector('select[name$="-pressure_pipe_grade"], input[name$="-pressure_pipe_grade"]');
        var docsInput = row.querySelector('textarea[name$="-required_documents_note"], input[name$="-required_documents_note"]');
        var brandInput = row.querySelector('textarea[name$="-brand_or_special_requirement"], input[name$="-brand_or_special_requirement"]');

        if (gradeInput) gradeInput.value = '';
        if (docsInput) docsInput.value = '';
        if (brandInput) brandInput.value = '';

        clearGradeTag(row);
    }

    /* ============================
     * 页面加载时，为已保存的行显示等级标签
     * ============================ */
    function setupPressureGradeTag(row) {
        var gradeInput = row.querySelector('select[name$="-pressure_pipe_grade"], input[name$="-pressure_pipe_grade"]');
        if (!gradeInput || !gradeInput.value) return;

        // 从 select 的选中项获取等级名称
        var gradeName = '';
        if (gradeInput.tagName === 'SELECT') {
            var sel = gradeInput.options[gradeInput.selectedIndex];
            if (sel) gradeName = sel.textContent;
        }

        // 如果 select 没有选项（hidden input），从显示列读取
        if (!gradeName) {
            var displayCell = row.querySelector('td.field-pressure_grade_display');
            if (displayCell) {
                gradeName = displayCell.textContent.trim();
            }
        }

        if (gradeName) {
            showGradeTag(row, gradeName);
        }
    }

    /* ============================
     * 监听新行添加（"添加另一个"按钮）
     * ============================ */
    function monitorNewRows(inlineGroup) {
        var addBtn = inlineGroup.querySelector('.add-row a') || inlineGroup.querySelector('a.add-row');
        if (!addBtn) return;

        addBtn.addEventListener('click', function() {
            setTimeout(function() {
                var rows = inlineGroup.querySelectorAll('tbody tr.dynamic-form');
                var lastRow = rows[rows.length - 1];
                if (lastRow) {
                    initRow(lastRow, inlineGroup);
                    fixDateShortcutsForRow(lastRow);
                }
            }, 150);
        });
    }

    /* ============================
     * 日期快捷按钮布局修复
     * ============================ */
    function fixDateShortcuts(inlineGroup) {
        var cells = inlineGroup.querySelectorAll('td.field-need_date');
        for (var i = 0; i < cells.length; i++) {
            fixDateShortcutsForRow(cells[i].closest('tr'));
        }
    }

    function fixDateShortcutsForRow(row) {
        if (!row) return;
        var cell = row.querySelector('td.field-need_date');
        if (!cell) return;
        var shortcuts = cell.querySelectorAll('.datetimeshortcuts');
        for (var i = 0; i < shortcuts.length; i++) {
            shortcuts[i].style.display = 'inline';
            shortcuts[i].style.whiteSpace = 'nowrap';
        }
    }

})();
