# 施工现场物资管理系统 —— 数据库设计（V12）

## 0. 总体设计原则

### 0.1 数据分层：基础数据 vs 项目数据
为满足"一个项目用完、可导出Excel归档，基础数据留给下一个项目复用"这一核心要求，所有表分为两类：

- **全局基础数据（不挂 project_id，跨项目复用）**：物资分类、标准号、物资编码、物资别名、单位换算、供应商
- **项目数据（挂 project_id，项目结束后整体导出归档）**：班组、需求计划、采购计划、采购合同、入库、库存、领料/退料/调拨、盘点、发票、附件

预算价比较特殊：它既依赖物资，又依赖项目和专业（土建/安装），所以挂 project_id，但不属于"业务流水"，项目结束后可选择性地作为参考数据保留。

项目归档时的动作：`project.status = 归档`，导出该 project_id 下所有业务表为 Excel/CSV，物理表数据可保留也可迁出主库，不影响全局基础数据表。

### 0.2 记录不可变 + 变更留痕
需求计划提交后不可改，只能"新增重报"或"申请作废/取消"，因此这类表一律采用 **追加记录** 的方式，而不是原地 UPDATE 覆盖，保证可追溯。

### 0.3 系统不做审批流程，只做记录
按您的确认，本系统不设任何"审批状态机"。所有需要留痕的动作（取消需求计划、材料代用、盘点调整等）都只记录"谁、什么时候、依据是什么"。原来设计里"approved_by/approve_date/审批状态"这类字段全部简化为"记录人/记录日期"。

### 0.4 附件统一多态挂载
合同、资质、质保书、监检报告、变更依据、领料单扫描件、发票等，全部走同一张 `attachment` 表，通过 `related_table + related_id` 挂到任意业务对象上。

### 0.5 库存批次 = "来源收料记录" ★（看过您的收发存实表后调整）
> 上一版我把库存批次跟"需求计划"绑定，看了您提供的收发存实表后发现这是想多了——**库存本身该跟着"这批货是哪次收料收进来的"走**（这样才能天然带出入库时间、收料单号、质保书号、单价），而"这批货是为哪个班组/图号准备的"是**领料的时候**才需要关心的事，不需要提前绑在库存上。

设计方式：
1. 每次收料入库（`inbound_receipt_item`），系统生成一条对应的仓库级库存批次（`inventory_stock`，`source_inbound_receipt_item_id` 指回这条收料记录），批次自带单价、税率、质保书号、入库日期、收料单号（全部从来源收料记录直接带出）。
2. 领料时，仓库管理员按批次（一般按先进先出）发料，同时在 `requisition_item` 上记录这次领用是为了满足哪个需求计划明细（`demand_plan_item_id`），从而带出图号、用途、领料班组——这个"是为了哪个需求"的标记只在**领用这个动作**上打，不需要提前打在库存批次上。
3. 库存批次流转到班组后，还是同一个批次（同一个 `source_inbound_receipt_item_id`），只是 `location_type` 变成"班组"、`team_id` 变成对应班组，这样质保书号等信息在班组手里也能追溯到。

### 0.6 角色与权限（第一阶段）★
> 班组不设系统账号。需求计划由计划员或信息管理员代为录入：`demand_plan.submitted_by` 记班组申报人姓名（文本），`entered_by` 记系统里的录入人。查看范围不按班组隔离。

| 角色 | 可以做 | 不可以做 |
|---|---|---|
| 计划员 | 查看和修改几乎所有数据；录入/导入/提交需求计划；**录入采购结果和合同（货先到时先录采购结果，合同号、签订日期可后补；信息管理员同样可以录入）**；维护供应商、班组、图号等基础数据；作废单据；新建、停用物资编码；期初库存导入；为"待补计划"的领料补关联需求计划 | 不能修改或删除：已提交的需求计划、库存批次与库存流水（只能由业务单据产生）、收料保存后的单价和税率、修改历史记录。已记账的业务单据没有物理删除，只有作废；删除规则见 0.8 |
| 信息管理员 | 录入、导入、提交需求计划（与计划员相同）；**维护供应商、班组、图号等基础数据（计划员同样可以）**；**录入、修改采购结果和合同（与计划员相同）**；按 0.8 删除"基础数据"以外的可删除对象；查看数据 | 不能新建物资编码；不能作废影响库存的单据（收料、领料、退料等）；不能删除基础数据（见 0.8）。需求计划的作废可以 |
| 仓库管理员 | 收料（只能依据已有的需求计划、采购计划或合同，选择对应记录后录入，不能凭空新建依据）；领料发料、退料录入；收料和发料时可看到所依据计划的申报班组、申报人、用途/部位、需用日期，以及该物资当前的仓库库存 | 不能新建物资编码，不能作废单据，不能修改需求计划或合同；采购结果尚未录入时无法收料（应先通知计划员或信息管理员录入，见下方 0.7） |

### 0.7 待办提醒（首页）★

计划员和信息管理员登录后，首页顶部显示待办提醒，数字红色标注，点击进入对应清单：

| 提醒 | 触发条件 | 显示内容 | 处理方式 |
|---|---|---|---|
| 待补计划的领料 | 领料明细 `plan_link_status=待补计划` | 领料单号、领料日期、班组、物资、数量、**已拖几天**；超过设定天数的整行标红 | 信息管理员或计划员先补报需求计划；由计划员在清单中为这条领料补关联（见5.4），关联后自动从提醒中消失 |
| 待补合同信息的采购结果 | 采购结果已录入，但 `contract_no` 或 `sign_date` 为空 | 供应商、物资、录入日期、**已拖几天** | 计划员或信息管理员补录合同号、签订日期 |

- 超期天数是一个系统设置项，默认 7 天，由计划员修改，不写死在代码里。
- 仓库管理员的首页不显示以上提醒；他收料或发料时遇到"没有可选的采购结果/计划"，只需通知计划员或信息管理员。
- 提醒只是显示和统计，不阻止任何业务操作，符合"系统不做审批、只做记录"的原则。

### 0.8 删除规则 ★

> 区分三个概念：**作废**（已记账的业务单据，如收料、领料：写冲销流水，保留记录）；**软删除**（附件：标记已删除，文件和记录都保留）；**物理删除**（记录真正从数据库删掉，只允许草稿类记录和没有被引用的基础数据）。

1. **不可删除**：已提交的需求计划、已记账的业务单据、库存批次和流水、作废记录、修改历史、**作废依据附件**。需求计划和单据只能作废；作废依据任何网页角色都不能删除，只能追加补充，确需删除由超级用户在后台操作，必须填原因并写入删除日志。
2. **谁能删除什么**：

| 对象 | 计划员 | 信息管理员 | 仓库管理员 |
|---|---|---|---|
| 基础数据：物资编码、供应商、仓库库别、班组、项目、图号（物资编码的从属数据——标准号、分类、别名、单位换算、压力管道等级——按基础数据处理） | 可以，但只限没有被任何记录引用的；已被引用的只能"停用" | 不可以 | 不可以 |
| 其他允许删除的对象：需求计划草稿等 | 可以 | 可以 | 不可以 |
| 附件 | 可以删除任何人上传的 | 可以删除任何人上传的 | 只能删除自己上传的 |

3. **每个角色都能删除自己上传的附件**。超级用户仅用于运维，不受限制。
4. **所有删除都必须填写原因**（去掉空白后不能为空）：
   - 软删除（附件）：原因、删除人、删除时间存在记录本身上；
   - 物理删除：写入"删除日志"（对象类型、对象标识和关键字段快照、所属项目、原因、删除人、删除时间）。删除日志不可修改、不可删除。
5. 后台里 Django 默认的删除功能（含批量删除动作）替换为"带原因的删除"；新页面里的删除统一用带原因的确认框。

---

## 1. 基础数据模块（全局，跨项目复用）

### 1.1 project 项目
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_name | varchar | 项目名称 |
| project_code | varchar | 项目编码 |
| start_date / end_date | date | |
| status | enum | 进行中 / 已归档 |
| archived_at | datetime | 归档时间 |
| remark | text | |

### 1.2 team 班组
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project | 班组按项目建立 |
| team_name | varchar | |
| leader | varchar | 班组负责人 |
| discipline | enum | 土建 / 安装（用于预算价匹配，见1.9） |
| remark | text | |

### 1.3 dict_category 物资分类字典（树形）
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| parent_id | FK→self | |
| category_code | varchar | |
| category_name | varchar | |
| level | int | |

### 1.4 dict_warehouse 仓库/库别字典 ★新增
> 对应收发存表里的"库别"（收料时归入哪个库）和"发料仓库"（领料时从哪个库发出）。如果项目现场只有一个总仓库，也建议保留这张表（放一条默认记录），方便以后细分。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project | |
| warehouse_name | varchar | 如"主仓库"、"2#灰库" |
| remark | text | |

