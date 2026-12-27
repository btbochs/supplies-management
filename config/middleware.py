"""T3a: 当前项目中间件。"""

from __future__ import annotations

from django.http import HttpRequest
from django.urls import resolve

from apps.core.utils.project import auto_select_if_single_active, get_current_project

EXEMPT_NAMESPACES = {"admin", "core"}
EXEMPT_PATHS = {"/admin/", "/core/", "/planning/project/select/", "/planning/api/", "/login/", "/logout/"}


def _is_department_manager(user) -> bool:
    from apps.core.services.roles import DEPARTMENT_MANAGER

    return user.groups.filter(name=DEPARTMENT_MANAGER).exists()


class CurrentProjectMiddleware:
    """
    检查当前项目是否已设置。

    对于业务页面的请求，如果当前项目未设置，重定向到项目选择页。
    管理后台和核心功能页面不受影响。
    部门主管可查看全部项目的数据，无需选择项目。
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest):
        if request.user.is_authenticated and not request.user.is_superuser and not _is_department_manager(request.user):
            auto_select_if_single_active(request)

            if not self._is_exempt(request) and get_current_project(request) is None:
                from django.shortcuts import redirect

                return redirect("planning:project_select")

        return self.get_response(request)

    def _is_exempt(self, request: HttpRequest) -> bool:
        if any(request.path.startswith(p) for p in EXEMPT_PATHS):
            return True
        try:
            match = resolve(request.path)
            if match.namespace in EXEMPT_NAMESPACES:
                return True
        except Exception:
            pass
        return False
