"""全局模板上下文处理器。"""

from __future__ import annotations

from django.http import HttpRequest

from apps.core.utils.project import get_current_project


def current_project(request: HttpRequest) -> dict:
    return {"current_project": get_current_project(request)}