### 1.5 standard_reference 标准号主数据 ★（解决"标准号会变化"的问题）
> 把"标准号"独立建表。同一标准族（如 GB/T 8163）随时间会有多个版本（2008版→2018版），用 `replaces_standard_id` 做版本链，`status` 标记现行/废止。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| standard_family_code | varchar | 标准族编号：标准号去掉年份和"/T"，如 GB/T 8163-2018 的族编号为 GB 8163；GB 1499.2-2024 与 GB/T 1499.2-2018 的族编号同为 GB 1499.2（前缀由推荐性变为强制性，不影响版本归并） |
| standard_no | varchar | 完整标准号，如 GB/T 8163-2018 |
| standard_name | varchar | |
| publish_date / implement_date | date | |
| replaces_standard_id | FK→self | 指向被替代的旧版本 |
| status | enum | 现行 / 废止 |

### 1.6 material_master 物资主数据（物资编码表）★核心表
> "同名称同规格，标准号不同或材质不同 = 不同物资"，标准号、材质是物资身份的一部分，体现为不同的 material_code 行。为跨标准版本做统计归并，增加 `lineage_group_id`，**由系统自动判定**：新建物资时按 `(name, spec_model, material_texture, standard_reference.standard_family_code)` 四要素匹配，四要素齐全一致则自动归入同一个 lineage_group（若不存在则新建），任一要素不同则各自独立分组。编码本身仍然各自独立，质保书、监检报告不能混用，`lineage_group_id` 只用于统计报表汇总。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| material_code | varchar,唯一 | 系统编码，格式为 M + 6 位顺序号（如 M000123），由数据库序列生成。编码里不含分类、标准号、年份等会变化的信息；编码一经生成不回收，不再使用的物资改为"停用"，不物理删除 |
| name | varchar | 名称 |
| spec_model | varchar | 型号规格 |
| material_texture | varchar | 材质 |
| standard_reference_id | FK→standard_reference | |
| category_id | FK→dict_category | |
| lineage_group_id | uuid | 见上。由四要素规范化后经 `uuid5` 确定性生成（同样的四要素永远得到同一个 id），任一要素修改时自动重算，另提供管理命令全量重建 |
| base_unit | varchar | 采购/预算计量单位 |
| site_unit | varchar，可空 | 现场习惯单位 |
| has_theoretical_weight | bool | |
| default_is_pressure_pipe | bool | |
| status | enum | 启用 / 停用 |
| source_project_id | FK→project，可空 | |
| remark | text | |

唯一性约束：`UNIQUE(name, spec_model, material_texture, standard_reference_id)`

### 1.7 material_alias 现场习惯名称
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| material_id | FK→material_master | |
| alias_name | varchar | |
| remark | text | |

### 1.8 material_unit_conversion 单位换算关系
> 只对 `has_theoretical_weight=true` 的物资建立；桥架类不建，其现场清单数量与结算重量在入库单里各自独立记录（见4.2）。理论重量随标准变化不需要额外时间维度——标准号变了本就产生新的 material_master 记录，换算关系天然挂在具体版本上。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| material_id | FK→material_master | |
| site_unit | varchar | |
| base_unit | varchar | |
| theoretical_weight_per_site_unit | decimal(12,4) | |
| remark | text | |

### 1.9 supplier 供应商
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| supplier_name | varchar | |
| credit_code | varchar | |
| contact_person / contact_phone | varchar | |
| status | enum | 合格 / 黑名单 / 停用 |
| remark | text | |

资质材料作为附件挂在 supplier 上。

### 1.10 budget_price 预算价
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project | |
| material_id | FK→material_master | |
| discipline | enum | 土建 / 安装 |
| price_excl_tax | decimal(18,6) | 不含税预算价（与采购单价同口径，保留6位小数） |
| effective_date | date | |
| adjust_basis | enum | 固定 / 信息价 / 市场价 |
| remark | text | |

### 1.11 drawing_info 图号信息
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project | |
| drawing_no | varchar | 图号 |
| drawing_version | varchar | 图纸升版号 |
| purpose | varchar | 用途，与图号一一对应 |
| upload_date | date | |
| remark | text | |

### 1.12 dict_pressure_pipe_grade 压力管道等级字典 ★
> 光有"是否压力管道材料"这个布尔值不够——不同等级的压力管道，需要提交的资料清单不一样（比如GC1级要求的监检报告、无损检测报告等级，比GC3级严格得多）。这张字典表把"等级"和"该等级默认要交哪些资料"绑在一起，维护一次，所有该等级的物资都能带出默认清单，不用每条需求计划明细手动重复填一遍。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| grade_code | varchar | 等级代号，如 GC1 / GC2 / GC3（按现行《特种设备安全技术规范》分级，或按现场实际使用的其他分级方式，如长输/公用管道分级） |
| grade_name | varchar | 等级名称/说明 |
| default_required_documents | text | 该等级默认需要提供的资料清单（如"质量证明书、无损检测报告、监检报告、竣工资料"），按现场实际维护，一行一份文档类型或用顿号分隔 |
| remark | text | |

---

## 2. 需求计划模块（项目数据，提交后不可改）

### 2.1 demand_plan 需求计划主表
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| plan_no | varchar | 系统编号（对应收发存/领料单里的"计划单号"） |
| project_id | FK→project | |
| team_id | FK→team | |
| drawing_id | FK→drawing_info | |
| origin_plan_id | FK→self，可空 | 变更重报时指向原计划 |
| submitted_by | varchar | 申报人（班组一方的人员姓名，班组没有系统账号，所以是文本） |
| entered_by | FK→系统用户 | 录入人（计划员或信息管理员），系统自动记录 |
| submit_date | datetime | |
| status | enum | 草稿 / 已提交 / 已作废 |
| group_system_demand_no | varchar，可空 | 集团系统需求编号。**同一项目内不能重复**（忽略首尾空格和大小写；空值不参与；已作废的需求计划所占的编号可以被再次使用） |
| remark | text | |

**约束**：status='已提交' 后，**业务内容字段**不允许 UPDATE（表头：班组、图号、申报人、备注；明细：物资、数量、单位、需用日期、压力管道相关字段、品牌/特殊要求、备注）。但有三个**状态跟踪字段**在提交后仍可由计划员和信息管理员修改，并留修改记录：表头的 `group_system_demand_no`（集团系统编号，要在集团系统录入之后才有）、明细的 `approval_status` 和 `current_submission_no`（报审进度）。内容有变更，走"新建 demand_plan + origin_plan_id 指回原计划"。

**编号**：`plan_no` 格式为 XQ + 6 位顺序号（如 XQ000123），由数据库序列生成，全库唯一。

**重报与作废**：重报（`origin_plan_id` 不为空）提交时，必须同时对原计划做作废记录——整份作废，或只作废被替代的几项——写明原因类型和说明，避免原计划和新计划重复计入需求。

**提交校验**：至少有一条明细；每条数量大于 0；每条已选物资编码（保存草稿时就已强制）；班组、图号必须属于当前项目；**不校验需用日期不得早于今天**（现场会先领料、后补计划，需用日期可能是过去的日期）。草稿可以物理删除，已提交的不可删除。

### 2.2 demand_plan_item 需求计划明细
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| demand_plan_id | FK→demand_plan | |
| line_no | int | 序号：同一计划内唯一，保存时按页面上的顺序重新编号（1、2、3……），提交后锁定；读取、查看、导出都按它排序，用来和纸质需求计划一一对应 |
| material_id | FK→material_master | **必填**：保存草稿时就必须选择物资编码。物资还没有编码的，先请计划员新建编码（信息管理员无权新建），再录入需求计划 |
| spec_text_snapshot | varchar | 申报时的规格文字快照：**提交时由系统自动生成**，内容是所关联物资的"名称 规格型号 材质 完整标准号"（如"无缝钢管 Φ159×6 20 GB/T 8163-2018"），之后即使物资编码被修改，历史计划仍显示当时的描述；提交后锁定。草稿阶段不填，界面实时显示所关联物资的当前描述 |
| qty | decimal | |
| unit | varchar | 计量单位：**一律是物资编码里登记的单位**（基本单位，如钢材用吨），不可选择；导入时表格里写的是其他单位的，系统只给数量折算提示，数量由导入人员确认。详见 T4 要求文档第 11 节 |
| need_date | date | |
| is_pressure_pipe | bool | 是否压力管道材料 |
| pressure_pipe_grade_id | FK→dict_pressure_pipe_grade，可空 | 压力管道等级，仅 is_pressure_pipe=true 时填写 |
| required_documents_note | text，可空 | 该项实际需要提供的资料清单。默认可从 `dict_pressure_pipe_grade.default_required_documents` 带出，如现场对这一项有额外/特殊要求（比如某个厂家资质另外要求），可以在这里覆盖或补充，不是简单复制等级字典 |
| brand_or_special_requirement | text | |
| import_batch_id | FK→demand_plan_import_batch，可空 | |
| approval_status | enum | 到货报审状态：不需要 / 未报审 / 报审流转中 / 退回 / 已报审闭环。**默认"未报审"**——报计划这个时点，材料显然还没走完报审，"不需要"是需要申报人主动选择的例外，不是默认值。"不需要"仅限临时使用材料、工具、部分辅材；用于工程实体的材料（含相当一部分辅材）默认都要走报审，不能默认豁免。系统只记录当前状态，不做流转控制，谁在什么时候更新可以顺带记在 remark 里，或另外挂报审单据附件 |
| current_submission_no | varchar，可空 | 报审表编号——冗余存放当前（最新一次）对应的 `approval_submission.submission_no`，方便直接在需求计划表上看到编号，不用跳转查2.4的关联表。退回重报后编号变化，这里跟着更新为最新一次的；完整的历史报审记录（含每次的编号、状态、附件）仍以2.4 `approval_submission`/`approval_submission_item` 为准，本字段只是加速查看用的冗余快照 |
| remark | text | |

