function setToday(btn) {
    var input = btn.parentElement.querySelector('input[type="date"]');
    var today = new Date();
    var y = today.getFullYear();
    var m = String(today.getMonth() + 1).padStart(2, '0');
    var d = String(today.getDate()).padStart(2, '0');
    input.value = y + '-' + m + '-' + d;
}

function getGradeOptions() {
    var tpl = document.getElementById('grade-options-template');
    if (tpl) return tpl.innerHTML;
    var row = document.querySelector('#items-tbody .item-row');
    if (!row) return '';
    var sel = row.querySelector('.grade-select');
    if (!sel) return '';
    return sel.innerHTML;
}

function insertRowBelow(btn) {
    var row = btn.closest('tr');
    var expandRow = row.nextElementSibling;
    var tbody = row.closest('tbody');
    var rows = Array.from(tbody.querySelectorAll('.item-row'));
    var currentIndex = rows.indexOf(row);
    
    // 使用纯逻辑函数计算新行位置
    var newRowIndex = window.RowOperations.getNewRowIndexAfterInsertBelow(currentIndex);
    
    var template = document.getElementById('empty-row-template');
    var fragment = template.content.cloneNode(true);
    var newRows = fragment.querySelectorAll('tr');
    var newRow = newRows[0];
    var newExpandRow = newRows[1];
    
    var gradeOpts = getGradeOptions();
    var gradeSel = newRow.querySelector('.grade-select');
    if (gradeSel && gradeOpts) {
        gradeSel.innerHTML = gradeOpts;
    }
    
    // 在指定位置插入新行（总是在当前行的展开行之后）
    if (expandRow && expandRow.nextSibling) {
        tbody.insertBefore(newRow, expandRow.nextSibling);
        tbody.insertBefore(newExpandRow, newRow.nextSibling);
    } else if (expandRow) {
        tbody.appendChild(newRow);
        tbody.appendChild(newExpandRow);
    } else {
        if (row.nextSibling) {
            tbody.insertBefore(newRow, row.nextSibling);
        } else {
            tbody.appendChild(newRow);
        }
        tbody.appendChild(newExpandRow);
    }
    
    renumberRows();
    updateDeleteButtons();
    updateMoveButtons();
    syncPressurePipeState();
    
    // 初始化新行的搜索功能
    var searchInput = newRow.querySelector('input[name="material_search"]');
    if (searchInput && typeof initMaterialSearch === 'function') {
        initMaterialSearch(searchInput, newRow);
    }
}

function moveRowUp(btn) {
    var row = btn.closest('tr');
    var tbody = row.closest('tbody');
    var rows = Array.from(tbody.querySelectorAll('.item-row'));
    var index = rows.indexOf(row);
    
    // 使用纯逻辑函数计算新顺序
    var newOrder = window.RowOperations.getNewOrderAfterMoveUp(index);
    if (!newOrder) {
        return; // 不能上移（第一行）
    }
    
    var [currentIndex, newIndex] = newOrder;
    var targetRow = rows[newIndex];
    
    // DOM 操作：在目标行之前插入当前行
    var expandRow = row.nextElementSibling;
    tbody.insertBefore(row, targetRow);
    if (expandRow && expandRow.classList.contains('expand-row')) {
        tbody.insertBefore(expandRow, row.nextSibling);
    }
    renumberRows();
    updateDeleteButtons();
    updateMoveButtons();
}

function moveRowDown(btn) {
    var row = btn.closest('tr');
    var tbody = row.closest('tbody');
    var rows = Array.from(tbody.querySelectorAll('.item-row'));
    var index = rows.indexOf(row);
    
    // 使用纯逻辑函数计算新顺序
    var newOrder = window.RowOperations.getNewOrderAfterMoveDown(index, rows.length);
    if (!newOrder) {
        return; // 不能下移（最后一行）
    }
    
    var [currentIndex, newIndex] = newOrder;
    var targetRow = rows[newIndex];
    var targetExpandRow = targetRow.nextElementSibling;
    
    // DOM 操作：在目标行的展开行之后插入当前行
    var expandRow = row.nextElementSibling;
    var insertBefore = (targetExpandRow && targetExpandRow.classList.contains('expand-row')) ? targetExpandRow.nextSibling : targetRow.nextSibling;
    
    if (insertBefore) {
        tbody.insertBefore(row, insertBefore);
    } else {
        tbody.appendChild(row);
    }
    if (expandRow && expandRow.classList.contains('expand-row')) {
        tbody.insertBefore(expandRow, row.nextSibling);
    }
    renumberRows();
    updateDeleteButtons();
    updateMoveButtons();
}

