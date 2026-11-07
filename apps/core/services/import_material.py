"""T2: 物资编码 Excel 导入服务。"""

from __future__ import annotations

import datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO

import openpyxl
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction

from apps.core.models import (
    DictCategory,
    MaterialAlias,
    MaterialMaster,
    MaterialStatus,
    MaterialUnitConversion,
    StandardReference,
    StandardStatus,
)
from apps.core.services.material import normalize_for_lineage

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
MATERIAL_HEADER = (
    "品名",
    "规格型号",
    "材质",
    "标准号",
    "分类编码",
    "基本单位",
    "现场单位",
    "理论重量(kg/现场单位)",
    "默认压力管道材料",
    "状态",
    "备注",
    "核对状态",
)
ALIAS_HEADER = ("品名", "别名")

MATERIAL_HEADER_WITH_CODE = (
    "material_code",
    "品名",
    "规格型号",
    "材质",
    "标准号",
    "分类编码",
    "基本单位",
    "现场单位",
    "理论重量(kg/现场单位)",
    "默认压力管道材料",
    "状态",
    "备注",
    "核对状态",
)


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

    required_sheets = ["分类", "标准号", "物资编码", "现场别名"]
    for name in required_sheets:
        if name not in wb.sheetnames:
            raise ImportValidationError(f"缺少工作表：{name}")

    result = {
        "sheets": {},
        "has_errors": False,
    }

    result["sheets"]["分类"] = _validate_categories(wb["分类"])
    result["sheets"]["标准号"] = _validate_standards(wb["标准号"])

    pending_category_codes = set()
    for row in result["sheets"]["分类"]["rows"]:
        if row["status"] in ("new", "existing"):
            pending_category_codes.add(row["data"]["code"])

    pending_standard_nos = set()
    for row in result["sheets"]["标准号"]["rows"]:
        if row["status"] in ("new", "existing"):
            pending_standard_nos.add(row["data"]["standard_no"])

    result["sheets"]["物资编码"] = _validate_materials(wb["物资编码"], pending_category_codes, pending_standard_nos)

    material_names = set()
    for row in result["sheets"]["物资编码"]["rows"]:
        if row["status"] in ("new", "existing", "supplement", "diff"):
            material_names.add(normalize_for_lineage(row["data"]["name"]))

    result["sheets"]["现场别名"] = _validate_aliases(wb["现场别名"], material_names)

    for _sheet_name, sheet_data in result["sheets"].items():
        if any(r["status"] == "error" for r in sheet_data["rows"]):
            result["has_errors"] = True
            break

    return result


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
            existing = DictCategory.objects.filter(category_code=code).first()
            if existing and existing.category_name == name:
                rows_data.append(
                    {
                        "row_num": i,
                        "status": "existing",
                        "data": {"code": code, "parent_code": parent_code, "name": name},
                    }
                )
            else:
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