> 报审相关的凭证（监理报审表、监检报告、退回意见等）作为附件挂在本条明细（`related_table='demand_plan_item'`），方便点开状态直接看到对应材料。

### 2.2a demand_plan_import_batch 需求计划Excel导入批次记录
> 一次导入 = 一个班组 + 一个文件 = 一份需求计划草稿（文件里出现多个图号则整个文件退回，由计划员拆分后再导）。批次与草稿一对一：批次指向它生成的草稿，明细（`demand_plan_item.import_batch`）也指向批次。原始 Excel 作为"导入原始文件"类型的附件挂在批次上，任何网页角色都不能删除。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project | |
| team_id | FK→team | 导入时选择的班组 |
| applicant | varchar | 申报人（导入时填写） |
| source_file_name | varchar | 原始文件名 |
| source_sha256 | varchar(64) | 文件哈希，用于发现重复导入 |
| imported_by | FK→user | |
| import_date | datetime | |
| total_rows | int | 数据行总数 |
| imported_rows | int | 实际导入的行数 |
| excluded_rows | int | 用户排除的行数 |
| demand_plan_id | FK→demand_plan | 生成的那份草稿（一对一） |
| report | JSON | 被排除的行及原因、警告汇总 |

### 2.3 demand_plan_cancellation 需求计划取消/作废记录
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| demand_plan_id | FK→demand_plan | |
| demand_plan_item_id | FK→demand_plan_item，可空 | |
| reason_type | enum | 设计变更 / 图纸升版 / 计划错误 / 其他 |
| reason_desc | text | |
| recorded_by | varchar | |
| record_date | date | |

证明材料作为附件挂在本表。

**规则**：
- 整份作废：`demand_plan_item_id` 为空，计划状态变为"已作废"。
- 部分作废：只作废指定的几项，计划状态仍保持"已提交"，被作废的明细通过作废记录标识；当计划的所有明细都已被作废时，计划状态自动变为"已作废"。
- "有效明细"= 所属计划未作废、且本条未被作废的明细。后续的采购汇总、库存平衡、领料对比，只能通过统一的"有效明细"查询入口取数。
- 作废记录一旦创建，不可修改、不可删除、不可撤销；误作废只能新建计划补报。同一条明细不能重复作废。



### 2.4 报审表管理 ★（按图号/计划单号/物资名称规格追溯报审表编号及质保资料）
> `demand_plan_item.approval_status`（状态）和 `demand_plan_item.current_submission_no`（当前报审表编号）是两个方便直接在需求计划表上一眼看到的冗余字段。真正承载完整报审历史、以及"质保资料"附件的，是下面这两张表。一份报审表通常会打包好几个物资/好几份需求计划明细一起报（比如同一批钢筋、同一图号下的几种规格一起报审），所以完整关系仍然是主表+多对多明细，`current_submission_no` 只反映"最新一次"，如果同一条明细历史上被退回重报过、或者需要看某一次具体报审的附件，还是要经2.4b关联表查到对应的 `approval_submission` 那一行。

#### 2.4a approval_submission 报审表
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project | |
| submission_no | varchar，唯一 | 报审表编号 |
| submission_date | date | 报审提交日期 |
| submitted_by | varchar | |
| status | enum | 未报审 / 报审流转中 / 退回 / 已报审闭环 |
| remark | text | 如为退回后重新报审，可在此注明对应上一次的 submission_no |

质保资料、监理报审表原件、监理签认单等作为附件挂在本表（`related_table='approval_submission'`），这就是"报审表附件存放质保资料"的落点。

#### 2.4b approval_submission_item 报审表明细（多对多，关联具体物资）
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| submission_id | FK→approval_submission | |
| demand_plan_item_id | FK→demand_plan_item，可空 | 正常需求计划的材料关联到此 |
| framework_notice_id | FK→framework_delivery_notice，可空 | 框架合同无需求计划的材料（如桥架、支吊架）关联到此 |
| remark | text | |

**查询方式（对应您的需求）**：给定图号/计划单号/物资名称+规格，先定位到 `demand_plan_item`（经 `demand_plan.drawing_id`→图号、`demand_plan.plan_no`→计划单号、`material_id`→名称规格三条路径都能查到同一条明细）。最快的方式是直接读该行的 `current_submission_no` 拿到报审表编号；如果要看完整报审历史（含退回重报的每一次记录）或者要拿附件，再经 `approval_submission_item` 找到对应的 `approval_submission`，取上面挂的 attachment（质保资料）即可完成追溯。框架合同材料同理，只是中间换成 `framework_delivery_notice`。

> 补充说明：`inbound_receipt_item.quality_cert_no` 是供应商随货带的质保书编号本身，`approval_submission.submission_no` 是项目部/监理这边报审流转单据的编号，两者不是同一件事——质保书是报审时要附的材料之一（连同厂家资质、监检报告等一起打包报审），但报审表编号是走流程时新生成的单据号。实际使用中，质保书扫描件既可以挂在 `inbound_receipt_item`（收货凭证角度），也可以挂在 `approval_submission`（报审流转角度），建议以后者为准、前者留空或互相引用，避免同一份文件重复上传两处管理不一致。

---

## 3. 采购模块

### 3.1 procurement_plan 采购计划主表
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| plan_no | varchar | 系统编号（采购计划编号；收发存-入库汇总里的"计划单号"实际取自需求计划编号，见2.1） |
| project_id | FK→project | |
| created_by | varchar | |
| create_date | date | |
| status | enum | 草稿 / 已上报集团 / 已完成采购（仅进度标记）/ 已作废 |
| group_system_procurement_no | varchar，可空 | 已上报后仍可修改（状态跟踪字段，记录修改人和时间）。**同一项目内不能重复**（忽略首尾空格和大小写；空值不参与；已作废的采购计划所占用的编号可以被再次使用） |
| remark | text | |
| void_reason | text | 作废原因，作废时必填 |
| voided_by / voided_at | FK→user / datetime | 作废人、作废时间。不单独建作废记录表 |

### 3.2 procurement_plan_item 采购计划明细
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| procurement_plan_id | FK→procurement_plan | |
| material_id | FK→material_master | |
| line_no | int | 序号，保存时按页面顺序重新编号，从 1 开始 |
| discipline | enum | 专业：土建 / 安装，取自来源需求计划的班组。预算价土建、安装可能不同，所以同一物资按专业分条汇总；同一采购计划内（物资、专业）不重复 |
| qty_needed_total | decimal | |
| qty_from_stock_balance | decimal | 库存平衡抵扣数量 |
| qty_to_purchase | decimal | = qty_needed_total − qty_from_stock_balance |
| unit | varchar | |
| remark | text | |

### 3.3 procurement_plan_item_demand_link 采购明细 ↔ 需求明细 关联表（多对多）★
> 采购盈亏分析（9.7）按此表的 `allocated_qty` 把采购数量/金额拆到每个需求计划明细（进而得到图号/用途/班组）。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| procurement_plan_item_id | FK→procurement_plan_item | |
| demand_plan_item_id | FK→demand_plan_item | |
| allocated_qty | decimal | 纳入数量：这条需求明细有多少数量被纳入这条采购明细（页面上叫"纳入数量"，业务上也叫"分摊"）。作用：①防止同一需求被重复采购（需求数量 − 已纳入 = 待汇总）；②一条采购明细来自多个班组、图号时，记录各占多少，用于追溯和采购盈亏分析 |

### 3.4 stock_balance_record 库存平衡记录
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| procurement_plan_item_id | FK→procurement_plan_item | |
| inventory_stock_id | FK→inventory_stock | 被平衡掉的库存批次，必须满足 `balance_status=可平衡` 且尚未被任何需求领用 |
| qty | decimal | |
| remark | text | 需注明"确认此库存当前无在途需求"的依据 |

