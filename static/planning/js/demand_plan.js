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
    
    if (!window.RowOperations.canMoveUp(index)) {
        return;
    }
    
    var expandRow = row.nextElementSibling;
    var prevRow = row.previousElementSibling;
    // 跳过展开行找到上一个 item-row
    while (prevRow && prevRow.classList.contains('expand-row')) {
        prevRow = prevRow.previousElementSibling;
    }
    if (prevRow) {
        var prevExpandRow = prevRow.nextElementSibling;
        // 在 prevRow 之前插入当前行和展开行
        row.parentNode.insertBefore(row, prevRow);
        if (expandRow && expandRow.classList.contains('expand-row')) {
            row.parentNode.insertBefore(expandRow, row.nextSibling);
        }
        renumberRows();
    }
}

function moveRowDown(btn) {
    var row = btn.closest('tr');
    var tbody = row.closest('tbody');
    var rows = Array.from(tbody.querySelectorAll('.item-row'));
    var index = rows.indexOf(row);
    
    if (!window.RowOperations.canMoveDown(index, rows.length)) {
        return;
    }
    
    var expandRow = row.nextElementSibling;
    var nextRow = expandRow && expandRow.classList.contains('expand-row') ? expandRow.nextElementSibling : row.nextElementSibling;
    // 跳过展开行找到下一个 item-row
    while (nextRow && nextRow.classList.contains('expand-row')) {
        nextRow = nextRow.nextElementSibling;
    }
    if (nextRow) {
        var nextExpandRow = nextRow.nextElementSibling;
        // 在 nextExpandRow 之后（或 nextRow 之后）插入当前行和展开行
        var insertBefore = (nextExpandRow && nextExpandRow.classList.contains('expand-row')) ? nextExpandRow.nextSibling : nextRow.nextSibling;
        if (insertBefore) {
            row.parentNode.insertBefore(row, insertBefore);
        } else {
            row.parentNode.appendChild(row);
        }
        if (expandRow && expandRow.classList.contains('expand-row')) {
            row.parentNode.insertBefore(expandRow, row.nextSibling);
        }
        renumberRows();
    }
}

function deleteRow(btn) {
    var tbody = btn.closest('tbody');
    var rows = Array.from(tbody.querySelectorAll('.item-row'));
    
    if (!window.RowOperations.canDelete(rows)) {
        alert('至少保留一行');
        return;
    }
    
    var row = btn.closest('tr');
    var index = rows.indexOf(row);
    var expandRow = row.nextElementSibling;
    
    // 检查行是否为空
    var matId = row.querySelector('input[name="material_id"]');
    var qtyInput = row.querySelector('input[name="item_qty"]');
    var rowData = {
        materialId: matId ? matId.value : '',
        quantity: qtyInput ? qtyInput.value : ''
    };
    
    // 如果行有内容，需要确认删除
    if (!window.RowOperations.isRowEmpty(rowData)) {
        if (!confirm('确定删除此行？')) return;
    }
    
    row.remove();
    if (expandRow && expandRow.classList.contains('expand-row')) {
        expandRow.remove();
    }
    renumberRows();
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
    syncPressurePipeState();
});