function deleteRow(btn) {
    var tbody = btn.closest('tbody');
    var rows = Array.from(tbody.querySelectorAll('.item-row'));
    
    var row = btn.closest('tr');
    var index = rows.indexOf(row);
    var expandRow = row.nextElementSibling;
    
    // 构造 rowsData 数组供 canDelete 使用
    var rowsData = rows.map(function(r) {
        var matId = r.querySelector('input[name="material_id"]');
        var qtyInput = r.querySelector('input[name="item_qty"]');
        return {
            materialId: matId ? matId.value : '',
            quantity: qtyInput ? qtyInput.value : ''
        };
    });
    
    // 检查行是否为空
    var matId = row.querySelector('input[name="material_id"]');
    var qtyInput = row.querySelector('input[name="item_qty"]');
    var rowData = {
        materialId: matId ? matId.value : '',
        quantity: qtyInput ? qtyInput.value : ''
    };
    
    // 检查是否可以删除
    if (!window.RowOperations.canDelete(rowsData, index)) {
        return;
    }
    
    // 如果行有内容，需要确认删除
    if (!window.RowOperations.isRowEmpty(rowData)) {
        if (!confirm('确定删除此行？')) return;
    }
    
    // 如果只剩一行且有内容，清空该行而不是删除
    if (rows.length === 1) {
        // 清空所有输入字段
        var inputs = row.querySelectorAll('input[type="text"], input[type="number"], input[type="date"], input[type="hidden"], select, textarea');
        inputs.forEach(function(input) {
            if (input.type === 'checkbox' || input.type === 'radio') {
                input.checked = false;
            } else {
                input.value = '';
            }
        });
        // 重置压力管道为"否"
        var pressureRadio = row.querySelector('input[type="radio"][value="false"]');
        if (pressureRadio) {
            pressureRadio.checked = true;
        }
        // 清空展开行的字段
        if (expandRow && expandRow.classList.contains('expand-row')) {
            var expandInputs = expandRow.querySelectorAll('textarea');
            expandInputs.forEach(function(input) {
                input.value = '';
            });
        }
    } else {
        // 多行时直接删除
        row.remove();
        if (expandRow && expandRow.classList.contains('expand-row')) {
            expandRow.remove();
        }
    }
    renumberRows();
    updateDeleteButtons();
    updateMoveButtons();
}

function updateDeleteButtons() {
    var tbody = document.querySelector('#items-tbody');
    if (!tbody) return;
    
    var rows = Array.from(tbody.querySelectorAll('.item-row'));
    
    // 构造 rowData 数组供 canDelete 使用
    var rowsData = rows.map(function(row) {
        var matId = row.querySelector('input[name="material_id"]');
        var qtyInput = row.querySelector('input[name="item_qty"]');
        return {
            materialId: matId ? matId.value : '',
            quantity: qtyInput ? qtyInput.value : ''
        };
    });
    
    rows.forEach(function(row, index) {
        // 根据 canDelete 的结果设置按钮状态
        var canDelete = window.RowOperations.canDelete(rowsData, index);
        var deleteBtn = row.querySelector('.delete-row-btn');
        if (deleteBtn) {
            deleteBtn.disabled = !canDelete;
            deleteBtn.style.opacity = canDelete ? '1' : '0.3';
            deleteBtn.style.cursor = canDelete ? 'pointer' : 'not-allowed';
        }
    });
}

function updateMoveButtons() {
    var tbody = document.querySelector('#items-tbody');
    if (!tbody) return;
    
    var rows = Array.from(tbody.querySelectorAll('.item-row'));
    var rowCount = rows.length;
    
    rows.forEach(function(row, index) {
        var canMoveUp = window.RowOperations.canMoveUp(index);
        var canMoveDown = window.RowOperations.canMoveDown(index, rowCount);
        
        var moveUpBtn = row.querySelector('.move-up-btn');
        var moveDownBtn = row.querySelector('.move-down-btn');
        
        if (moveUpBtn) {
            moveUpBtn.disabled = !canMoveUp;
            moveUpBtn.style.opacity = canMoveUp ? '1' : '0.3';
            moveUpBtn.style.cursor = canMoveUp ? 'pointer' : 'not-allowed';
        }
        
        if (moveDownBtn) {
            moveDownBtn.disabled = !canMoveDown;
            moveDownBtn.style.opacity = canMoveDown ? '1' : '0.3';
            moveDownBtn.style.cursor = canMoveDown ? 'pointer' : 'not-allowed';
        }
    });
}

