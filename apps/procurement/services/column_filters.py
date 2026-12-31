"""列表列筛选里"空值"的统一处理。

筛选选项来自 distinct 值，空值会被丢掉，于是"这一列没填"的记录在下拉里没有选项，
永远筛不出来（页面上这些行的该列显示"—"）。约定：
- 用哨兵值 EMPTY_FILTER_VALUE 代表"空"，出现在 URL 参数里（如 ?contract_no=__empty__）；
- 下拉和已选标签显示中文标签（如"无合同号"），页面上不出现哨兵值本身；
- 哨兵值可以和真实值一起勾选（OR），与其它列之间仍是 AND。
"""

from __future__ import annotations

from django.db.models import Q

EMPTY_FILTER_VALUE = "__empty__"

EMPTY_CONTRACT_NO_LABEL = "无合同号"
EMPTY_GROUP_NO_LABEL = "无集团系统采购编号"


def empty_aware_q(field: str, values) -> Q:
    """按字段值筛选，哨兵值表示该字段为空（NULL 或空字符串）。"""
    q = Q()
    real_values = [v for v in values if v != EMPTY_FILTER_VALUE]
    if real_values:
        q |= Q(**{f"{field}__in": real_values})
    if EMPTY_FILTER_VALUE in values:
        q |= Q(**{f"{field}__isnull": True})
        q |= Q(**{field: ""})
    return q


def empty_aware_options(qs, field: str, empty_label: str, *, descending: bool = False) -> list[dict]:
    """某列的筛选选项 [{value,label}]，确实存在空值记录时才多出"空"这一项。"""
    values = [v for v in qs.values_list(field, flat=True).distinct() if v]
    values.sort(reverse=descending)
    options = [{"value": v, "label": v} for v in values]
    if qs.filter(empty_aware_q(field, [EMPTY_FILTER_VALUE])).exists():
        options.append({"value": EMPTY_FILTER_VALUE, "label": empty_label})
    return options


def option_label(value: str, empty_label: str) -> dict:
    """已选筛选值的显示：哨兵值显示中文标签，其余显示原值。"""
    return {"value": value, "label": empty_label if value == EMPTY_FILTER_VALUE else value}
