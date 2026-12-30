from __future__ import annotations

from io import BytesIO

import openpyxl
from openpyxl.styles import Font

from apps.core.models import Supplier, SupplierStatus

SUPPLIER_HEADER = ("供应商名称", "统一社会信用代码", "联系人", "联系电话", "状态", "备注")

_STATUS_VALUE_TO_LABEL = {
    SupplierStatus.QUALIFIED: "合格",
    SupplierStatus.BLACKLIST: "黑名单",
    SupplierStatus.DISABLED: "停用",
}


def export_suppliers_to_excel() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "供应商"
    ws.append(list(SUPPLIER_HEADER))
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for s in Supplier.objects.order_by("supplier_name"):
        status_label = _STATUS_VALUE_TO_LABEL.get(s.status, s.status)
        ws.append(
            [
                s.supplier_name,
                s.credit_code or "",
                s.contact_person or "",
                s.contact_phone or "",
                status_label,
                s.remark or "",
            ]
        )

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_supplier_template() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "供应商"
    ws.append(list(SUPPLIER_HEADER))
    for cell in ws[1]:
        cell.font = Font(bold=True)

    text_format = "0"
    phone_col = 4
    for row in ws.iter_rows(min_row=2, max_row=1000, min_col=phone_col, max_col=phone_col):
        for cell in row:
            cell.number_format = text_format

    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 25
    ws.column_dimensions["C"].width = 15
    ws.column_dimensions["D"].width = 20
    ws.column_dimensions["E"].width = 10
    ws.column_dimensions["F"].width = 40

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
