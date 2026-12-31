/**
 * T4: 需求计划导入预览页交互
 *
 * 纯函数（可在 Node.js 中测试）：
 *   computeRowStatus, computeSummary, canConfirm, formatMaterialDisplay
 *
 * DOM 操作（jsdom 测试）：
 *   initImportPreview 及事件处理
 */

// ===== 纯函数 =====

function computeRowStatus(rd) {
    if (rd.isExcluded) return 'excluded';
    if (rd.hasErrors) return 'error';
    if (rd.matchStatus === 'needs_selection') {
        if (!rd.hasSelection) return 'needs_selection';
    }
    if (rd.matchStatus === 'needs_unit_selection') {
        if (!rd.hasUnitSelection) return 'needs_selection';
    }
    if (rd.matchStatus === 'unmatched') {
        if (!rd.hasSelection) return 'unmatched';
    }
    if (rd.matchStatus === 'will_generate') {
        if (!rd.hasSelection && !rd.genConfirmed) return 'will_generate';
    }
    if (rd.needsQtyConfirm && !rd.qtyFilled) return 'needs_qty_confirm';
    if (rd.needsQtyFix && !rd.qtyFixFilled) return 'needs_qty_fix';
    if (rd.needsDateFix && !rd.dateFilled) return 'needs_date_fix';
    if (rd.needsPpFix && !rd.ppFixFilled) return 'needs_pp_fix';
    return 'processed';
}

function computeSummary(rowStatuses, rowWarningFlags) {
    var r = { total: rowStatuses.length, matched: 0, needsSelection: 0, unmatched: 0, willGenerate: 0, errors: 0, warnings: 0, excluded: 0, needsQtyConfirm: 0, needsFix: 0 };
    for (var i = 0; i < rowStatuses.length; i++) {
        var s = rowStatuses[i];
        if (s === 'processed') r.matched++;
        else if (s === 'needs_selection') r.needsSelection++;
        else if (s === 'unmatched') r.unmatched++;
        else if (s === 'will_generate') r.willGenerate++;
        else if (s === 'error') r.errors++;
        else if (s === 'excluded') r.excluded++;
        else if (s === 'needs_qty_confirm') r.needsQtyConfirm++;
        else if (s === 'needs_date_fix' || s === 'needs_qty_fix' || s === 'needs_pp_fix') r.needsFix++;
    }
    if (rowWarningFlags) {
        for (var j = 0; j < rowWarningFlags.length; j++) {
            if (rowWarningFlags[j]) r.warnings++;
        }
    }
    return r;
}

function canConfirm(summary, opts) {
    opts = opts || {};
    if (opts.hasDuplicate && !opts.duplicateConfirmed) {
        return { ok: false, message: '请勾选"确认重复导入"' };
    }
    if (summary.needsSelection > 0) {
        return { ok: false, message: '还有 ' + summary.needsSelection + ' 行需选择物资或单位' };
    }
    if (summary.unmatched > 0) {
        return { ok: false, message: '还有 ' + summary.unmatched + ' 行未匹配物资，请选择或排除' };
    }
    if (summary.willGenerate > 0) {
        return { ok: false, message: '还有 ' + summary.willGenerate + ' 行将生成新物资，请勾选"确认生成"或排除' };
    }
    if (summary.errors > 0) {
        return { ok: false, message: '有 ' + summary.errors + ' 行错误，请排除后再确认' };
    }
    if (summary.needsQtyConfirm > 0) {
        return { ok: false, message: '还有 ' + summary.needsQtyConfirm + ' 行需确认数量' };
    }
    if (summary.needsFix > 0) {
        return { ok: false, message: '还有 ' + summary.needsFix + ' 行需修正' };
    }
    return { ok: true, message: '' };
}

function ipDebounce(func, wait) {
    var timeout;
    return function () {
        var args = arguments;
        var ctx = this;
        clearTimeout(timeout);
        timeout = setTimeout(function () { func.apply(ctx, args); }, wait);
    };
}