### 3.5 procurement_contract 采购合同/采购结果
> 采购在集团系统完成，本系统滞后手工补录。新增"采购来源/委托"字段，对应原文档"部分零星材料或公司委托的材料由项目部完成采购"这一情况。新增 `contract_type`，区分普通采购合同和框架合同——**框架合同不对应某一次具体的采购计划**（是长期供货协议，签订后按需连续供货），所以 `procurement_plan_id` 改为可空。
> **货先到的常见情形**：供应商经常先送货，合同还没签完。做法是由计划员或信息管理员先把采购结果录入本系统（供应商、物资、价格、税率），`contract_no` 和 `sign_date` 允许为空、后补；仓库管理员再依据这条采购结果收料。合同号和签订日期长期未补的，会出现在首页待办提醒里（见0.7）。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project | |
| contract_type | enum | 普通采购合同 / 框架合同 / 商城订单（商城订单是框架合同的一种）。系统行为依赖它，所以是固定选项，不是字典 |
| procurement_plan_id | FK→procurement_plan，可空 | 框架合同不对应具体采购计划，留空。**T5b 起，普通合同的采购计划关联放在明细上（procurement_plan_item_id），一份合同可以覆盖多份采购计划的明细，所以这个字段不再使用** |
| estimate_plan_id | FK→framework_estimate_plan，可空 | 框架合同签订前，先报的整体预估计划（见3.7a），普通合同留空 |
| supplier_id | FK→supplier | |
| group_system_purchase_no | varchar，可空 | |
| contract_no | varchar，可空 | 合同编号，可后补 |
| sign_date | date，可空 | |
| framework_valid_from / framework_valid_to | date，可空 | 框架合同有效期（仅contract_type=框架合同时填写） |
| result_entry_date | date | |
| procurement_source | enum | **公司集中采购 / 公司委托项目采购 / 项目自采**（合同的属性，采购计划上显示的"采购来源"由它自动推出，详见 T5b 要求文档） |
| entrust_info | varchar，可空 | 委托方/委托说明（procurement_source为委托类型时填写） |
| status | enum | 采购结果已录入 / 合同已补录（仅数据完整度标记） |
| contract_subject | varchar | 合同标的 |
| contract_amount | decimal(18,2)，可空 | 合同金额（含税）。默认带出明细含税合计，可以修改；与明细合计相差时给出提示 |
| contact_person / contact_phone | varchar，可空 | 联系人、联系方式（默认取自供应商资料，可以按合同修改） |
| pricing_method | enum | 固定单价 / 固定总价 / 单价可调 / 总价可调。系统行为依赖它（见 T5b 要求文档 2A），所以是固定选项 |
| payment_method | varchar | 付款方式，自由填写 |
| remark | text | |

### 3.6 procurement_contract_item 采购合同明细
> 普通合同：`contracted_qty`、`unit_price_excl_tax` 是固定值，直接用于收料结算。框架合同：这里的数量/单价只是**参考值**（比如签合同时的框架数量估计、基准单价），实际每次到货的结算价按3.7的定价规则动态计算，不直接取本表的 `unit_price_excl_tax`。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| contract_id | FK→procurement_contract | |
| procurement_plan_item_id | FK→procurement_plan_item，可空 | 框架合同无对应采购计划，留空 |
| material_id | FK→material_master | |
| discipline | enum | 土建 / 安装 |
| contracted_qty | decimal，可空 | 计划采购数量（对应收发存"计划数量"）；框架合同可空或填估计量 |
| unit | varchar | |
| unit_price_excl_tax | decimal(18,6)，可空 | 普通合同为固定结算单价；框架合同为签约基准单价（参考值，不直接用于结算） |
| tax_rate | decimal(5,2) | |
| remark | text | |

### 3.7 框架合同专项设计 ★

**业务特点**：框架合同签订后，一般不再走"需求计划→采购计划"这条正式流程——尤其混凝土，是班组浇筑前直接同时通知物资部门和供应商，供应商直接送货。价格也不是固定单价，而是跟着市场价动态调整（如钢筋按"我的钢铁网"某地某时点价格为基准，波动超过阈值才调整结算价；混凝土按当地信息价乘以约定下浮比例）。

**设计方式**：框架合同跳过采购计划环节，直接从"整体预估计划（签约依据）"→"合同(已存在)"→"供货通知(替代需求计划，逐次下单)"→"收料(动态算价)"，收料及以后的库存/领料/报表环节，尽量复用主链路的表结构。

#### 3.7a framework_estimate_plan 框架合同整体预估计划 ★
> 按您的说明：混凝土、支吊架这类材料，不会按图号一份一份报需求计划，而是先报一个**整体预估的总量计划**（比如"预计全年用混凝土XX方"），据此跟供应商谈框架协议；协议签订后，实际用料时才逐次通知供应商分批供货（见3.7d）。这张表就是承载这个"整体预估"的文档，是签框架合同的依据，不细化到图号，跟"框架合同签订后不再走正式需求计划"并不矛盾——它是签约前的粗颗粒度立项依据，跟签约后的逐次供货通知是两个不同粒度的东西。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project | |
| plan_no | varchar | 预估计划编号 |
| material_id | FK→material_master | |
| estimated_total_qty | decimal | 预估总量 |
| unit | varchar | |
| estimate_period_desc | varchar | 预估覆盖的周期说明，如"项目全周期"、"2026年度" |
| created_by | varchar | |
| create_date | date | |
| remark | text | |

#### 3.7b framework_price_rule 框架合同调价规则
> 一份框架合同下，不同物资（甚至同一物资不同规格）可能各有各的调价规则，所以按"合同+物资"建一行。

> 波动阈值(5%)、基准价、下浮比例这些参数**不是一次性写死的**——同一份框架合同执行期间，双方可能协商调整这些参数（比如阈值从5%改成8%），所以本表按"合同+物资+生效日期"存多条记录，取某次结算参考日期对应的最新一条即为当期参数（做法与预算价 `budget_price` 一致）。区间浮动结算明确是**双向**的：市场价高于基准价超过阈值，往上调；低于基准价超过阈值，往下调；阈值区间内一律按合同单价不调整。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| contract_id | FK→procurement_contract | 必须是 contract_type=框架合同 |
| material_id | FK→material_master | |
| pricing_mechanism | enum | 区间浮动结算（钢筋/桥架/支吊架常用，双向调整）/ 信息价比例下浮结算（混凝土常用） |
| reference_source | enum | 我的钢铁网 / 地区信息价 / 其他 |
| reference_region | varchar | 参考价所在城市/地区 |
| price_reference_day_type | enum | 下单日 / 收货日 / 下单后N天 / 收货后N天 —— 结算依据取哪一天的市场价，按合同约定填，不同合同可能不一样 |
| price_reference_offset_days | int，可空 | 仅当 price_reference_day_type 为"下单后N天"/"收货后N天"时填写N |
| base_price | decimal(14,4)，可空 | 基准价（区间浮动结算用，签约/本次调整时按参考源在某时点的价格确定） |
| base_price_date | date，可空 | 基准价确定日期 |
| threshold_pct | decimal(5,2)，可空 | 波动阈值（区间浮动结算用，双向对称，如5%；此参数会变，见上方说明） |
| contract_unit_price | decimal(14,4)，可空 | 合同单价（区间浮动结算用，波动未超阈值时的结算价） |
| discount_pct | decimal(5,2)，可空 | 下浮比例（信息价比例下浮结算用，如"信息价×(1-下浮比例)"） |
| effective_date | date | 本组参数的生效日期 |
| remark | text | 建议写清楚公式口径，方便核对 |

唯一性约束建议：`UNIQUE(contract_id, material_id, effective_date)`；取某次结算时，按 `effective_date <= 结算参考日期` 取最新一条。

#### 3.7c market_price_record 市场参考价记录
> 用来登记某个参考来源、某地、某天的市场价，供签约定基准价、以及每次到货/下单时计算结算价使用。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| price_source | enum | 我的钢铁网 / 地区信息价 / 其他 |
| region | varchar | |
| material_id | FK→material_master，可空 | 精确到具体物资；信息价有时按大类发布，可留空只填备注说明对应哪一类 |
| price_date | date | |
| price_value | decimal(14,4) | |
| recorded_by | varchar | |
| record_date | datetime | |
| remark | text | |

#### 3.7d framework_delivery_notice 框架合同供货通知（替代需求计划）
> 班组浇筑/用料前，同时通知物资部门和供应商，本表记录这个通知动作，承载"图号/用途/班组"这些原本由需求计划提供的信息，供后续报表追溯用。系统只做记录，不做审批。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project | |
| contract_id | FK→procurement_contract | 必须是框架合同 |
| team_id | FK→team | **必填**——通知的班组，是"哪个班组使用"这个统计要求的直接落点，不允许为空 |
| material_id | FK→material_master | |
| purpose | varchar | 用途/浇筑部位（如"3号楼2层柱"），对应报表里的"用途"列 |
| drawing_id | FK→drawing_info，可空 | 图号，若有则填，混凝土通知有时没有明确图号 |
| estimated_qty | decimal | 预计数量（如混凝土方量） |
| need_date | date | |
| order_date | date，可空 | 正式向供应商下单的日期（如与notify_date不是同一天，单独记录；用于"下单日"/"下单后N天"结算依据的取值） |
| notified_by | varchar | 通知人 |
| notify_date | datetime | |
| is_pressure_pipe | bool | 是否压力管道材料（支吊架等框架合同材料如用于压力管道支撑，同样需要标注） |
| pressure_pipe_grade_id | FK→dict_pressure_pipe_grade，可空 | 压力管道等级，仅 is_pressure_pipe=true 时填写，同2.2 |
| required_documents_note | text，可空 | 该项实际需要提供的资料清单，逻辑同2.2 |
| approval_status | enum | 到货报审状态：不需要 / 未报审 / 报审流转中 / 退回 / 已报审闭环（默认"未报审"，与2.2的 `demand_plan_item.approval_status` 同一套枚举和默认值逻辑，用于走框架合同、没有正式需求计划的材料，如桥架/支吊架） |
| current_submission_no | varchar，可空 | 报审表编号，与2.2的 `demand_plan_item.current_submission_no` 同一套逻辑，冗余快照最新一次 `approval_submission.submission_no` |
| remark | text | |

