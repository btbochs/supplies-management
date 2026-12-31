from __future__ import annotations

import datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

import openpyxl
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction

from apps.core.models import (
    DictCategory,
    DictMaterialTexture,
    DictPressureGrade,
    MaterialMaster,
    MaterialStatus,
    MaterialVariety,
    MaterialVarietyAlias,
    PressureSystem,
    StandardReference,
    StandardStatus,
)
from apps.core.services.material import create_concrete_material, create_variety, normalize_for_lineage

MAX_FILE_SIZE = 10 * 1024 * 1024

CATEGORY_HEADER = ("category_code", "parent_code", "分类名称")
STANDARD_HEADER = (
    "标准族编号",
    "标准号",
    "标准名称",
    "发布日期",
    "实施日期",
    "状态",
    "代替的旧标准号",
    "核对状态/备注",
)
TEXTURE_HEADER = ("材质",)
PRESSURE_GRADE_HEADER = ("体系", "压力等级")
VARIETY_HEADER = (
    "品名",
    "规格型号",
    "分类编码",
    "基本单位",
    "现场单位",
    "理论重量(kg/现场单位)",
    "默认压力管道材料",
    "备注",
)
CONCRETE_HEADER = (
    "品名",
    "规格型号",
    "材质",
    "压力等级",
    "标准号",
    "理论重量覆盖",
    "状态",
    "备注",
    "核对状态",
)
ALIAS_HEADER = ("品名", "别名")

SHEET_NAMES = ["分类", "标准号", "材质字典", "压力等级字典", "品种规格", "具体物资", "现场别名"]


class ImportValidationError(Exception):
    pass


def _cell_to_str(cell_value) -> str:
    if cell_value is None:
        return ""
    if isinstance(cell_value, float):
        if cell_value == int(cell_value):
            return str(int(cell_value))
        return str(cell_value)
    return str(cell_value).strip()


def _parse_date(value) -> datetime.date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    s = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _parse_pressure_grade(text: str) -> tuple[str, str] | None:
    if not text:
        return None
    parts = text.strip().split(None, 1)
    if len(parts) == 2:
        system_str, grade_str = parts[0], parts[1]
        for choice_val, choice_label in PressureSystem.choices:
            if system_str.upper() == choice_val.upper() or system_str.upper() == choice_label.upper():
                return (choice_val, grade_str)
    if len(parts) == 1:
        token = parts[0]
        for choice_val, _choice_label in PressureSystem.choices:
            if token.upper().startswith(choice_val.upper()):
                grade_str = token[len(choice_val) :]
                if grade_str:
                    return (choice_val, grade_str)
        for choice_val, _choice_label in PressureSystem.choices:
            if token.upper() == choice_val.upper():
                return (choice_val, "")
    return None


