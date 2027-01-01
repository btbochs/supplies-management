"""T4: 需求计划 Excel 导入服务。

解析、校验、物资匹配、临时存储。
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import uuid
import zipfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.core.models import (
    DictMaterialTexture,
    DictPressureGrade,
    DictPressurePipeGrade,
    DrawingInfo,
    MaterialMaster,
    MaterialStatus,
    MaterialVariety,
    Project,
    StandardReference,
    StandardStatus,
    Team,
)
from apps.core.services.material import (
    get_theoretical_weight,
    normalize_for_lineage,
    normalize_standard_family,
)
from apps.core.services.units import judge_import_row_unit

REQUIRED_COLUMNS = ["物资名称", "规格型号", "数量", "需用日期"]
OPTIONAL_COLUMNS = [
    "图号",
    "用途",
    "材质",
    "压力等级",
    "标准号",
    "计量单位",
    "压力管道",
    "压力管道等级",
    "备注",
    "使用部位",
]
ALL_COLUMNS = REQUIRED_COLUMNS + OPTIONAL_COLUMNS

TEMPLATE_HEADERS = [
    "图号",
    "使用部位",
    "用途",
    "物资名称",
    "规格型号",
    "材质",
    "压力等级",
    "标准号",
    "计量单位",
    "数量",
    "需用日期",
    "压力管道",
    "压力管道等级",
    "备注",
]

TEMPLATE_EXAMPLE = [
    "J1001",
    "主厂房基础",
    "主体结构",
    "无缝钢管",
    "Φ159×6",
    "20",
    "PN16",
    "GB/T 8163-2018",
    "米",
    "100",
    "2026-12-01",
    "否",
    "",
    "品牌要求：宝钢",
]

TEMPLATE_INSTRUCTIONS = [
    ["列名", "是否必填", "说明"],
    ["图号", '否（无图号时填"无图号"）', '必须是当前项目里已登记、启用的图号，或填"无图号"'],
    ["使用部位", "无图号时必填", "填写使用部位（如主厂房基础），有图号时选填"],
    ["用途", "否", "只用来核对，与图号登记的用途不一致时给黄色警告"],
    ["物资名称", "是", "物资编码的名称"],
    ["规格型号", "是", "物资编码的规格型号"],
    ["材质", "否（强烈建议填）", "不填容易匹配到多个物资"],
    ["压力等级", "否", "与压力等级字典对应（如 PN16、Class150）；不填表示不限定压力等级"],
    ["标准号", "否", "可写完整标准号（如 GB/T 8163-2018），不写则不限定标准版本"],
    ["计量单位", "否", "只用来核对，单位以物资编码为准"],
    ["数量", "是", "大于 0，最多 4 位小数"],
    ["需用日期", "是", "Excel 日期，或 2026-11-24、2026/11/24、2026年11月24日"],
    ["压力管道", "否", "是 / 否，默认'否'"],
    ["压力管道等级", "压力管道为'是'时必填", "与压力管道等级字典的代号对应（如 GC1）"],
    ["备注", "否", "品牌、颜色、特殊要求等"],
    ["", "", ""],
    ["注意", "", "一份文件只能对应一个图号（或无图号），出现多个图号整个文件会被拒绝"],
    ["注意", "", "材质、压力等级、标准号能对上已有具体物资时直接匹配；对不上但品种存在时，预览里可确认生成新物资"],
]

MAX_CELL_LENGTH = 500


def _json_default(obj):
    if isinstance(obj, Decimal):
        return str(obj)
    raise TypeError(f"Object of type {obj.__class__.__name__} is not JSON serializable")


def generate_import_template() -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "需求计划"
    ws.append(TEMPLATE_HEADERS)
    ws.append(TEMPLATE_EXAMPLE)
    from openpyxl.styles import Font

    bold_font = Font(bold=True)
    for col_idx in range(1, len(TEMPLATE_HEADERS) + 1):
        ws.cell(row=1, column=col_idx).font = bold_font

    ws2 = wb.create_sheet("填写说明")
    for row in TEMPLATE_INSTRUCTIONS:
        ws2.append(row)
    for col_idx in range(1, len(TEMPLATE_INSTRUCTIONS[0]) + 1):
        ws2.cell(row=1, column=col_idx).font = bold_font

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _check_zip_bomb(file_content: bytes) -> None:
    max_uncompressed = getattr(settings, "IMPORT_MAX_UNCOMPRESSED_SIZE", 50 * 1024 * 1024)
    if zipfile.is_zipfile(io.BytesIO(file_content)):
        try:
            with zipfile.ZipFile(io.BytesIO(file_content)) as zf:
                total = sum(info.file_size for info in zf.infolist())
                if total > max_uncompressed:
                    raise ValidationError(
                        f"文件解压后大小超过限制（{total // (1024 * 1024)} MB > {max_uncompressed // (1024 * 1024)} MB）"
                    )
        except zipfile.BadZipFile:
            pass


def _cell_to_text(cell) -> str:
    val = cell.value
    if val is None:
        return ""
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, date):
        return val.strftime("%Y-%m-%d")
    s = str(val).strip()
    return s[:MAX_CELL_LENGTH] if len(s) > MAX_CELL_LENGTH else s


def _parse_date(text: str) -> date | None:
    if not text:
        return None
    text = text.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    m = re.match(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?", text)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass
    try:
        from openpyxl.utils.datetime import from_excel

        dt = from_excel(float(text))
        if isinstance(dt, datetime):
            return dt.date()
        return dt
    except (ValueError, TypeError):
        pass
    return None


def _parse_quantity(text: str) -> Decimal | None:
    if not text:
        return None
    text = text.strip().replace(",", "")
    try:
        q = Decimal(text)
    except InvalidOperation:
        return None
    if q <= 0:
        return None
    if q.as_tuple().exponent < -4:
        return None
    return q


def _is_pressure_pipe_yes(text: str) -> bool | None:
    t = text.strip()
    if t in ("是", "yes", "Yes", "YES", "1", "true", "True"):
        return True
    if t in ("否", "no", "No", "NO", "0", "false", "False", ""):
        return False
    return None


class MaterialIndex:
    def __init__(self, materials: list[MaterialMaster]):
        self._index: dict[tuple[str, str], list[MaterialMaster]] = {}
        for m in materials:
            key = (normalize_for_lineage(m.variety.name), normalize_for_lineage(m.variety.spec_model))
            self._index.setdefault(key, []).append(m)

    def find_candidates(
        self,
        name: str,
        spec_model: str,
        texture: str = "",
        std_no: str = "",
        pressure: str = "",
    ) -> list[MaterialMaster]:
        key = (normalize_for_lineage(name), normalize_for_lineage(spec_model))
        candidates = self._index.get(key, [])
        if not candidates:
            return []

        norm_texture = normalize_for_lineage(texture) if texture else ""
        norm_std = normalize_for_lineage(std_no) if std_no else ""
        norm_pressure = normalize_for_lineage(pressure) if pressure else ""
        has_year = bool(re.search(r"-\d{4}\s*$", std_no)) if std_no else False

        result = []
        for m in candidates:
            if (
                norm_texture
                and normalize_for_lineage(m.material_texture.texture_name if m.material_texture else "") != norm_texture
            ):
                continue
            if norm_pressure:
                m_pressure = normalize_for_lineage(str(m.pressure_grade) if m.pressure_grade else "")
                if m_pressure != norm_pressure:
                    continue
            if norm_std:
                m_std_ref = m.standard_reference
                if has_year:
                    m_full_std = normalize_for_lineage(m_std_ref.standard_no if m_std_ref else "")
                    if m_full_std != norm_std:
                        continue
                else:
                    m_family = normalize_standard_family(m_std_ref.standard_family_code if m_std_ref else "")
                    search_family = normalize_standard_family(std_no)
                    if m_family != search_family:
                        continue
            result.append(m)
        return result


class VarietyIndex:
    """T5d 第 7 条：按规范化（品名、规格型号）查启用中的品种规格。"""

    def __init__(self, varieties: list[MaterialVariety]):
        self._index: dict[tuple[str, str], MaterialVariety] = {}
        for v in varieties:
            key = (normalize_for_lineage(v.name), normalize_for_lineage(v.spec_model))
            self._index.setdefault(key, v)

    def find(self, name: str, spec_model: str) -> MaterialVariety | None:
        return self._index.get((normalize_for_lineage(name), normalize_for_lineage(spec_model)))


class GenerationDicts:
    """生成新物资时把表格文本解析成字典对象（材质、压力等级、标准号）。

    只有解析成功（或该项留空）才算"表格信息足以确定"该组合。
    """

    def __init__(self):
        self.textures: dict[str, DictMaterialTexture] = {}
        for t in DictMaterialTexture.objects.filter(is_active=True):
            self.textures[normalize_for_lineage(t.texture_name)] = t
        self.grades: dict[str, DictPressureGrade] = {}
        for g in DictPressureGrade.objects.filter(is_active=True):
            self.grades[normalize_for_lineage(str(g))] = g
            self.grades[normalize_for_lineage(g.grade)] = g
        self.standards: dict[str, StandardReference] = {}
        for s in StandardReference.objects.filter(status=StandardStatus.ACTIVE):
            self.standards[normalize_for_lineage(s.standard_no)] = s

    def resolve_texture(self, text: str):
        if not text.strip():
            return None, True
        obj = self.textures.get(normalize_for_lineage(text))
        return obj, obj is not None

    def resolve_grade(self, text: str):
        if not text.strip():
            return None, True
        obj = self.grades.get(normalize_for_lineage(text))
        return obj, obj is not None

    def resolve_standard(self, text: str):
        if not text.strip():
            return None, True
        obj = self.standards.get(normalize_for_lineage(text))
        return obj, obj is not None


def build_material_index() -> MaterialIndex:
    materials = list(
        MaterialMaster.objects.filter(status=MaterialStatus.ACTIVE).select_related(
            "variety", "standard_reference", "material_texture", "pressure_grade"
        )
    )
    return MaterialIndex(materials)


def build_variety_index() -> VarietyIndex:
    varieties = list(MaterialVariety.objects.filter(status=MaterialStatus.ACTIVE))
    return VarietyIndex(varieties)


def _find_drawings(project: Project) -> dict[str, DrawingInfo]:
    result = {}
    for d in DrawingInfo.objects.filter(project=project, is_active=True):
        norm = normalize_for_lineage(d.drawing_no)
        result[norm] = d
    return result


def _find_grades() -> dict[str, DictPressurePipeGrade]:
    result = {}
    for g in DictPressurePipeGrade.objects.filter(is_active=True):
        result[normalize_for_lineage(g.grade_code)] = g
    return result


def _apply_unit_and_purpose(
    row_data: dict[str, Any],
    material: MaterialMaster,
    qty,
    qty_text: str,
    unit_text: str,
    purpose_text: str,
    drawing_text: str,
    drawings_map: dict[str, DrawingInfo],
    norm_drawing: str,
) -> None:
    """为 matched / will_generate 行计算单位折算建议、数量确认、备注追溯和用途警告。

    material 可以是已存在的具体物资，也可以是内存里未保存的临时物资（will_generate 用），
    judge_import_row_unit 只读 material.variety 和理论重量，临时实例同样适用。
    """
    from apps.core.services.units import normalize_unit as _norm_unit

    variety = material.variety
    row_data["registered_unit"] = variety.base_unit
    unit_judge = judge_import_row_unit(qty, unit_text, material)
    row_data["needs_qty_confirm"] = unit_judge["needs_qty_confirm"]
    row_data["suggested_qty"] = str(unit_judge["suggested_qty"]) if unit_judge["suggested_qty"] else None
    row_data["hint"] = unit_judge["hint"]

    norm_excel = _norm_unit(unit_text)
    norm_registered = _norm_unit(variety.base_unit)
    if norm_excel and norm_excel != norm_registered:
        qty_display = str(qty) if qty else qty_text
        row_data["remark_trace"] = f"表格原值：{qty_display} {unit_text}"
    else:
        row_data["remark_trace"] = ""

    if purpose_text and drawing_text:
        drawing_obj = drawings_map.get(norm_drawing)
        if (
            drawing_obj
            and drawing_obj.purpose
            and normalize_for_lineage(purpose_text) != normalize_for_lineage(drawing_obj.purpose)
        ):
            row_data["warnings"].append(
                {
                    "column": "用途",
                    "warning": f"用途与登记不一致：文件 {purpose_text} / 登记 {drawing_obj.purpose}",
                }
            )


def _build_gen_display(variety, texture_obj, grade_obj, std_obj) -> str:
    """预览里"将生成新物资"的显示文本，不含预计编码（编码在确认导入时才分配）。"""
    parts = [
        variety.name,
        variety.spec_model,
        texture_obj.texture_name if texture_obj else "",
        str(grade_obj) if grade_obj else "",
        std_obj.standard_no if std_obj else "",
    ]
    return " ".join(p for p in parts if p)


def _apply_no_candidate(
    row_data: dict[str, Any],
    variety_index: VarietyIndex,
    gen_dicts: GenerationDicts,
    name_text: str,
    spec_text: str,
    texture_text: str,
    pressure_text: str,
    std_text: str,
    qty,
    qty_text: str,
    unit_text: str,
    purpose_text: str,
    drawing_text: str,
    drawings_map: dict[str, DrawingInfo],
    norm_drawing: str,
) -> None:
    """没有匹配到具体物资时：判断能否"将生成新物资"，否则标未匹配。

    T5d 第 7 条 + 调整：
    - 匹配不到品种 → unmatched（不自动新建）；
    - 匹配到品种，但材质/压力等级/标准号里有填了却对不上字典的 → 信息不足以确定组合 → unmatched；
    - 匹配到品种且填的项都能解析（留空视为该项为 NULL）→ will_generate（由使用者在预览确认）。
    """
    variety = variety_index.find(name_text, spec_text)
    if variety is None:
        row_data["match_status"] = "unmatched"
        row_data["remark_trace"] = ""
        return

    texture_obj, texture_ok = gen_dicts.resolve_texture(texture_text)
    grade_obj, grade_ok = gen_dicts.resolve_grade(pressure_text)
    std_obj, std_ok = gen_dicts.resolve_standard(std_text)
    if not (texture_ok and grade_ok and std_ok):
        row_data["match_status"] = "unmatched"
        row_data["remark_trace"] = ""
        row_data["gen_insufficient"] = True
        return

    # 调整 5：组合已存在但已停用时，不得自动选中或重复新建，提示"该物资已停用"
    from apps.core.services.material import find_concrete_combination

    existing = find_concrete_combination(variety, texture_obj, grade_obj, std_obj)
    if existing is not None and existing.status != MaterialStatus.ACTIVE:
        row_data["match_status"] = "unmatched"
        row_data["remark_trace"] = ""
        row_data["gen_disabled_combo"] = True
        row_data["gen_disabled_code"] = existing.material_code
        return

    row_data["match_status"] = "will_generate"
    row_data["remark_trace"] = ""
    row_data["gen_variety_id"] = variety.pk
    row_data["gen_texture_id"] = texture_obj.pk if texture_obj else None
    row_data["gen_pressure_id"] = grade_obj.pk if grade_obj else None
    row_data["gen_std_id"] = std_obj.pk if std_obj else None
    row_data["gen_display"] = _build_gen_display(variety, texture_obj, grade_obj, std_obj)

    temp = MaterialMaster(
        variety=variety,
        material_texture=texture_obj,
        pressure_grade=grade_obj,
        standard_reference=std_obj,
    )
    _apply_unit_and_purpose(
        row_data, temp, qty, qty_text, unit_text, purpose_text, drawing_text, drawings_map, norm_drawing
    )


def parse_import_excel(
    file_content: bytes,
    filename: str,
    project: Project,
) -> dict[str, Any]:
    from openpyxl import load_workbook

    errors: list[dict[str, Any]] = []

    if not filename.lower().endswith(".xlsx"):
        if filename.lower().endswith(".xls"):
            raise ValidationError("不支持 .xls 格式，请另存为 .xlsx 后重新上传")
        raise ValidationError("只接受 .xlsx 格式文件")

    max_size = getattr(settings, "IMPORT_MAX_FILE_SIZE", 5 * 1024 * 1024)
    if len(file_content) > max_size:
        raise ValidationError(
            f"文件大小超过限制（{len(file_content) // (1024 * 1024)} MB > {max_size // (1024 * 1024)} MB）"
        )

    _check_zip_bomb(file_content)

    sha256 = hashlib.sha256(file_content).hexdigest()

    try:
        wb = load_workbook(io.BytesIO(file_content), data_only=True, read_only=True)
    except Exception:
        raise ValidationError("无法打开 Excel 文件，请确认文件格式正确") from None

    ws = wb.active
    if ws is None:
        raise ValidationError("Excel 文件没有工作表")

    header_row = None
    for row_idx, row in enumerate(ws.iter_rows(max_row=5, values_only=False), 1):
        vals = [_cell_to_text(c).strip() for c in row]
        non_empty = [v for v in vals if v]
        matched_cols = [v for v in non_empty if v in ALL_COLUMNS]
        if len(matched_cols) >= 3:
            header_row = row_idx
            header_vals = vals
            break

    if header_row is None:
        raise ValidationError("未找到表头行，请确认文件格式")

    col_map: dict[str, int] = {}
    for idx, val in enumerate(header_vals):
        if val in ALL_COLUMNS and val not in col_map:
            col_map[val] = idx

    missing_required = [col for col in REQUIRED_COLUMNS if col not in col_map]
    if missing_required:
        raise ValidationError(f"缺少必填列：{'、'.join(missing_required)}")

    drawings_map = _find_drawings(project)
    grades_map = _find_grades()
    mat_index = build_material_index()
    variety_index = build_variety_index()
    gen_dicts = GenerationDicts()

    rows: list[dict[str, Any]] = []
    drawing_rows: dict[str, list[int]] = {}
    drawing_norm_map: dict[str, str] = {}
    max_rows = getattr(settings, "IMPORT_MAX_ROWS", 1000)
    data_row_count = 0

    for actual_row_idx, row in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=False), header_row + 1):
        vals = [_cell_to_text(c) for c in row]
        if not any(v.strip() for v in vals):
            continue

        data_row_count += 1
        if data_row_count > max_rows:
            errors.append({"row": data_row_count, "column": "", "error": f"数据行数超过限制（最多 {max_rows} 行）"})
            break

        excel_row = actual_row_idx
        row_data: dict[str, Any] = {
            "excel_row": excel_row,
            "line_no": data_row_count,
            "errors": [],
            "warnings": [],
            "match_status": "",
            "material_id": None,
            "candidates": [],
        }

        drawing_text = vals[col_map["图号"]].strip() if "图号" in col_map and col_map["图号"] < len(vals) else ""
        usage_location_text = (
            vals[col_map["使用部位"]].strip() if "使用部位" in col_map and col_map["使用部位"] < len(vals) else ""
        )
        purpose_text = vals[col_map["用途"]].strip() if "用途" in col_map and col_map["用途"] < len(vals) else ""
        name_text = (
            vals[col_map["物资名称"]].strip() if "物资名称" in col_map and col_map["物资名称"] < len(vals) else ""
        )
        spec_text = (
            vals[col_map["规格型号"]].strip() if "规格型号" in col_map and col_map["规格型号"] < len(vals) else ""
        )
        texture_text = vals[col_map["材质"]].strip() if "材质" in col_map and col_map["材质"] < len(vals) else ""
        pressure_text = (
            vals[col_map["压力等级"]].strip() if "压力等级" in col_map and col_map["压力等级"] < len(vals) else ""
        )
        std_text = vals[col_map["标准号"]].strip() if "标准号" in col_map and col_map["标准号"] < len(vals) else ""
        unit_text = (
            vals[col_map["计量单位"]].strip() if "计量单位" in col_map and col_map["计量单位"] < len(vals) else ""
        )
        qty_text = vals[col_map["数量"]].strip() if "数量" in col_map and col_map["数量"] < len(vals) else ""
        date_text = (
            vals[col_map["需用日期"]].strip() if "需用日期" in col_map and col_map["需用日期"] < len(vals) else ""
        )
        pp_text = vals[col_map["压力管道"]].strip() if "压力管道" in col_map and col_map["压力管道"] < len(vals) else ""
        grade_text = (
            vals[col_map["压力管道等级"]].strip()
            if "压力管道等级" in col_map and col_map["压力管道等级"] < len(vals)
            else ""
        )
        remark_text = vals[col_map["备注"]].strip() if "备注" in col_map and col_map["备注"] < len(vals) else ""

        row_data["drawing_no"] = drawing_text
        row_data["usage_location"] = usage_location_text
        row_data["purpose"] = purpose_text
        row_data["material_name"] = name_text
        row_data["spec_model"] = spec_text
        row_data["texture"] = texture_text
        row_data["pressure"] = pressure_text
        row_data["std_no"] = std_text
        row_data["unit_text"] = unit_text
        row_data["qty_text"] = qty_text
        row_data["need_date_text"] = date_text
        row_data["pp_text"] = pp_text
        row_data["grade_text"] = grade_text
        row_data["remark"] = remark_text

        norm_drawing = normalize_for_lineage(drawing_text)
        if drawing_text and drawing_text != "无图号":
            if norm_drawing not in drawing_norm_map:
                drawing_norm_map[norm_drawing] = drawing_text
            drawing_rows.setdefault(norm_drawing, []).append(excel_row)
        else:
            drawing_rows.setdefault("__无图号__", []).append(excel_row)

        if not drawing_text and not usage_location_text:
            row_data["errors"].append({"column": "图号", "error": "无图号时必须填写使用部位"})
        if drawing_text == "无图号" and not usage_location_text:
            row_data["errors"].append({"column": "使用部位", "error": '图号为"无图号"时必须填写使用部位'})
        if not name_text:
            row_data["errors"].append({"column": "物资名称", "error": "物资名称不能为空"})
        if not spec_text:
            row_data["errors"].append({"column": "规格型号", "error": "规格型号不能为空"})

        qty = _parse_quantity(qty_text)
        if qty is None:
            row_data["needs_qty_fix"] = True
            row_data["qty_original_text"] = qty_text
        else:
            row_data["needs_qty_fix"] = False
            row_data["qty_original_text"] = ""
        row_data["qty"] = qty

        need_date = _parse_date(date_text)
        if need_date is None:
            row_data["needs_date_fix"] = True
            row_data["date_original_text"] = date_text
        else:
            row_data["needs_date_fix"] = False
            row_data["date_original_text"] = ""
        row_data["need_date"] = need_date.isoformat() if need_date else None

        pp_val = _is_pressure_pipe_yes(pp_text)
        needs_pp_fix = False
        pp_fix_fields: list[str] = []

        if pp_val is None and pp_text:
            needs_pp_fix = True
            pp_fix_fields.append("压力管道")
        is_pp = pp_val if pp_val is not None else False
        row_data["is_pressure_pipe"] = is_pp

        grade_obj = None
        if is_pp:
            if not grade_text:
                needs_pp_fix = True
                pp_fix_fields.append("压力管道等级")
            else:
                norm_grade = normalize_for_lineage(grade_text)
                grade_obj = grades_map.get(norm_grade)
                if grade_obj is None:
                    needs_pp_fix = True
                    pp_fix_fields.append("压力管道等级")

        row_data["needs_pp_fix"] = needs_pp_fix
        row_data["pp_fix_fields"] = pp_fix_fields
        row_data["pp_original_text"] = pp_text
        row_data["grade_original_text"] = grade_text
        row_data["grade_code"] = grade_text
        row_data["grade_id"] = grade_obj.pk if grade_obj else None

        row_data["excel_unit"] = unit_text
        row_data["excel_qty"] = str(qty) if qty else ""

        if name_text and spec_text and not row_data["errors"]:
            candidates = mat_index.find_candidates(name_text, spec_text, texture_text, std_text, pressure_text)
            if len(candidates) == 1:
                m = candidates[0]
                row_data["match_status"] = "matched"
                row_data["material_id"] = m.pk
                row_data["candidates"] = [_material_to_dict(m)]
                _apply_unit_and_purpose(
                    row_data, m, qty, qty_text, unit_text, purpose_text, drawing_text, drawings_map, norm_drawing
                )
            elif len(candidates) > 1:
                row_data["match_status"] = "needs_selection"
                row_data["candidates"] = [_material_to_dict(c) for c in candidates]
                row_data["remark_trace"] = ""
            else:
                _apply_no_candidate(
                    row_data,
                    variety_index,
                    gen_dicts,
                    name_text,
                    spec_text,
                    texture_text,
                    pressure_text,
                    std_text,
                    qty,
                    qty_text,
                    unit_text,
                    purpose_text,
                    drawing_text,
                    drawings_map,
                    norm_drawing,
                )
        elif not row_data["errors"]:
            row_data["match_status"] = "unmatched"
            row_data["remark_trace"] = ""

        if drawing_text and norm_drawing not in drawings_map:
            row_data["errors"].append(
                {"column": "图号", "error": f"图号 {drawing_text} 未登记，请先请信息管理员或计划员新增图号"}
            )

        rows.append(row_data)

    wb.close()

    if data_row_count == 0:
        raise ValidationError("Excel 文件没有数据行")

    drawing_check: dict[str, Any] = {"ok": True, "drawings": {}, "errors": []}
    drawing_keys = list(drawing_rows.keys())
    has_no_drawing = "__无图号__" in drawing_keys
    real_drawing_keys = [k for k in drawing_keys if k != "__无图号__"]

    if has_no_drawing and len(drawing_keys) > 1:
        drawing_check["ok"] = False
        drawing_check["errors"].append("一份文件不能同时包含有图号和无图号的行，请拆分成多个文件")
    elif has_no_drawing and len(drawing_keys) == 1:
        pass
    elif len(real_drawing_keys) > 1:
        drawing_check["ok"] = False
        drawing_check["errors"].append("一份需求计划只能对应一个图号，请拆分成多个文件后分别导入")
    elif len(real_drawing_keys) == 1:
        the_drawing = real_drawing_keys[0]
        if the_drawing not in drawings_map:
            drawing_check["ok"] = False
            drawing_check["errors"].append("图号未登记或已停用，请先请信息管理员或计划员新增图号")

    for dk, excel_rows in drawing_rows.items():
        label = drawing_norm_map.get(dk, dk) if dk != "__无图号__" else "无图号"
        row_range = _format_row_ranges(excel_rows)
        drawing_check["drawings"][label] = row_range

    return {
        "rows": rows,
        "file_errors": [e["error"] for e in errors],
        "drawing_check": drawing_check,
        "sha256": sha256,
        "filename": filename,
        "total_rows": data_row_count,
    }


def _material_to_dict(m: MaterialMaster) -> dict[str, Any]:
    return {
        "pk": m.pk,
        "material_code": m.material_code,
        "name": m.variety.name,
        "spec_model": m.variety.spec_model,
        "material_texture": m.material_texture.texture_name if m.material_texture else "",
        "pressure": str(m.pressure_grade) if m.pressure_grade else "",
        "standard_no": m.standard_reference.standard_no if m.standard_reference else "",
        "base_unit": m.variety.base_unit,
        "registered_unit": m.variety.base_unit,
        "has_conversion": bool(get_theoretical_weight(m) and (m.variety.site_unit or "").strip()),
    }


def _format_row_ranges(rows: list[int]) -> str:
    if not rows:
        return ""
    sorted_rows = sorted(rows)
    ranges = []
    start = sorted_rows[0]
    prev = sorted_rows[0]
    for r in sorted_rows[1:]:
        if r == prev + 1:
            prev = r
        else:
            if start == prev:
                ranges.append(f"第 {start} 行")
            else:
                ranges.append(f"第 {start}–{prev} 行")
            start = r
            prev = r
    if start == prev:
        ranges.append(f"第 {start} 行")
    else:
        ranges.append(f"第 {start}–{prev} 行")
    return "；".join(ranges)


def save_staging(
    parse_result: dict[str, Any],
    file_content: bytes,
    user,
    project: Project,
    team_id: int,
    applicant: str,
    responsible_planner_id: int | None = None,
) -> str:
    staging_id = str(uuid.uuid4())
    staging_dir = _get_staging_dir() / str(user.pk) / staging_id
    staging_dir.mkdir(parents=True, exist_ok=True)

    cleanup_user_staging(user)

    staging_dir.mkdir(parents=True, exist_ok=True)

    xlsx_path = staging_dir / "original.xlsx"
    xlsx_path.write_bytes(file_content)

    json_data = {
        "created_at": timezone.now().isoformat(),
        "user_id": user.pk,
        "project_id": project.pk,
        "team_id": team_id,
        "applicant": applicant,
        "responsible_planner_id": responsible_planner_id,
        "parse_result": parse_result,
    }
    json_path = staging_dir / "data.json"
    json_path.write_text(json.dumps(json_data, ensure_ascii=False, indent=2, default=_json_default), encoding="utf-8")

    return staging_id


def load_staging(staging_id: str, user, project: Project) -> dict[str, Any] | None:
    staging_dir = _get_staging_dir() / str(user.pk) / staging_id
    json_path = staging_dir / "data.json"
    if not json_path.exists():
        return None

    data = json.loads(json_path.read_text(encoding="utf-8"))

    if data.get("user_id") != user.pk:
        return None
    if data.get("project_id") != project.pk:
        return None

    created_at = datetime.fromisoformat(data["created_at"])
    if timezone.is_naive(created_at):
        created_at = timezone.make_aware(created_at)
    hours = getattr(settings, "IMPORT_STAGING_HOURS", 24)
    if (timezone.now() - created_at).total_seconds() > hours * 3600:
        cleanup_staging(staging_id, user)
        return None

    xlsx_path = staging_dir / "original.xlsx"
    if not xlsx_path.exists():
        return None

    file_content = xlsx_path.read_bytes()
    data["file_content"] = file_content
    data["file_sha256"] = hashlib.sha256(file_content).hexdigest()

    return data


def save_user_choices(
    staging_id: str,
    user,
    selections: dict[int, int],
    exclusions: list[int],
) -> None:
    """Save user's material selections and exclusions to staging JSON."""
    staging_dir = _get_staging_dir() / str(user.pk) / staging_id
    json_path = staging_dir / "data.json"
    if not json_path.exists():
        return

    data = json.loads(json_path.read_text(encoding="utf-8"))
    data["user_selections"] = {str(k): v for k, v in selections.items()}
    data["user_exclusions"] = exclusions
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=_json_default), encoding="utf-8")