function escapeIp(text) {
    if (!text) return '';
    var map = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;' };
    return String(text).replace(/[&<>"']/g, function (m) { return map[m]; });
}

// ===== DOM 操作（所有函数接受可选 doc 参数） =====

function getRowData(tr) {
    var ms = tr.getAttribute('data-match-status') || '';
    var he = tr.getAttribute('data-has-errors') === '1';
    var hw = tr.getAttribute('data-has-warnings') === '1';
    var er = tr.getAttribute('data-excel-row');
    var cb = tr.querySelector('.exclude-checkbox');
    var ex = cb ? cb.checked : false;
    var hs = false;
    var si = tr.querySelector('.selection-input');
    if (si && si.value !== '') hs = true;
    var ns = tr.querySelector('.needs-selection');
    if (ns && ns.value !== '') hs = true;
    var hus = false;
    var us = tr.querySelector('.unit-selection');
    if (us && us.value !== '') hus = true;
    var needsQtyConfirm = tr.getAttribute('data-needs-qty-confirm') === '1';
    var qtyFilled = false;
    var qi = tr.querySelector('.qty-confirm-input');
    if (qi && qi.value !== '' && parseFloat(qi.value) > 0) qtyFilled = true;
    var needsDateFix = tr.getAttribute('data-needs-date-fix') === '1';
    var dateFilled = false;
    var di = tr.querySelector('.date-fix-input');
    if (di && di.value !== '') dateFilled = true;
    var needsQtyFix = tr.getAttribute('data-needs-qty-fix') === '1';
    var qtyFixFilled = false;
    var qfi = tr.querySelector('.qty-fix-input');
    if (qfi && qfi.value !== '' && parseFloat(qfi.value) > 0) qtyFixFilled = true;
    if (qtyFilled || qtyFixFilled) { qtyFilled = true; qtyFixFilled = true; }
    var needsPpFix = tr.getAttribute('data-needs-pp-fix') === '1';
    var ppFixFilled = false;
    if (needsPpFix) {
        var ppYes = tr.querySelector('.pp-radio[value="是"]');
        var ppNo = tr.querySelector('.pp-radio[value="否"]');
        var ppVal = (ppNo && ppNo.checked) ? '否' : (ppYes && ppYes.checked) ? '是' : '';
        if (ppVal === '否') {
            ppFixFilled = true;
        } else if (ppVal === '是') {
            var gradeSelect = tr.querySelector('.pp-grade-select');
            if (gradeSelect && gradeSelect.value !== '') ppFixFilled = true;
        }
    }
    var genCb = tr.querySelector('.gen-confirm-checkbox');
    var genConfirmed = genCb ? genCb.checked : false;
    return { matchStatus: ms, hasErrors: he, hasWarnings: hw, isExcluded: ex, hasSelection: hs, hasUnitSelection: hus, needsQtyConfirm: needsQtyConfirm, qtyFilled: qtyFilled, needsDateFix: needsDateFix, dateFilled: dateFilled, needsQtyFix: needsQtyFix, qtyFixFilled: qtyFixFilled, needsPpFix: needsPpFix, ppFixFilled: ppFixFilled, genConfirmed: genConfirmed, excelRow: er };
}

function refreshRowVisuals(tr) {
    var rd = getRowData(tr);
    var status = computeRowStatus(rd);
    var er = rd.excelRow;
    var badge = (tr.ownerDocument || document).getElementById('status-' + er);
    if (badge) {
        badge.className = 'badge status-badge';
        if (status === 'processed') { badge.classList.add('bg-success'); badge.textContent = '已处理'; }
        else if (status === 'needs_selection') { badge.classList.add('bg-warning', 'text-dark'); badge.textContent = '需选择'; }
        else if (status === 'unmatched') { badge.classList.add('bg-danger'); badge.textContent = '未匹配'; }
        else if (status === 'will_generate') { badge.classList.add('bg-info', 'text-dark'); badge.textContent = '将生成'; }
        else if (status === 'error') { badge.classList.add('bg-danger'); badge.textContent = '错误'; }
        else if (status === 'excluded') { badge.classList.add('bg-dark'); badge.textContent = '已排除'; }
        else if (status === 'needs_qty_confirm') { badge.classList.add('bg-warning', 'text-dark'); badge.textContent = '需确认数量'; }
        else if (status === 'needs_date_fix' || status === 'needs_qty_fix' || status === 'needs_pp_fix') { badge.classList.add('bg-warning', 'text-dark'); badge.textContent = '需修正'; }
    }
    tr.classList.remove('row-needs-action', 'row-error', 'row-excluded', 'table-warning', 'table-danger');
    tr.style.removeProperty('opacity');
    if (status === 'error' || status === 'unmatched') tr.classList.add('row-error');
    else if (status === 'needs_selection' || status === 'will_generate' || status === 'needs_qty_confirm' || status === 'needs_date_fix' || status === 'needs_qty_fix' || status === 'needs_pp_fix') tr.classList.add('row-needs-action');
    else if (status === 'excluded') tr.classList.add('row-excluded');
}

function updateSummary(summary, doc) {
    doc = doc || document;
    var pairs = [
        ['cnt-total', summary.total], ['cnt-matched', summary.matched],
        ['cnt-needs-selection', summary.needsSelection], ['cnt-unmatched', summary.unmatched],
        ['cnt-will-generate', summary.willGenerate],
        ['cnt-errors', summary.errors], ['cnt-warnings', summary.warnings],
        ['cnt-excluded', summary.excluded], ['cnt-needs-qty-confirm', summary.needsQtyConfirm],
        ['cnt-needs-fix', summary.needsFix],
    ];
    pairs.forEach(function (p) {
        var el = doc.getElementById(p[0]);
        if (el) el.textContent = p[1];
    });
}

function updateConfirmButton(doc) {
    doc = doc || document;
    var rows = doc.querySelectorAll('.import-row');
    var statuses = [];
    var warnings = [];
    rows.forEach(function (tr) {
        var rd = getRowData(tr);
        statuses.push(computeRowStatus(rd));
        warnings.push(rd.hasWarnings);
    });
    var summary = computeSummary(statuses, warnings);
    updateSummary(summary, doc);
    var cfg = typeof IMPORT_PREVIEW_CONFIG !== 'undefined' ? IMPORT_PREVIEW_CONFIG : {};
    var dupCb = doc.getElementById('confirm-duplicate-checkbox');
    var dupConfirmed = dupCb ? dupCb.checked : false;
    var check = canConfirm(summary, { hasDuplicate: !!cfg.hasDuplicate, duplicateConfirmed: dupConfirmed });
    var btn = doc.getElementById('confirm-btn');
    var hint = doc.getElementById('confirm-hint');
    if (btn) { btn.disabled = !check.ok; btn.title = check.ok ? '' : check.message; }
    if (hint) { hint.textContent = check.ok ? '' : check.message; hint.style.display = check.ok ? 'none' : ''; }
    return summary;
}

function refreshAll(doc) {
    doc = doc || document;
    doc.querySelectorAll('.import-row').forEach(function (tr) { refreshRowVisuals(tr); });
    updateConfirmButton(doc);
}

// ===== 搜索下拉 =====

var _sr = [];
var _si = -1;
var _sd = null;
var _sinp = null;

function showSearchDropdown(inputEl, results, doc, error) {
    doc = doc || document;
    var row = inputEl.getAttribute('data-row');
    var dd = doc.querySelector('.unmatched-dropdown[data-row="' + row + '"]');
    if (!dd) return;
    _sd = dd; _sinp = inputEl; _sr = results; _si = -1;
    if (error) {
        dd.innerHTML = '<div class="search-error-msg" style="padding:6px 10px;color:#c0392b;background:white;">搜索请求失败，请稍后重试</div>';
        dd.style.display = 'block';
        return;
    }
    if (!results || results.length === 0) {
        dd.innerHTML = '<div style="padding:6px 10px;color:#999;background:white;">没有找到匹配的物资</div>';
        dd.style.display = 'block';
        return;
    }
    dd.innerHTML = results.map(function (item, idx) {
        var displayText = formatMaterialDisplay({ code: item.code, name: item.name, spec: item.spec, texture: item.texture, pressure: item.pressure, standard: item.standard });
        var aliasPart = item.alias_hint ? ' <span style="color:#e67e22;font-size:0.85em;">' + item.alias_hint + '</span>' : '';
        return '<div class="ip-search-item" data-index="' + idx + '" data-id="' + item.id +
            '" style="padding:6px 10px;cursor:pointer;border-bottom:1px solid #eee;background:white;color:black;">' +
            escapeIp(displayText) + aliasPart + '</div>';
    }).join('');
    dd.style.display = 'block';
    dd.querySelectorAll('.ip-search-item').forEach(function (el) {
        el.addEventListener('click', function () {
            selectSearchResult(parseInt(el.getAttribute('data-index'), 10), doc);
        });
        el.addEventListener('mouseenter', function () {
            _si = parseInt(el.getAttribute('data-index'), 10);
            highlightSearchItem();
        });
    });
}

function hideSearchDropdown() {
    if (_sd) _sd.style.display = 'none';
    _sd = null; _sinp = null; _sr = []; _si = -1;
}

function highlightSearchItem() {
    if (!_sd) return;
    _sd.querySelectorAll('.ip-search-item').forEach(function (el, idx) {
        el.style.background = idx === _si ? '#e3f2fd' : 'white';
        el.style.color = 'black';
    });
}

function selectSearchResult(index, doc) {
    doc = doc || document;
    if (index < 0 || index >= _sr.length || !_sinp) return;
    var item = _sr[index];
    var row = _sinp.getAttribute('data-row');
    applyUnmatchedSelection(row, item, doc);
    hideSearchDropdown();
}

function applyUnmatchedSelection(row, material, doc) {
    doc = doc || document;
    var container = doc.querySelector('.unmatched-container[data-row="' + row + '"]');
    if (!container) return;
    var hi = container.querySelector('.unmatched-input');
    if (hi) hi.value = material.id;
    var sa = container.querySelector('.unmatched-search-area');
    var sel = container.querySelector('.unmatched-selected-area');
    var disp = container.querySelector('.unmatched-selected-display');
    if (sa) sa.style.display = 'none';
    if (sel) sel.style.display = '';
    if (disp) disp.textContent = formatMaterialDisplay({ code: material.code, name: material.name, spec: material.spec, texture: material.texture, pressure: material.pressure, standard: material.standard });
    var tr = doc.getElementById('row-' + row);
    if (tr) {
        refreshRowVisuals(tr);
        updateConfirmButton(doc);
        onMaterialSelected(tr, material.id, doc);
    }
}

function clearUnmatchedSelection(row, doc) {
    doc = doc || document;
    var container = doc.querySelector('.unmatched-container[data-row="' + row + '"]');
    if (!container) return;
    var hi = container.querySelector('.unmatched-input');
    if (hi) hi.value = '';
    var sa = container.querySelector('.unmatched-search-area');
    var sel = container.querySelector('.unmatched-selected-area');
    var si = container.querySelector('.unmatched-search-input');
    if (sa) sa.style.display = '';
    if (sel) sel.style.display = 'none';
    if (si) si.value = '';
    var rtEl = doc.querySelector('.remark-trace-display[data-row="' + row + '"]');
    if (rtEl) rtEl.innerHTML = '';
    var tr = doc.getElementById('row-' + row);
    if (tr) { refreshRowVisuals(tr); updateConfirmButton(doc); }
}

function applyGeneratedToRow(row, material, doc) {
    doc = doc || document;
    var tr = doc.getElementById('row-' + row);
    if (!tr) return;
    var ms = tr.getAttribute('data-match-status');
    if (ms === 'unmatched') {
        applyUnmatchedSelection(row, material, doc);
        return;
    }
    if (ms === 'needs_selection') {
        var sel = tr.querySelector('.needs-selection');
        if (sel) {
            var opt = doc.createElement('option');
            opt.value = material.id;
            opt.textContent = material.display || formatMaterialDisplay(material);
            opt.selected = true;
            sel.appendChild(opt);
            sel.value = String(material.id);
        }
        refreshRowVisuals(tr);
        updateConfirmButton(doc);
        onMaterialSelected(tr, material.id, doc);
        return;
    }
    if (ms === 'will_generate') {
        var container = tr.querySelector('.will-generate-container');
        var hidden = tr.querySelector('.gen-selection-input');
        if (hidden) hidden.value = material.id;
        var cb = tr.querySelector('.gen-confirm-checkbox');
        if (cb) cb.checked = false;
        var confirmArea = container ? container.querySelector('.gen-confirm-area') : null;
        var selectedArea = container ? container.querySelector('.gen-selected-area') : null;
        var display = container ? container.querySelector('.gen-selected-display') : null;
        if (confirmArea) confirmArea.style.display = 'none';
        if (selectedArea) selectedArea.style.display = '';
        if (display) display.textContent = (material.display || formatMaterialDisplay(material)) + '（已生成并选中）';
        refreshRowVisuals(tr);
        updateConfirmButton(doc);
        onMaterialSelected(tr, material.id, doc);
    }
}

function openGenerateForRow(row, doc) {
    doc = doc || document;
    if (typeof window.MaterialGenerate === 'undefined' || !window.MaterialGenerate.open) {
        showError('生成弹窗不可用，请刷新页面或联系管理员', doc);
        return;
    }
    window.MaterialGenerate.open({
        onSelected: function (material) { applyGeneratedToRow(row, material, doc); }
    });
}

function fetchSearchResults(query, callback) {
    var cfg = typeof IMPORT_PREVIEW_CONFIG !== 'undefined' ? IMPORT_PREVIEW_CONFIG : {};
    var url = (cfg.searchApiUrl || '/planning/api/material-search/') + '?q=' + encodeURIComponent(query);
    fetch(url).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
    }).then(function (d) { callback(null, d); }).catch(function (e) { callback(e, []); });
}