> 结算参考日期的计算：按对应 `framework_price_rule.price_reference_day_type`，分别取 `order_date`（下单日/下单后N天，N=`price_reference_offset_days`）或 `inbound_receipt.receive_date`（收货日/收货后N天）。同一份框架合同不同物资、甚至不同批次合同变更后，取值方式可能不同，这也是把该字段放在 `framework_price_rule`（可按生效日期变化）而不是写死在代码里的原因。

#### 3.7e framework_delivery_allocation 到货 ↔ 下单通知 分摊关联表（多对多）★
> **要解决的问题**：班组可能一天下好几个图号的单，供应商可能把这几个图号的货分三天陆续送到；也可能第二天下的单，供应商一天就送齐了。到货数量和下单数量几乎不会完全对得上。而且钢筋/桥架/支吊架这类框架合同材料每天市场价都在变，所以"这一批到货，到底是在满足哪(几)个下单、按哪天的价结算"这件事，不能像普通材料那样简单假定一对一，必须单独建一张多对多的分摊表，由物资管理员在实际对账时手工勾对（不做自动匹配算法，因为数量、日期天然对不齐，机器猜的对应关系不可靠，人工核对更稳妥；系统只提供"当前还有哪些下单尚未领到齐"的辅助清单）。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| inbound_receipt_item_id | FK→inbound_receipt_item | 具体某一天、某一笔到货记录 |
| framework_notice_id | FK→framework_delivery_notice | 具体某一次下单通知 |
| allocated_qty | decimal | 这笔到货里，有多少数量算是在满足这个下单 |
| recorded_by | varchar | 对账/勾对人 |
| record_date | date | |
| remark | text | |

**由此支持的查询/统计**（均为查询逻辑，不额外建表）：
- 某笔到货 `inbound_receipt_item` 服务了哪几个下单/图号/班组：`GROUP BY inbound_receipt_item_id`，一笔到货的金额也按 `allocated_qty` 占比拆到各个图号/班组（用法与3.3 `procurement_plan_item_demand_link` 完全一致）。
- 某个下单 `framework_delivery_notice` 到货进度：`已到货数量 = SUM(allocated_qty) WHERE framework_notice_id=X`，`未到货数量 = estimated_qty − 已到货数量`（可正可负，正数=还没到齐，负数=超量到货，都是正常情况，不做校验拦截）。
- 到货中还没被勾对到任何下单的部分（`settlement_qty − SUM(已分摊数量)`）：视为该批次的"未分摊余量"，物资管理员后续可以继续勾对，也可以当作无来源结余处理（跟5.1的"无来源结余"批次逻辑一致）。

因为分摊关系是事后人工勾对的，`inbound_receipt_item` 入库当时不强制要求立刻分摊完（该批次照样正常入库存、正常计价），分摊可以滞后完成，不影响正常收发货节奏。

---

## 4. 入库与代用模块

### 4.1 inbound_receipt 入库单主表
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| receipt_no | varchar | 收料单号 |
| project_id | FK→project | |
| receipt_type | enum | 正常收料 / 期初导入（见4.4） —— 是否框架合同、是否动态计价，由 `contract_id`→`procurement_contract.contract_type` 及本表下方明细行是否填了 `framework_price_rule_id` 决定，不再单独枚举，避免和合同类型重复 |
| supplier_id | FK→supplier，可空 | receipt_type=期初导入 时通常无明确供应商，可空或填"原XX项目结转" |
| contract_id | FK→procurement_contract，可空 | receipt_type=期初导入 时无合同，留空；正常收料填对应合同（可以是普通合同，也可以是框架合同） |
| warehouse_id | FK→dict_warehouse | 库别 |
| warehouse_keeper | varchar | |
| receive_date | date | 收料日期（期初导入时填项目实际接收/开工日期，不是系统录入日期） |
| remark | text | |

### 4.2 inbound_receipt_item 入库明细 ★
> 字段覆盖收料单、收发存-入库汇总两张实表的列。框架合同的价格是动态算出来的，增加了几个字段承载计算过程（见下方"框架合同结算价计算"说明）。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| receipt_id | FK→inbound_receipt | |
| contract_item_id | FK→procurement_contract_item，可空 | 走正常需求计划链路时填写（普通合同必填；框架合同下如果这批材料仍然有需求计划——比如钢筋提前备料——也可以填，用于追溯图号/用途/班组，见下方说明） |
| framework_price_rule_id | FK→framework_price_rule，可空 | 只要合同是框架合同，不管有没有需求计划，都填这个字段用于动态算价；`contract_item_id` 和 `framework_price_rule_id` 可以同时有值，两者是独立的两件事——一个管"这批货对应哪个需求"，一个管"这批货怎么定价" |
| material_id | FK→material_master | 实际入库物资 |
| site_qty | decimal | 现场清单数量 |
| site_unit | varchar | |
| settlement_qty | decimal | 结算数量/入账数量 |
| settlement_unit | varchar | |
| settlement_source | enum | 理论重量换算 / 实际过磅结算 / 供货清单直接按吨结算 |
| actual_weighed_qty | decimal，可空 | 实际过磅重量 |
| weighing_diff | decimal，可空 | = actual_weighed_qty − settlement_qty |
| unit_price_excl_tax | decimal(18,6) | 不含税单价，保留6位小数；收料保存后不可修改 |
| tax_rate | decimal(5,2) | 税率，百分数（13% 存 13.00），常用档位 13 / 10 / 9 / 3；收料保存后不可修改 |
| amount_excl_tax | decimal(14,2) | = round2(settlement_qty × unit_price_excl_tax) |
| tax_amount | decimal(14,2) | 增值税额 = round2(amount_excl_tax × tax_rate / 100) |
| unit_price_incl_tax | decimal(14,2) | = round2(unit_price_excl_tax × (1 + tax_rate / 100))，含税价格只保留两位 |
| amount_incl_tax | decimal(14,2) | = amount_excl_tax + tax_amount |
| quality_cert_no | varchar，可空 | 质保书号（对应收料单/领料单里的"质保书号"列） |
| quality_status | enum | 合格 / 不合格 —— 来料检验结果（见0.5说明，替换原先的库存状态设计） |
| is_substitution | bool | |
| origin_note | varchar，可空 | 物资来源说明，正常收料一般不填；期初导入时用来注明"原XX项目结转"等（见4.4） |
| market_price_on_delivery | decimal(14,4)，可空 | 框架合同收料时，按对应 `framework_price_rule.price_reference_day_type` 规则取到的参考市场价（取自 market_price_record 或人工录入），具体取哪一天见3.7d的说明 |
| price_calc_detail | text，可空 | 框架合同结算价的计算过程文字记录，如"基准价4200，阈值5%，当日市场价4550，超出210元/吨，结算价=合同价+210"，方便日后核对 |
| direct_consumption | bool，默认false | 是否"到货即用、不占用库存"的材料（混凝土等）。为true时不生成 inventory_stock 批次；归属哪个班组/图号，看这笔到货在 `framework_delivery_allocation` 里分摊给了哪个下单通知（混凝土通常是送到就直接对应一个浇筑部位，分摊多为即时、1:1完成，不像钢筋会跨天延后勾对），系统据此自动生成对应的领料记录（见5.3说明） |
| remark | text | |

说明：钢管/钢板类由理论重量换算得出 `settlement_qty`；如现场有过磅，`actual_weighed_qty` 单独记录，`weighing_diff` 供核对。桥架类没有换算关系，`settlement_qty` 由人工按到货清单及合同吨价直接录入。**只有 `quality_status=合格` 的入库明细才会生成可用库存批次**（见5.1），不合格的走退货/让步接收等线下流程，本系统只需要记录检验结果。

**价格口径与修改规则**：
- 不含税单价保留6位小数；含税单价、各类金额、税额保留2位小数。
- 含税金额以"不含税金额 + 税额"为准，**不等于**"数量 × 含税单价"，两者可能相差几分钱，属正常现象。
- 收料保存后，单价和税率不可修改。录错了只能作废该收料单后重录；已被领用的收料单，要先作废下游单据才能作废。

**框架合同结算价计算**（`unit_price_excl_tax` 的取值方式，两种机制择一）：
- **区间浮动结算**（钢筋/桥架/支吊架）：取 `market_price_on_delivery` 与 `framework_price_rule.base_price` 比较，偏离幅度未超过 `threshold_pct` 时，`unit_price_excl_tax = contract_unit_price`；超过阈值时，只把超出阈值以外的部分加/减到合同单价上：`unit_price_excl_tax = contract_unit_price ± (|market_price_on_delivery − base_price| − base_price×threshold_pct)`，符号跟偏离方向一致。
- **信息价比例下浮结算**（混凝土）：`unit_price_excl_tax = market_price_on_delivery ×(1 − discount_pct)`，这里 `market_price_on_delivery` 取当期地区信息价。
- 两种情况都建议把计算过程写进 `price_calc_detail`，供结算核对，不依赖系统重新反算。

