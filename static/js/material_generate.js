/**
 * T5d 第 6 条：从品种生成具体物资（需求计划录入页、导入预览、合同无计划物资三处共用）。
 *
 * - 选品种、材质、压力等级、标准号后"立即生成"并回调选中；
 * - 组合已存在时后端直接返回已有物资，不重复新建；
 * - 只有计划员、信息管理员、超级用户可用（入口由 canGenerate 控制，后端也校验）；
 * - 品种和字典项不在这里新增，找不到时提示联系计划员在后台维护。
 *
 * 纯函数（可在 Node.js 测试）：filterOptions, buildComboPreview, getCsrfToken
 * DOM/交互：MaterialGenerate.open（jsdom 测试）
 */

(function () {
    "use strict";

    // ===== 纯函数 =====

    function filterOptions(options, query) {
        if (!options) return [];
        var q = (query || "").trim().toLowerCase();
        if (!q) return options.slice();
        return options.filter(function (o) {
            return (o.label || "").toLowerCase().indexOf(q) !== -1;
        });
    }

    function buildComboPreview(varietyText, textureText, gradeText, standardText) {
        var parts = [varietyText, textureText, gradeText, standardText].filter(function (p) {
            return p && String(p).trim();
        });
        return parts.join(" ");
    }

    function getCsrfToken(doc) {
        doc = doc || document;
        var input = doc.querySelector('[name=csrfmiddlewaretoken]');
        if (input) return input.value;
        var match = doc.cookie.match(/csrftoken=([^;]+)/);
        return match ? match[1] : "";
    }

    function esc(text) {
        if (text === null || text === undefined) return "";
        var map = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" };
        return String(text).replace(/[&<>"']/g, function (m) { return map[m]; });
    }

    // ===== 样式（一次性注入） =====

    var CSS = [
        ".mg-overlay{position:fixed;inset:0;background:rgba(0,0,0,0.4);z-index:3000;display:flex;align-items:flex-start;justify-content:center;}",
        ".mg-modal{background:#fff;border-radius:6px;box-shadow:0 6px 24px rgba(0,0,0,0.25);width:560px;max-width:94vw;margin-top:8vh;font-size:14px;color:#212529;}",
        ".mg-header{display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid #e9ecef;font-size:16px;font-weight:600;}",
        ".mg-close{border:none;background:none;font-size:20px;line-height:1;cursor:pointer;color:#6c757d;}",
        ".mg-body{padding:16px;max-height:64vh;overflow-y:auto;}",
        ".mg-field{margin-bottom:14px;position:relative;}",
        ".mg-field>label{display:block;margin-bottom:4px;font-weight:600;color:#495057;}",
        ".mg-input{width:100%;box-sizing:border-box;padding:6px 8px;border:1px solid #ced4da;border-radius:4px;font-size:14px;}",
        ".mg-dropdown{position:absolute;left:0;right:0;top:100%;background:#fff;border:1px solid #ced4da;border-radius:4px;box-shadow:0 2px 8px rgba(0,0,0,0.15);max-height:220px;overflow-y:auto;z-index:10;display:none;}",
        ".mg-option{padding:6px 10px;cursor:pointer;border-bottom:1px solid #f1f3f5;}",
        ".mg-option:hover,.mg-option.mg-active{background:#e3f2fd;}",
        ".mg-empty{padding:6px 10px;color:#999;}",
        ".mg-selected-tag{display:inline-block;margin-top:4px;padding:2px 8px;background:#e7f5ee;color:#198754;border-radius:3px;font-size:12px;}",
        ".mg-preview{margin:8px 0;padding:8px 10px;background:#f8f9fa;border:1px dashed #ced4da;border-radius:4px;min-height:20px;}",
        ".mg-hint{color:#6c757d;font-size:12px;margin:4px 0;}",
        ".mg-error{color:#dc3545;font-size:13px;margin-top:8px;min-height:18px;}",
        ".mg-msg{color:#198754;font-size:13px;margin-top:8px;min-height:18px;}",
        ".mg-footer{display:flex;justify-content:flex-end;gap:8px;padding:12px 16px;border-top:1px solid #e9ecef;}",
        ".mg-btn{padding:6px 16px;border-radius:4px;border:1px solid #ced4da;background:#fff;cursor:pointer;font-size:14px;}",
        ".mg-btn-primary{background:#1a5490;border-color:#1a5490;color:#fff;}",
        ".mg-btn-primary:disabled{background:#8fa8c4;border-color:#8fa8c4;cursor:not-allowed;}"
    ].join("");

    function injectCss(doc) {
        if (doc.getElementById("mg-style")) return;
        var style = doc.createElement("style");
        style.id = "mg-style";
        style.textContent = CSS;
        doc.head.appendChild(style);
    }

    // ===== 可输入过滤的下拉（combobox） =====

    function createCombobox(opts) {
        var doc = opts.doc;
        var field = doc.createElement("div");
        field.className = "mg-field";
        field.setAttribute("data-mg-field", opts.label);
        var label = doc.createElement("label");
        label.textContent = opts.label;
        field.appendChild(label);

        var input = doc.createElement("input");
        input.type = "text";
        input.className = "mg-input " + (opts.inputClass || "");
        input.placeholder = opts.placeholder || "";
        input.setAttribute("autocomplete", "off");
        field.appendChild(input);

        var dropdown = doc.createElement("div");
        dropdown.className = "mg-dropdown " + (opts.dropdownClass || "");
        field.appendChild(dropdown);

        var state = { value: "", label: "", options: opts.options || [], remote: !!opts.remoteSearch };

        function renderOptions(list) {
            dropdown.innerHTML = "";
            if (!list || list.length === 0) {
                var empty = doc.createElement("div");
                empty.className = "mg-empty";
                empty.textContent = opts.emptyText || "无匹配项";
                dropdown.appendChild(empty);
            } else {
                list.forEach(function (o) {
                    var div = doc.createElement("div");
                    div.className = "mg-option";
                    div.textContent = o.label;
                    div.setAttribute("data-value", o.value);
                    div.addEventListener("mousedown", function (e) {
                        e.preventDefault();
                        choose(o);
                    });
                    dropdown.appendChild(div);
                });
            }
            dropdown.style.display = "block";
        }

        function choose(o) {
            state.value = o.value;
            state.label = o.label;
            input.value = o.label;
            dropdown.style.display = "none";
            if (opts.onChange) opts.onChange(state.value, state.label);
        }

        function clearIfNotMatching() {
            if (input.value.trim() !== state.label) {
                state.value = "";
                if (opts.onChange) opts.onChange("", input.value);
            }
        }

        var debounceTimer = null;
        input.addEventListener("focus", function () {
            if (state.remote) {
                if (input.value.trim()) triggerRemote(input.value);
            } else {
                renderOptions(filterOptions(state.options, input.value));
            }
        });
        input.addEventListener("input", function () {
            clearIfNotMatching();
            if (state.remote) {
                clearTimeout(debounceTimer);
                var q = input.value.trim();
                debounceTimer = setTimeout(function () { triggerRemote(q); }, 200);
            } else {
                renderOptions(filterOptions(state.options, input.value));
            }
        });
        input.addEventListener("blur", function () {
            setTimeout(function () { dropdown.style.display = "none"; }, 150);
        });

        function triggerRemote(q) {
            if (!q) { dropdown.style.display = "none"; return; }
            opts.remoteSearch(q, function (list) {
                state.options = list || [];
                renderOptions(state.options);
            });
        }

        return {
            element: field,
            input: input,
            getValue: function () { return state.value; },
            getLabel: function () { return state.label; },
            setOptions: function (list) { state.options = list || []; },
            clear: function () { state.value = ""; state.label = ""; input.value = ""; }
        };
    }

    // ===== 弹窗主体 =====

    function getConfig() {
        return (typeof window !== "undefined" && window.MATERIAL_GENERATE_CONFIG) || {};
    }

    function open(opts) {
        opts = opts || {};
        var doc = opts.doc || document;
        var cfg = getConfig();
        if (!cfg.canGenerate) {
            if (opts.onForbidden) opts.onForbidden();
            return null;
        }
        injectCss(doc);

        var onSelected = opts.onSelected || function () {};

        var overlay = doc.createElement("div");
        overlay.className = "mg-overlay";
        var modal = doc.createElement("div");
        modal.className = "mg-modal";
        overlay.appendChild(modal);

        var header = doc.createElement("div");
        header.className = "mg-header";
        var title = doc.createElement("span");
        title.textContent = "从品种生成具体物资";
        var closeBtn = doc.createElement("button");
        closeBtn.type = "button";
        closeBtn.className = "mg-close";
        closeBtn.textContent = "×";
        header.appendChild(title);
        header.appendChild(closeBtn);
        modal.appendChild(header);

        var body = doc.createElement("div");
        body.className = "mg-body";
        modal.appendChild(body);

        // 品种（远程搜索）
        var varietyCombo = createCombobox({
            doc: doc,
            label: "品种规格 *",
            inputClass: "mg-variety-input",
            dropdownClass: "mg-variety-dropdown",
            placeholder: "搜索：名称 / 规格 / 别名",
            emptyText: "没有找到品种，请联系计划员在后台维护",
            remote: true,
            remoteSearch: function (q, cb) { searchVarieties(cfg, q, cb); },
            onChange: updatePreview
        });
        body.appendChild(varietyCombo.element);

        // 材质 / 压力等级 / 标准号（本地过滤）
        var textureCombo = createCombobox({
            doc: doc, label: "材质", inputClass: "mg-texture-input", placeholder: "可留空；输入过滤",
            emptyText: "无匹配材质", onChange: updatePreview
        });
        body.appendChild(textureCombo.element);

        var gradeCombo = createCombobox({
            doc: doc, label: "压力等级", inputClass: "mg-grade-input", placeholder: "可留空；输入过滤",
            emptyText: "无匹配压力等级", onChange: updatePreview
        });
        body.appendChild(gradeCombo.element);

        var standardCombo = createCombobox({
            doc: doc, label: "标准号", inputClass: "mg-standard-input", placeholder: "可留空；输入过滤",
            emptyText: "无匹配标准号", onChange: updatePreview
        });
        body.appendChild(standardCombo.element);

        var preview = doc.createElement("div");
        preview.className = "mg-preview";
        body.appendChild(preview);

        var hint1 = doc.createElement("div");
        hint1.className = "mg-hint";
        hint1.textContent = "组合已存在时将直接选中已有物资，不重复新建。";
        body.appendChild(hint1);
        var hint2 = doc.createElement("div");
        hint2.className = "mg-hint";
        hint2.textContent = "找不到品种或字典项？请联系计划员在后台维护，这里不新增品种和字典项。";
        body.appendChild(hint2);

        var msg = doc.createElement("div");
        msg.className = "mg-msg";
        body.appendChild(msg);
        var errorBox = doc.createElement("div");
        errorBox.className = "mg-error";
        body.appendChild(errorBox);

        var footer = doc.createElement("div");
        footer.className = "mg-footer";
        var cancelBtn = doc.createElement("button");
        cancelBtn.type = "button";
        cancelBtn.className = "mg-btn mg-cancel";
        cancelBtn.textContent = "取消";
        var submitBtn = doc.createElement("button");
        submitBtn.type = "button";
        submitBtn.className = "mg-btn mg-btn-primary mg-submit";
        submitBtn.textContent = "立即生成";
        footer.appendChild(cancelBtn);
        footer.appendChild(submitBtn);
        modal.appendChild(footer);

        doc.body.appendChild(overlay);

        loadOptions(cfg, function (data) {
            textureCombo.setOptions((data.textures || []).map(function (t) { return { value: String(t.id), label: t.name }; }));
            gradeCombo.setOptions((data.grades || []).map(function (g) { return { value: String(g.id), label: g.display }; }));
            standardCombo.setOptions((data.standards || []).map(function (s) { return { value: String(s.id), label: s.standard_no }; }));
        });

        function updatePreview() {
            var text = buildComboPreview(
                varietyCombo.getLabel(),
                textureCombo.getLabel(),
                gradeCombo.getLabel(),
                standardCombo.getLabel()
            );
            preview.textContent = text ? ("生成预览：" + text) : "生成预览：（请先选择品种）";
        }
        updatePreview();

        function close() {
            if (overlay.parentNode) overlay.parentNode.removeChild(overlay);
            doc.removeEventListener("keydown", onKeydown);
        }
        function onKeydown(e) {
            if (e.key === "Escape") close();
        }
        doc.addEventListener("keydown", onKeydown);
        closeBtn.addEventListener("click", close);
        cancelBtn.addEventListener("click", close);
        overlay.addEventListener("click", function (e) { if (e.target === overlay) close(); });

        submitBtn.addEventListener("click", function () {
            errorBox.textContent = "";
            msg.textContent = "";
            var varietyId = varietyCombo.getValue();
            if (!varietyId) {
                errorBox.textContent = "请先选择品种规格";
                return;
            }
            submitBtn.disabled = true;
            var payload = {
                variety_id: varietyId,
                material_texture_id: textureCombo.getValue() || "",
                pressure_grade_id: gradeCombo.getValue() || "",
                standard_reference_id: standardCombo.getValue() || ""
            };
            postGenerate(cfg, payload, function (err, data) {
                submitBtn.disabled = false;
                if (err) {
                    errorBox.textContent = err;
                    return;
                }
                if (!data || !data.ok) {
                    errorBox.textContent = (data && data.error) || "生成失败，请重试";
                    return;
                }
                msg.textContent = data.created
                    ? ("已生成并选中 " + data.material.code)
                    : ("该组合已存在，已为您选中 " + data.material.code);
                var material = data.material;
                setTimeout(function () {
                    close();
                    onSelected(material);
                }, 300);
            });
        });

        return { overlay: overlay, close: close, varietyCombo: varietyCombo };
    }

    // ===== 网络 =====

    function searchVarieties(cfg, query, cb) {
        var url = (cfg.varietySearchUrl || "/core/api/variety-search/") + "?q=" + encodeURIComponent(query);
        fetch(url, { headers: { "Accept": "application/json" } })
            .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
            .then(function (d) {
                var list = (d.results || []).map(function (v) {
                    return { value: String(v.id), label: v.display, unit: v.unit };
                });
                cb(list);
            })
            .catch(function () { cb([]); });
    }

    function loadOptions(cfg, cb) {
        var url = cfg.optionsUrl || "/core/api/generate-options/";
        fetch(url, { headers: { "Accept": "application/json" } })
            .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
            .then(function (d) { cb(d || {}); })
            .catch(function () { cb({}); });
    }

    function postGenerate(cfg, payload, cb) {
        var url = cfg.generateUrl || "/core/api/materials/generate-from-variety/";
        fetch(url, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "X-CSRFToken": getCsrfToken(typeof document !== "undefined" ? document : null),
                "X-Requested-With": "XMLHttpRequest"
            },
            body: JSON.stringify(payload)
        })
            .then(function (r) {
                return r.json().then(function (d) { return { status: r.status, ok: r.ok, data: d }; });
            })
            .then(function (res) {
                if (res.data && res.data.ok) cb(null, res.data);
                else cb((res.data && res.data.error) || ("请求失败（HTTP " + res.status + "）"), res.data);
            })
            .catch(function () { cb("网络错误，生成失败，请重试", null); });
    }

    var api = {
        open: open,
        filterOptions: filterOptions,
        buildComboPreview: buildComboPreview,
        getCsrfToken: getCsrfToken,
        createCombobox: createCombobox
    };

    if (typeof window !== "undefined") window.MaterialGenerate = api;
    if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