function submitConfirmForm(form, callback) {
    var cfg = typeof IMPORT_PREVIEW_CONFIG !== 'undefined' ? IMPORT_PREVIEW_CONFIG : {};
    var url = cfg.confirmUrl || form.action;
    fetch(url, {
        method: 'POST', body: new FormData(form),
        headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' },
    }).then(function (r) {
        return r.json().then(function (d) { return { ok: r.ok, data: d, status: r.status }; });
    }).then(function (res) {
        if (!res) return;
        if (res.ok && res.data && res.data.ok) callback(null, res.data);
        else callback((res.data && res.data.error) || '导入失败，请重试', null);
    }).catch(function () {
        callback('服务器返回了异常内容，请重试或联系管理员', null);
    });
}

function showError(message, doc) {
    doc = doc || document;
    var c = doc.getElementById('import-error-container');
    var m = doc.getElementById('import-error-msg');
    if (c && m) {
        m.textContent = message;
        c.style.display = '';
        if (c.scrollIntoView) c.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
}

function fetchUnitHint(materialId, excelUnit, excelQty, callback) {
    var cfg = typeof IMPORT_PREVIEW_CONFIG !== 'undefined' ? IMPORT_PREVIEW_CONFIG : {};
    var url = (cfg.unitHintUrl || '/planning/api/import-unit-hint/')
        + '?material_id=' + encodeURIComponent(materialId)
        + '&excel_unit=' + encodeURIComponent(excelUnit || '')
        + '&excel_qty=' + encodeURIComponent(excelQty || '');
    fetch(url).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
    }).then(function (d) { callback(null, d); }).catch(function (e) { callback(e, null); });
}

