"""图号统一显示的模板过滤器（共用函数在 apps/core/utils/format_drawing_display）。"""

from __future__ import annotations

from django import template

from apps.core.utils import format_drawing_display

register = template.Library()


@register.filter
def drawing_display(value, usage_location: str = "") -> str:
    """DrawingInfo（或 None）→ "图号-用途" / "无图号-使用部位"。"""
    return format_drawing_display(value, usage_location)


@register.filter
def plan_drawing_display(plan) -> str:
    """带 drawing/usage_location 字段的单据（需求计划等）→ 统一图号显示。"""
    return format_drawing_display(getattr(plan, "drawing", None), getattr(plan, "usage_location", ""))
