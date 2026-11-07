"""T3a: 当前项目管理。

当前项目存在会话里，登录后在页面顶部切换。
只有一个进行中的项目时自动选中。
"""

from __future__ import annotations

from django.http import HttpRequest

from apps.core.models import Project, ProjectStatus

SESSION_KEY = "current_project_id"


def get_current_project(request: HttpRequest) -> Project | None:
    """从会话中获取当前项目，不存在返回 None。"""
    project_id = request.session.get(SESSION_KEY)
    if project_id is None:
        return None
    try:
        return Project.objects.get(pk=project_id, status=ProjectStatus.ACTIVE)
    except Project.DoesNotExist:
        del request.session[SESSION_KEY]
        return None


def set_current_project(request: HttpRequest, project: Project) -> None:
    """设置当前项目到会话。"""
    request.session[SESSION_KEY] = project.pk


def auto_select_if_single_active(request: HttpRequest) -> None:
    """如果只有一个进行中的项目，自动选中。"""
    if SESSION_KEY in request.session:
        return
    active_projects = Project.objects.filter(status=ProjectStatus.ACTIVE)
    if active_projects.count() == 1:
        request.session[SESSION_KEY] = active_projects.first().pk