### 4.3 material_substitution 材料代用记录
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| inbound_receipt_item_id | FK→inbound_receipt_item | |
| original_material_id | FK→material_master | |
| substituted_material_id | FK→material_master | |
| proposer | enum | 供应商提出 / 设计变更 / 图纸升版 / 其他 |
| reason_desc | text | |
| recorded_by | varchar | |
| record_date | date | |

依据材料作为附件挂在本表。

### 4.4 opening_balance_import_batch 期初库存导入批次 ★（新项目承接旧项目结存物资）
> 场景：工程刚开始时，很多物资是接收之前一个或几个已完工项目的结存，没有正式调拨单据，需要管理员手工批量导入建账。
>
> **实现思路**：不单独建一套平行的库存写入逻辑，而是把"期初导入"处理成收料的一种特殊类型——导入时系统自动生成一张 `receipt_type=期初导入` 的 `inbound_receipt`（无供应商、无合同），Excel里每一行落地为这张收料单下的一条 `inbound_receipt_item`（`unit_price_excl_tax` 由管理员按原项目账面价或评估价手工填写，`origin_note` 注明来源，如"原XX标段结转，无正式调拨单"）。这样后续库存批次生成（5.1）、库存统计报表（9.3子表3）都直接复用现有逻辑，不需要任何特殊分支处理。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project | 接收方（新）项目 |
| generated_receipt_id | FK→inbound_receipt | 系统自动生成、承载本批数据的期初收料单 |
| imported_by | varchar | 管理员 |
| import_date | datetime | |
| source_file_name | varchar | 原始Excel文件名 |
| source_description | text | 整体来源说明，如"承接A标段、B标段结转物资" |
| total_rows / success_rows / fail_rows | int | |
| error_log | text | 未导入成功的行及原因（物资未匹配上、数量格式错误等） |
| remark | text | |

导入模板建议列：物资名称、规格型号、材质、标准号（可选）、计量单位、数量、单价（不含税，管理员按原项目账面价/评估价填写）、质保书号（如有）、来源说明（如"原XX项目结转"）。

物资匹配逻辑与2.2a需求计划Excel导入一致：按"名称+规格型号+材质"模糊匹配 `material_master`，匹配不上的行提示人工在导入界面手动选择或新建编码。原始Excel、以及如果有的任何非正式凭证（交接记录、照片等，即使不是正式调拨单）都可以作为附件挂在 `opening_balance_import_batch` 或生成的 `generated_receipt_id` 对应的收料单上，留作依据。

导入成功的行生成的库存批次（5.1）默认 `balance_status=可平衡`（因为没有对应任何本项目的需求计划，天然属于"无来源结余"，可以直接进入下一次采购计划的库存平衡环节）。

---

## 5. 库存与领料模块

### 5.1 inventory_stock 库存批次表 ★（批次 = 来源收料记录）
> 关于"库存状态"，按您的说明区分两个不同概念，分别用两个字段表达：
> - `quality_status`（合格/不合格）：来料检验结果，继承自收料记录，是物理质量层面的状态。
> - `balance_status`（可平衡/不可平衡）：这批库存能不能被计划员在下次编制采购计划时用来"抵扣需求、少采购"，是业务可用性层面的状态，和质量无关（即使合格的库存，如果已被其他工序预留、或数量太少太杂不值得平衡，也可以标记为不可平衡）。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project | |
| material_id | FK→material_master | |
| location_type | enum | 仓库 / 班组 |
| team_id | FK→team，可空 | location_type=班组 时必填 |
| warehouse_id | FK→dict_warehouse，可空 | location_type=仓库 时填写 |
| source_inbound_receipt_item_id | FK→inbound_receipt_item | 来源收料记录，批次的单价/税率/质保书号/入库日期/收料单号均从此追溯 |
| qty_on_hand | decimal | 该批次当前结余量 |
| unit | varchar | |
| quality_status | enum | 合格 / 不合格（继承自来源收料记录） |
| balance_status | enum | 可平衡 / 不可平衡（默认可平衡，仅 location_type=仓库 且 quality_status=合格 的批次才有意义；计划员可手工调整） |
| last_updated | datetime | |

唯一性约束：`UNIQUE(project_id, material_id, location_type, team_id, source_inbound_receipt_item_id)`

> 库存统计报表（9.3的第3个sheet）直接从本表 + `source_inbound_receipt_item_id` 关联到 `inbound_receipt_item`（拿单价/税率/质保书号）和 `inbound_receipt`（拿收料日期/收料单号）即可生成，不需要额外字段冗余存储。

### 5.2 inventory_transaction 库存流水账
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project | |
| material_id | FK→material_master | |
| location_type | enum | 仓库 / 班组 |
| team_id | FK→team，可空 | |
| source_inbound_receipt_item_id | FK→inbound_receipt_item | 对应哪个库存批次 |
| demand_plan_item_id | FK→demand_plan_item，可空 | 仅领料/退料类流水填写，记录这次出入库是为了满足哪个需求 |
| transaction_type | enum | 入库 / 领料出仓 / 领料入班组 / 退料出班组 / 退料入仓 / 调拨转出 / 调拨转入 / 盘点调增 / 盘点调减 |
| ref_table / ref_id | varchar/int | 来源单据 |
| qty_change | decimal | |
| balance_after | decimal | |
| transaction_date | date | |
| operator | varchar | |

### 5.3 requisition 领料单主表（仓库→班组）
> 字段覆盖领料单实表：领用单位、编号、日期。"费用归属"不单独建字段——按您的说明，材料费用归属就是"哪个班组领用，费用就转到哪个班组"，直接等于本单的 `team_id`，出库汇总报表里"费用归属"列直接取 `team.team_name` 即可，不需要额外字段。
> `demand_plan_id` 改为可空：框架合同材料（尤其混凝土）没有正式需求计划，领用凭 `framework_notice_id` 追溯图号/用途/班组。`direct_consumption=true` 的收料明细，按它在 `framework_delivery_allocation` 里的分摊记录，**逐条**自动生成领料单+领料明细（每条分摊对应一条 `requisition_item`，`issued_qty`=`allocated_qty`，`team_id`/`framework_notice_id` 取自对应的下单通知），做到"到货即领用"，不在库存里停留；如果这笔到货还有尚未勾对分摊的余量，则暂不生成领料记录，等分摊补齐后再生成（正常情况下混凝土到货应即时完成分摊，不会积压）。

| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| requisition_no | varchar | 领料单编号 |
| project_id | FK→project | |
| team_id | FK→team | 领用单位 |
| demand_plan_id | FK→demand_plan，可空 | 正常领料填写；框架合同直接消耗自动生成的领料单、以及整单都是"待补计划"的领料单可为空 |
| framework_notice_id | FK→framework_delivery_notice，可空 | 框架合同直接消耗自动生成的领料单，关联对应供货通知 |
| warehouse_id | FK→dict_warehouse | 发料仓库 |
| apply_date | date | |
| reviewed_by | varchar | 计划员审核纸质单据签字（仅记录） |
| review_date | date | |
| issued_by | varchar | 仓库管理员 |
| issue_date | date | 领用日期 |
| remark | text | |

纸质领料单签字扫描件作为附件挂在本表。发料按批次先进先出（`source_inbound_receipt_item_id`）扣减仓库级库存，同时生成同批次的班组级库存。

### 5.4 requisition_item 领料明细
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| requisition_id | FK→requisition | |
| material_id | FK→material_master | |
| demand_plan_item_id | FK→demand_plan_item，可空 | 关联需求计划明细（带出图号/用途，用于超领/节约对比）；框架合同直接消耗、或 `plan_link_status=待补计划` 时为空 |
| plan_link_status | enum | 已关联 / 待补计划。现场很少但无法杜绝"先领料、后补计划"：仓库管理员发料时可选"待补计划"；需求计划补报后，由计划员补关联（回填 `demand_plan_item_id`，状态改为"已关联"）。补关联只改归属、不影响库存，所以允许在发料之后进行，并留修改历史 |
| plan_linked_by | varchar，可空 | 补关联人 |
| plan_linked_date | date，可空 | 补关联日期 |
| source_inbound_receipt_item_id | FK→inbound_receipt_item，可空 | 实际发出的具体批次（决定单价、质保书号），系统按FIFO自动匹配，允许人工调整 |
| applied_qty | decimal | |
| issued_qty | decimal | |
| unit | varchar | |
| remark | text | |

### 5.5 return_order 退料单（班组→仓库）/ return_order_item 退料明细
| 字段（主表） | 类型 | 说明 |
|---|---|---|
| id | PK | |
| return_no | varchar | |
| project_id | FK→project | |
| team_id | FK→team | |
| related_requisition_id | FK→requisition，可空 | |
| return_date | date | |
| warehouse_keeper | varchar | |

| 字段（明细） | 类型 | 说明 |
|---|---|---|
| id | PK | |
| return_id | FK→return_order | |
| material_id | FK→material_master | |
| source_inbound_receipt_item_id | FK→inbound_receipt_item，可空 | 退回对应批次 |
| qty | decimal | |
| unit | varchar | |
| reason | text | |

### 5.6 transfer_order 调拨单（仅项目之间）/ transfer_order_item 调拨明细
| 字段（主表） | 类型 | 说明 |
|---|---|---|
| id | PK | |
| transfer_no | varchar | |
| from_project_id | FK→project | |
| to_project_id | FK→project | |
| transfer_date | date | |
| operator | varchar | |
| remark | text | |

