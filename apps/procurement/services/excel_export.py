"""T5a 节点3：采购计划 Excel 导出服务。"""

from __future__ import annotations

from datetime import date

import openpyxl
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from apps.procurement.models import ProcurementPlan, ProcurementPlanItemDemandLink

HEADERS = ["序号", "物资名称", "规格型号", "材质", "标准号", "单位", "数量", "专业", "需用日期", "备注"]

FORMULA_PREFIX_CHARS = ("=", "+", "-", "@")


def _safe_text(ws, row: int, col: int, value: str) -> None:
    cell = ws.cell(row=row, column=col, value=value)
    if value and isinstance(value, str) and value[:1] in FORMULA_PREFIX_CHARS:
        cell.data_type = "s"


def _get_earliest_need_date(item) -> date | None:
    links = ProcurementPlanItemDemandLink.objects.filter(
        procurement_plan_item=item,
    ).select_related("demand_plan_item")
    dates = [link.demand_plan_item.need_date for link in links if link.demand_plan_item.need_date]
    return min(dates) if dates else None


def export_procurement_plan(plan: ProcurementPlan):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "采购计划"

    for col_idx, header in enumerate(HEADERS, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = Font(bold=True)

    ws.freeze_panes = "A2"

    items = plan.items.select_related(
        "material", "material__variety", "material__material_texture", "material__standard_reference"
    ).order_by("line_no")

    for row_idx, item in enumerate(items, 2):
        ws.cell(row=row_idx, column=1, value=item.line_no)
        _safe_text(ws, row_idx, 2, item.material.variety.name)
        _safe_text(ws, row_idx, 3, item.material.variety.spec_model)
        _safe_text(
            ws, row_idx, 4, item.material.material_texture.texture_name if item.material.material_texture else ""
        )

        std_no = ""
        if item.material.standard_reference:
            std_no = item.material.standard_reference.standard_no or ""
        _safe_text(ws, row_idx, 5, std_no)

        _safe_text(ws, row_idx, 6, item.unit)

        qty_cell = ws.cell(row=row_idx, column=7, value=float(item.qty_to_purchase))
        qty_cell.number_format = "0.000"

        _safe_text(ws, row_idx, 8, item.get_discipline_display())

        need_date = _get_earliest_need_date(item)
        if need_date:
            ws.cell(row=row_idx, column=9, value=need_date.isoformat())
        else:
            ws.cell(row=row_idx, column=9, value="")

        _safe_text(ws, row_idx, 10, item.remark or "")

    col_widths = [6, 20, 18, 12, 18, 8, 12, 8, 14, 20]
    for idx, width in enumerate(col_widths, 1):
        ws.column_dimensions[get_column_letter(idx)].width = width

    return wb