function _updateRemarkTrace(tr, remarkTrace, doc) {
    doc = doc || document;
    var er = tr.getAttribute('data-excel-row');
    var el = doc.querySelector('.remark-trace-display[data-row="' + er + '"]');
    if (!el) return;
    var originalRemark = tr.getAttribute('data-original-remark') || '';
    var fullText = '';
    if (remarkTrace) {
        fullText = originalRemark ? (originalRemark + '；' + remarkTrace) : remarkTrace;
        el.innerHTML = '<br><small class="text-info" title="确认导入后将写入备注列">将写入备注：' + escapeIp(fullText) + '</small>';
    } else {
        el.innerHTML = '';
    }
}

function _bindQtyListeners(scope, doc) {
    doc = doc || document;
    scope.querySelectorAll('.qty-confirm-input').forEach(function (inp) {
        inp.addEventListener('input', function () {
            var tr = inp.closest('.import-row');
            if (tr) { refreshRowVisuals(tr); updateConfirmButton(doc); }
        });
    });
    scope.querySelectorAll('.apply-suggested-qty').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var row = btn.getAttribute('data-row');
            var suggested = btn.getAttribute('data-suggested');
            var tr = doc.getElementById('row-' + row);
            if (!tr) return;
            var inp = tr.querySelector('.qty-confirm-input');
            if (inp) {
                inp.value = suggested;
                refreshRowVisuals(tr);
                updateConfirmButton(doc);
            }
        });
    });
}

