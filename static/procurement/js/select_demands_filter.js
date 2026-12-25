// 选择需求页 - 客户端列筛选纯函数（浏览器 + Node 可用）
var SelectDemandsFilter = (function () {
  function getCheckedValues(panel) {
    var values = [];
    if (!panel) return values;
    var cbs = panel.querySelectorAll(
      '.filter-checkbox-list input[type="checkbox"]:checked'
    );
    for (var i = 0; i < cbs.length; i++) {
      values.push(cbs[i].value);
    }
    return values;
  }

  function getKeyword(panel) {
    if (!panel) return "";
    var input = panel.querySelector('input[type="text"].filter-keyword');
    return input ? input.value.trim().toLowerCase() : "";
  }

  function getDateRange(panel) {
    if (!panel) return { from: "", to: "" };
    var inputs = panel.querySelectorAll('input[type="date"]');
    var from = "";
    var to = "";
    for (var i = 0; i < inputs.length; i++) {
      if (inputs[i].name === "date_from" || inputs[i].dataset.role === "from") {
        from = inputs[i].value;
      } else {
        to = inputs[i].value;
      }
    }
    return { from: from, to: to };
  }

  function rowMatchesValueFilters(row, activeFilters) {
    for (var i = 0; i < activeFilters.length; i++) {
      var f = activeFilters[i];
      if (f.type === "values" && f.values.length > 0) {
        var cellVal = row.getAttribute("data-" + f.field);
        if (!cellVal || f.values.indexOf(cellVal) === -1) return false;
      }
    }
    return true;
  }

  function rowMatchesKeywordFilters(rows, activeFilters) {
    if (!rows) return [];
    var result = [];
    for (var r = 0; r < rows.length; r++) {
      var row = rows[r];
      var match = true;
      for (var i = 0; i < activeFilters.length; i++) {
        var f = activeFilters[i];
        if (f.type === "keyword" && f.keyword) {
          var cellText = (
            row.getAttribute("data-" + f.field + "-text") || ""
          ).toLowerCase();
          if (cellText.indexOf(f.keyword) === -1) {
            match = false;
            break;
          }
        }
      }
      if (match) result.push(row);
    }
    return result;
  }

  function rowMatchesDateFilters(row, dateRange) {
    if (!dateRange.from && !dateRange.to) return true;
    var dateStr = row.getAttribute("data-date_range");
    if (!dateStr) return false;
    if (dateRange.from && dateStr < dateRange.from) return false;
    if (dateRange.to && dateStr > dateRange.to) return false;
    return true;
  }

  function getVisibleRows(rows, filterState) {
    var result = [];
    var valueFilters = [];
    var keywordFilters = [];
    var dateRange = { from: "", to: "" };

    for (var i = 0; i < filterState.length; i++) {
      var f = filterState[i];
      if (f.field === "date_range") {
        dateRange = f.range;
      } else if (f.type === "keyword") {
        keywordFilters.push(f);
      } else if (f.values && f.values.length > 0) {
        valueFilters.push(f);
      }
    }

    for (var r = 0; r < rows.length; r++) {
      var row = rows[r];
      if (!rowMatchesValueFilters(row, valueFilters)) continue;
      if (!rowMatchesDateFilters(row, dateRange)) continue;
      var keywordMatch = true;
      for (var k = 0; k < keywordFilters.length; k++) {
        var kf = keywordFilters[k];
        var cellText = (
          row.getAttribute("data-" + kf.field + "_text") || ""
        ).toLowerCase();
        if (cellText.indexOf(kf.keyword) === -1) {
          keywordMatch = false;
          break;
        }
      }
      if (!keywordMatch) continue;
      result.push(row);
    }
    return result;
  }

  function applyFilters(container) {
    var rows = container.querySelectorAll("tbody tr.demand-row");
    var filterState = collectFilterState(container);
    var visible = getVisibleRows(rows, filterState);
    var visibleSet = new Set(visible);
    for (var i = 0; i < rows.length; i++) {
      rows[i].style.display = visibleSet.has(rows[i]) ? "" : "none";
    }
    highlightActiveIcons(container);
    updateSelectionDisplay(container);
    return visible.length;
  }

  function collectFilterState(container) {
    var state = [];
    var scope = typeof document !== "undefined" ? document : container;
    var panels = scope.querySelectorAll(
      ".filter-panel[data-filter-panel]"
    );
    for (var i = 0; i < panels.length; i++) {
      var panel = panels[i];
      var field = panel.dataset.filterPanel;
      if (field === "date_range") {
        var range = getDateRange(panel);
        if (range.from || range.to) {
          state.push({ field: field, type: "date", range: range });
        }
        continue;
      }
      var values = getCheckedValues(panel);
      var keyword = getKeyword(panel);
      if (field === "material" && keyword) {
        state.push({ field: field, type: "keyword", keyword: keyword });
      }
      if (values.length > 0) {
        state.push({ field: field, type: "values", values: values });
      }
    }
    return state;
  }

  function getCheckedCount(container) {
    var checked = container.querySelectorAll(
      'input[type="checkbox"].item-checkbox:checked'
    );
    return checked.length;
  }

  function getVisibleCount(container) {
    return container.querySelectorAll(
      'tbody tr.demand-row:not([style*="display: none"])'
    ).length;
  }

  function getHiddenCheckedCount(container) {
    var count = 0;
    var rows = container.querySelectorAll("tbody tr.demand-row");
    for (var i = 0; i < rows.length; i++) {
      if (rows[i].style.display === "none") {
        var cb = rows[i].querySelector('input[type="checkbox"].item-checkbox');
        if (cb && cb.checked) count++;
      }
    }
    return count;
  }

  function selectAllVisible(container, checked) {
    var rows = container.querySelectorAll("tbody tr.demand-row");
    for (var i = 0; i < rows.length; i++) {
      var row = rows[i];
      if (row.style.display === "none") continue;
      var cb = row.querySelector('input[type="checkbox"].item-checkbox');
      if (cb && !cb.disabled) {
        cb.checked = checked;
      }
    }
  }

  function clearAllFilterUI(container) {
    var panels = container.querySelectorAll(".filter-panel");
    for (var i = 0; i < panels.length; i++) {
      var cbs = panels[i].querySelectorAll('input[type="checkbox"]');
      for (var j = 0; j < cbs.length; j++) cbs[j].checked = false;
      var texts = panels[i].querySelectorAll('input[type="text"]');
      for (var k = 0; k < texts.length; k++) texts[k].value = "";
      var dates = panels[i].querySelectorAll('input[type="date"]');
      for (var d = 0; d < dates.length; d++) dates[d].value = "";
    }
  }

  function highlightActiveIcons(container) {
    var icons = container.querySelectorAll(".filter-icon");
    for (var i = 0; i < icons.length; i++) {
      var icon = icons[i];
      var field = icon.dataset.field;
      var panel = container.querySelector(
        '[data-filter-panel="' + field + '"]'
      );
      if (!panel) continue;
      var hasFilter = false;
      if (field === "date_range") {
        var range = getDateRange(panel);
        hasFilter = !!(range.from || range.to);
      } else {
        var values = getCheckedValues(panel);
        var keyword = getKeyword(panel);
        hasFilter = values.length > 0 || !!keyword;
      }
      if (hasFilter) {
        icon.classList.add("active");
      } else {
        icon.classList.remove("active");
      }
    }
  }

  function updateSelectionDisplay(container) {
    var totalChecked = getCheckedCount(container);
    var visibleCount = getVisibleCount(container);
    var hiddenChecked = getHiddenCheckedCount(container);

    var counter = container.querySelector("#selection-counter");
    if (counter) {
      counter.textContent =
        "\u5df2\u9009 " +
        totalChecked +
        " \u6761\uff08\u5f53\u524d\u663e\u793a " +
        visibleCount +
        " \u6761\uff09";
    }

    var warning = container.querySelector("#hidden-checked-warning");
    if (warning) {
      if (hiddenChecked > 0) {
        warning.style.display = "";
        warning.textContent =
          "\u6709 " +
          hiddenChecked +
          " \u6761\u5df2\u9009\u660e\u7ec6\u88ab\u7b5b\u9009\u9690\u85cf";
      } else {
        warning.style.display = "none";
      }
    }
  }

  function getColumnUniqueValues(rows, attrName) {
    var seen = {};
    var result = [];
    for (var i = 0; i < rows.length; i++) {
      var v = rows[i].getAttribute("data-" + attrName);
      if (v !== null && v !== "" && !seen[v]) {
        seen[v] = true;
        result.push(v);
      }
    }
    return result;
  }

  function getCascadedValues(allRows, filterState, targetField) {
    var otherFilters = [];
    for (var i = 0; i < filterState.length; i++) {
      if (filterState[i].field !== targetField) {
        otherFilters.push(filterState[i]);
      }
    }
    var matchingRows = getVisibleRows(allRows, otherFilters);
    var values = getColumnUniqueValues(matchingRows, targetField);
    values.sort();
    return values;
  }

  function updatePanelOptions(container, allRows, filterState) {
    var panels = container.querySelectorAll(".filter-panel[data-filter-panel]");
    for (var i = 0; i < panels.length; i++) {
      var panel = panels[i];
      var field = panel.dataset.filterPanel;
      if (field === "date_range") continue;

      var listEl = panel.querySelector(".filter-checkbox-list");
      if (!listEl) continue;

      var cascadedValues = getCascadedValues(allRows, filterState, field);
      var currentChecked = getCheckedValues(panel);
      var keyword = getKeyword(panel);

      var isMaterial = field === "material";
      var html = "";
      for (var j = 0; j < cascadedValues.length; j++) {
        var v = cascadedValues[j];
        var displayVal = v;
        if (field === "discipline") {
          var map = { civil: "土建", installation: "安装" };
          displayVal = map[v] || v;
        }
        if (isMaterial) {
          for (var r = 0; r < allRows.length; r++) {
            if (allRows[r].getAttribute("data-material") === v) {
              displayVal = allRows[r].getAttribute("data-material_text") || v;
              break;
            }
          }
        }
        var isChecked = currentChecked.indexOf(v) !== -1;
        var cbName = isMaterial ? "material_id" : field.replace(/-/g, "_");
        var optStyle = "";
        if (keyword) {
          var lowerDisplay = displayVal.toLowerCase();
          if (lowerDisplay.indexOf(keyword) === -1) {
            optStyle = ' style="display:none"';
          }
        }
        html +=
          '<div class="filter-option"' +
          optStyle +
          '><input type="checkbox" name="' +
          cbName +
          '" value="' +
          v +
          '" id="cf_' +
          field +
          "_" +
          j +
          '"' +
          (isChecked ? " checked" : "") +
          '><label for="cf_' +
          field +
          "_" +
          j +
          '">' +
          displayVal +
          "</label></div>";
      }
      listEl.innerHTML = html;
    }
  }

  return {
    applyFilters: applyFilters,
    collectFilterState: collectFilterState,
    getVisibleRows: getVisibleRows,
    getCheckedCount: getCheckedCount,
    getVisibleCount: getVisibleCount,
    getHiddenCheckedCount: getHiddenCheckedCount,
    selectAllVisible: selectAllVisible,
    clearAllFilterUI: clearAllFilterUI,
    highlightActiveIcons: highlightActiveIcons,
    updateSelectionDisplay: updateSelectionDisplay,
    getColumnUniqueValues: getColumnUniqueValues,
    getCascadedValues: getCascadedValues,
    updatePanelOptions: updatePanelOptions,
    getCheckedValues: getCheckedValues,
    getKeyword: getKeyword,
    getDateRange: getDateRange,
    rowMatchesValueFilters: rowMatchesValueFilters,
    rowMatchesDateFilters: rowMatchesDateFilters,
  };
})();

if (typeof module !== "undefined" && module.exports) {
  module.exports = SelectDemandsFilter;
}
