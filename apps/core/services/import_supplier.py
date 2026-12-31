from __future__ import annotations

import unicodedata
from io import BytesIO

import openpyxl
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction

from apps.core.models import Supplier, SupplierStatus

MAX_FILE_SIZE = 10 * 1024 * 1024

SUPPLIER_HEADER = ("供应商名称", "统一社会信用代码", "联系人", "联系电话", "状态", "备注")

_STATUS_LABEL_TO_VALUE = {
    "合格": SupplierStatus.QUALIFIED,
    "黑名单": SupplierStatus.BLACKLIST,
    "停用": SupplierStatus.DISABLED,
}

_STATUS_VALUES = {v for v in SupplierStatus.values}

_FORMULA_PREFIXES = ("=", "+", "-", "@")


class SupplierImportValidationError(Exception):
    pass


def normalize_supplier_name(value: str | None) -> str:
    s = unicodedata.normalize("NFKC", str(value or ""))
    s = s.strip()
    s = s.lower()
    return s


def _cell_to_str(cell_value) -> str:
    if cell_value is None:
        return ""
    if isinstance(cell_value, str):
        if cell_value.startswith(_FORMULA_PREFIXES):
            return cell_value
        return cell_value.strip()
    if isinstance(cell_value, float):
        if cell_value == int(cell_value):
            return str(int(cell_value))
        return str(cell_value)
    return str(cell_value).strip()


def _is_formula(value: str) -> bool:
    return bool(value) and value[0] in _FORMULA_PREFIXES


def _validate_status(status_str: str) -> str | None:
    if not status_str:
        return None
    if status_str in _STATUS_LABEL_TO_VALUE:
        return _STATUS_LABEL_TO_VALUE[status_str]
    if status_str in _STATUS_VALUES:
        return status_str
    return "INVALID"


def validate_supplier_file(uploaded: UploadedFile) -> dict:
    if not uploaded.name.endswith(".xlsx"):
        raise SupplierImportValidationError("只支持 .xlsx 格式")
    if uploaded.size > MAX_FILE_SIZE:
        raise SupplierImportValidationError("文件大小超过限制（最大 10 MB）")

    content = uploaded.read()
    uploaded.seek(0)

    try:
        wb = openpyxl.load_workbook(BytesIO(content))
    except Exception as e:
        raise SupplierImportValidationError(f"无法打开 Excel 文件：{e}") from e

    sheet_name = "供应商"
    if sheet_name not in wb.sheetnames:
        raise SupplierImportValidationError(f"缺少工作表：{sheet_name}")

    ws = wb[sheet_name]
    result = _validate_sheet(ws)
    result["has_errors"] = any(r["status"] == "error" for r in result["rows"])
    return result


def _validate_sheet(ws) -> dict:
    rows_data = []

    all_rows = list(ws.iter_rows(values_only=True))
    if not all_rows:
        return {"rows": []}

    header = tuple(_cell_to_str(c) for c in all_rows[0])
    if header != SUPPLIER_HEADER:
        return {
            "rows": [
                {
                    "row_num": 1,
                    "status": "error",
                    "errors": [f"表头不匹配，期望 {SUPPLIER_HEADER}"],
                    "data": {},
                }
            ]
        }

    existing_suppliers = {}
    for s in Supplier.objects.all():
        key = normalize_supplier_name(s.supplier_name)
        existing_suppliers[key] = s

    parsed_rows: list[tuple[int, dict, str, list[str]]] = []
    for i, row in enumerate(all_rows[1:], start=2):
        supplier_name = _cell_to_str(row[0])
        credit_code = _cell_to_str(row[1]) if len(row) > 1 else ""
        contact_person = _cell_to_str(row[2]) if len(row) > 2 else ""
        contact_phone = _cell_to_str(row[3]) if len(row) > 3 else ""
        status_str = _cell_to_str(row[4]) if len(row) > 4 else ""
        remark = _cell_to_str(row[5]) if len(row) > 5 else ""

        errors = []
        if not supplier_name:
            errors.append("供应商名称不能为空")

        for field_label, val in [
            ("供应商名称", supplier_name),
            ("统一社会信用代码", credit_code),
            ("联系人", contact_person),
            ("联系电话", contact_phone),
            ("状态", status_str),
            ("备注", remark),
        ]:
            if _is_formula(val):
                errors.append(f"{field_label}包含公式，不允许导入")

        status_value = None
        if status_str:
            status_value = _validate_status(status_str)
            if status_value == "INVALID":
                errors.append(f"状态值无效：{status_str}（可选：合格、黑名单、停用）")
                status_value = None

        data = {
            "supplier_name": supplier_name,
            "credit_code": credit_code,
            "contact_person": contact_person,
            "contact_phone": contact_phone,
            "status": status_str,
            "status_value": status_value,
            "remark": remark,
        }

        norm_name = normalize_supplier_name(supplier_name) if supplier_name else ""
        parsed_rows.append((i, data, norm_name, errors))

    name_occurrences: dict[str, list[int]] = {}
    for row_num, _data, norm_name, _errors in parsed_rows:
        if norm_name:
            name_occurrences.setdefault(norm_name, []).append(row_num)

    for row_num, data, norm_name, errors in parsed_rows:
        if not norm_name:
            rows_data.append({"row_num": row_num, "status": "error", "errors": errors, "data": data})
            continue

        if len(name_occurrences[norm_name]) > 1:
            other_lines = [r for r in name_occurrences[norm_name] if r != row_num]
            errors.append(f"文件内名称重复（行 {', '.join(str(r) for r in other_lines)}）")
            rows_data.append({"row_num": row_num, "status": "error", "errors": errors, "data": data})
            continue

        if errors:
            rows_data.append({"row_num": row_num, "status": "error", "errors": errors, "data": data})
        elif norm_name in existing_suppliers:
            existing = existing_suppliers[norm_name]
            rows_data.append(
                {
                    "row_num": row_num,
                    "status": "existing",
                    "data": data,
                    "existing_supplier_pk": existing.pk,
                    "existing_data": {
                        "supplier_name": existing.supplier_name,
                        "credit_code": existing.credit_code,
                        "contact_person": existing.contact_person,
                        "contact_phone": existing.contact_phone,
                        "status": existing.status,
                        "remark": existing.remark,
                    },
                }
            )
        else:
            rows_data.append({"row_num": row_num, "status": "new", "data": data})

    return {"rows": rows_data}