def cleanup_staging(staging_id: str, user) -> None:
    import shutil

    staging_dir = _get_staging_dir() / str(user.pk) / staging_id
    if staging_dir.exists():
        shutil.rmtree(staging_dir, ignore_errors=True)


def cleanup_user_staging(user) -> None:
    import shutil

    user_dir = _get_staging_dir() / str(user.pk)
    if user_dir.exists():
        shutil.rmtree(user_dir, ignore_errors=True)


def _get_staging_dir() -> Path:
    return Path(getattr(settings, "IMPORT_STAGING_ROOT", Path(settings.BASE_DIR) / "var" / "import_staging"))


def check_duplicate_file(sha256: str, project: Project) -> dict[str, Any] | None:
    from apps.planning.models import DemandPlanImportBatch

    existing = (
        DemandPlanImportBatch.objects.filter(source_sha256=sha256, project=project)
        .select_related("imported_by")
        .first()
    )
    if existing:
        return {
            "import_date": existing.import_date.strftime("%Y-%m-%d %H:%M"),
            "imported_by": existing.imported_by.get_username(),
        }
    return None


def confirm_import(
    staging_id: str,
    user,
    project: Project,
    exclusions: list[int],
    selections: dict[int, int],
    qty_confirmed: dict[int, str] | None = None,
    date_confirmed: dict[int, str] | None = None,
    pp_confirmed: dict[int, str] | None = None,
    grade_confirmed: dict[int, str] | None = None,
    generations: list[int] | None = None,
) -> dict[str, Any]:
    """确认导入：创建批次、草稿、明细，挂原始文件附件。

    exclusions: 被排除的行号列表
    selections: 用户选择的物资 {excel_row: material_pk}
    qty_confirmed: 用户确认的数量 {excel_row: qty_str}，用于 needs_qty_confirm 行
    date_confirmed: 用户修正的日期 {excel_row: date_str}，用于 needs_date_fix 行
    generations: 使用者勾选"确认生成"的 will_generate 行号列表；这些行在导入事务里生成新物资

    返回 {"batch": DemandPlanImportBatch, "plan": DemandPlan, "excluded_count": int}
    """
    from django.db import transaction

    qty_confirmed = qty_confirmed or {}
    date_confirmed = date_confirmed or {}
    pp_confirmed = pp_confirmed or {}
    grade_confirmed = grade_confirmed or {}
    generations = set(generations or [])

    from apps.attachments.models import AttachmentType
    from apps.attachments.services.attachment import upload_attachment
    from apps.planning.models import (
        ApprovalStatus,
        DemandPlan,
        DemandPlanImportBatch,
        DemandPlanItem,
    )

    staging_data = load_staging(staging_id, user, project)
    if staging_data is None:
        raise ValidationError("导入数据已过期或不存在，请重新上传")

    parse_result = staging_data["parse_result"]
    file_content = staging_data["file_content"]
    file_sha256 = staging_data["file_sha256"]
    team_id = staging_data["team_id"]
    applicant = staging_data["applicant"]
    responsible_planner_id = staging_data.get("responsible_planner_id")

    if not parse_result.get("drawing_check", {}).get("ok", False):
        raise ValidationError("文件图号检查未通过，请重新上传")

    rows = parse_result.get("rows", [])
    total_rows = len(rows)

    mat_index = build_material_index()
    grades_map = _find_grades()

    valid_rows = []
    excluded_rows = []
    for row in rows:
        excel_row = row["excel_row"]
        line_no = row.get("line_no", excel_row)
        row_label = f"序号 {line_no}（Excel 第 {excel_row} 行）"
        if excel_row in exclusions:
            excluded_rows.append(row)
            continue

        if row.get("errors"):
            excluded_rows.append(row)
            continue

        match_status = row.get("match_status", "")
        material = None

        if match_status in ("matched", "needs_qty_confirm"):
            name = row.get("material_name", "")
            spec = row.get("spec_model", "")
            texture = row.get("texture", "")
            std_no = row.get("std_no", "")
            candidates = mat_index.find_candidates(name, spec, texture, std_no)
            if len(candidates) == 1:
                material = candidates[0]
            elif len(candidates) > 1:
                if excel_row in selections:
                    mat = _get_material_by_pk(selections[excel_row], candidates)
                    if mat:
                        material = mat
                    else:
                        raise ValidationError(f"{row_label}：提交的物资不在候选列表中")
                else:
                    raise ValidationError(f"{row_label}：多个候选物资，请选择一个")
            else:
                if excel_row in selections:
                    mat = MaterialMaster.objects.filter(pk=selections[excel_row], status=MaterialStatus.ACTIVE).first()
                    if mat:
                        material = mat
                    else:
                        raise ValidationError(f"{row_label}：选择的物资无效")
                else:
                    raise ValidationError(f"{row_label}：物资匹配失败，请重新上传")

        elif match_status == "needs_selection":
            if excel_row not in selections:
                raise ValidationError(f"{row_label}：需要选择物资")
            material = MaterialMaster.objects.filter(pk=selections[excel_row], status=MaterialStatus.ACTIVE).first()
            if not material:
                raise ValidationError(f"{row_label}：选择的物资不在候选列表中")

        elif match_status == "unmatched":
            if excel_row not in selections:
                raise ValidationError(f"{row_label}：未匹配物资，请选择或排除")
            material = MaterialMaster.objects.filter(pk=selections[excel_row], status=MaterialStatus.ACTIVE).first()
            if not material:
                raise ValidationError(f"{row_label}：选择的物资无效或已停用")

        elif match_status == "will_generate":
            if excel_row in selections:
                # 使用者已在预览里用"从品种生成"弹窗立即生成并选中了具体物资
                material = MaterialMaster.objects.filter(pk=selections[excel_row], status=MaterialStatus.ACTIVE).first()
                if not material:
                    raise ValidationError(f"{row_label}：选择的物资无效或已停用")
            elif excel_row in generations:
                # 延迟生成：先建临时物资用于单位/数量校验，正式生成放在导入事务里
                variety = MaterialVariety.objects.filter(pk=row.get("gen_variety_id")).first()
                if variety is None:
                    raise ValidationError(f"{row_label}：品种不存在，无法生成物资")
                texture = (
                    DictMaterialTexture.objects.filter(pk=row.get("gen_texture_id")).first()
                    if row.get("gen_texture_id")
                    else None
                )
                grade = (
                    DictPressureGrade.objects.filter(pk=row.get("gen_pressure_id")).first()
                    if row.get("gen_pressure_id")
                    else None
                )
                std = (
                    StandardReference.objects.filter(pk=row.get("gen_std_id")).first()
                    if row.get("gen_std_id")
                    else None
                )
                row["_gen_args"] = (variety, texture, grade, std)
                material = MaterialMaster(
                    variety=variety, material_texture=texture, pressure_grade=grade, standard_reference=std
                )
            else:
                raise ValidationError(f"{row_label}：将生成新物资，请勾选'确认生成'或排除该行")

        if material is None:
            raise ValidationError(f"{row_label}：无法确定物资")

        row["_material"] = material
        valid_rows.append(row)

    pre_errors: list[str] = []
    for row in valid_rows:
        excel_row = row["excel_row"]
        line_no = row.get("line_no", excel_row)
        row_label = f"序号 {line_no}（Excel 第 {excel_row} 行）"
        if row.get("needs_date_fix"):
            confirmed_date_str = date_confirmed.get(excel_row)
            if not confirmed_date_str:
                pre_errors.append(f"{row_label}：需用日期需修正，请填写日期")
            else:
                parsed = _parse_date(confirmed_date_str)
                if parsed is None:
                    pre_errors.append(f"{row_label}：修正的日期格式无效：{confirmed_date_str}")
        elif not row.get("need_date"):
            pre_errors.append(f"{row_label}：需用日期不能为空")
        if row.get("needs_qty_fix"):
            confirmed_qty_str = qty_confirmed.get(excel_row)
            if not confirmed_qty_str:
                pre_errors.append(f"{row_label}：数量需修正，请填写有效数量")
            else:
                try:
                    confirmed_qty = Decimal(confirmed_qty_str)
                    if confirmed_qty <= 0:
                        pre_errors.append(f"{row_label}：修正的数量必须大于 0")
                except (InvalidOperation, ValueError):
                    pre_errors.append(f"{row_label}：修正的数量格式无效：{confirmed_qty_str}")
        elif row.get("qty") is None:
            pre_errors.append(f"{row_label}：数量不能为空")
        if not row.get("unit_text", "").strip() and not row["_material"].variety.base_unit:
            pre_errors.append(f"{row_label}：单位不能为空")
        if row.get("needs_pp_fix"):
            pp_val_str = pp_confirmed.get(excel_row, "").strip()
            pp_result = _is_pressure_pipe_yes(pp_val_str)
            if pp_result is None:
                pre_errors.append(f"{row_label}：压力管道需修正，请填写'是'或'否'")
            elif pp_result:
                grade_str = grade_confirmed.get(excel_row, "").strip()
                if not grade_str:
                    pre_errors.append(f"{row_label}：压力管道为'是'时必须选择等级")
                else:
                    norm_g = normalize_for_lineage(grade_str)
                    if norm_g not in grades_map:
                        pre_errors.append(f"{row_label}：等级代号未找到：{grade_str}")
    if pre_errors:
        raise ValidationError("；".join(pre_errors))

    if not valid_rows:
        raise ValidationError("没有可导入的有效行")

    drawing_no = None
    usage_location = ""
    for row in valid_rows:
        dn = row.get("drawing_no", "").strip()
        if dn and dn != "无图号":
            drawing_no = dn
            break
        ul = row.get("usage_location", "").strip()
        if ul and not usage_location:
            usage_location = ul

    drawings_map = _find_drawings(project)
    drawing_obj = None
    if drawing_no:
        drawing_obj = drawings_map.get(normalize_for_lineage(drawing_no))
        if not drawing_obj:
            raise ValidationError("图号未登记或已停用")
    elif not usage_location:
        raise ValidationError("无图号时必须填写使用部位")

    team = Team.objects.filter(pk=team_id, project=project).first()
    if not team:
        raise ValidationError("班组不存在或不属于当前项目")

    corrections: list[dict[str, str]] = []
    for row in valid_rows:
        excel_row = row["excel_row"]
        line_no = row.get("line_no", excel_row)
        if row.get("needs_date_fix"):
            confirmed_date_str = date_confirmed.get(excel_row)
            original_text = row.get("date_original_text", "")
            corrections.append(
                {
                    "line_no": line_no,
                    "excel_row": excel_row,
                    "field": "需用日期",
                    "old_value": original_text,
                    "new_value": confirmed_date_str,
                }
            )
        if row.get("needs_qty_fix"):
            confirmed_qty_str = qty_confirmed.get(excel_row)
            original_text = row.get("qty_original_text", "")
            corrections.append(
                {
                    "line_no": line_no,
                    "excel_row": excel_row,
                    "field": "数量",
                    "old_value": original_text,
                    "new_value": confirmed_qty_str,
                }
            )
        if row.get("needs_pp_fix"):
            pp_old = row.get("pp_original_text", "")
            grade_old = row.get("grade_original_text", "")
            pp_new = pp_confirmed.get(excel_row, "").strip()
            grade_new = grade_confirmed.get(excel_row, "").strip()
            if pp_new and _is_pressure_pipe_yes(pp_old) is None:
                corrections.append(
                    {
                        "line_no": line_no,
                        "excel_row": excel_row,
                        "field": "压力管道",
                        "old_value": pp_old,
                        "new_value": pp_new,
                    }
                )
            if grade_new and grade_new != grade_old:
                corrections.append(
                    {
                        "line_no": line_no,
                        "excel_row": excel_row,
                        "field": "压力管道等级",
                        "old_value": grade_old,
                        "new_value": grade_new,
                    }
                )

    with transaction.atomic():
        batch = DemandPlanImportBatch.objects.create(
            project=project,
            team=team,
            applicant=applicant,
            source_file_name=parse_result.get("filename", ""),
            source_sha256=file_sha256,
            imported_by=user,
            total_rows=total_rows,
            imported_rows=len(valid_rows),
            excluded_rows=len(excluded_rows),
            report={
                "excluded": [
                    {
                        "excel_row": r["excel_row"],
                        "reason": "; ".join(e.get("error", "") for e in r.get("errors", [])) or "用户排除",
                    }
                    for r in excluded_rows
                ],
                "corrections": corrections,
            },
        )

        if responsible_planner_id:
            from django.contrib.auth.models import User

            try:
                responsible_planner = User.objects.get(pk=responsible_planner_id)
            except User.DoesNotExist:
                raise ValidationError("责任计划员不存在，请重新上传导入") from None
        else:
            responsible_planner = None

        plan = DemandPlan.objects.create(
            project=project,
            team=team,
            drawing=drawing_obj,
            usage_location=usage_location,
            submitted_by=applicant,
            entered_by=user,
            **({"responsible_planner": responsible_planner} if responsible_planner else {}),
        )

        from apps.core.services.staff import record_operation

        record_operation(plan, user, "import")

        batch.demand_plan = plan
        batch.save(update_fields=["demand_plan"])

        for line_no, row in enumerate(valid_rows, 1):
            excel_row = row["excel_row"]
            if row.get("_gen_args"):
                # T5d 第 7 条：生成与导入同一事务；相同组合只生成一个；导入失败整体回滚
                from apps.core.services.material import get_or_create_concrete_material

                variety, texture, grade, std = row["_gen_args"]
                material, _created = get_or_create_concrete_material(variety, texture, grade, std)
                row["_material"] = material
            material = row["_material"]
            if row.get("needs_pp_fix"):
                pp_val_str = pp_confirmed.get(excel_row, "").strip()
                is_pp = _is_pressure_pipe_yes(pp_val_str) or False
            else:
                is_pp = row.get("is_pressure_pipe", False)
            grade = None
            required_docs = ""
            if is_pp:
                if row.get("needs_pp_fix"):
                    grade_str = grade_confirmed.get(excel_row, "").strip()
                    grade = grades_map.get(normalize_for_lineage(grade_str))
                else:
                    grade_code = row.get("grade_code", "")
                    grade = grades_map.get(normalize_for_lineage(grade_code))
                if grade:
                    required_docs = grade.default_required_documents

            qty = row.get("qty")
            if isinstance(qty, str):
                qty = Decimal(qty)
            if row.get("needs_qty_fix"):
                confirmed_str = qty_confirmed.get(excel_row)
                if not confirmed_str:
                    row_label = f"序号 {line_no}（Excel 第 {excel_row} 行）"
                    raise ValidationError(f"{row_label}：数量需修正，请填写有效数量")
                try:
                    qty = Decimal(confirmed_str)
                except (InvalidOperation, ValueError):
                    row_label = f"序号 {line_no}（Excel 第 {excel_row} 行）"
                    raise ValidationError(f"{row_label}：修正的数量格式无效") from None
                if qty <= 0:
                    row_label = f"序号 {line_no}（Excel 第 {excel_row} 行）"
                    raise ValidationError(f"{row_label}：修正的数量必须大于 0")
                if qty.as_tuple().exponent < -4:
                    row_label = f"序号 {line_no}（Excel 第 {excel_row} 行）"
                    raise ValidationError(f"{row_label}：修正的数量最多 4 位小数")
            if row.get("needs_date_fix"):
                confirmed_date_str = date_confirmed.get(excel_row)
                need_date = _parse_date(confirmed_date_str)
                if need_date is None:
                    row_label = f"序号 {line_no}（Excel 第 {excel_row} 行）"
                    raise ValidationError(f"{row_label}：修正的日期格式无效：{confirmed_date_str}")
            else:
                need_date_str = row.get("need_date")
                need_date = datetime.strptime(need_date_str, "%Y-%m-%d").date() if need_date_str else None

            item_unit = material.variety.base_unit
            from apps.core.services.units import judge_import_row_unit, normalize_unit

            excel_unit = row.get("excel_unit", "")
            excel_qty_text = row.get("qty_text", "")
            qty_decimal = Decimal(str(qty)) if qty else Decimal("0")
            unit_judge = judge_import_row_unit(qty_decimal, excel_unit, material)
            if unit_judge["needs_qty_confirm"]:
                confirmed_str = qty_confirmed.get(excel_row)
                if not confirmed_str:
                    raise ValidationError(f"{row_label}：单位与登记单位不一致，需确认数量")
                try:
                    confirmed_qty = Decimal(confirmed_str)
                except (InvalidOperation, ValueError):
                    raise ValidationError(f"{row_label}：数量格式无效") from None
                if confirmed_qty <= 0:
                    raise ValidationError(f"{row_label}：数量必须大于 0")
                qty = confirmed_qty

            original_remark = row.get("remark", "")
            trace_text = ""
            norm_excel = normalize_unit(excel_unit)
            norm_registered = normalize_unit(material.variety.base_unit)
            if norm_excel and norm_excel != norm_registered:
                trace_text = f"表格原值：{excel_qty_text} {excel_unit}"
            if trace_text and trace_text not in original_remark:
                brand_text = f"{original_remark}；{trace_text}" if original_remark else trace_text
            else:
                brand_text = original_remark

            DemandPlanItem.objects.create(
                demand_plan=plan,
                line_no=line_no,
                material=material,
                qty=qty,
                unit=item_unit,
                need_date=need_date,
                is_pressure_pipe=is_pp,
                pressure_pipe_grade=grade,
                required_documents_note=required_docs,
                approval_status=ApprovalStatus.PENDING,
                brand_or_special_requirement=brand_text,
                import_batch=batch,
            )

        upload_attachment(
            obj=batch,
            user=user,
            file_content=file_content,
            filename=parse_result.get("filename", "import.xlsx"),
            attachment_type=AttachmentType.IMPORT_SOURCE,
            project=project,
        )

    cleanup_staging(staging_id, user)

    return {
        "batch": batch,
        "plan": plan,
        "excluded_count": len(excluded_rows),
        "excluded_rows": excluded_rows,
    }


def _get_material_by_pk(pk: int, candidates: list) -> MaterialMaster | None:
    for m in candidates:
        if m.pk == pk:
            return m
    return None