def _validate_materials(ws, pending_category_codes: set, pending_standard_nos: set) -> dict:
    rows_data = []

    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        return {"rows": []}

    header = tuple(_cell_to_str(c) for c in all_rows[0])
    has_material_code = header == MATERIAL_HEADER_WITH_CODE
    if not has_material_code and header != MATERIAL_HEADER:
        return {"rows": [{"row_num": 1, "status": "error", "errors": ["表头不匹配"], "data": {}}]}

    offset = 1 if has_material_code else 0

    existing_standards = {s.standard_no: s for s in StandardReference.objects.all()}
    existing_categories = {c.category_code: c for c in DictCategory.objects.all()}
    existing_materials = {}
    for m in MaterialMaster.objects.select_related("standard_reference", "category").all():
        std_no = m.standard_reference.standard_no if m.standard_reference else ""
        key = (
            normalize_for_lineage(m.name),
            normalize_for_lineage(m.spec_model),
            normalize_for_lineage(m.material_texture),
            normalize_for_lineage(std_no),
        )
        existing_materials[key] = m

    seen_keys = set()

    for i, row in enumerate(all_rows[1:], start=2):
        material_code_in_file = _cell_to_str(row[0]) if has_material_code else ""
        name = _cell_to_str(row[0 + offset])
        spec_model = _cell_to_str(row[1 + offset])
        material_texture = _cell_to_str(row[2 + offset])
        standard_no = _cell_to_str(row[3 + offset])
        category_code = _cell_to_str(row[4 + offset])
        base_unit = _cell_to_str(row[5 + offset])
        site_unit = _cell_to_str(row[6 + offset])
        theoretical_weight_raw = row[7 + offset] if len(row) > 7 + offset else None
        pressure_pipe_str = _cell_to_str(row[8 + offset]) if len(row) > 8 + offset else ""
        status_str = _cell_to_str(row[9 + offset]) if len(row) > 9 + offset else ""
        remark = _cell_to_str(row[10 + offset]) if len(row) > 10 + offset else ""

        errors = []
        if not name:
            errors.append("品名不能为空")
        if not standard_no:
            errors.append("标准号不能为空")
        elif standard_no not in existing_standards and standard_no not in pending_standard_nos:
            errors.append(f"标准号未登记：{standard_no}")

        if category_code and category_code not in existing_categories and category_code not in pending_category_codes:
            errors.append(f"分类编码不存在：{category_code}")

        if status_str and status_str not in ("启用", "停用"):
            errors.append(f"状态值无效：{status_str}")

        if pressure_pipe_str and pressure_pipe_str not in ("是", "否"):
            errors.append(f"压力管道标识无效：{pressure_pipe_str}")

        theoretical_weight = None
        if theoretical_weight_raw is not None and theoretical_weight_raw != "":
            try:
                theoretical_weight = Decimal(str(theoretical_weight_raw))
            except (InvalidOperation, ValueError):
                errors.append("理论重量格式无法解析")

        key = (
            normalize_for_lineage(name),
            normalize_for_lineage(spec_model),
            normalize_for_lineage(material_texture),
            normalize_for_lineage(standard_no),
        )
        if key in seen_keys:
            errors.append("文件内重复")
        seen_keys.add(key)

        data = {
            "material_code": material_code_in_file,
            "name": name,
            "spec_model": spec_model,
            "material_texture": material_texture,
            "standard_no": standard_no,
            "category_code": category_code,
            "base_unit": base_unit,
            "site_unit": site_unit,
            "theoretical_weight": theoretical_weight,
            "pressure_pipe": pressure_pipe_str,
            "status": status_str,
            "remark": remark,
        }

        if errors:
            rows_data.append({"row_num": i, "status": "error", "errors": errors, "data": data})
            continue

        if key in existing_materials:
            existing_m = existing_materials[key]

            if material_code_in_file and material_code_in_file != existing_m.material_code:
                rows_data.append(
                    {
                        "row_num": i,
                        "status": "error",
                        "errors": [
                            f"material_code 不一致：文件为 {material_code_in_file}，数据库为 {existing_m.material_code}"
                        ],
                        "data": data,
                    }
                )
                continue

            diffs = {}
            supplements = {}

            if base_unit and existing_m.base_unit != base_unit:
                if not existing_m.base_unit:
                    supplements["基本单位"] = {"db": existing_m.base_unit, "file": base_unit}
                else:
                    diffs["基本单位"] = {"db": existing_m.base_unit, "file": base_unit}

            if site_unit and existing_m.site_unit != site_unit:
                if not existing_m.site_unit:
                    supplements["现场单位"] = {"db": existing_m.site_unit, "file": site_unit}
                else:
                    diffs["现场单位"] = {"db": existing_m.site_unit, "file": site_unit}

            if theoretical_weight is not None:
                conv = MaterialUnitConversion.objects.filter(material=existing_m).first()
                if conv:
                    if conv.theoretical_weight_per_site_unit != theoretical_weight:
                        diffs["理论重量"] = {
                            "db": str(conv.theoretical_weight_per_site_unit),
                            "file": str(theoretical_weight),
                        }
                elif existing_m.has_theoretical_weight:
                    diffs["理论重量"] = {"db": "有（但无换算记录）", "file": str(theoretical_weight)}
                else:
                    supplements["理论重量"] = {"db": "空", "file": str(theoretical_weight)}

            if status_str:
                expected_status = MaterialStatus.ACTIVE if status_str == "启用" else MaterialStatus.DISABLED
                if existing_m.status != expected_status:
                    diffs["状态"] = {"db": existing_m.get_status_display(), "file": status_str}

            if remark and existing_m.remark != remark:
                if not existing_m.remark:
                    supplements["备注"] = {"db": existing_m.remark, "file": remark}
                else:
                    diffs["备注"] = {"db": existing_m.remark, "file": remark}

            if diffs:
                rows_data.append({"row_num": i, "status": "diff", "diffs": diffs, "data": data})
            elif supplements:
                rows_data.append(
                    {
                        "row_num": i,
                        "status": "supplement",
                        "supplements": supplements,
                        "data": data,
                        "existing_material": existing_m,
                    }
                )
            else:
                rows_data.append({"row_num": i, "status": "existing", "data": data})
        else:
            rows_data.append({"row_num": i, "status": "new", "data": data})

    return {"rows": rows_data}