@transaction.atomic
def confirm_supplier_import(validation_result: dict, update_pks: set[int] | None = None) -> None:
    has_errors = any(r["status"] == "error" for r in validation_result["rows"])
    if has_errors:
        raise SupplierImportValidationError("存在错误行，无法导入")

    update_pks = update_pks or set()

    for row in validation_result["rows"]:
        if row["status"] == "new":
            _create_supplier(row["data"])
        elif row["status"] == "existing" and row.get("existing_supplier_pk") in update_pks:
            _update_supplier(row["existing_supplier_pk"], row["data"])


def _create_supplier(data: dict) -> None:
    status = data.get("status_value") or SupplierStatus.QUALIFIED
    Supplier.objects.create(
        supplier_name=data["supplier_name"],
        credit_code=data.get("credit_code", ""),
        contact_person=data.get("contact_person", ""),
        contact_phone=data.get("contact_phone", ""),
        status=status,
        remark=data.get("remark", ""),
    )


def _update_supplier(pk: int, data: dict) -> None:
    try:
        supplier = Supplier.objects.get(pk=pk)
    except Supplier.DoesNotExist:
        return

    if data.get("credit_code"):
        supplier.credit_code = data["credit_code"]
    if data.get("contact_person"):
        supplier.contact_person = data["contact_person"]
    if data.get("contact_phone"):
        supplier.contact_phone = data["contact_phone"]
    if data.get("status_value"):
        supplier.status = data["status_value"]
    if data.get("remark"):
        supplier.remark = data["remark"]
    supplier.save()


def serialize_supplier_result(result: dict) -> dict:
    rows = []
    for row in result["rows"]:
        row_copy = {
            "row_num": row["row_num"],
            "status": row["status"],
            "data": row.get("data", {}),
        }
        if "errors" in row:
            row_copy["errors"] = row["errors"]
        if "existing_supplier_pk" in row:
            row_copy["existing_supplier_pk"] = row["existing_supplier_pk"]
        if "existing_data" in row:
            row_copy["existing_data"] = row["existing_data"]
        rows.append(row_copy)
    return {"rows": rows, "has_errors": result.get("has_errors", False)}


def deserialize_supplier_result(result: dict) -> dict:
    for row in result["rows"]:
        if "existing_supplier_pk" in row:
            try:
                row["existing_supplier"] = Supplier.objects.get(pk=row["existing_supplier_pk"])
            except Supplier.DoesNotExist:
                row["status"] = "error"
                row["errors"] = ["供应商已被删除"]
    return result


def compute_supplier_stats(result: dict) -> dict:
    counts = {"new": 0, "existing": 0, "error": 0}
    for row in result["rows"]:
        status = row["status"]
        if status in counts:
            counts[status] += 1
    return counts
