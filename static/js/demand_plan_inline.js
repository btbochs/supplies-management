/* T3a: 需求计划明细行内交互 */

(function() {
    'use strict';

    // 等待 DOM 加载完成
    document.addEventListener('DOMContentLoaded', function() {
        initInlineInteractions();
    });

    function initInlineInteractions() {
        const inlineGroup = document.querySelector('.inline-group[data-inline-type="tabular"]');
        if (!inlineGroup) return;

        // 1. 删除确认对话框
        setupDeleteConfirmation(inlineGroup);

        // 2. 压力管道对话框（带等级选择和自动填充）
        setupPressurePipeDialog(inlineGroup);

        // 3. 插入行功能
        setupRowInsertion(inlineGroup);

        // 4. 行排序功能
        setupRowReordering(inlineGroup);

        // 5. 为现有行初始化按钮
        initializeExistingRows(inlineGroup);

        // 6. 初始化现有行的压力管道等级摘要
        initExistingPressureGradeSummaries(inlineGroup);

        // 7. 修复日期快捷按钮布局（将"今天"和日历图标移到输入框右侧）
        fixDateShortcuts(inlineGroup);
    }

    /**
     * 1. 删除确认对话框
     */
    function setupDeleteConfirmation(inlineGroup) {
        inlineGroup.addEventListener('click', function(e) {
            if (e.target.matches('.delete-row-btn')) {
                e.preventDefault();
                e.stopPropagation();
                const row = e.target.closest('tr');
                if (!row) return;

                const isDeleted = row.classList.contains('row-deleted');

                if (isDeleted) {
                    // 撤销删除
                    const deleteCheckbox = row.querySelector('input[name$="-DELETE"]');
                    if (deleteCheckbox) {
                        deleteCheckbox.checked = false;
                    }
                    row.classList.remove('row-deleted');
                } else {
                    // 确认删除
                    if (confirm('确定要删除这一行吗？')) {
                        const deleteCheckbox = row.querySelector('input[name$="-DELETE"]');
                        if (deleteCheckbox) {
                            deleteCheckbox.checked = true;
                        }
                        row.classList.add('row-deleted');
                    }
                }
            }
        });
    }

    /**
     * 2. 压力管道对话框（带等级选择和自动填充）
     */
    function setupPressurePipeDialog(inlineGroup) {
        inlineGroup.addEventListener('change', function(e) {
            if (e.target.matches('input[type="radio"][name$="-is_pressure_pipe"]')) {
                const row = e.target.closest('tr');
                if (!row) return;

                const isYes = e.target.checked && e.target.value === 'True';

                if (isYes) {
                    showPressurePipeDialog(row);
                } else {
                    // 选"否"时隐藏等级摘要
                    hideGradeSummary(row);
                }
            }
        });

        // 点击等级摘要文本时重新打开对话框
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
        // 获取当前行的字段
        const docsTextarea = row.querySelector('textarea[name$="-required_documents_note"]');
        const brandTextarea = row.querySelector('textarea[name$="-brand_or_special_requirement"]');
        const gradeSelect = row.querySelector('select[name$="-pressure_pipe_grade"]');

        // 创建对话框
        const dialog = document.createElement('div');
        dialog.className = 'pressure-pipe-dialog-overlay';
        dialog.innerHTML = `
            <div class="pressure-pipe-dialog">
                <h3>压力管道材料详细信息</h3>
                <div class="form-row">
                    <label>压力管道等级：</label>
                    <div class="field-wrapper">
                        <select class="grade-select">
                            <option value="">请选择等级</option>
                        </select>
                    </div>
                </div>
                <div class="form-row">
                    <label>所需资料说明：</label>
                    <div class="field-wrapper">
                        <textarea class="docs-textarea" rows="3" placeholder="选择等级后将自动填充"></textarea>
                    </div>
                </div>
                <div class="form-row">
                    <label>品牌或特殊要求：</label>
                    <div class="field-wrapper">
                        <textarea class="brand-textarea" rows="3" placeholder="请输入品牌或特殊要求"></textarea>
                    </div>
                </div>
                <div class="button-row">
                    <button type="button" class="button cancel-btn">取消</button>
                    <button type="button" class="button default confirm-btn">确定</button>
                </div>
            </div>
        `;

        document.body.appendChild(dialog);

        const gradeSelectElem = dialog.querySelector('.grade-select');
        const docsTextareaElem = dialog.querySelector('.docs-textarea');
        const brandTextareaElem = dialog.querySelector('.brand-textarea');

        // 填充现有值
        if (docsTextarea) {
            docsTextareaElem.value = docsTextarea.value;
        }
        if (brandTextarea) {
            brandTextareaElem.value = brandTextarea.value;
        }
        if (gradeSelect) {
            gradeSelectElem.value = gradeSelect.value;
        }

        // 从 API 获取压力管道等级
        fetch('/admin/planning/demandplan/api/pressure-pipe-grades/')
            .then(response => response.json())
            .then(grades => {
                grades.forEach(grade => {
                    const option = document.createElement('option');
                    option.value = grade.id;
                    option.textContent = grade.grade_name;
                    option.dataset.docs = grade.default_required_documents || '';
                    gradeSelectElem.appendChild(option);
                });

                // 设置当前值
                if (gradeSelect) {
                    gradeSelectElem.value = gradeSelect.value;
                }
            })
            .catch(error => {
                console.error('获取压力管道等级失败:', error);
            });

        // 等级选择变化时自动填充所需资料
        gradeSelectElem.addEventListener('change', function() {
            const selectedOption = this.options[this.selectedIndex];
            if (selectedOption && selectedOption.dataset.docs) {
                docsTextareaElem.value = selectedOption.dataset.docs;
            }
        });

        // 绑定事件
        const cancelBtn = dialog.querySelector('.cancel-btn');
        const confirmBtn = dialog.querySelector('.confirm-btn');

        cancelBtn.addEventListener('click', function() {
            // 如果之前没有选过等级，取消选择"是"
            const hasGrade = gradeSelect && gradeSelect.value;
            if (!hasGrade) {
                const noRadio = row.querySelector('input[type="radio"][name$="-is_pressure_pipe"][value="False"]');
                if (noRadio) {
                    noRadio.checked = true;
                }
            }
            dialog.remove();
        });

        confirmBtn.addEventListener('click', function() {
            // 同步对话框中的值回原表单
            let gradeName = '';
            if (gradeSelect) {
                gradeSelect.value = gradeSelectElem.value;
                const selectedOption = gradeSelectElem.options[gradeSelectElem.selectedIndex];
                gradeName = selectedOption ? selectedOption.textContent : '';
            }
            if (docsTextarea) {
                docsTextarea.value = docsTextareaElem.value;
            }
            if (brandTextarea) {
                brandTextarea.value = brandTextareaElem.value;
            }

            // 显示等级摘要
            if (gradeName && gradeName !== '请选择等级') {
                showGradeSummary(row, gradeName);
            }

            dialog.remove();
        });

        // 点击遮罩层关闭
        dialog.addEventListener('click', function(e) {
            if (e.target === dialog) {
                cancelBtn.click();
            }
        });
    }

    function showGradeSummary(row, gradeName) {
        let summary = row.querySelector('.pressure-grade-summary');
        if (!summary) {
            summary = document.createElement('span');
            summary.className = 'pressure-grade-summary';
            summary.title = '点击编辑压力管道详细信息';
            // 插入到单选框容器之后
            const radioContainer = row.querySelector('td.field-is_pressure_pipe');
            if (radioContainer) {
                radioContainer.appendChild(summary);
            }
        }
        summary.textContent = gradeName;
    }

    function hideGradeSummary(row) {
        const summary = row.querySelector('.pressure-grade-summary');
        if (summary) {
            summary.remove();
        }
        // 清空相关字段
        const gradeSelect = row.querySelector('select[name$="-pressure_pipe_grade"]');
        const docsTextarea = row.querySelector('textarea[name$="-required_documents_note"]');
        const brandTextarea = row.querySelector('textarea[name$="-brand_or_special_requirement"]');
        if (gradeSelect) gradeSelect.value = '';
        if (docsTextarea) docsTextarea.value = '';
        if (brandTextarea) brandTextarea.value = '';
    }

    function initExistingPressureGradeSummaries(inlineGroup) {
        const tbody = inlineGroup.querySelector('tbody');
        if (!tbody) return;

        const rows = tbody.querySelectorAll('tr.has_original, tr.dynamic-form');
        rows.forEach(function(row) {
            const gradeSelect = row.querySelector('select[name$="-pressure_pipe_grade"]');
            if (gradeSelect && gradeSelect.value) {
                const selectedOption = gradeSelect.options[gradeSelect.selectedIndex];
                if (selectedOption && selectedOption.textContent) {
                    showGradeSummary(row, selectedOption.textContent);
                }
            }
        });
    }

    /**
     * 7. 修复日期快捷按钮布局
     * 将 Django 生成的日期快捷按钮（"今天"和日历图标）包装为内联元素
     */
    function fixDateShortcuts(inlineGroup) {
        const dateCells = inlineGroup.querySelectorAll('td.field-need_date');
        dateCells.forEach(function(cell) {
            const shortcuts = cell.querySelectorAll('.datetimeshortcuts');
            shortcuts.forEach(function(s) {
                s.style.display = 'inline';
                // 确保不会换行
                s.style.whiteSpace = 'nowrap';
            });
        });
    }

    /**
     * 3. 插入行功能
     */
    function setupRowInsertion(inlineGroup) {
        // 监听新行添加（Django inline 的"添加另一个"按钮）
        const addAnotherBtn = inlineGroup.querySelector('.add-row a, a.add-row');
        if (addAnotherBtn) {
            addAnotherBtn.addEventListener('click', function() {
                setTimeout(function() {
                    const tbody = inlineGroup.querySelector('tbody');
                    const rows = tbody.querySelectorAll('tr.dynamic-form');
                    const lastRow = rows[rows.length - 1];
                    if (lastRow) {
                        initializeRowButtons(lastRow, inlineGroup);
                        fixDateShortcutsForRow(lastRow);
                    }
                }, 100);
            });
        }
    }

    function fixDateShortcutsForRow(row) {
        const cell = row.querySelector('td.field-need_date');
        if (cell) {
            const shortcuts = cell.querySelectorAll('.datetimeshortcuts');
            shortcuts.forEach(function(s) {
                s.style.display = 'inline';
                s.style.whiteSpace = 'nowrap';
            });
        }
    }

    function insertNewRow(targetRow, inlineGroup) {
        const tbody = inlineGroup.querySelector('tbody');
        const emptyRow = inlineGroup.querySelector('tr.empty-form');
        if (!emptyRow) return;

        // 克隆空行
        const newRow = emptyRow.cloneNode(true);
        newRow.classList.remove('empty-form');
        newRow.classList.add('dynamic-form');
        newRow.style.display = '';

        // 更新 formset 编号
        const totalFormsInput = inlineGroup.querySelector('input[name$="-TOTAL_FORMS"]');
        const totalForms = parseInt(totalFormsInput.value, 10);

        // 替换__prefix__为新的索引
        newRow.innerHTML = newRow.innerHTML.replace(/__prefix__/g, totalForms);

        // 在目标行之前插入
        tbody.insertBefore(newRow, targetRow);

        // 更新总数
        totalFormsInput.value = totalForms + 1;

        // 为新行初始化按钮
        initializeRowButtons(newRow, inlineGroup);

        // 修复日期快捷按钮
        fixDateShortcutsForRow(newRow);
    }

    /**
     * 4. 行排序功能
     */
    function setupRowReordering(inlineGroup) {
        // 已由 setupRowInsertion 中的 addAnotherBtn 监听器处理
    }

    function moveRowUp(row, inlineGroup) {
        const tbody = inlineGroup.querySelector('tbody');
        const prevRow = row.previousElementSibling;

        if (prevRow && prevRow.tagName === 'TR' && !prevRow.classList.contains('empty-form')) {
            tbody.insertBefore(row, prevRow);
        }
    }

    function moveRowDown(row, inlineGroup) {
        const tbody = inlineGroup.querySelector('tbody');
        const nextRow = row.nextElementSibling;

        if (nextRow && nextRow.tagName === 'TR' && !nextRow.classList.contains('empty-form')) {
            tbody.insertBefore(nextRow, row);
        }
    }

    /**
     * 5. 初始化现有行的按钮
     */
    function initializeExistingRows(inlineGroup) {
        const tbody = inlineGroup.querySelector('tbody');
        if (!tbody) return;

        const rows = tbody.querySelectorAll('tr.has_original, tr.dynamic-form');
        rows.forEach(function(row) {
            initializeRowButtons(row, inlineGroup);
        });
    }

    /**
     * 为单行初始化所有按钮
     */
    function initializeRowButtons(row, inlineGroup) {
        // 获取操作列和删除列
        const cells = row.querySelectorAll('td');
        if (cells.length < 10) return;

        const actionCell = cells[8]; // 操作列（第 9 列，索引 8）
        const deleteCell = cells[9]; // 删除列（第 10 列，索引 9）

        // 清空现有内容
        actionCell.innerHTML = '';
        deleteCell.innerHTML = '';

        // 创建操作按钮容器（横排）
        const actionContainer = document.createElement('div');
        actionContainer.className = 'action-buttons-container';

        // 编辑按钮（仅对已保存的行显示）
        if (row.classList.contains('has_original')) {
            const editBtn = document.createElement('a');
            editBtn.href = '#';
            editBtn.className = 'button edit-row-btn';
            editBtn.textContent = '编辑';

            // 从 edit_link 获取 URL
            const editLink = row.querySelector('.field-edit_link a');
            if (editLink) {
                editBtn.href = editLink.href;
                editBtn.target = '_blank';
            }
            actionContainer.appendChild(editBtn);
        }

        // 插入按钮
        const insertBtn = document.createElement('button');
        insertBtn.type = 'button';
        insertBtn.className = 'button insert-btn';
        insertBtn.textContent = '插入';

        insertBtn.addEventListener('click', function() {
            insertNewRow(row, inlineGroup);
        });
        actionContainer.appendChild(insertBtn);

        // 上移按钮
        const moveUpBtn = document.createElement('button');
        moveUpBtn.type = 'button';
        moveUpBtn.className = 'button move-up-btn';
        moveUpBtn.textContent = '上移';

        moveUpBtn.addEventListener('click', function() {
            moveRowUp(row, inlineGroup);
        });
        actionContainer.appendChild(moveUpBtn);

        // 下移按钮
        const moveDownBtn = document.createElement('button');
        moveDownBtn.type = 'button';
        moveDownBtn.className = 'button move-down-btn';
        moveDownBtn.textContent = '下移';

        moveDownBtn.addEventListener('click', function() {
            moveRowDown(row, inlineGroup);
        });
        actionContainer.appendChild(moveDownBtn);

        actionCell.appendChild(actionContainer);

        // 删除按钮
        const deleteBtn = document.createElement('button');
        deleteBtn.type = 'button';
        deleteBtn.className = 'button delete-row-btn';
        deleteBtn.textContent = '删除';

        // 如果行已被标记为删除，显示撤销状态
        const deleteCheckbox = row.querySelector('input[name$="-DELETE"]');
        if (deleteCheckbox && deleteCheckbox.checked) {
            row.classList.add('row-deleted');
        }

        deleteCell.appendChild(deleteBtn);
    }

})();