def validate_import_file(uploaded: UploadedFile) -> dict:
    if not uploaded.name.endswith(".xlsx"):
        raise ImportValidationError("只支持 .xlsx 格式")
    if uploaded.size > MAX_FILE_SIZE:
        raise ImportValidationError("文件大小超过限制（最大 10 MB）")

    content = uploaded.read()
    uploaded.seek(0)

    try:
        wb = openpyxl.load_workbook(BytesIO(content), data_only=True)
    except Exception as e:
        raise ImportValidationError(f"无法打开 Excel 文件：{e}") from e

    for name in SHEET_NAMES:
        if name not in wb.sheetnames:
            raise ImportValidationError(f"缺少工作表：{name}")

    result = {
        "sheets": {},
        "has_errors": False,
    }

    result["sheets"]["分类"] = _validate_categories(wb["分类"])
    result["sheets"]["标准号"] = _validate_standards(wb["标准号"])
    result["sheets"]["材质字典"] = _validate_textures(wb["材质字典"])
    result["sheets"]["压力等级字典"] = _validate_pressure_grades(wb["压力等级字典"])

    pending_category_codes = set()
    for row in result["sheets"]["分类"]["rows"]:
        if row["status"] in ("new", "existing"):
            pending_category_codes.add(row["data"]["code"])

    pending_standard_nos = set()
    for row in result["sheets"]["标准号"]["rows"]:
        if row["status"] in ("new", "existing"):
            pending_standard_nos.add(row["data"]["standard_no"])

    pending_textures = set()
    for row in result["sheets"]["材质字典"]["rows"]:
        if row["status"] in ("new", "existing"):
            pending_textures.add(row["data"]["texture_name"])

    pending_pressure_grades = set()
    for row in result["sheets"]["压力等级字典"]["rows"]:
        if row["status"] in ("new", "existing"):
            pending_pressure_grades.add((row["data"]["system"], row["data"]["grade"]))

    result["sheets"]["品种规格"] = _validate_varieties(wb["品种规格"], pending_category_codes)

    pending_variety_names = set()
    for row in result["sheets"]["品种规格"]["rows"]:
        if row["status"] in ("new", "existing"):
            pending_variety_names.add(normalize_for_lineage(row["data"]["name"]))

    result["sheets"]["具体物资"] = _validate_concrete_materials(
        wb["具体物资"],
        pending_standard_nos,
        pending_textures,
        pending_pressure_grades,
        pending_variety_names,
    )

    result["sheets"]["现场别名"] = _validate_aliases(wb["现场别名"], pending_variety_names)

    for _sheet_name, sheet_data in result["sheets"].items():
        if any(r["status"] == "error" for r in sheet_data["rows"]):
            result["has_errors"] = True
            break

    return result


def _get_header(ws) -> tuple[str, ...]:
    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        return ()
    return tuple(_cell_to_str(c) for c in all_rows[0])


def _get_data_rows(ws) -> list[tuple]:
    all_rows = list(ws.iter_rows(values_only=True))
    if len(all_rows) <= 1:
        return []
    return all_rows[1:]


def _validate_categories(ws) -> dict:
    rows_data = []
    seen_codes = set()

    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        return {"rows": []}

    header = tuple(_cell_to_str(c) for c in all_rows[0])
    if header != CATEGORY_HEADER:
        return {
            "rows": [{"row_num": 1, "status": "error", "errors": [f"表头不匹配，期望 {CATEGORY_HEADER}"], "data": {}}]
        }

    existing_codes = set(DictCategory.objects.values_list("category_code", flat=True))

    for i, row in enumerate(all_rows[1:], start=2):
        code = _cell_to_str(row[0])
        parent_code = _cell_to_str(row[1]) if len(row) > 1 else ""
        name = _cell_to_str(row[2]) if len(row) > 2 else ""

        errors = []
        if not code:
            errors.append("分类编码不能为空")
        if not name:
            errors.append("分类名称不能为空")
        if code in seen_codes:
            errors.append("分类编码重复")
        seen_codes.add(code)

        if parent_code and parent_code not in existing_codes and parent_code not in seen_codes:
            errors.append("父分类不存在")

        if errors:
            rows_data.append(
                {
                    "row_num": i,
                    "status": "error",
                    "errors": errors,
                    "data": {"code": code, "parent_code": parent_code, "name": name},
                }
            )
        elif code in existing_codes:
            rows_data.append(
                {
                    "row_num": i,
                    "status": "existing",
                    "data": {"code": code, "parent_code": parent_code, "name": name},
                }
            )
        else:
            rows_data.append(
                {"row_num": i, "status": "new", "data": {"code": code, "parent_code": parent_code, "name": name}}
            )

    return {"rows": rows_data}