function applyUnitHint(tr, data, doc) {
    doc = doc || document;
    var unitCell = tr.querySelector('.unit-cell');
    if (!unitCell) return;
    var html = '';
    if (data.needs_qty_confirm) {
        var er = tr.getAttribute('data-excel-row');
        html += '<strong class="text-primary">' + escapeIp(data.registered_unit) + '</strong>';
        if (data.hint) {
            html += '<small class="text-info d-block">' + escapeIp(data.hint) + '</small>';
        }
        if (data.suggested_qty) {
            html += '<small class="text-muted d-block">建议数量：' + escapeIp(data.suggested_qty) + '</small>';
            html += '<button type="button" class="btn btn-sm btn-outline-primary mt-1 apply-suggested-qty" data-row="' + er + '" data-suggested="' + escapeIp(data.suggested_qty) + '">采用折算值</button>';
        }
        html += '<input type="number" name="qty_' + er + '" class="form-control form-control-sm mt-1 qty-confirm-input" data-row="' + er + '" step="0.0001" min="0.0001" placeholder="填写数量">';
        html += '<small class="text-warning d-block mt-1">已更换物资，请重新确认数量</small>';
        tr.setAttribute('data-needs-qty-confirm', '1');
    } else {
        html = escapeIp(data.registered_unit);
        tr.setAttribute('data-needs-qty-confirm', '0');
    }
    unitCell.innerHTML = html;

    _bindQtyListeners(unitCell, doc);

    _updateRemarkTrace(tr, data.remark_trace || '', doc);
}

