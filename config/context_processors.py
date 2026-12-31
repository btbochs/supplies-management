"""全局模板上下文处理器。"""

from __future__ import annotations

from django.http import HttpRequest

from apps.core.utils.project import get_current_project


def current_project(request: HttpRequest) -> dict:
    return {"current_project": get_current_project(request)}


def material_generate_perms(request: HttpRequest) -> dict:
    """T5d 第 6 条：是否显示"从品种生成具体物资"入口。"""
    from apps.core.services.roles import can_generate_material

    user = getattr(request, "user", None)
    allowed = bool(user is not None and user.is_authenticated and can_generate_material(user))
    return {"can_generate_material": allowed}