def _validate_standards(ws) -> dict:
    rows_data = []
    seen_nos = set()

    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        return {"rows": []}

    header = tuple(_cell_to_str(c) for c in all_rows[0])
    if header != STANDARD_HEADER:
        return {
            "rows": [{"row_num": 1, "status": "error", "errors": [f"表头不匹配，期望 {STANDARD_HEADER}"], "data": {}}]
        }

    existing_nos = set(StandardReference.objects.values_list("standard_no", flat=True))

    for i, row in enumerate(all_rows[1:], start=2):
        family_code = _cell_to_str(row[0])
        standard_no = _cell_to_str(row[1])
        standard_name = _cell_to_str(row[2]) if len(row) > 2 else ""
        publish_date = row[3] if len(row) > 3 else None
        implement_date = row[4] if len(row) > 4 else None
        status_str = _cell_to_str(row[5]) if len(row) > 5 else ""
        replaces_no = _cell_to_str(row[6]) if len(row) > 6 else ""
        remark = _cell_to_str(row[7]) if len(row) > 7 else ""

        errors = []
        if not standard_no:
            errors.append("标准号不能为空")
        if standard_no in seen_nos:
            errors.append("标准号重复")
        seen_nos.add(standard_no)

        if status_str and status_str not in ("现行", "废止"):
            errors.append(f"状态值无效：{status_str}")

        publish_date_parsed = _parse_date(publish_date)
        implement_date_parsed = _parse_date(implement_date)

        if publish_date is not None and publish_date != "" and publish_date_parsed is None:
            errors.append("发布日期格式无法识别")
        if implement_date is not None and implement_date != "" and implement_date_parsed is None:
            errors.append("实施日期格式无法识别")

        data = {
            "family_code": family_code,
            "standard_no": standard_no,
            "standard_name": standard_name,
            "publish_date": publish_date_parsed,
            "implement_date": implement_date_parsed,
            "status": status_str,
            "replaces_no": replaces_no,
            "remark": remark,
        }

        if errors:
            rows_data.append({"row_num": i, "status": "error", "errors": errors, "data": data})
        elif standard_no in existing_nos:
            rows_data.append({"row_num": i, "status": "existing", "data": data})
        else:
            rows_data.append({"row_num": i, "status": "new", "data": data})

    return {"rows": rows_data}


def _validate_textures(ws) -> dict:
    rows_data = []
    seen = set()

    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        return {"rows": []}

    header = tuple(_cell_to_str(c) for c in all_rows[0])
    if header != TEXTURE_HEADER:
        return {
            "rows": [{"row_num": 1, "status": "error", "errors": [f"表头不匹配，期望 {TEXTURE_HEADER}"], "data": {}}]
        }

    existing_names = set(DictMaterialTexture.objects.values_list("texture_name", flat=True))

    for i, row in enumerate(all_rows[1:], start=2):
        texture_name = _cell_to_str(row[0])

        errors = []
        if not texture_name:
            errors.append("材质不能为空")
        if texture_name in seen:
            errors.append("材质重复")
        seen.add(texture_name)

        data = {"texture_name": texture_name}

        if errors:
            rows_data.append({"row_num": i, "status": "error", "errors": errors, "data": data})
        elif texture_name in existing_names:
            rows_data.append({"row_num": i, "status": "existing", "data": data})
        else:
            rows_data.append({"row_num": i, "status": "new", "data": data})

    return {"rows": rows_data}


def _validate_pressure_grades(ws) -> dict:
    rows_data = []
    seen = set()

    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        return {"rows": []}

    header = tuple(_cell_to_str(c) for c in all_rows[0])
    if header != PRESSURE_GRADE_HEADER:
        return {
            "rows": [
                {"row_num": 1, "status": "error", "errors": [f"表头不匹配，期望 {PRESSURE_GRADE_HEADER}"], "data": {}}
            ]
        }

    existing_grades = set()
    for pg in DictPressureGrade.objects.all():
        existing_grades.add((pg.system, pg.grade))

    for i, row in enumerate(all_rows[1:], start=2):
        system_str = _cell_to_str(row[0])
        grade_str = _cell_to_str(row[1]) if len(row) > 1 else ""

        errors = []
        if not system_str:
            errors.append("体系不能为空")
        if not grade_str:
            errors.append("压力等级不能为空")

        if system_str and system_str not in [c[0] for c in PressureSystem.choices]:
            errors.append(f"体系值无效：{system_str}")

        key = (system_str, grade_str)
        if key in seen:
            errors.append("压力等级重复")
        seen.add(key)

        data = {"system": system_str, "grade": grade_str}

        if errors:
            rows_data.append({"row_num": i, "status": "error", "errors": errors, "data": data})
        elif key in existing_grades:
            rows_data.append({"row_num": i, "status": "existing", "data": data})
        else:
            rows_data.append({"row_num": i, "status": "new", "data": data})

    return {"rows": rows_data}