function onMaterialSelected(tr, materialId, doc) {
    doc = doc || document;
    var excelUnit = tr.getAttribute('data-excel-unit') || '';
    var excelQty = tr.getAttribute('data-excel-qty') || '';
    fetchUnitHint(materialId, excelUnit, excelQty, function (err, data) {
        if (err) {
            showError('获取单位提示失败：' + err.message, doc);
            return;
        }
        applyUnitHint(tr, data, doc);
        refreshRowVisuals(tr);
        updateConfirmButton(doc);
    });
}

// ===== 初始化 =====

function initImportPreview(doc) {
    doc = doc || document;

    doc.querySelectorAll('.needs-selection').forEach(function (sel) {
        sel.addEventListener('change', function () {
            var tr = sel.closest('.import-row');
            if (tr) {
                refreshRowVisuals(tr);
                updateConfirmButton(doc);
                if (sel.value) {
                    onMaterialSelected(tr, sel.value, doc);
                } else {
                    var er = tr.getAttribute('data-excel-row');
                    var rtEl = doc.querySelector('.remark-trace-display[data-row="' + er + '"]');
                    if (rtEl) rtEl.innerHTML = '';
                }
            }
        });
    });

    doc.querySelectorAll('.unit-selection').forEach(function (sel) {
        sel.addEventListener('change', function () {
            var tr = sel.closest('.import-row');
            if (tr) { refreshRowVisuals(tr); updateConfirmButton(doc); }
        });
    });

    var dupCb = doc.getElementById('confirm-duplicate-checkbox');
    if (dupCb) {
        dupCb.addEventListener('change', function () {
            updateConfirmButton(doc);
        });
    }

    doc.querySelectorAll('.exclude-checkbox').forEach(function (cb) {
        cb.addEventListener('change', function () {
            var tr = cb.closest('.import-row');
            if (tr) { refreshRowVisuals(tr); updateConfirmButton(doc); }
        });
    });

    doc.querySelectorAll('.qty-confirm-input').forEach(function (inp) {
        inp.addEventListener('input', function () {
            var tr = inp.closest('.import-row');
            if (tr) { refreshRowVisuals(tr); updateConfirmButton(doc); }
        });
    });

    doc.querySelectorAll('.date-fix-input').forEach(function (inp) {
        inp.addEventListener('change', function () {
            var tr = inp.closest('.import-row');
            if (tr) { refreshRowVisuals(tr); updateConfirmButton(doc); }
        });
    });

    doc.querySelectorAll('.qty-fix-input').forEach(function (inp) {
        inp.addEventListener('input', function () {
            var tr = inp.closest('.import-row');
            if (tr) { refreshRowVisuals(tr); updateConfirmButton(doc); }
        });
    });

    doc.querySelectorAll('.pp-radio').forEach(function (radio) {
        radio.addEventListener('change', function () {
            var tr = radio.closest('.import-row');
            if (!tr) return;
            var gradeSelect = tr.querySelector('.pp-grade-select');
            var otherRadio = tr.querySelector('.pp-radio[value="' + (radio.value === '是' ? '否' : '是') + '"]');
            if (radio.checked && otherRadio) {
                otherRadio.checked = false;
            }
            if (radio.value === '是' && radio.checked) {
                if (gradeSelect) gradeSelect.disabled = false;
            } else if (radio.value === '否' && radio.checked) {
                if (gradeSelect) { gradeSelect.value = ''; gradeSelect.disabled = true; }
            }
            refreshRowVisuals(tr);
            updateConfirmButton(doc);
        });
    });

    doc.querySelectorAll('.pp-grade-select').forEach(function (sel) {
        sel.addEventListener('change', function () {
            var tr = sel.closest('.import-row');
            if (tr) { refreshRowVisuals(tr); updateConfirmButton(doc); }
        });
    });

    doc.querySelectorAll('.apply-suggested-qty').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var row = btn.getAttribute('data-row');
            var suggested = btn.getAttribute('data-suggested');
            var tr = doc.getElementById('row-' + row);
            if (!tr) return;
            var inp = tr.querySelector('.qty-confirm-input');
            if (inp) {
                inp.value = suggested;
                refreshRowVisuals(tr);
                updateConfirmButton(doc);
            }
        });
    });

    var applyAllBtn = doc.getElementById('apply-all-suggested-btn');
    if (applyAllBtn) {
        applyAllBtn.addEventListener('click', function () {
            doc.querySelectorAll('.import-row').forEach(function (tr) {
                if (tr.getAttribute('data-needs-qty-confirm') !== '1') return;
                var inp = tr.querySelector('.qty-confirm-input');
                if (!inp) return;
                var sugBtn = tr.querySelector('.apply-suggested-qty');
                if (sugBtn) {
                    inp.value = sugBtn.getAttribute('data-suggested');
                }
            });
            refreshAll(doc);
        });
    }

    doc.querySelectorAll('.unmatched-clear-btn').forEach(function (btn) {
        btn.addEventListener('click', function () { clearUnmatchedSelection(btn.getAttribute('data-row'), doc); });
    });

    // T5d 第 7 条：将生成新物资的行——确认生成勾选、全部确认生成、从品种生成弹窗
    doc.querySelectorAll('.gen-confirm-checkbox').forEach(function (cb) {
        cb.addEventListener('change', function () {
            var tr = cb.closest('.import-row');
            if (tr) { refreshRowVisuals(tr); updateConfirmButton(doc); }
        });
    });

    var confirmAllGenBtn = doc.getElementById('confirm-all-generate-btn');
    if (confirmAllGenBtn) {
        confirmAllGenBtn.addEventListener('click', function () {
            doc.querySelectorAll('.gen-confirm-checkbox').forEach(function (cb) {
                var tr = cb.closest('.import-row');
                var excluded = tr && tr.querySelector('.exclude-checkbox');
                if (excluded && excluded.checked) return;
                cb.checked = true;
            });
            refreshAll(doc);
        });
    }

    doc.querySelectorAll('.open-generate-btn').forEach(function (btn) {
        btn.addEventListener('click', function () {
            openGenerateForRow(btn.getAttribute('data-row'), doc);
        });
    });

    doc.querySelectorAll('.unmatched-search-input').forEach(function (input) {
        var debouncedSearch = ipDebounce(function (query) {
            if (!query || query.trim().length === 0) { hideSearchDropdown(); return; }
            fetchSearchResults(query, function (err, results) {
                if (err) { showSearchDropdown(input, [], doc, err); return; }
                showSearchDropdown(input, results, doc);
            });
        }, 200);

        input.addEventListener('input', function () { debouncedSearch(input.value); });
        input.addEventListener('keydown', function (e) {
            if (!_sd || _sd.style.display === 'none') return;
            if (e.key === 'ArrowDown') { e.preventDefault(); if (_si < _sr.length - 1) { _si++; highlightSearchItem(); } }
            else if (e.key === 'ArrowUp') { e.preventDefault(); if (_si > 0) { _si--; highlightSearchItem(); } }
            else if (e.key === 'Enter') { e.preventDefault(); if (_si >= 0) selectSearchResult(_si, doc); }
            else if (e.key === 'Escape') { e.preventDefault(); hideSearchDropdown(); }
        });
    });

    doc.addEventListener('click', function (e) {
        if (_sd && _sinp && !_sinp.contains(e.target) && !_sd.contains(e.target)) hideSearchDropdown();
    });

    var activeFilter = null;
    doc.querySelectorAll('.summary-badge').forEach(function (badge) {
        badge.addEventListener('click', function () {
            var filter = badge.getAttribute('data-filter');
            if (activeFilter === filter) {
                activeFilter = null;
                doc.querySelectorAll('.import-row').forEach(function (tr) { tr.style.display = ''; });
            } else {
                activeFilter = filter;
                doc.querySelectorAll('.import-row').forEach(function (tr) {
                    var rd = getRowData(tr);
                    var status = computeRowStatus(rd);
                    var show = false;
                    if (filter === 'all') show = true;
                    else if (filter === 'warning') show = rd.hasWarnings;
                    else if (filter === 'processed') show = status === 'processed';
                    else if (filter === 'needs_fix') show = (status === 'needs_date_fix' || status === 'needs_qty_fix' || status === 'needs_pp_fix');
                    else show = status === filter;
                    tr.style.display = show ? '' : 'none';
                });
            }
        });
    });

    var form = doc.getElementById('import-confirm-form');
    if (form) {
        form.addEventListener('submit', function (e) {
            e.preventDefault();
            var check = updateConfirmButton(doc);
            var cfg = typeof IMPORT_PREVIEW_CONFIG !== 'undefined' ? IMPORT_PREVIEW_CONFIG : {};
            var dupCb = doc.getElementById('confirm-duplicate-checkbox');
            var dupConfirmed = dupCb ? dupCb.checked : false;
            if (!canConfirm(check, { hasDuplicate: !!cfg.hasDuplicate, duplicateConfirmed: dupConfirmed }).ok) return;
            var btn = doc.getElementById('confirm-btn');
            if (btn) { btn.disabled = true; btn.textContent = '正在导入...'; }
            submitConfirmForm(form, function (err, data) {
                if (err) {
                    if (btn) { btn.disabled = false; btn.textContent = '确认导入'; }
                    showError(err, doc);
                    updateConfirmButton(doc);
                } else if (data && data.redirect) {
                    window.location.href = data.redirect;
                }
            });
        });
    }

    refreshAll(doc);
}

