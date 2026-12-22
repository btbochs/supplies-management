var CascadingFilter = (function () {
  var cache = {};
  var apiUrl = "";
  var dateFields = [];

  function init(config) {
    apiUrl = config.apiUrl || "";
    dateFields = config.dateFields || [];
    window.onFilterPanelOpening = function (field, panel) {
      if (dateFields.indexOf(field) !== -1) return;
      loadOptions(field, panel);
    };
  }

  function buildCacheKey(field, otherParams) {
    var keys = Object.keys(otherParams).sort();
    var parts = [];
    for (var i = 0; i < keys.length; i++) {
      var v = otherParams[keys[i]];
      if (Array.isArray(v)) {
        parts.push(keys[i] + "=" + v.slice().sort().join(","));
      } else {
        parts.push(keys[i] + "=" + v);
      }
    }
    return field + "|" + parts.join("&");
  }

  function collectOtherFilters(excludeField) {
    var params = {};
    var panels = document.querySelectorAll(".filter-panel[data-filter-panel]");
    for (var i = 0; i < panels.length; i++) {
      var panel = panels[i];
      var field = panel.dataset.filterPanel;
      if (field === excludeField) continue;
      if (dateFields.indexOf(field) !== -1) continue;

      var checkboxes = panel.querySelectorAll(
        ".filter-checkbox-list input[type=\"checkbox\"]:checked"
      );
      if (checkboxes.length > 0) {
        var values = [];
        for (var j = 0; j < checkboxes.length; j++) {
          values.push(checkboxes[j].value);
        }
        params[field] = values;
        continue;
      }

      var selects = panel.querySelectorAll("select");
      for (var k = 0; k < selects.length; k++) {
        var sel = selects[k];
        var paramName = sel.name || field;
        if (paramName === excludeField) continue;
        if (sel.value) {
          if (params[paramName]) {
            if (!Array.isArray(params[paramName])) {
              params[paramName] = [params[paramName]];
            }
            params[paramName].push(sel.value);
          } else {
            params[paramName] = sel.value;
          }
        }
      }
    }
    return params;
  }

  function buildUrl(field, otherParams) {
    var url = apiUrl + "?column=" + encodeURIComponent(field);
    var keys = Object.keys(otherParams);
    for (var i = 0; i < keys.length; i++) {
      var v = otherParams[keys[i]];
      if (Array.isArray(v)) {
        for (var j = 0; j < v.length; j++) {
          url += "&" + encodeURIComponent(keys[i]) + "=" + encodeURIComponent(v[j]);
        }
      } else {
        url += "&" + encodeURIComponent(keys[i]) + "=" + encodeURIComponent(v);
      }
    }
    return url;
  }

  function showLoading(panel) {
    var list = panel.querySelector(".filter-checkbox-list");
    if (list) list.style.display = "none";
    var selectEl = panel.querySelector("select");
    if (selectEl) selectEl.style.display = "none";

    var existing = panel.querySelector(".filter-loading");
    if (!existing) {
      var div = document.createElement("div");
      div.className = "filter-loading";
      div.textContent = "加载中...";
      div.style.padding = "8px 0";
      div.style.color = "#999";
      div.style.fontSize = "13px";
      var btns = panel.querySelector(".filter-panel-buttons") || panel.querySelector(".filter-panel-actions");
      if (btns) {
        panel.insertBefore(div, btns);
      } else {
        panel.appendChild(div);
      }
    }
  }

  function hideLoading(panel) {
    var el = panel.querySelector(".filter-loading");
    if (el) el.remove();
    var list = panel.querySelector(".filter-checkbox-list");
    if (list) list.style.display = "";
    var selectEl = panel.querySelector("select");
    if (selectEl) selectEl.style.display = "";
  }

  function showError(panel, field) {
    var existing = panel.querySelector(".filter-error");
    if (!existing) {
      var div = document.createElement("div");
      div.className = "filter-error";
      div.style.padding = "8px 0";
      div.style.color = "#d32f2f";
      div.style.fontSize = "13px";
      div.style.cursor = "pointer";

      var span = document.createElement("span");
      span.textContent = "加载失败，请重试";
      div.appendChild(span);

      div.addEventListener("click", function () {
        div.remove();
        loadOptions(field, panel);
      });

      var btns = panel.querySelector(".filter-panel-buttons") || panel.querySelector(".filter-panel-actions");
      if (btns) {
        panel.insertBefore(div, btns);
      } else {
        panel.appendChild(div);
      }
    }
  }

  function hideError(panel) {
    var el = panel.querySelector(".filter-error");
    if (el) el.remove();
  }

  function updateCheckboxPanel(panel, values, field) {
    var list = panel.querySelector(".filter-checkbox-list");
    if (!list) return;

    var currentChecked = {};
    var existing = list.querySelectorAll("input[type=\"checkbox\"]");
    for (var i = 0; i < existing.length; i++) {
      if (existing[i].checked) {
        currentChecked[existing[i].value] = true;
      }
    }

    var html = "";
    for (var j = 0; j < values.length; j++) {
      var v = values[j];
      var isChecked = currentChecked[v.value] || false;
      var id = "cf_" + field + "_" + j;
      html +=
        '<div class="filter-option">' +
        '<input type="checkbox" name="' + field + '" value="' + v.value + '" id="' + id + '"' +
        (isChecked ? " checked" : "") + ">" +
        '<label for="' + id + '">' + v.label + "</label>" +
        "</div>";
    }
    list.innerHTML = html;
  }

  function updateSelectPanel(panel, values, field) {
    var selectEl = panel.querySelector("select");
    if (!selectEl) return;

    var currentVal = selectEl.value;
    var html = '<option value="">全部</option>';
    for (var j = 0; j < values.length; j++) {
      var v = values[j];
      var selected = v.value === currentVal ? " selected" : "";
      html += '<option value="' + v.value + '"' + selected + ">" + v.label + "</option>";
    }
    selectEl.innerHTML = html;
  }

  function loadOptions(field, panel) {
    var otherParams = collectOtherFilters(field);
    var cacheKey = buildCacheKey(field, otherParams);

    if (cache[cacheKey]) {
      var cached = cache[cacheKey];
      if (panel.querySelector(".filter-checkbox-list")) {
        updateCheckboxPanel(panel, cached, field);
      } else if (panel.querySelector("select")) {
        updateSelectPanel(panel, cached, field);
      }
      return;
    }

    hideError(panel);
    showLoading(panel);

    var url = buildUrl(field, otherParams);
    fetch(url)
      .then(function (resp) {
        if (!resp.ok) throw new Error("HTTP " + resp.status);
        return resp.json();
      })
      .then(function (data) {
        hideLoading(panel);
        var values = data.values || [];
        cache[cacheKey] = values;
        if (panel.querySelector(".filter-checkbox-list")) {
          updateCheckboxPanel(panel, values, field);
        } else if (panel.querySelector("select")) {
          updateSelectPanel(panel, values, field);
        }
      })
      .catch(function () {
        hideLoading(panel);
        showError(panel, field);
      });
  }

  function clearCache() {
    cache = {};
  }

  return {
    init: init,
    clearCache: clearCache,
    loadOptions: loadOptions,
    collectOtherFilters: collectOtherFilters,
  };
})();

if (typeof module !== "undefined" && module.exports) {
  module.exports = CascadingFilter;
}
