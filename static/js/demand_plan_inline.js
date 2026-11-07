/* T3a: 需求计划明细行内交互 */

(function() {
    'use strict';

    // 存储每行的压力管道等级信息（因为相关字段不在 inline 表单中）
    const pressureGradeData = new Map();

    // 等待 DOM 加载完成
    document.addEventListener('DOMContentLoaded', function() {
        initInlineInteractions();
    });

    function initInlineInteractions() {
        const inlineGroup = document.querySelector('.inline-group[data-inline-type="tabular"]');
        if (!inlineGroup) return;

        // 1. 压力管道对话框（带等级选择和自动填充）
        setupPressurePipeDialog(inlineGroup);

        // 2. 行排序功能
        setupRowReordering(inlineGroup);

        // 3. 为现有行初始化按钮
        initializeExistingRows(inlineGroup);

        // 4. 初始化现有行的压力管道等级摘要
        initExistingPressureGradeSummaries(inlineGroup);

        // 5. 修复日期快捷按钮布局
        fixDateShortcuts(inlineGroup);

        // 6. 监听新行添加
        monitorNewRows(inlineGroup);
    }

    /**
     * 1. 压力管道对话框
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
        const rowId = getRowId(row);
        const existingData = pressureGradeData.get(rowId) || {};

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
        if (existingData.docs) {
            docsTextareaElem.value = existingData.docs;
        }
        if (existingData.brand) {
            brandTextareaElem.value = existingData.brand;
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
                    option.dataset.gradeName = grade.grade_name;
                    gradeSelectElem.appendChild(option);
                });

                // 设置当前值
                if (existingData.gradeId) {
                    gradeSelectElem.value = existingData.gradeId;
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
            if (!existingData.gradeId) {
                const noRadio = row.querySelector('input[type="radio"][name$="-is_pressure_pipe"][value="False"]');
                if (noRadio) {
                    noRadio.checked = true;
                }
            }
            dialog.remove();
        });

        confirmBtn.addEventListener('click', function() {
            const selectedOption = gradeSelectElem.options[gradeSelectElem.selectedIndex];
            const gradeId = gradeSelectElem.value;
            const gradeName = selectedOption && selectedOption.dataset.gradeName ? selectedOption.dataset.gradeName : '';
            const docs = docsTextareaElem.value;
            const brand = brandTextareaElem.value;

            // 保存到内存
            pressureGradeData.set(rowId, {
                gradeId: gradeId,
                gradeName: gradeName,
                docs: docs,
                brand: brand
            });

            // 显示等级摘要
            if (gradeName && gradeName !== '请选择等级') {
                showGradeSummary(row, gradeName);
            } else {
                hideGradeSummary(row);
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

    function getRowId(row) {
        // 使用行的 ID 或索引作为唯一标识
        const idInput = row.querySelector('input[name$="-id"]');
        if (idInput && idInput.value) {
            return 'id-' + idInput.value;
        }
        // 对于新行，使用 form 索引
        const indexInput = row.querySelector('input[name$="-TOTAL_FORMS"]');
        const allInputs = row.querySelectorAll('input[name]');
        if (allInputs.length > 0) {
            const name = allInputs[0].name;
            const match = name.match(/items-(\d+)-/);
            if (match) {
                return 'index-' + match[1];
            }
        }
        return 'row-' + Math.random().toString(36).substr(2, 9);
    }

    function showGradeSummary(row, gradeName) {
        let summary = row.querySelector('.pressure-grade-summary');
        if (!summary) {
            summary = document.createElement('span');
            summary.className = 'pressure-grade-summary';
            summary.title = '点击编辑压力管道详细信息';
            const radioContainer = row.querySelector('td.field-is_pressure_pipe');
            if (radioContainer) {
                radioContainer.appendChild(summary);
            }
        }
        summary.textContent = gradeName;
        summary.style.display = 'inline-block';
    }

    function hideGradeSummary(row) {
        const summary = row.querySelector('.pressure-grade-summary');
        if (summary) {
            summary.style.display = 'none';
        }
        // 清空内存中的数据
        const rowId = getRowId(row);
        pressureGradeData.delete(rowId);
    }

    function initExistingPressureGradeSummaries(inlineGroup) {
        const tbody = inlineGroup.querySelector('tbody');
        if (!tbody) return;

        const rows = tbody.querySelectorAll('tr.has_original, tr.dynamic-form');
        rows.forEach(function(row) {
            const yesRadio = row.querySelector('input[type="radio"][name$="-is_pressure_pipe"][value="True"]');
            if (yesRadio && yesRadio.checked) {
                // 从隐藏字段中读取已保存的等级信息
                const gradeSelect = row.querySelector('select[name$="-pressure_pipe_grade"]');
                if (gradeSelect && gradeSelect.value) {
                    const selectedOption = gradeSelect.options[gradeSelect.selectedIndex];
                    if (selectedOption && selectedOption.textContent && selectedOption.value) {
                        const gradeName = selectedOption.textContent;
                        const gradeId = selectedOption.value;
                        
                        // 读取所需资料和特殊要求
                        const docsTextarea = row.querySelector('textarea[name$="-required_documents_note"]');
                        const brandTextarea = row.querySelector('textarea[name$="-brand_or_special_requirement"]');
                        const docs = docsTextarea ? docsTextarea.value : '';
                        const brand = brandTextarea ? brandTextarea.value : '';
                        
                        // 保存到内存
                        const rowId = getRowId(row);
                        pressureGradeData.set(rowId, {
                            gradeId: gradeId,
                            gradeName: gradeName,
                            docs: docs,
                            brand: brand
                        });
                        
                        // 显示等级摘要
                        showGradeSummary(row, gradeName);
                    }
                }
            }
        });
    }

    /**
     * 2. 行排序功能
     */
    function setupRowReordering(inlineGroup) {
        // 排序按钮在 initializeRowButtons 中添加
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
     * 3. 初始化现有行的按钮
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
     * 6. 监听新行添加
     */
    function monitorNewRows(inlineGroup) {
        const addAnotherBtn = inlineGroup.querySelector('.add-row a, a.add-row');
        if (addAnotherBtn) {
            addAnotherBtn.addEventListener('click', function() {
                setTimeout(function() {
                    const tbody = inlineGroup.querySelector('tbody');
                    const rows = tbody.querySelectorAll('tr.dynamic-form');
                    const lastRow = rows[rows.length - 1];
                    if (lastRow && !lastRow.querySelector('.action-buttons-container')) {
                        initializeRowButtons(lastRow, inlineGroup);
                        fixDateShortcutsForRow(lastRow);
                    }
                }, 100);
            });
        }
    }

    /**
     * 5. 修复日期快捷按钮布局
     */
    function fixDateShortcuts(inlineGroup) {
        const dateCells = inlineGroup.querySelectorAll('td.field-need_date');
        dateCells.forEach(function(cell) {
            const shortcuts = cell.querySelectorAll('.datetimeshortcuts');
            shortcuts.forEach(function(s) {
                s.style.display = 'inline';
                s.style.whiteSpace = 'nowrap';
            });
        });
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

    /**
     * 为单行初始化按钮
     * 添加：编辑（已保存行）、上移、下移
     * 删除列使用圆形 X 按钮
     */
    function initializeRowButtons(row, inlineGroup) {
        const cells = row.querySelectorAll('td');
        if (cells.length < 10) return;

        const actionCell = cells[8]; // 操作列（第 9 列，索引 8）
        const deleteCell = cells[9]; // 删除列（第 10 列，索引 9）

        // 清空操作列现有内容（保留 delete 列）
        actionCell.innerHTML = '';

        // 创建操作按钮容器（横排）
        const actionContainer = document.createElement('div');
        actionContainer.className = 'action-buttons-container';

        // 编辑按钮（仅对已保存的行显示）
        if (row.classList.contains('has_original')) {
            const editBtn = document.createElement('a');
            editBtn.className = 'button edit-row-btn';
            editBtn.textContent = '编辑';
            editBtn.target = '_blank';

            // 从 edit_link 获取 URL
            const editLink = row.querySelector('.field-edit_link a');
            if (editLink && editLink.href && editLink.href !== '#') {
                editBtn.href = editLink.href;
            } else {
                // 如果没有 edit_link，构造 URL
                const idInput = row.querySelector('input[name$="-id"]');
                if (idInput && idInput.value) {
                    editBtn.href = '/admin/planning/demandplan/item/' + idInput.value + '/edit/';
                } else {
                    editBtn.href = '#';
                    editBtn.style.display = 'none'; // 没有 ID 时隐藏编辑按钮
                }
            }
            actionContainer.appendChild(editBtn);
        }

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

        // 处理删除列：将复选框替换为圆形 X 按钮
        const deleteCheckbox = deleteCell.querySelector('input[type="checkbox"][name$="-DELETE"]');
        if (deleteCheckbox) {
            // 隐藏原始复选框
            deleteCheckbox.style.display = 'none';

            // 创建圆形 X 按钮
            let deleteBtn = deleteCell.querySelector('.delete-row-btn');
            if (!deleteBtn) {
                deleteBtn = document.createElement('button');
                deleteBtn.type = 'button';
                deleteBtn.className = 'delete-row-btn';
                deleteBtn.innerHTML = '×';
                deleteBtn.title = '删除此行';
                deleteCell.appendChild(deleteBtn);
            }

            // 如果行已被标记为删除，显示撤销状态
            if (deleteCheckbox.checked) {
                row.classList.add('row-deleted');
                deleteBtn.innerHTML = '↺';
                deleteBtn.title = '撤销删除';
            }

            // 点击事件处理
            deleteBtn.onclick = function(e) {
                e.preventDefault();
                e.stopPropagation();

                if (row.classList.contains('row-deleted')) {
                    // 撤销删除
                    deleteCheckbox.checked = false;
                    row.classList.remove('row-deleted');
                    deleteBtn.innerHTML = '×';
                    deleteBtn.title = '删除此行';
                } else {
                    // 确认删除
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

})();