function renumberRows() {
    var rows = document.querySelectorAll('#items-tbody .item-row');
    rows.forEach(function (row, i) {
        var cell = row.querySelector('.col-line-no');
        if (cell) cell.textContent = i + 1;
    });
    fixRadioNames();
}

function fixRadioNames() {
    var rows = document.querySelectorAll('#items-tbody .item-row');
    rows.forEach(function (row, i) {
        var radios = row.querySelectorAll('input[type="radio"]');
        radios.forEach(function (r) {
            r.name = 'item_is_pressure_pipe__' + i;
        });
    });
}

function togglePressurePipe(radio) {
    var row = radio.closest('tr');
    var gradeSel = row.querySelector('.grade-select');
    var hidden = row.querySelector('.pp-hidden');
    var isYes = radio.value === 'true';
    
    if (gradeSel) {
        // 使用纯逻辑函数判断是否应该启用等级选择器
        var shouldEnable = window.PressurePipe.shouldEnableGrade(isYes);
        gradeSel.disabled = !shouldEnable;
        
        // 使用纯逻辑函数判断是否应该清空等级
        var clearResult = window.PressurePipe.shouldClearGrade(isYes, gradeSel.value);
        if (clearResult.shouldClear) {
            gradeSel.value = clearResult.newGrade;
            // 清空所需资料
            var expandRow = row.nextElementSibling;
            if (expandRow && expandRow.classList.contains('expand-row')) {
                var docsTextarea = expandRow.querySelector('textarea[name="item_required_documents_note"]');
                if (docsTextarea) {
                    docsTextarea.value = '';
                }
            }
        }
    }
    if (hidden) hidden.value = isYes ? 'true' : 'false';
}

function onGradeChange(select) {
    var row = select.closest('tr');
    var selectedOption = select.options[select.selectedIndex];
    var docs = selectedOption.getAttribute('data-docs') || '';
    
    // 找到展开行的所需资料文本框
    var expandRow = row.nextElementSibling;
    if (expandRow && expandRow.classList.contains('expand-row')) {
        var docsTextarea = expandRow.querySelector('textarea[name="item_required_documents_note"]');
        if (docsTextarea) {
            docsTextarea.value = docs;
        }
    }
}

function toggleRowExpand(btn) {
    var row = btn.closest('tr');
    var expandRow = row.nextElementSibling;
    if (expandRow && expandRow.classList.contains('expand-row')) {
        var isHidden = expandRow.style.display === 'none';
        expandRow.style.display = isHidden ? 'table-row' : 'none';
        btn.textContent = isHidden ? '▾' : '▸';
        btn.title = isHidden ? '收起详情' : '展开详情';
    }
}

function onMaterialSelect(sel) {
    var row = sel.closest('tr');
    var unitInput = row.querySelector('input[name="item_unit"]');
    var option = sel.options[sel.selectedIndex];
    if (unitInput && option && option.value) {
        unitInput.value = option.getAttribute('data-unit') || '';
    } else if (unitInput) {
        unitInput.value = '';
    }
}

function syncPressurePipeState() {
    var rows = document.querySelectorAll('#items-tbody .item-row');
    rows.forEach(function (row) {
        var hidden = row.querySelector('.pp-hidden');
        if (!hidden) return;
        var isYes = hidden.value === 'true';
        var radios = row.querySelectorAll('input[type="radio"]');
        radios.forEach(function (r) {
            r.checked = (r.value === hidden.value);
        });
        var gradeSel = row.querySelector('.grade-select');
        if (gradeSel) {
            // 使用纯逻辑函数判断是否应该启用等级选择器
            var shouldEnable = window.PressurePipe.shouldEnableGrade(isYes);
            gradeSel.disabled = !shouldEnable;
            
            // 使用纯逻辑函数判断是否应该清空等级
            var clearResult = window.PressurePipe.shouldClearGrade(isYes, gradeSel.value);
            if (clearResult.shouldClear) {
                gradeSel.value = clearResult.newGrade;
            }
        }
    });
}

document.addEventListener('DOMContentLoaded', function () {
    renumberRows();
    updateDeleteButtons();
    updateMoveButtons();
    syncPressurePipeState();
});