| 字段（明细） | 类型 | 说明 |
|---|---|---|
| id | PK | |
| transfer_id | FK→transfer_order | |
| material_id | FK→material_master | |
| source_inbound_receipt_item_id | FK→inbound_receipt_item，可空 | 保留原批次质保书等追溯信息 |
| qty | decimal | |
| unit | varchar | |

转出方仓库级批次 −qty，转入方新增一条仓库级库存（`source_inbound_receipt_item_id` 沿用原批次，供转入项目继续追溯来源），并记两条流水。

---

## 6. 盘点模块

### 6.1 stocktaking 盘点主表
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| stocktaking_no | varchar | |
| project_id | FK→project | |
| location_type | enum | 仓库 / 班组 |
| team_id | FK→team，可空 | |
| period_type | enum | 月盘 / 季盘 / 年盘 |
| period | varchar | 如 2026-06 |
| stocktaking_date | date | |
| status | enum | 盘点中 / 已完成调整 |

### 6.2 stocktaking_item 盘点明细
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| stocktaking_id | FK→stocktaking | |
| inventory_stock_id | FK→inventory_stock | 按批次盘点 |
| book_qty | decimal | |
| actual_qty | decimal | |
| diff_qty | decimal | |
| diff_reason | text | |

### 6.3 stocktaking_adjustment 盘点调整
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| stocktaking_item_id | FK→stocktaking_item | |
| adjust_qty | decimal | |
| inventory_transaction_id | FK→inventory_transaction | |
| adjusted_by | varchar | |
| adjust_date | date | |

---

## 7. 附件与压力管道监检模块

### 7.1 attachment
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| related_table | varchar | |
| related_id | int | |
| attachment_type | enum | 合同 / 厂家资质 / 质保书 / 监检报告 / 变更依据 / 送货单扫描件 / 到货照片 / 领料单扫描件 / 退料单扫描件 / 调拨单扫描件 / 盘点表扫描件 / 发票 / 微信聊天记录 / 导入原始文件 / 其他 |
| file_name | varchar | |
| file_url | varchar | |
| upload_by | varchar | |
| upload_date | datetime | |
| remark | text | |

### 7.2 pressure_pipe_inspection_batch 压力管道监检批次主表（不跨项目）
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project，必填 | |
| batch_no | varchar | |
| inspection_org | varchar | |
| inspection_date | date | |
| status | enum | 待监检 / 监检中 / 已完成 |
| remark | text | |

### 7.3 pressure_pipe_inspection_batch_item 监检批次明细
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| batch_id | FK→pressure_pipe_inspection_batch | |
| inbound_receipt_item_id | FK→inbound_receipt_item | |
| remark | text | |

---

## 8. 发票模块 ★（处理"发票与合同存在几分钱尾差"的问题）

### 8.1 invoice 发票主表
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| invoice_no | varchar | 发票号 |
| project_id | FK→project | |
| supplier_id | FK→supplier | |
| contract_id | FK→procurement_contract | |
| invoice_date | date | |
| invoice_type | enum | 增值税专用发票 / 普通发票 |
| amount_incl_tax_manual | decimal(14,2) | 发票上打印的价税合计 |
| tax_amount_manual | decimal(14,2) | 发票上打印的税额 |
| remark | text | |

### 8.1a invoice_inbound_link 发票 ↔ 入库单 关联表（多对多）
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| invoice_id | FK→invoice | |
| inbound_receipt_id | FK→inbound_receipt | |
| matched_qty | decimal，可空 | |
| remark | text | |

### 8.2 invoice_item 发票明细
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| invoice_id | FK→invoice | |
| material_id | FK→material_master | |
| inbound_receipt_item_id | FK→inbound_receipt_item，可空 | |
| qty | decimal | |
| unit_price_excl_tax_raw | decimal(18,6) | 发票高精度不含税单价 |
| amount_excl_tax_calculated | decimal(14,2) | 系统计算金额 |
| amount_excl_tax_final | decimal(14,2) | 人工确认金额 |
| tax_amount_calculated | decimal(14,2) | |
| tax_amount_final | decimal(14,2) | |
| diff_amount / diff_tax | decimal(14,2) | 计算值与确认值之差，供核对 |
| remark | text | |

---

## 9. 统计报表与Excel导出（对齐您提供的真实模板）

### 9.1 收料单（单据，逐张打印/导出）
来源：`inbound_receipt` + `inbound_receipt_item`。

**表头**：日期、编号（收料单号）、供应单位、发票号码
**列**：物资名称、型号规格、材质、单位、数量（settlement_qty）、不含税单价、不含税金额、税率、增值税（tax_amount）、含税单价、含税总金额、质保书号

### 9.2 领料单（单据，逐张打印/导出）
来源：`requisition` + `requisition_item`。

**表头**：领用单位、编号（领料单号）、日期
**列**：物资名称、规格型号、材质、单位、数量、单价（unit_price_excl_tax，取自批次来源）、总价、计划单号（`demand_plan.plan_no`，框架合同直接消耗时此列为空）、图号/使用部位（正常领料经`demand_plan_item`→`drawing_info`；框架合同领料经`requisition_item.framework_notice_id`→`purpose`/`drawing_id`）、质保书号（经source_inbound_receipt_item_id关联）

> "待补计划"的领料行：计划单号、图号/使用部位暂为空，备注列自动标注"待补计划"；补关联后自动恢复正常显示。收发存的出库汇总同理。

### 9.3 收发存（月度台账，三个子表，对应您的"收发存.xlsx"结构）

**子表1：项目入库汇总**
来源：`inbound_receipt` + `inbound_receipt_item` + `procurement_contract`
**列**：序号、物资名称、型号规格、材质、单位、计划单号（需求计划编号，普通合同经`procurement_plan_item_demand_link`从采购明细追溯到`demand_plan.plan_no`；框架合同经`framework_delivery_allocation`追溯到`framework_delivery_notice`，一笔到货对应多个下单/图号时全部列出并按`allocated_qty`占比拆分金额）、计划数量（procurement_contract_item.contracted_qty，框架合同可空）、入账数量（settlement_qty）、不含税采购单价、不含税采购总价、税率、增值税、含税采购单价、含税采购总价、采购合同（contract_no）、收料单号、发票号（经invoice_inbound_link）、收料日期、供应单位、库别（warehouse_id）、采购来源（procurement_source）、委托（entrust_info）、月度（取自收料日期）、备注

**子表2：项目出库汇总**
来源：`requisition` + `requisition_item` + `demand_plan_item`→`drawing_info`（正常领料）或 `framework_notice_id`（框架合同直接消耗自动生成的领料，见4.2）
**列**：序号、物资名称、型号规格、材质、单位、数量（issued_qty）、不含税出库单价、不含税出库总价、含税出库单价、含税出库总价、计划单号（demand_plan.plan_no，框架合同直接消耗为空）、工程图号、用途（正常走demand_plan_item→drawing_info，框架合同走framework_notice_id）、发料仓库（warehouse_id）、领料单位（team，即费用归属所在班组）、领用日期（issue_date）、领料单编号、费用归属（=领料单位team.team_name，材料费用直接转到该班组）、月份、备注

**子表3：项目库存统计**（"XX年XX月份在库物资库存统计表"，只统计物资部门/仓库级库存，不含班组库存）
> 混凝土等 `direct_consumption=true` 的框架合同材料不会出现在这张表里——它们收料后立即自动出库消耗，不生成库存批次。

来源：`inventory_stock`（`location_type=仓库`，`qty_on_hand>0` 的批次）+ 经 `source_inbound_receipt_item_id` 关联 `inbound_receipt_item` / `inbound_receipt`
**列**：序号、名称、型号规格、材质、单位、数量（qty_on_hand）、不含税入库单价、不含税入库总价、含税入库单价、含税入库总价、库存物资入库时间（receive_date）、库存物资所属收料单号（receipt_no）、备注

### 9.4 实际供货表（按合同分开统计）
来源：`inbound_receipt` + `inbound_receipt_item` 按 supplier + contract + 月份 汇总，可关联 `invoice_inbound_link` 取发票号。框架合同的到货记录（`contract_type=框架合同`）同样按此规则汇总，`unit_price_excl_tax` 用的是每次动态算出来的结算价，不影响汇总逻辑。

**表头**：供货单位、编号
**列**：月份、供应商名称、合同号、物资名称、型号规格、单位、数量（settlement_qty汇总）、材质、单价（含税）、金额（含税）

### 9.5 采购盈亏分析（无固定模板，按您给的公式实现）
来源：普通合同经 `procurement_plan_item_demand_link.allocated_qty` 拆到每个 `demand_plan_item`（带出图号/用途/班组）；框架合同经 `framework_delivery_allocation.allocated_qty` 拆到每个 `framework_delivery_notice`（同样带出图号/用途/班组，一笔到货可能同时拆给好几个不同图号的下单，按分摊数量占比拆分金额），两条路径 UNION 后统一对比 `budget_price`。

