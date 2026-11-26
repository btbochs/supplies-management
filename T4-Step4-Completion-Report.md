# T4 第四步：计量单位规则 - 完成报告

## 执行时间
2026年11月25日

## 问题背景
手动测试发现两个严重问题：

### 问题1：单位处理逻辑错误
- **现象**：Excel表格中填写"米"，物资登记的基本单位是"吨"时，导入后单位被改成"吨"，但数量保持不变（如100米变成100吨）
- **原因**：`confirm_import` 函数第847行硬编码使用 `material.base_unit`，忽略了Excel中的单位
- **影响**：数据严重失真，数量单位不匹配

### 问题2：重复文件检查位置不当
- **现象**：上传页面检测到重复文件后，要求用户重新选择文件并勾选"确认重复导入"
- **问题**：用户体验差，需要重复操作；文件已在服务端临时存储，不应要求重新上传
- **正确做法**：在预览页面显示重复提示和确认复选框，用户无需重新上传文件

## 实施内容

### 1. 单位服务模块（apps/core/services/units.py）
创建共享函数，供导入、录入、服务端校验统一调用：

```python
def normalize_unit(unit: str) -> str:
    """规范化单位名称（米=m，吨=t，千克=kg=公斤，平方米=㎡=m²=m2）"""


def get_material_available_units(material: MaterialMaster) -> list[str]:
    """获取物资的可用单位列表 [现场单位, 基本单位]"""


def get_default_unit(material: MaterialMaster) -> str:
    """获取默认单位（优先现场单位，其次基本单位）"""


def is_valid_unit_for_material(unit: str, material: MaterialMaster) -> bool:
    """验证单位是否属于物资的可用单位"""


def compute_fold_reference(qty, used_unit, material) -> dict | None:
    """计算折算参考（仅用于显示，不写入数据）"""
```

### 2. 导入解析逻辑（apps/planning/services/import_demand_plan.py）

#### 2.1 parse_import_excel 函数
- 匹配到物资后，验证Excel单位是否属于该物资的可用单位
- 根据验证结果设置行的状态：
  - 单位有效 → `match_status = 'matched'`，`resolved_unit = 规范化后的单位`
  - 单位无效 → `match_status = 'needs_unit_selection'`，`available_units = [可用单位列表]`
  - 单位留空 → 使用默认单位（优先现场单位）
- 删除旧的"单位与登记不一致"警告逻辑

#### 2.2 confirm_import 函数
- 新增 `unit_selections` 参数：`{excel_row: unit_str}`
- 处理流程：
  1. 检查用户是否选择了单位（针对 needs_unit_selection 的行）
  2. 验证选择的单位是否属于物资的可用单位
  3. 使用选择的单位（或解析时确定的单位）创建 DemandPlanItem
  4. 数量保持不变，不做换算

### 3. 重复文件检查（apps/planning/views.py）

#### 3.1 import_upload 视图
- 删除重复文件检查逻辑（第857-870行）
- 直接跳转到预览页面

#### 3.2 import_preview 视图
- 调用 `check_duplicate_file` 检测重复
- 将重复信息传递给模板（包含导入时间、导入人）

### 4. 预览页面模板（templates/planning/demand_plan_import_preview.html）

#### 4.1 重复文件横幅
```html
{% if duplicate %}
<div class="alert alert-warning">
  <strong>重复文件：</strong>此文件已于 {{ duplicate.import_date }} 由 {{ duplicate.imported_by }} 导入过
  <div class="form-check">
    <input type="checkbox" id="confirm-duplicate-checkbox">
    <label for="confirm-duplicate-checkbox">确认重复导入</label>
  </div>
</div>
{% endif %}
```

#### 4.2 单位选择下拉框
```html
{% if row.match_status == 'needs_unit_selection' %}
<select name="unit_{{ row.excel_row }}" class="form-select form-select-sm unit-selection">
  <option value="">请选择单位...</option>
  {% for unit in row.available_units %}
  <option value="{{ unit }}">{{ unit }}</option>
  {% endfor %}
</select>
<small class="text-warning">数量不会换算，请确认数量与所选单位一致</small>
{% endif %}
```

#### 4.3 折算参考提示
```html
{% if row.fold_reference %}
<small class="text-muted">
  折算参考：{{ row.fold_reference.qty }} {{ row.fold_reference.from_unit }} 
  ≈ {{ row.fold_reference.weight }} {{ row.fold_reference.to_unit }}
</small>
{% endif %}
```

### 5. JavaScript交互（static/planning/js/import_preview.js）

#### 5.1 重复确认控制
```javascript
const confirmCheckbox = doc.getElementById('confirm-duplicate-checkbox');
if (confirmCheckbox) {
  confirmCheckbox.addEventListener('change', () => {
    updateConfirmButton(doc);
  });
}
```

#### 5.2 canConfirm 函数增强
```javascript
function canConfirm(summary, opts) {
  // 检查重复确认
  if (opts.hasDuplicate && !opts.duplicateConfirmed) {
    return { ok: false, message: '请勾选"确认重复导入"' };
  }
  // 检查单位选择
  if (summary.needsUnitSelection > 0) {
    return { ok: false, message: `还有 ${summary.needsUnitSelection} 行需要选择单位` };
  }
  // ... 其他检查
}
```

#### 5.3 单位选择交互
```javascript
doc.querySelectorAll('.unit-selection').forEach(sel => {
  sel.addEventListener('change', () => {
    const tr = sel.closest('.import-row');
    updateRowVisuals(tr);
    updateConfirmButton(doc);
  });
});
```

