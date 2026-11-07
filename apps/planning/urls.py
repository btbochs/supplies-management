"""T3a: 需求计划路由。"""

from __future__ import annotations

from django.urls import path

from apps.planning.views import project_select

urlpatterns = [
    path("project/select/", project_select, name="project_select"),
]