def _validate_aliases(ws, pending_material_names: set) -> dict:
    rows_data = []
    seen = set()

    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        return {"rows": []}

    header = tuple(_cell_to_str(c) for c in all_rows[0])
    if header != ALIAS_HEADER:
        return {"rows": [{"row_num": 1, "status": "error", "errors": [f"表头不匹配，期望 {ALIAS_HEADER}"], "data": {}}]}

    existing_materials_by_name = {}
    for m in MaterialMaster.objects.all():
        existing_materials_by_name.setdefault(normalize_for_lineage(m.name), []).append(m)

    existing_aliases = set()
    for alias in MaterialAlias.objects.select_related("material").all():
        existing_aliases.add((alias.material.pk, alias.alias_name))

    for i, row in enumerate(all_rows[1:], start=2):
        name = _cell_to_str(row[0])
        alias_name = _cell_to_str(row[1]) if len(row) > 1 else ""

        errors = []
        if not name:
            errors.append("品名不能为空")
        if not alias_name:
            errors.append("别名不能为空")

        norm_name = normalize_for_lineage(name)
        materials = existing_materials_by_name.get(norm_name, [])
        name_exists_in_db = bool(materials)
        name_in_pending = norm_name in pending_material_names

        if not name_exists_in_db and not name_in_pending and not errors:
            errors.append(f"品名不存在：{name}")

        if (name, alias_name) in seen:
            errors.append("别名重复")
        seen.add((name, alias_name))

        data = {"name": name, "alias_name": alias_name}

        if errors:
            rows_data.append({"row_num": i, "status": "error", "errors": errors, "data": data})
        elif name_in_pending and not name_exists_in_db:
            rows_data.append({"row_num": i, "status": "new", "data": data, "materials": [], "pending_name": name})
        else:
            all_existing = all((m.pk, alias_name) in existing_aliases for m in materials)
            if all_existing:
                rows_data.append({"row_num": i, "status": "existing", "data": data})
            else:
                rows_data.append({"row_num": i, "status": "new", "data": data, "materials": materials})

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
    _confirm_materials(validation_result["sheets"]["物资编码"]["rows"])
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
            old_std = StandardReference.objects.filter(standard_no=row["data"]["replaces_no"]).first()
            if std and old_std:
                std.replaces_standard = old_std
                StandardReference.objects.filter(pk=std.pk).update(replaces_standard=old_std)


def _confirm_materials(rows: list[dict]) -> None:
    existing_standards = {s.standard_no: s for s in StandardReference.objects.all()}
    existing_categories = {c.category_code: c for c in DictCategory.objects.all()}

    for row in rows:
        if row["status"] == "new":
            std = existing_standards.get(row["data"]["standard_no"])
            cat = existing_categories.get(row["data"]["category_code"])
            status_val = MaterialStatus.ACTIVE if row["data"]["status"] == "启用" else MaterialStatus.DISABLED

            has_weight = row["data"]["theoretical_weight"] is not None
            is_pressure = row["data"]["pressure_pipe"] == "是"

            m = MaterialMaster(
                name=row["data"]["name"],
                spec_model=row["data"]["spec_model"],
                material_texture=row["data"]["material_texture"],
                standard_reference=std,
                category=cat,
                base_unit=row["data"]["base_unit"],
                site_unit=row["data"]["site_unit"],
                has_theoretical_weight=has_weight,
                default_is_pressure_pipe=is_pressure,
                status=status_val,
                remark=row["data"]["remark"],
            )
            m.save()

            if has_weight and row["data"]["site_unit"]:
                MaterialUnitConversion.objects.create(
                    material=m,
                    site_unit=row["data"]["site_unit"],
                    base_unit=row["data"]["base_unit"],
                    theoretical_weight_per_site_unit=row["data"]["theoretical_weight"],
                )

        elif row["status"] == "supplement":
            m = row["existing_material"]
            for field_name, diff in row.get("supplements", {}).items():
                if field_name == "基本单位":
                    m.base_unit = diff["file"]
                elif field_name == "现场单位":
                    m.site_unit = diff["file"]
                elif field_name == "理论重量":
                    m.has_theoretical_weight = True
                elif field_name == "备注":
                    m.remark = diff["file"]
            m.save()

            if "理论重量" in row.get("supplements", {}):
                weight = Decimal(row["supplements"]["理论重量"]["file"])
                if not MaterialUnitConversion.objects.filter(material=m).exists():
                    MaterialUnitConversion.objects.create(
                        material=m,
                        site_unit=m.site_unit,
                        base_unit=m.base_unit,
                        theoretical_weight_per_site_unit=weight,
                    )


def _confirm_aliases(rows: list[dict]) -> None:
    pending_materials_by_name = {}
    for m in MaterialMaster.objects.all():
        pending_materials_by_name.setdefault(normalize_for_lineage(m.name), []).append(m)

    for row in rows:
        if row["status"] == "new":
            materials = row.get("materials", [])
            pending_name = row.get("pending_name")
            if pending_name and not materials:
                materials = pending_materials_by_name.get(normalize_for_lineage(pending_name), [])

            for m in materials:
                if not MaterialAlias.objects.filter(material=m, alias_name=row["data"]["alias_name"]).exists():
                    MaterialAlias.objects.create(material=m, alias_name=row["data"]["alias_name"])