**公式**（按您的原话）：
`盈亏金额 = 预算价 × 数量 − 不含税采购价 × 数量`
结果为正 = 采购价低于预算价，有盈余；结果为负 = 采购价高于预算价，有亏损。框架合同物资的"不含税采购价"就是每次动态算出的结算价（`inbound_receipt_item.unit_price_excl_tax`），公式不变。

**列**：所分析的月/年、物资名称、规格型号、计量单位、数量、标准号、图号、用途、申报计划班组、不含税采购单价、不含税采购金额、税率、含税单价、含税金额、预算价、预算金额（=预算价×数量）、盈亏金额

### 9.6 report_export_log 报表/单据导出记录（留痕用）
| 字段 | 类型 | 说明 |
|---|---|---|
| id | PK | |
| project_id | FK→project | |
| report_type | enum | 收料单 / 领料单 / 收发存 / 实际供货表 / 采购盈亏分析 |
| period | varchar | |
| ref_id | int，可空 | 若为单据导出（收料单/领料单），记录对应单据id |
| generated_by | varchar | |
| generate_date | datetime | |
| file_url | varchar | |
| remark | text | |

---

## 10. 核心实体关系简述

```
project ──< team ──< demand_plan ──< demand_plan_item
                         │                   │
                         └──< demand_plan_cancellation
                         
demand_plan_item >──< procurement_plan_item_demand_link >──< procurement_plan_item ──< procurement_plan

procurement_plan_item ──< procurement_contract_item ──< procurement_contract ──< inbound_receipt

inbound_receipt ──< inbound_receipt_item ──(可选)── material_substitution
                            │
                            └──(生成仓库级批次)──> inventory_stock (source_inbound_receipt_item_id)

inventory_stock(批次) ──< inventory_transaction ──> 领料/退料/调拨/盘点调整均按 source_inbound_receipt_item_id 批次流转
requisition_item ──> demand_plan_item（记录这次领用满足哪个需求，带出图号/用途/班组）

invoice ──< invoice_inbound_link >──< inbound_receipt

pressure_pipe_inspection_batch ──< pressure_pipe_inspection_batch_item ──> inbound_receipt_item

demand_plan_item / framework_delivery_notice >──< approval_submission_item >──< approval_submission（报审表，挂质保资料附件，凭图号/计划单号/物资名称规格可查到报审表编号及资料）

material_master ──< material_alias / material_unit_conversion
material_master ──> standard_reference ──> standard_reference(自关联版本链)

【框架合同并行路径，跳过采购计划环节】
framework_estimate_plan（整体预估计划，签约依据）──> procurement_contract(contract_type=框架合同)
procurement_contract(框架合同) ──< framework_price_rule(按生效日期存多版参数)
procurement_contract(框架合同) ──< framework_delivery_notice（班组下单通知，替代需求计划，必填team_id，承载图号/用途/班组）
inbound_receipt(可关联框架合同) ──< inbound_receipt_item(framework_price_rule_id算价, direct_consumption标记)
inbound_receipt_item >──< framework_delivery_allocation >──< framework_delivery_notice （到货↔下单，多对多，人工勾对，解决"下单与到货天然对不齐"的结算问题）
inbound_receipt_item(direct_consumption=true) ──按分摊记录逐条自动生成──> requisition + requisition_item（到货即消耗，不进inventory_stock）

demand_plan_item / framework_delivery_notice ──> dict_pressure_pipe_grade（压力管道等级，带出默认所需资料清单）

* 表 ──> attachment（多态挂载）
```

---

## 11. 设计确认情况

至此，前面几轮提出的问题都已按您的确认落实：

- 收发存-入库汇总的"计划单号" = **需求计划编号**（`demand_plan.plan_no`，经采购明细↔需求明细关联表追溯，一笔采购对应多个需求计划时列出全部）。
- "费用归属"**不单独建字段**，直接等于该次领料的班组（`requisition.team_id`），哪个班组领用，费用就归属哪个班组，出库汇总报表直接取班组名称。
- 实际供货表按**含税**口径统计。
- 库存统计报表**只统计仓库级（物资部门库存）**，不含班组库存。

目前设计已经覆盖原始需求文档的全部13条要求、以及本轮补充的库存分级、报表格式、审批简化、期初库存导入（4.4）、**框架合同调价机制**（3.7）等要求。

框架合同这轮的三点确认都已落实：

- 区间浮动**双向**调整，且阈值（原5%）、基准价、下浮比例等参数不写死——`framework_price_rule` 改成按"合同+物资+生效日期"存多条记录，参数可以随合同执行过程调整，取结算参考日期对应的最新一条。
- 结算依据日**按合同约定灵活配置**：`price_reference_day_type` 支持下单日/收货日/下单后N天/收货后N天，`framework_delivery_notice` 增加了 `order_date`（下单日）字段配合取值。
- 钢筋等可入库材料**可能同时有需求计划又用框架合同动态计价**：`inbound_receipt_item` 的 `contract_item_id`（对应需求，追溯图号/用途/班组）和 `framework_price_rule_id`（只管算价）是两个独立字段，可以同时填，互不冲突。

**下单与到货的多对多分摊**（3.7e `framework_delivery_allocation`）。原设计假定"一次到货对应一次下单"，但实际是班组可能一天下好几个图号的单、供应商可能分好几天陆续送货，到货数量和下单数量也总有差异。改用一张多对多分摊表，由物资管理员事后手工勾对"这笔到货里，哪些数量算满足了哪个下单"，不做自动匹配（数量、日期天然对不齐，机器猜的对应关系不可靠）。这样：
- 每笔到货依然按当天市场价单独计价、单独生成库存批次，价格不会因为分摊而混淆；
- 到货的金额可以按分摊比例拆到各个图号/班组，供采购盈亏、出入库汇总报表使用；
- 每个下单的到货进度（已到货/未到齐/超量到货）可以通过分摊记录随时查询，不需要额外状态字段；
- 分摊可以滞后完成，不影响正常收发货节奏；直接消耗类材料（混凝土）通常是到货即时完成分摊。

**到货报审状态**。`demand_plan_item`（正常需求计划）和 `framework_delivery_notice`（框架合同无需求计划的材料）都增加了 `approval_status` 字段，五个状态：不需要 / 未报审 / 报审流转中 / 退回 / 已报审闭环，**默认"未报审"**（报计划的时点材料显然还没走完报审，"不需要"要申报人主动选，仅限临时使用材料/工具/部分辅材，用于工程实体的材料默认都要走报审）。这是单纯的状态记录（跟质保书/监检报告一样是外部流程的结果），不是系统内部的审批流程，跟0.3的原则不冲突——系统只负责显示"现在是什么状态"，谁来推进这个状态、什么时候报审，都在系统外完成，相关凭证可以作为附件挂在对应明细上。

**报审表管理**（2.4 `approval_submission` + `approval_submission_item`）。之前 `approval_status` 只是个状态字段，本身查不到具体是哪张报审表、附件是什么。现在单独建了报审表主表（存报审表编号、挂质保资料附件）和多对多明细表（一份报审表可以打包多个物资/多份需求计划明细一起报），这样凭图号、计划单号、或物资名称+规格，都能一路查到对应的报审表编号，再从报审表上挂的附件里拿到质保资料，实现追溯。另外在 `demand_plan_item`（及 `framework_delivery_notice`）上直接加了 `current_submission_no` 冗余字段，不用跳转关联表就能在需求计划表上直接看到当前报审表编号，完整历史仍以2.4的表为准。

**新增：框架合同的"整体预估计划"**（3.7a `framework_estimate_plan`）。混凝土、支吊架这类材料不按图号报需求计划，而是先报一个粗颗粒度的整体预估总量（签框架合同的依据），签约后再逐次通知供应商分批供货（3.7d `framework_delivery_notice`，`team_id` 已改为必填，"哪个班组使用"这个统计要求直接落到这个字段，不允许为空）。`procurement_contract` 增加了 `estimate_plan_id` 挂钩这份预估计划，普通合同不涉及此字段留空。

**新增：压力管道等级与所需资料**（1.12 `dict_pressure_pipe_grade`）。原来只有 `is_pressure_pipe` 一个布尔值，现在 `demand_plan_item` 和 `framework_delivery_notice` 都增加了 `pressure_pipe_grade_id`（等级，如GC1/GC2/GC3）和 `required_documents_note`（该项实际需要提供的资料清单，默认从等级字典带出，可按现场实际覆盖/补充）。等级字典本身维护"这个等级默认要交哪些资料"，不用每条明细都重复填一遍。

下一步我可以据此给出可以直接导入 Baserow/NocoBase 的建表清单（含字段类型映射），或者先看某几张核心表的示例数据/录入界面草图。

**第一阶段业务规则确认（V12）**：
- 未报需求计划就领料：很少但无法杜绝，允许"先领料、后补计划"（5.4 `plan_link_status`），计划员事后补关联。
- 收料保存后不改价格和税率，录错作废重录（4.2）。
- 角色：班组不设账号；计划员权限最大；信息管理员录入需求计划；仓库管理员只能依据计划/合同收料并可看到申报信息和库存（0.6）。
- 税率常用 13% / 10% / 9% / 3%；不含税单价 6 位小数，含税价格 2 位小数（4.2）。