// ===== 模块导出 =====

if (typeof module !== 'undefined' && module.exports) {
    module.exports = {
        computeRowStatus: computeRowStatus,
        computeSummary: computeSummary,
        canConfirm: canConfirm,
        formatMaterialDisplay: formatMaterialDisplay,
        ipDebounce: ipDebounce,
        escapeIp: escapeIp,
        initImportPreview: initImportPreview,
        getRowData: getRowData,
        refreshRowVisuals: refreshRowVisuals,
        updateSummary: updateSummary,
        updateConfirmButton: updateConfirmButton,
        refreshAll: refreshAll,
        applyUnmatchedSelection: applyUnmatchedSelection,
        clearUnmatchedSelection: clearUnmatchedSelection,
        applyGeneratedToRow: applyGeneratedToRow,
        openGenerateForRow: openGenerateForRow,
        showSearchDropdown: showSearchDropdown,
        hideSearchDropdown: hideSearchDropdown,
        showError: showError,
        submitConfirmForm: submitConfirmForm,
        fetchSearchResults: fetchSearchResults,
        fetchUnitHint: fetchUnitHint,
        applyUnitHint: applyUnitHint,
        onMaterialSelected: onMaterialSelected,
    };
}

if (typeof window !== 'undefined') {
    window.ImportPreview = {
        computeRowStatus: computeRowStatus,
        computeSummary: computeSummary,
        canConfirm: canConfirm,
        formatMaterialDisplay: formatMaterialDisplay,
        initImportPreview: initImportPreview,
        applyUnmatchedSelection: applyUnmatchedSelection,
        clearUnmatchedSelection: clearUnmatchedSelection,
        applyGeneratedToRow: applyGeneratedToRow,
        openGenerateForRow: openGenerateForRow,
        showSearchDropdown: showSearchDropdown,
        hideSearchDropdown: hideSearchDropdown,
        showError: showError,
        updateConfirmButton: updateConfirmButton,
        refreshRowVisuals: refreshRowVisuals,
        refreshAll: refreshAll,
        fetchSearchResults: fetchSearchResults,
        fetchUnitHint: fetchUnitHint,
        applyUnitHint: applyUnitHint,
        onMaterialSelected: onMaterialSelected,
        getRowData: getRowData,
    };
    if (typeof document !== 'undefined') {
        document.addEventListener('DOMContentLoaded', function () { initImportPreview(document); });
    }
}
