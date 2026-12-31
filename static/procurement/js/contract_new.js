(function () {
  "use strict";

  var D = "decimal.js not available";
  try { if (typeof Decimal !== "undefined") D = null; } catch (e) {}

  function decRound2(val) {
    var n = new Decimal(val);
    return n.toDecimalPlaces(2, Decimal.ROUND_HALF_UP);
  }
  function decRound6(val) {
    var n = new Decimal(val);
    return n.toDecimalPlaces(6, Decimal.ROUND_HALF_UP);
  }

  function calcItemAmounts(qty, priceInclTax, taxRate) {
    if (!qty || !priceInclTax || !taxRate) return { exclTax: "0.00", taxAmt: "0.00", inclTax: "0.00", priceExcl: "0.000000" };
    var q = new Decimal(qty);
    var p = new Decimal(priceInclTax);
    var r = new Decimal(taxRate);
    var factor = new Decimal("1").add(r.div(new Decimal("100")));
    var amtIncl = decRound2(q.mul(p));
    var amtExcl = decRound2(amtIncl.div(factor));
    var taxAmt = amtIncl.minus(amtExcl);
    var priceExcl = decRound6(p.div(factor));
    return {
      exclTax: amtExcl.toFixed(2),
      taxAmt: taxAmt.toFixed(2),
      inclTax: amtIncl.toFixed(2),
      priceExcl: priceExcl.toFixed(6)
    };
  }

  var planItemsData = [];
  var contractItems = [];
  var nextItemIdx = 0;
  var amountManuallyChanged = false;
  var disciplineMap = { civil: "土建", installation: "安装" };

  var taxRateChoices = window.__TAX_RATE_CHOICES || [{value: "13", label: "13%"}];
  var defaultTaxRate = taxRateChoices[0] ? taxRateChoices[0].value : "13";

  function buildTaxRateOptions(selectedValue) {
    var html = "";
    for (var i = 0; i < taxRateChoices.length; i++) {
      var c = taxRateChoices[i];
      html += '<option value="' + c.value + '"' + (c.value === selectedValue ? " selected" : "") + '>' + c.label + '</option>';
    }
    return html;
  }

  document.addEventListener("DOMContentLoaded", function () {
    initSupplierAutoFill();
    initContractTypeDefaults();
    initEntrustField();
    initPlanItemsSelection();
    initAmountDiffHint();
    initExcessModal();
    initFormPreventEnter();
    recalcAll();
  });

  function initSupplierAutoFill() {
    var sel = document.getElementById("supplierId");
    if (!sel) return;
    sel.addEventListener("change", function () {
      var opt = sel.options[sel.selectedIndex];
      if (!opt || !opt.value) return;
      var cp = document.getElementById("contactPerson");
      var ph = document.getElementById("contactPhone");
      if (cp && !cp.value) cp.value = opt.dataset.contact || "";
      if (ph && !ph.value) ph.value = opt.dataset.phone || "";
    });
  }

  function initContractTypeDefaults() {
    var ct = document.getElementById("contractType");
    var pm = document.getElementById("pricingMethod");
    if (!ct || !pm) return;
    ct.addEventListener("change", function () {
      if (ct.value === "framework" || ct.value === "mall_order") {
        pm.value = "total_adjustable";
      } else if (ct.value === "normal") {
        pm.value = "fixed_unit";
      }
    });
  }

  function initEntrustField() {
    var src = document.getElementById("procurementSource");
    var ef = document.getElementById("entrustField");
    if (!src || !ef) return;
    function toggle() {
      ef.style.display = src.value === "company_entrusted" ? "" : "none";
    }
    src.addEventListener("change", function () {
      toggle();
      refreshPlanItemsDisabled();
    });
    toggle();
  }

  function initPlanItemsSelection() {
    var body = document.getElementById("planItemsBody");
    if (!body) return;
    body.querySelectorAll("tr[data-item-id]").forEach(function (tr) {
      planItemsData.push({
        id: tr.dataset.itemId,
        planNo: tr.dataset.plan_no,
        material: tr.dataset.material,
        discipline: tr.dataset.discipline,
        unit: tr.dataset.unit,
        pendingQty: tr.dataset.pending,
        existingSource: tr.dataset.existingSource || ""
      });
      var cb = tr.querySelector(".plan-item-check");
      if (cb) {
        cb.addEventListener("change", function () {
          if (cb.checked) {
            addContractItemFromPlan(tr);
          } else {
            removeContractItemByPlanId(tr.dataset.itemId);
          }
        });
      }
    });

    var selectAll = document.getElementById("selectAllPlanItems");
    if (selectAll) {
      selectAll.addEventListener("change", function () {
        body.querySelectorAll("tr.plan-row").forEach(function (tr) {
          if (tr.style.display === "none") return;
          var cb = tr.querySelector(".plan-item-check");
          if (cb && !cb.disabled) {
            cb.checked = selectAll.checked;
            cb.dispatchEvent(new Event("change"));
          }
        });
      });
    }
  }

  function refreshPlanItemsDisabled() {
    var src = document.getElementById("procurementSource");
    if (!src) return;
    var currentSource = src.value;
    var body = document.getElementById("planItemsBody");
    if (!body) return;
    body.querySelectorAll("tr[data-item-id]").forEach(function (tr) {
      var existingSrc = tr.dataset.existingSource || "";
      var cb = tr.querySelector(".plan-item-check");
      if (!cb) return;
      if (existingSrc && existingSrc !== currentSource) {
        cb.disabled = true;
        tr.classList.add("disabled-row");
        tr.title = "该明细已由其他来源采购，不能选择";
        if (cb.checked) {
          cb.checked = false;
          removeContractItemByPlanId(tr.dataset.itemId);
        }
      } else {
        cb.disabled = false;
        tr.classList.remove("disabled-row");
        tr.title = "";
      }
    });
  }

  function addContractItemFromPlan(tr) {
    var idx = nextItemIdx++;
    var item = {
      idx: idx,
      planItemId: tr.dataset.itemId,
      materialText: tr.dataset.material_text || tr.dataset.material,
      discipline: tr.dataset.discipline,
      unit: tr.dataset.unit,
      contractedQty: tr.dataset.pending,
      unitPriceInclTax: "",
      taxRate: defaultTaxRate,
      remark: "",
      isNoPlan: false,
      planNo: tr.dataset.plan_no || "",
      groupSystemNo: tr.dataset.group_system_no || "",
      isNew: !!window.__IS_EDIT
    };
    contractItems.push(item);
    renderItemRow(item);
    recalcAll();
  }

  function renderItemRow(item) {
    var tbody = document.getElementById("contractItemsBody");
    if (!tbody) return;
    var tr = document.createElement("tr");
    tr.id = "citem-" + item.idx;
    var newBadge = item.isNew ? ' <span style="background:#e8f5e9;color:#2e7d32;font-size:11px;padding:1px 6px;border-radius:3px;margin-left:4px;">新增</span>' : '';
    var planNoText = item.isNoPlan ? '无采购计划' : (item.planNo || '—');
    var groupNoText = item.groupSystemNo || '—';
    tr.innerHTML =
      '<td>' + (contractItems.length) + newBadge + '</td>' +
      '<td class="text-left">' + escHtml(item.materialText) + (item.isNoPlan ? ' <span style="color:#999;">(无采购计划)</span>' : '') + '</td>' +
      '<td>' + escHtml(disciplineMap[item.discipline] || item.discipline) + '</td>' +
      '<td>' + escHtml(item.unit) + '</td>' +
      '<td><input type="number" step="0.0001" min="0" value="' + escHtml(item.contractedQty) + '" data-field="qty" data-idx="' + item.idx + '"></td>' +
      '<td><input type="number" step="0.000001" min="0" value="' + escHtml(item.unitPriceInclTax) + '" data-field="price" data-idx="' + item.idx + '"></td>' +
      '<td><select data-field="tax" data-idx="' + item.idx + '">' +
        buildTaxRateOptions(item.taxRate) +
      '</select></td>' +
      '<td class="calc-price-excl" style="text-align:right;">0.000000</td>' +
      '<td class="calc-excl" style="text-align:right;">0.00</td>' +
      '<td class="calc-tax" style="text-align:right;">0.00</td>' +
      '<td class="calc-incl" style="text-align:right;">0.00</td>' +
      '<td style="font-size:12px;">' + escHtml(planNoText) + '</td>' +
      '<td style="font-size:12px;">' + escHtml(groupNoText) + '</td>' +
      '<td class="excess-hint"></td>' +
      '<td><button type="button" class="btn btn-sm" style="color:#c0392b;" data-remove="' + item.idx + '">×</button></td>';
    tbody.appendChild(tr);

    tr.querySelectorAll("input,select").forEach(function (el) {
      el.addEventListener("input", onItemFieldChange);
      el.addEventListener("change", onItemFieldChange);
    });
    tr.querySelector("[data-remove]").addEventListener("click", function () {
      removeContractItemByIndex(item.idx);
    });
  }

  function onItemFieldChange(e) {
    var idx = parseInt(e.target.dataset.idx, 10);
    var field = e.target.dataset.field;
    var item = contractItems.find(function (i) { return i.idx === idx; });
    if (!item) return;
    if (field === "qty") item.contractedQty = e.target.value;
    else if (field === "price") item.unitPriceInclTax = e.target.value;
    else if (field === "tax") item.taxRate = e.target.value;
    recalcAll();
  }

  function removeContractItemByIndex(idx) {
    contractItems = contractItems.filter(function (i) { return i.idx !== idx; });
    var tr = document.getElementById("citem-" + idx);
    if (tr) tr.remove();
    var body = document.getElementById("planItemsBody");
    if (body) {
      body.querySelectorAll(".plan-item-check").forEach(function (cb) {
        var parentTr = cb.closest("tr");
        if (parentTr) {
          var found = contractItems.some(function (ci) { return ci.planItemId === parentTr.dataset.itemId; });
          cb.checked = found;
        }
      });
    }
    renumberItems();
    recalcAll();
  }

  function removeContractItemByPlanId(planItemId) {
    var toRemove = contractItems.filter(function (i) { return i.planItemId === planItemId; });
    toRemove.forEach(function (i) {
      var tr = document.getElementById("citem-" + i.idx);
      if (tr) tr.remove();
    });
    contractItems = contractItems.filter(function (i) { return i.planItemId !== planItemId; });
    renumberItems();
    recalcAll();
  }

  function renumberItems() {
    var tbody = document.getElementById("contractItemsBody");
    if (!tbody) return;
    var rows = tbody.querySelectorAll("tr");
    rows.forEach(function (tr, i) {
      tr.children[0].textContent = (i + 1);
    });
  }

  function recalcAll() {
    var totalExcl = new Decimal("0");
    var totalTax = new Decimal("0");
    var totalIncl = new Decimal("0");

    contractItems.forEach(function (item) {
      var tr = document.getElementById("citem-" + item.idx);
      if (!tr) return;
      var res = calcItemAmounts(item.contractedQty, item.unitPriceInclTax, item.taxRate);
      var priceExclCell = tr.querySelector(".calc-price-excl");
      if (priceExclCell) priceExclCell.textContent = res.priceExcl;
      tr.querySelector(".calc-excl").textContent = res.exclTax;
      tr.querySelector(".calc-tax").textContent = res.taxAmt;
      tr.querySelector(".calc-incl").textContent = res.inclTax;
      totalExcl = totalExcl.add(new Decimal(res.exclTax));
      totalTax = totalTax.add(new Decimal(res.taxAmt));
      totalIncl = totalIncl.add(new Decimal(res.inclTax));
    });

    var te = document.getElementById("totalExclTax");
    var tt = document.getElementById("totalTax");
    var ti = document.getElementById("totalInclTax");
    if (te) te.textContent = totalExcl.toFixed(2);
    if (tt) tt.textContent = totalTax.toFixed(2);
    if (ti) ti.textContent = totalIncl.toFixed(2);

    updateAmountDiff(totalIncl);
    updateExcessHints();
  }

  function updateAmountDiff(totalIncl) {
    var ca = document.getElementById("contractAmount");
    var hint = document.getElementById("amountDiffHint");
    if (!ca || !hint) return;
    if (!amountManuallyChanged && contractItems.length > 0) {
      ca.value = totalIncl.toFixed(2);
      hint.style.display = "none";
    } else if (amountManuallyChanged && ca.value) {
      var diff = new Decimal(ca.value).minus(totalIncl);
      if (diff.abs().gt("0.005")) {
        hint.style.display = "";
        hint.innerHTML = '<span class="amount-diff">合同金额与明细含税合计差额：' + diff.toFixed(2) + '</span>';
      } else {
        hint.style.display = "none";
      }
    }
  }

  function initAmountDiffHint() {
    var ca = document.getElementById("contractAmount");
    if (!ca) return;
    ca.addEventListener("input", function () {
      amountManuallyChanged = true;
      recalcAll();
    });
  }

  function updateExcessHints() {
    contractItems.forEach(function (item) {
      var tr = document.getElementById("citem-" + item.idx);
      if (!tr) return;
      var hintCell = tr.querySelector(".excess-hint");
      if (!hintCell) return;
      if (item.isNoPlan || !item.planItemId) {
        hintCell.textContent = "";
        return;
      }
      var planData = planItemsData.find(function (p) { return p.id === item.planItemId; });
      if (!planData) { hintCell.textContent = ""; return; }
      var pending = new Decimal(planData.pendingQty);
      var qty = new Decimal(item.contractedQty || "0");
      if (pending.lte("0") || qty.lte("0")) { hintCell.textContent = ""; return; }
      if (qty.gt(pending)) {
        var excess = qty.minus(pending);
        var pct = excess.div(pending).mul(new Decimal("100")).toDecimalPlaces(1, Decimal.ROUND_HALF_UP);
        hintCell.innerHTML = '<span class="excess-warning">超出计划 ' + excess.toFixed(2) + '（' + pct.toFixed(1) + '%）</span>';
      } else {
        hintCell.textContent = "";
      }
    });
  }

  function initExcessModal() {
    var form = document.getElementById("contractForm");
    if (!form) return;
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      try {
        var excessItems = getExcessItems();
        if (excessItems.length > 0) {
          showExcessModal(excessItems);
        } else {
          doSubmit(false);
        }
      } catch (err) {
        showSaveError("保存失败：" + (err.message || "未知错误"));
      }
    });
  }

  function getExcessItems() {
    var result = [];
    var pm = document.getElementById("pricingMethod");
    if (pm && pm.value === "total_adjustable") return result;

    contractItems.forEach(function (item) {
      if (item.isNoPlan || !item.planItemId) return;
      var planData = planItemsData.find(function (p) { return p.id === item.planItemId; });
      if (!planData) return;
      var pending = new Decimal(planData.pendingQty);
      var qty = new Decimal(item.contractedQty || "0");
      if (pending.lte("0") || qty.lte("0")) return;
      var pct = qty.minus(pending).div(pending).mul(new Decimal("100"));
      if (pct.gt("20")) {
        result.push({
          material: item.materialText,
          planQty: pending.toFixed(2),
          contractQty: qty.toFixed(2),
          excessPct: pct.toDecimalPlaces(1, Decimal.ROUND_HALF_UP).toFixed(1) + "%"
        });
      }
    });
    return result;
  }

  function showExcessModal(items) {
    var modal = document.getElementById("excessModal");
    var tbody = document.getElementById("excessModalBody");
    if (!modal || !tbody) return;
    tbody.innerHTML = "";
    items.forEach(function (it) {
      var tr = document.createElement("tr");
      tr.innerHTML = '<td>' + escHtml(it.material) + '</td><td style="text-align:right;">' + it.planQty + '</td><td style="text-align:right;">' + it.contractQty + '</td><td>' + it.excessPct + '</td>';
      tbody.appendChild(tr);
    });
    modal.style.display = "";

    document.getElementById("excessCancelBtn").onclick = function () {
      modal.style.display = "none";
    };
    document.getElementById("excessConfirmBtn").onclick = function () {
      modal.style.display = "none";
      doSubmit(true);
    };
  }

  function showSaveError(msg) {
    var existing = document.querySelector(".error-box");
    if (existing) existing.remove();
    var div = document.createElement("div");
    div.className = "error-box";
    div.textContent = msg;
    var form = document.getElementById("contractForm");
    if (form) form.insertBefore(div, form.firstChild);
    window.scrollTo(0, 0);
  }

  function doSubmit(confirmed) {
    var form = document.getElementById("contractForm");
    var itemsJson = document.getElementById("itemsJson");
    var confirmedField = document.getElementById("confirmedField");
    if (!form || !itemsJson || !confirmedField) {
      showSaveError("页面元素缺失，无法保存合同");
      return;
    }

    if (contractItems.length === 0) {
      showSaveError("合同至少需要一条明细");
      return;
    }

    try {
      var data = contractItems.map(function (item) {
        var obj = {
          contracted_qty: item.contractedQty,
          unit_price_incl_tax: item.unitPriceInclTax,
          tax_rate: item.taxRate,
          remark: item.remark || ""
        };
        if (item.itemId) obj.item_id = item.itemId;
        if (item.planItemId) {
          obj.procurement_plan_item_id = item.planItemId;
        } else {
          obj.material_id = item.materialId || "";
          obj.discipline = item.discipline || "";
        }
        return obj;
      });
      itemsJson.value = JSON.stringify(data);
      confirmedField.value = confirmed ? "1" : "0";
      form.submit();
    } catch (e) {
      showSaveError("保存失败：" + (e.message || "未知错误"));
    }
  }

  var addNoPlanBtn = document.getElementById("addNoPlanRow");
  if (addNoPlanBtn) {
    addNoPlanBtn.addEventListener("click", function () {
      showMaterialSearchDialog();
    });
  }

  function showMaterialSearchDialog() {
    var idx = nextItemIdx++;
    var item = {
      idx: idx,
      planItemId: null,
      materialText: "",
      materialId: "",
      discipline: "civil",
      unit: "",
      contractedQty: "",
      unitPriceInclTax: "",
      taxRate: defaultTaxRate,
      remark: "",
      isNoPlan: true,
      planNo: "",
      groupSystemNo: "",
      isNew: !!window.__IS_EDIT
    };
    contractItems.push(item);
    renderNoPlanItemRow(item);
    recalcAll();
  }

  function canGenerateMaterial() {
    return !!(window.MATERIAL_GENERATE_CONFIG && window.MATERIAL_GENERATE_CONFIG.canGenerate);
  }

  function appendGenerateEntry(resultsDiv, onGenerate) {
    if (!canGenerateMaterial()) return;
    var gen = document.createElement("div");
    gen.className = "search-item search-generate-entry";
    gen.textContent = "＋ 从品种生成新物资…";
    gen.style.color = "#1a5490";
    gen.style.borderTop = "1px solid #ddd";
    gen.style.background = "#f8fbff";
    gen.addEventListener("click", function () { onGenerate(); });
    resultsDiv.appendChild(gen);
  }

  function openGenerateForNoPlanRow(item, tr, searchInput, resultsDiv) {
    if (typeof window.MaterialGenerate === "undefined") return;
    resultsDiv.style.display = "none";
    window.MaterialGenerate.open({
      onSelected: function (m) {
        item.materialText = m.display;
        item.materialId = String(m.id);
        item.unit = m.unit;
        searchInput.value = m.display;
        var unitCell = tr.querySelector(".unit-cell");
        if (unitCell) unitCell.textContent = m.unit;
        resultsDiv.style.display = "none";
      }
    });
  }

  function renderNoPlanItemRow(item) {
    var tbody = document.getElementById("contractItemsBody");
    if (!tbody) return;
    var tr = document.createElement("tr");
    tr.id = "citem-" + item.idx;
    var newBadge = item.isNew ? ' <span style="background:#e8f5e9;color:#2e7d32;font-size:11px;padding:1px 6px;border-radius:3px;margin-left:4px;">新增</span>' : '';
    tr.innerHTML =
      '<td>' + (contractItems.length) + newBadge + '</td>' +
      '<td class="text-left material-search-box">' +
        '<input type="text" placeholder="搜索物资..." data-field="material_search" data-idx="' + item.idx + '" style="width:100%;">' +
        '<div class="material-search-results" id="search-results-' + item.idx + '"></div>' +
      '</td>' +
      '<td><select data-field="discipline" data-idx="' + item.idx + '">' +
        '<option value="civil">土建</option><option value="installation">安装</option>' +
      '</select></td>' +
      '<td class="unit-cell"></td>' +
      '<td><input type="number" step="0.0001" min="0" value="" data-field="qty" data-idx="' + item.idx + '"></td>' +
      '<td><input type="number" step="0.000001" min="0" value="" data-field="price" data-idx="' + item.idx + '"></td>' +
      '<td><select data-field="tax" data-idx="' + item.idx + '">' +
        buildTaxRateOptions(item.taxRate) +
      '</select></td>' +
      '<td class="calc-price-excl" style="text-align:right;">0.000000</td>' +
      '<td class="calc-excl" style="text-align:right;">0.00</td>' +
      '<td class="calc-tax" style="text-align:right;">0.00</td>' +
      '<td class="calc-incl" style="text-align:right;">0.00</td>' +
      '<td style="font-size:12px;color:#999;">无采购计划</td>' +
      '<td style="font-size:12px;color:#999;">—</td>' +
      '<td class="excess-hint"></td>' +
      '<td><button type="button" class="btn btn-sm" style="color:#c0392b;" data-remove="' + item.idx + '">×</button></td>';
    tbody.appendChild(tr);

    tr.querySelectorAll("input,select").forEach(function (el) {
      el.addEventListener("input", onItemFieldChange);
      el.addEventListener("change", onItemFieldChange);
    });
    tr.querySelector("[data-remove]").addEventListener("click", function () {
      removeContractItemByIndex(item.idx);
    });

    var searchInput = tr.querySelector("[data-field=material_search]");
    var resultsDiv = document.getElementById("search-results-" + item.idx);
    var debounceTimer = null;
    searchInput.addEventListener("input", function () {
      clearTimeout(debounceTimer);
      var q = searchInput.value.trim();
      if (!q) { resultsDiv.style.display = "none"; return; }
      debounceTimer = setTimeout(function () {
        fetch("/procurement/api/contract/material-search/?q=" + encodeURIComponent(q))
          .then(function (r) {
            if (!r.ok) throw new Error("HTTP " + r.status);
            return r.json();
          })
          .then(function (data) {
            resultsDiv.innerHTML = "";
            if (!data.results || data.results.length === 0) {
              var emptyDiv = document.createElement("div");
              emptyDiv.className = "search-empty-msg";
              emptyDiv.textContent = "没有找到匹配的物资";
              resultsDiv.appendChild(emptyDiv);
              appendGenerateEntry(resultsDiv, function () {
                openGenerateForNoPlanRow(item, tr, searchInput, resultsDiv);
              });
              // 必须显式设为 block：.material-search-results 在 CSS 里是 display:none，
              // 只清行内样式（= ""）在浏览器里仍然是隐藏的
              resultsDiv.style.display = "block";
              return;
            }
            data.results.forEach(function (m) {
              var div = document.createElement("div");
              div.className = "search-item";
              div.textContent = formatMaterialDisplay({ code: m.material_code, name: m.name, spec: m.spec_model, texture: m.material_texture, pressure: m.pressure, standard: m.standard_no });
              div.addEventListener("click", function () {
                item.materialText = formatMaterialDisplay({ code: m.material_code, name: m.name, spec: m.spec_model, texture: m.material_texture, pressure: m.pressure, standard: m.standard_no });
                item.materialId = String(m.id);
                item.unit = m.unit;
                searchInput.value = item.materialText;
                tr.querySelector(".unit-cell").textContent = m.unit;
                resultsDiv.style.display = "none";
              });
              resultsDiv.appendChild(div);
            });
            appendGenerateEntry(resultsDiv, function () {
              openGenerateForNoPlanRow(item, tr, searchInput, resultsDiv);
            });
            resultsDiv.style.display = "block";
          })
          .catch(function () {
            resultsDiv.innerHTML = "";
            var errDiv = document.createElement("div");
            errDiv.className = "search-error-msg";
            errDiv.textContent = "搜索请求失败，请稍后重试";
            resultsDiv.appendChild(errDiv);
            resultsDiv.style.display = "block";
          });
      }, 300);
    });
    searchInput.addEventListener("blur", function () {
      setTimeout(function () { resultsDiv.style.display = "none"; }, 200);
    });
  }

  function initFormPreventEnter() {
    var form = document.getElementById("contractForm");
    if (!form) return;
    form.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && e.target.tagName !== "TEXTAREA" && e.target.tagName !== "BUTTON") {
        e.preventDefault();
      }
    });
  }

  function escHtml(s) {
    if (!s) return "";
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  window.ContractNew = {
    calcItemAmounts: calcItemAmounts,
    decRound2: decRound2,
    decRound6: decRound6,
    getExcessItems: getExcessItems,
    getContractItems: function () { return contractItems; }
  };
})();
