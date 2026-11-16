"""T3a/T3b: 需求计划路由。"""

from __future__ import annotations

from django.urls import path

from apps.planning import views

app_name = "planning"

urlpatterns = [
    path("project/select/", views.project_select, name="project_select"),
    path("demand-plan/", views.demand_plan_list, name="demand_plan_list"),
    path("demand-plan/new/", views.demand_plan_new, name="demand_plan_new"),
    path("demand-plan/<int:pk>/edit/", views.demand_plan_edit, name="demand_plan_edit"),
    path("demand-plan/<int:pk>/", views.demand_plan_detail, name="demand_plan_detail"),
    path("demand-plan/<int:pk>/cancel/", views.demand_plan_cancel, name="demand_plan_cancel"),
    path("demand-plan/<int:pk>/resubmit/", views.demand_plan_resubmit, name="demand_plan_resubmit"),
    path("demand-plan/<int:pk>/delete/", views.demand_plan_delete, name="demand_plan_delete"),
    path("api/material-search/", views.material_search_api, name="material_search_api"),
]