def _validate_varieties(ws, pending_category_codes: set) -> dict:
    rows_data = []
    seen_keys = set()

    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        return {"rows": []}

    header = tuple(_cell_to_str(c) for c in all_rows[0])
    if header != VARIETY_HEADER:
        return {
            "rows": [{"row_num": 1, "status": "error", "errors": [f"表头不匹配，期望 {VARIETY_HEADER}"], "data": {}}]
        }

    existing_categories = {c.category_code: c for c in DictCategory.objects.all()}

    existing_varieties = {}
    for v in MaterialVariety.objects.all():
        key = (normalize_for_lineage(v.name), normalize_for_lineage(v.spec_model))
        existing_varieties[key] = v

    for i, row in enumerate(all_rows[1:], start=2):
        name = _cell_to_str(row[0])
        spec_model = _cell_to_str(row[1]) if len(row) > 1 else ""
        category_code = _cell_to_str(row[2]) if len(row) > 2 else ""
        base_unit = _cell_to_str(row[3]) if len(row) > 3 else ""
        site_unit = _cell_to_str(row[4]) if len(row) > 4 else ""
        theoretical_weight_raw = row[5] if len(row) > 5 else None
        pressure_pipe_str = _cell_to_str(row[6]) if len(row) > 6 else ""
        remark = _cell_to_str(row[7]) if len(row) > 7 else ""

        errors = []
        if not name:
            errors.append("品名不能为空")
        if not base_unit:
            errors.append("基本单位不能为空")

        if category_code and category_code not in existing_categories and category_code not in pending_category_codes:
            errors.append(f"分类编码不存在：{category_code}")

        if pressure_pipe_str and pressure_pipe_str not in ("是", "否"):
            errors.append(f"压力管道标识无效：{pressure_pipe_str}")

        theoretical_weight = None
        if theoretical_weight_raw is not None and theoretical_weight_raw != "":
            try:
                theoretical_weight = Decimal(str(theoretical_weight_raw))
            except (InvalidOperation, ValueError):
                errors.append("理论重量格式无法解析")

        key = (normalize_for_lineage(name), normalize_for_lineage(spec_model))
        if key in seen_keys:
            errors.append("文件内重复")
        seen_keys.add(key)

        data = {
            "name": name,
            "spec_model": spec_model,
            "category_code": category_code,
            "base_unit": base_unit,
            "site_unit": site_unit,
            "theoretical_weight": theoretical_weight,
            "pressure_pipe": pressure_pipe_str,
            "remark": remark,
        }

        if errors:
            rows_data.append({"row_num": i, "status": "error", "errors": errors, "data": data})
        elif key in existing_varieties:
            rows_data.append({"row_num": i, "status": "existing", "data": data})
        else:
            rows_data.append({"row_num": i, "status": "new", "data": data})

    return {"rows": rows_data}


