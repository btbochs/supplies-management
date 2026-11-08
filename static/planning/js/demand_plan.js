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
    var tbody = row.closest('tbody');
    var template = document.getElementById('empty-row-template');
    var newRow = template.content.cloneNode(true).querySelector('tr');
    var gradeOpts = getGradeOptions();
    var gradeSel = newRow.querySelector('.grade-select');
    if (gradeSel && gradeOpts) {
        gradeSel.innerHTML = gradeOpts;
    }
    if (row.nextSibling) {
        tbody.insertBefore(newRow, row.nextSibling);
    } else {
        tbody.appendChild(newRow);
    }
    renumberRows();
    
    // 初始化新行的搜索和图标功能
    if (typeof initMaterialSearch === 'function' && typeof initMaterialIcons === 'function') {
        var searchInput = newRow.querySelector('input[name="material_search"]');
        if (searchInput) {
            initMaterialSearch(searchInput, newRow);
        }
        var container = document.getElementById('demand-plan-edit');
        var canEdit = container && container.dataset.canEdit === 'true';
        initMaterialIcons(newRow, canEdit);
    }
}

function moveRowUp(btn) {
    var row = btn.closest('tr');
    var prev = row.previousElementSibling;
    if (prev) {
        row.parentNode.insertBefore(row, prev);
        renumberRows();
    }
}

function moveRowDown(btn) {
    var row = btn.closest('tr');
    var next = row.nextElementSibling;
    if (next) {
        row.parentNode.insertBefore(next, row);
        renumberRows();
    }
}

function deleteRow(btn) {
    var tbody = btn.closest('tbody');
    var rows = tbody.querySelectorAll('.item-row');
    if (rows.length <= 1) {
        alert('至少保留一行');
        return;
    }
    var row = btn.closest('tr');
    var matId = row.querySelector('input[name="material_id"]');
    var qtyInput = row.querySelector('input[name="item_qty"]');
    var hasContent = (matId && matId.value) || (qtyInput && qtyInput.value);
    if (hasContent) {
        if (!confirm('确定删除此行？')) return;
    }
    row.remove();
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
        gradeSel.disabled = !isYes;
        if (!isYes) gradeSel.value = '';
    }
    if (hidden) hidden.value = isYes ? 'true' : 'false';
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

document.addEventListener('DOMContentLoaded', function () {
    renumberRows();
});
