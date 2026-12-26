from django import template

from apps.core.utils import format_material_display

register = template.Library()


@register.filter(name="material_display")
def material_display_filter(material):
    """物资信息的统一显示过滤器。"""
    if material is None:
        return ""
    return format_material_display(material)