def _validate_concrete_materials(
    ws,
    pending_standard_nos: set,
    pending_textures: set,
    pending_pressure_grades: set,
    pending_variety_names: set,
) -> dict:
    rows_data = []
    seen_keys = set()

    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        return {"rows": []}

    header = tuple(_cell_to_str(c) for c in all_rows[0])
    if header != CONCRETE_HEADER:
        return {
            "rows": [{"row_num": 1, "status": "error", "errors": [f"表头不匹配，期望 {CONCRETE_HEADER}"], "data": {}}]
        }

    existing_standards = {s.standard_no: s for s in StandardReference.objects.all()}
    existing_textures = {t.texture_name: t for t in DictMaterialTexture.objects.all()}
    existing_pressure_grades = {}
    for pg in DictPressureGrade.objects.all():
        existing_pressure_grades[(pg.system, pg.grade)] = pg

    existing_varieties = {}
    for v in MaterialVariety.objects.all():
        key = (normalize_for_lineage(v.name), normalize_for_lineage(v.spec_model))
        existing_varieties[key] = v

    existing_concretes = {}
    for m in MaterialMaster.objects.select_related(
        "variety", "material_texture", "pressure_grade", "standard_reference"
    ).all():
        variety_key = (normalize_for_lineage(m.variety.name), normalize_for_lineage(m.variety.spec_model))
        texture_name = m.material_texture.texture_name if m.material_texture else ""
        pressure_key = (m.pressure_grade.system, m.pressure_grade.grade) if m.pressure_grade else ("", "")
        std_no = m.standard_reference.standard_no if m.standard_reference else ""
        ck = (variety_key, normalize_for_lineage(texture_name), pressure_key, normalize_for_lineage(std_no))
        existing_concretes[ck] = m

    for i, row in enumerate(all_rows[1:], start=2):
        name = _cell_to_str(row[0])
        spec_model = _cell_to_str(row[1]) if len(row) > 1 else ""
        texture_str = _cell_to_str(row[2]) if len(row) > 2 else ""
        pressure_str = _cell_to_str(row[3]) if len(row) > 3 else ""
        standard_no = _cell_to_str(row[4]) if len(row) > 4 else ""
        weight_override_raw = row[5] if len(row) > 5 else None
        status_str = _cell_to_str(row[6]) if len(row) > 6 else ""
        remark = _cell_to_str(row[7]) if len(row) > 7 else ""

        errors = []
        if not name:
            errors.append("品名不能为空")

        variety_key = (normalize_for_lineage(name), normalize_for_lineage(spec_model))
        variety_in_db = variety_key in existing_varieties
        variety_in_pending = normalize_for_lineage(name) in pending_variety_names

        if not variety_in_db and not variety_in_pending and not errors:
            errors.append(f"品种规格不存在：{name} {spec_model}")

        parsed_pressure = _parse_pressure_grade(pressure_str) if pressure_str else None
        pressure_system = ""
        pressure_grade_val = ""
        if pressure_str:
            if parsed_pressure is None:
                errors.append(f"压力等级格式无法解析：{pressure_str}")
            else:
                pressure_system, pressure_grade_val = parsed_pressure
                pg_key = (pressure_system, pressure_grade_val)
                if pg_key not in existing_pressure_grades and pg_key not in pending_pressure_grades:
                    errors.append(f"压力等级未登记：{pressure_str}")

        if texture_str and texture_str not in existing_textures and texture_str not in pending_textures:
            errors.append(f"材质未登记：{texture_str}")

        if standard_no:
            if standard_no not in existing_standards and standard_no not in pending_standard_nos:
                errors.append(f"标准号未登记：{standard_no}")
        else:
            standard_no = ""

        if status_str and status_str not in ("启用", "停用"):
            errors.append(f"状态值无效：{status_str}")

        weight_override = None
        if weight_override_raw is not None and weight_override_raw != "":
            try:
                weight_override = Decimal(str(weight_override_raw))
            except (InvalidOperation, ValueError):
                errors.append("理论重量覆盖格式无法解析")

        pressure_key = (pressure_system, pressure_grade_val) if pressure_str and parsed_pressure else ("", "")
        concrete_key = (
            variety_key,
            normalize_for_lineage(texture_str),
            pressure_key,
            normalize_for_lineage(standard_no),
        )
        if concrete_key in seen_keys:
            errors.append("文件内重复")
        seen_keys.add(concrete_key)

        data = {
            "name": name,
            "spec_model": spec_model,
            "texture_str": texture_str,
            "pressure_str": pressure_str,
            "pressure_system": pressure_system,
            "pressure_grade_val": pressure_grade_val,
            "standard_no": standard_no,
            "weight_override": weight_override,
            "status": status_str,
            "remark": remark,
        }

        if errors:
            rows_data.append({"row_num": i, "status": "error", "errors": errors, "data": data})
        elif concrete_key in existing_concretes:
            rows_data.append({"row_num": i, "status": "existing", "data": data})
        else:
            rows_data.append({"row_num": i, "status": "new", "data": data})

    return {"rows": rows_data}


