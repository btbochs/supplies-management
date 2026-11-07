/* T3a: 需求计划明细行内交互 */

(function() {
    'use strict';

    // 等待DOM加载完成
    document.addEventListener('DOMContentLoaded', function() {
        initInlineInteractions();
    });

    function initInlineInteractions() {
        const inlineGroup = document.querySelector('.inline-group[data-inline-type="tabular"]');
        if (!inlineGroup) return;

        // 1. 删除确认对话框
        setupDeleteConfirmation(inlineGroup);

        // 2. 压力管道对话框
        setupPressurePipeDialog(inlineGroup);

        // 3. 插入行功能
        setupRowInsertion(inlineGroup);

        // 4. 行排序功能
        setupRowReordering(inlineGroup);
    }

    /**
     * 1. 删除确认对话框
     */
    function setupDeleteConfirmation(inlineGroup) {
        inlineGroup.addEventListener('change', function(e) {
            if (e.target.matches('input[type="checkbox"].inline-deletelink, input[name$="-DELETE"]')) {
                if (e.target.checked) {
                    if (!confirm('确定要删除这一行吗？此操作在保存后不可撤销。')) {
                        e.target.checked = false;
                    }
                }
            }
        });
    }

    /**
     * 2. 压力管道对话框
     */
    function setupPressurePipeDialog(inlineGroup) {
        // 监听压力管道单选框变化
        inlineGroup.addEventListener('change', function(e) {
            if (e.target.matches('input[type="radio"][name$="-is_pressure_pipe"]')) {
                const row = e.target.closest('tr');
                if (!row) return;

                const isYes = e.target.checked && e.target.value === 'True';

                if (isYes) {
                    showPressurePipeDialog(row);
                }
            }
        });
    }

    function showPressurePipeDialog(row) {
        // 获取当前行的字段
        const gradeSelect = row.querySelector('select[name$="-pressure_pipe_grade"]');
        const docsTextarea = row.querySelector('textarea[name$="-required_documents_note"]');
        const brandTextarea = row.querySelector('textarea[name$="-brand_or_special_requirement"]');

        // 创建对话框
        const dialog = document.createElement('div');
        dialog.className = 'pressure-pipe-dialog-overlay';
        dialog.innerHTML = `
            <div class="pressure-pipe-dialog">
                <h3>压力管道材料详细信息</h3>
                <div class="form-row">
                    <label>压力管道等级：</label>
                    <div class="field-wrapper">
                        ${gradeSelect ? gradeSelect.outerHTML : '<em>无等级选项</em>'}
                    </div>
                </div>
                <div class="form-row">
                    <label>所需资料说明：</label>
                    <div class="field-wrapper">
                        ${docsTextarea ? docsTextarea.outerHTML : '<textarea rows="3" placeholder="请输入所需资料说明"></textarea>'}
                    </div>
                </div>
                <div class="form-row">
                    <label>品牌或特殊要求：</label>
                    <div class="field-wrapper">
                        ${brandTextarea ? brandTextarea.outerHTML : '<textarea rows="3" placeholder="请输入品牌或特殊要求"></textarea>'}
                    </div>
                </div>
                <div class="button-row">
                    <button type="button" class="button cancel-btn">取消</button>
                    <button type="button" class="button default confirm-btn">确定</button>
                </div>
            </div>
        `;

        document.body.appendChild(dialog);

        // 绑定事件
        const cancelBtn = dialog.querySelector('.cancel-btn');
        const confirmBtn = dialog.querySelector('.confirm-btn');

        cancelBtn.addEventListener('click', function() {
            // 取消选择"是"
            const noRadio = row.querySelector('input[type="radio"][name$="-is_pressure_pipe"][value="False"]');
            if (noRadio) {
                noRadio.checked = true;
            }
            dialog.remove();
        });

        confirmBtn.addEventListener('click', function() {
            // 同步对话框中的值回原表单
            const dialogGrade = dialog.querySelector('select');
            const dialogDocs = dialog.querySelector('textarea[name$="-required_documents_note"]');
            const dialogBrand = dialog.querySelector('textarea[name$="-brand_or_special_requirement"]');

            if (dialogGrade && gradeSelect) {
                gradeSelect.value = dialogGrade.value;
            }
            if (dialogDocs && docsTextarea) {
                docsTextarea.value = dialogDocs.value;
            }
            if (dialogBrand && brandTextarea) {
                brandTextarea.value = dialogBrand.value;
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

    /**
     * 3. 插入行功能
     */
    function setupRowInsertion(inlineGroup) {
        const tbody = inlineGroup.querySelector('tbody');
        if (!tbody) return;

        // 为每一行添加插入按钮
        const rows = tbody.querySelectorAll('tr.has_original, tr.dynamic-form');
        rows.forEach(function(row) {
            addInsertButton(row, inlineGroup);
        });

        // 监听新行添加（Django inline的"添加另一个"按钮）
        const addAnotherBtn = inlineGroup.querySelector('.add-row a, a.add-row');
        if (addAnotherBtn) {
            addAnotherBtn.addEventListener('click', function() {
                setTimeout(function() {
                    const rows = tbody.querySelectorAll('tr.dynamic-form');
                    const lastRow = rows[rows.length - 1];
                    if (lastRow && !lastRow.querySelector('.insert-btn')) {
                        addInsertButton(lastRow, inlineGroup);
                    }
                }, 100);
            });
        }
    }

    function addInsertButton(row, inlineGroup) {
        if (row.querySelector('.insert-btn')) return;

        const insertBtn = document.createElement('button');
        insertBtn.type = 'button';
        insertBtn.className = 'button insert-btn';
        insertBtn.textContent = '↑插入';
        insertBtn.style.marginRight = '5px';

        insertBtn.addEventListener('click', function() {
            insertNewRow(row, inlineGroup);
        });

        // 在操作列添加按钮
        const actionCell = row.querySelector('td.field-edit_link, td:last-child');
        if (actionCell) {
            actionCell.insertBefore(insertBtn, actionCell.firstChild);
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

        // 更新formset编号
        const totalFormsInput = inlineGroup.querySelector('input[name$="-TOTAL_FORMS"]');
        const totalForms = parseInt(totalFormsInput.value, 10);

        // 替换__prefix__为新的索引
        newRow.innerHTML = newRow.innerHTML.replace(/__prefix__/g, totalForms);

        // 在目标行之前插入
        tbody.insertBefore(newRow, targetRow);

        // 更新总数
        totalFormsInput.value = totalForms + 1;

        // 为新行添加插入按钮
        addInsertButton(newRow, inlineGroup);

        // 为新行添加排序按钮
        addReorderButtons(newRow, inlineGroup);
    }

    /**
     * 4. 行排序功能
     */
    function setupRowReordering(inlineGroup) {
        const tbody = inlineGroup.querySelector('tbody');
        if (!tbody) return;

        const rows = tbody.querySelectorAll('tr.has_original, tr.dynamic-form');
        rows.forEach(function(row) {
            addReorderButtons(row, inlineGroup);
        });

        // 监听新行添加
        const addAnotherBtn = inlineGroup.querySelector('.add-row a, a.add-row');
        if (addAnotherBtn) {
            addAnotherBtn.addEventListener('click', function() {
                setTimeout(function() {
                    const rows = tbody.querySelectorAll('tr.dynamic-form');
                    const lastRow = rows[rows.length - 1];
                    if (lastRow && !lastRow.querySelector('.move-up-btn')) {
                        addReorderButtons(lastRow, inlineGroup);
                    }
                }, 100);
            });
        }
    }

    function addReorderButtons(row, inlineGroup) {
        if (row.querySelector('.move-up-btn')) return;

        const moveUpBtn = document.createElement('button');
        moveUpBtn.type = 'button';
        moveUpBtn.className = 'button move-up-btn';
        moveUpBtn.textContent = '↑上移';
        moveUpBtn.style.marginRight = '3px';

        const moveDownBtn = document.createElement('button');
        moveDownBtn.type = 'button';
        moveDownBtn.className = 'button move-down-btn';
        moveDownBtn.textContent = '↓下移';

        moveUpBtn.addEventListener('click', function() {
            moveRowUp(row, inlineGroup);
        });

        moveDownBtn.addEventListener('click', function() {
            moveRowDown(row, inlineGroup);
        });

        const actionCell = row.querySelector('td.field-edit_link, td:last-child');
        if (actionCell) {
            actionCell.appendChild(moveUpBtn);
            actionCell.appendChild(moveDownBtn);
        }
    }

    function moveRowUp(row, inlineGroup) {
        const tbody = inlineGroup.querySelector('tbody');
        const prevRow = row.previousElementSibling;

        if (prevRow && prevRow.tagName === 'TR' && !prevRow.classList.contains('empty-form')) {
            // 交换POSITION值
            swapPosition(row, prevRow);
            tbody.insertBefore(row, prevRow);
        }
    }

    function moveRowDown(row, inlineGroup) {
        const tbody = inlineGroup.querySelector('tbody');
        const nextRow = row.nextElementSibling;

        if (nextRow && nextRow.tagName === 'TR' && !nextRow.classList.contains('empty-form')) {
            // 交换POSITION值
            swapPosition(row, nextRow);
            tbody.insertBefore(nextRow, row);
        }
    }

    function swapPosition(row1, row2) {
        const pos1Input = row1.querySelector('input[name$="-POSITION"], input[name$="-ORDER"]');
        const pos2Input = row2.querySelector('input[name$="-POSITION"], input[name$="-ORDER"]');

        if (pos1Input && pos2Input) {
            const temp = pos1Input.value;
            pos1Input.value = pos2Input.value;
            pos2Input.value = temp;
        }
    }

})();