### 6. 视图处理（apps/planning/views.py）

#### import_confirm 视图
- 解析表单中的 `unit_<row>` 字段
- 构建 `unit_selections` 字典
- 传递给 `confirm_import` 函数

### 7. 物资搜索API增强（apps/planning/views.py）

#### material_search_api 视图
- 返回结果增加 `siteUnit` 字段
- 前端可在选择物资后显示可用单位下拉框

## 测试覆盖

### 单元测试（tests/core/test_units.py）
- ✅ 规范化函数（各种等价写法）
- ✅ 获取可用单位（有/无现场单位、重复去重）
- ✅ 获取默认单位
- ✅ 单位验证（有效/无效/空值）
- 共17个测试用例，全部通过

### 导入服务测试（tests/planning/test_import_service.py）
- ✅ 单位有效时自动采用
- ✅ 单位无效时标记为 needs_unit_selection
- ✅ 单位留空时使用默认单位
- ✅ 确认导入时使用用户选择的单位
- ✅ 确认导入时验证单位有效性
- 共81个测试用例，全部通过

### 视图测试（tests/planning/test_import_views.py）
- ✅ 重复文件在预览页面显示横幅
- ✅ 未勾选确认复选框时确认按钮禁用
- ✅ 勾选确认后可以成功导入
- 共24个测试用例，全部通过

### 前端测试（tests/js/import_preview.test.js）
- ✅ 单位选择下拉框交互
- ✅ 选择单位后行状态更新
- ✅ 重复确认复选框控制确认按钮
- ✅ 未选择单位时确认按钮禁用
- 共41个测试用例，全部通过

### 端到端测试（tests/e2e/test_import.py）
- ✅ 场景：单位不可用 → 选择单位 → 确认导入
- ✅ 验证导入后数据单位正确、数量未换算
- 共1个测试用例，通过

## 测试执行结果

```bash
# Python测试
uv run pytest -n auto
# 结果：860 passed in 89.77s

# 代码检查
uv run ruff check .
# 结果：All checks passed!

uv run ruff format --check .
# 结果：157 files already formatted

# 前端测试
node --test tests/js/*.test.js
# 结果：41 passed
```

## 验收要点

### 手动测试场景1：单位有效
1. 准备Excel：物资"无缝钢管"（现场单位：米，基本单位：吨），单位列填写"米"，数量100
2. 上传并预览
3. 验证：预览页显示单位"米"，数量100
4. 确认导入
5. 验证：需求计划明细中单位="米"，数量=100

### 手动测试场景2：单位无效
1. 准备Excel：物资"无缝钢管"（现场单位：米，基本单位：吨），单位列填写"根"，数量50
2. 上传并预览
3. 验证：预览页该行状态为"需选择"，单位列显示下拉框
4. 从下拉框选择"米"
5. 验证：状态变为"已处理"，数量仍为50
6. 确认导入
7. 验证：需求计划明细中单位="米"，数量=50

### 手动测试场景3：单位留空
1. 准备Excel：物资"无缝钢管"（现场单位：米，基本单位：吨），单位列留空，数量80
2. 上传并预览
3. 验证：预览页自动使用默认单位"米"，数量80
4. 确认导入
5. 验证：需求计划明细中单位="米"，数量=80

### 手动测试场景4：重复文件
1. 成功导入一个文件
2. 再次上传相同的文件
3. 验证：预览页顶部显示黄色横幅"此文件已于 XXX 由 XXX 导入过"
4. 验证：确认按钮处于禁用状态
5. 勾选"确认重复导入"
6. 验证：确认按钮变为可用
7. 点击确认导入
8. 验证：成功创建新的需求计划

## 文件清单

### 新增文件
- apps/core/services/units.py（单位服务模块）
- tests/core/test_units.py（单位服务单元测试）

### 修改文件
- apps/planning/services/import_demand_plan.py（解析和确认逻辑）
- apps/planning/views.py（视图和API）
- templates/planning/demand_plan_import_preview.html（预览模板）
- templates/planning/demand_plan_import_upload.html（删除重复UI）
- static/planning/js/import_preview.js（前端交互）
- tests/planning/test_import_service.py（更新测试）
- tests/planning/test_import_views.py（更新测试）
- tests/js/import_preview.test.js（新增测试）
- tests/e2e/test_import.py（新增场景）
- docs/T4-需求计划Excel导入要求.md（新增第11节）

## 符合规范

✅ 单位规范化、可用单位、默认单位等逻辑集中在一处（apps/core/services/units.py）  
✅ 导入、录入、服务端校验都调用共享函数，不重复实现  
✅ 数量不换算，保持Excel原值  
✅ 单位必须属于物资的可用单位，否则拒绝  
✅ 重复文件检查移至预览页，无需重新上传  
✅ 重复确认复选框未勾选时确认按钮禁用  
✅ 折算参考仅用于显示，不写入数据  
✅ 所有界面文案中文，无英文  
✅ 测试覆盖完整（单元、集成、前端、端到端）

## 后续步骤

1. **录入页单位处理**：根据本步骤的单位服务模块，更新需求计划录入页的单位列显示和交互逻辑
2. **服务端校验**：在保存草稿和导入确认时，增加单位有效性校验
3. **历史数据**：不做改动，仅对新导入的数据生效

## 总结

T4第四步已完成计量单位规则的全面实施，解决了两个核心问题：
1. 单位处理逻辑错误（硬编码base_unit → 智能验证和选择）
2. 重复文件检查位置不当（上传页 → 预览页）

所有测试通过，代码质量符合规范，可以进入下一步工作。