def _validate_aliases(ws, pending_variety_names: set) -> dict:
    rows_data = []
    seen = set()

    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        return {"rows": []}

    header = tuple(_cell_to_str(c) for c in all_rows[0])
    if header != ALIAS_HEADER:
        return {"rows": [{"row_num": 1, "status": "error", "errors": [f"表头不匹配，期望 {ALIAS_HEADER}"], "data": {}}]}

    existing_aliases = set()
    for alias in MaterialVarietyAlias.objects.all():
        existing_aliases.add((normalize_for_lineage(alias.name), normalize_for_lineage(alias.alias_name)))

    existing_variety_names = set()
    for v in MaterialVariety.objects.all():
        existing_variety_names.add(normalize_for_lineage(v.name))

    for i, row in enumerate(all_rows[1:], start=2):
        name = _cell_to_str(row[0])
        alias_name = _cell_to_str(row[1]) if len(row) > 1 else ""

        errors = []
        if not name:
            errors.append("品名不能为空")
        if not alias_name:
            errors.append("别名不能为空")

        norm_name = normalize_for_lineage(name)
        name_exists_in_db = norm_name in existing_variety_names
        name_in_pending = norm_name in pending_variety_names

        if not name_exists_in_db and not name_in_pending and not errors:
            errors.append(f"品名不存在：{name}")

        alias_key = (norm_name, normalize_for_lineage(alias_name))
        if (name, alias_name) in seen:
            errors.append("别名重复")
        seen.add((name, alias_name))

        data = {"name": name, "alias_name": alias_name}

        if errors:
            rows_data.append({"row_num": i, "status": "error", "errors": errors, "data": data})
        elif alias_key in existing_aliases:
            rows_data.append({"row_num": i, "status": "existing", "data": data})
        else:
            rows_data.append({"row_num": i, "status": "new", "data": data})

    return {"rows": rows_data}


@transaction.atomic
def confirm_import(validation_result: dict) -> None:
    has_errors = any(
        any(r["status"] == "error" for r in sheet["rows"]) for sheet in validation_result["sheets"].values()
    )
    if has_errors:
        raise ImportValidationError("存在错误行，无法导入")

    _confirm_categories(validation_result["sheets"]["分类"]["rows"])
    _confirm_standards(validation_result["sheets"]["标准号"]["rows"])
    _confirm_textures(validation_result["sheets"]["材质字典"]["rows"])
    _confirm_pressure_grades(validation_result["sheets"]["压力等级字典"]["rows"])
    _confirm_varieties(validation_result["sheets"]["品种规格"]["rows"])
    _confirm_concrete_materials(validation_result["sheets"]["具体物资"]["rows"])
    _confirm_aliases(validation_result["sheets"]["现场别名"]["rows"])


def _confirm_categories(rows: list[dict]) -> None:
    for row in rows:
        if row["status"] == "new":
            parent = None
            if row["data"]["parent_code"]:
                parent = DictCategory.objects.filter(category_code=row["data"]["parent_code"]).first()
            DictCategory.objects.create(
                category_code=row["data"]["code"],
                category_name=row["data"]["name"],
                parent=parent,
            )


def _confirm_standards(rows: list[dict]) -> None:
    created_standards = {}
    for row in rows:
        if row["status"] == "new":
            status_val = StandardStatus.ACTIVE if row["data"]["status"] == "现行" else StandardStatus.ABOLISHED
            std = StandardReference(
                standard_family_code=row["data"]["family_code"],
                standard_no=row["data"]["standard_no"],
                standard_name=row["data"]["standard_name"],
                publish_date=row["data"]["publish_date"],
                implement_date=row["data"]["implement_date"],
                status=status_val,
            )
            std.save()
            created_standards[row["data"]["standard_no"]] = std

    for row in rows:
        if row["status"] == "new" and row["data"]["replaces_no"]:
            std = created_standards.get(row["data"]["standard_no"])
            if std is None:
                std = StandardReference.objects.filter(standard_no=row["data"]["standard_no"]).first()
            old_std = StandardReference.objects.filter(standard_no=row["data"]["replaces_no"]).first()
            if std and old_std:
                std.replaces_standard = old_std
                StandardReference.objects.filter(pk=std.pk).update(replaces_standard=old_std)


def _confirm_textures(rows: list[dict]) -> None:
    for row in rows:
        if row["status"] == "new":
            DictMaterialTexture.objects.get_or_create(
                texture_name=row["data"]["texture_name"],
                defaults={"is_active": True},
            )


def _confirm_pressure_grades(rows: list[dict]) -> None:
    for row in rows:
        if row["status"] == "new":
            DictPressureGrade.objects.get_or_create(
                system=row["data"]["system"],
                grade=row["data"]["grade"],
                defaults={"is_active": True},
            )


def _confirm_varieties(rows: list[dict]) -> None:
    existing_categories = {c.category_code: c for c in DictCategory.objects.all()}

    for row in rows:
        if row["status"] == "new":
            category = existing_categories.get(row["data"]["category_code"])
            is_pressure = row["data"]["pressure_pipe"] == "是"
            create_variety(
                name=row["data"]["name"],
                spec_model=row["data"]["spec_model"],
                category=category,
                base_unit=row["data"]["base_unit"],
                site_unit=row["data"]["site_unit"],
                default_theoretical_weight=row["data"]["theoretical_weight"],
                default_is_pressure_pipe=is_pressure,
                remark=row["data"]["remark"],
            )


def _confirm_concrete_materials(rows: list[dict]) -> None:
    existing_varieties = {}
    for v in MaterialVariety.objects.all():
        key = (normalize_for_lineage(v.name), normalize_for_lineage(v.spec_model))
        existing_varieties[key] = v

    existing_textures = {t.texture_name: t for t in DictMaterialTexture.objects.all()}
    existing_pressure_grades = {}
    for pg in DictPressureGrade.objects.all():
        existing_pressure_grades[(pg.system, pg.grade)] = pg
    existing_standards = {s.standard_no: s for s in StandardReference.objects.all()}

    for row in rows:
        if row["status"] == "new":
            variety_key = (normalize_for_lineage(row["data"]["name"]), normalize_for_lineage(row["data"]["spec_model"]))
            variety = existing_varieties.get(variety_key)
            if variety is None:
                continue

            texture = existing_textures.get(row["data"]["texture_str"]) if row["data"]["texture_str"] else None
            pressure = None
            if row["data"]["pressure_system"] and row["data"]["pressure_grade_val"]:
                pressure = existing_pressure_grades.get(
                    (row["data"]["pressure_system"], row["data"]["pressure_grade_val"])
                )
            standard = existing_standards.get(row["data"]["standard_no"]) if row["data"]["standard_no"] else None

            status_val = MaterialStatus.ACTIVE
            if row["data"]["status"] == "停用":
                status_val = MaterialStatus.DISABLED

            create_concrete_material(
                variety=variety,
                material_texture=texture,
                pressure_grade=pressure,
                standard_reference=standard,
                theoretical_weight_override=row["data"]["weight_override"],
                status=status_val,
                remark=row["data"]["remark"],
            )


def _confirm_aliases(rows: list[dict]) -> None:
    for row in rows:
        if row["status"] == "new":
            MaterialVarietyAlias.objects.get_or_create(
                name=row["data"]["name"],
                alias_name=row["data"]["alias_name"],
                defaults={"is_active": True},
            )
