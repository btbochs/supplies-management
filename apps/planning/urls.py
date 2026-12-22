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
    path("demand-plan/<int:pk>/group-no/", views.demand_plan_update_group_no, name="demand_plan_update_group_no"),
    path("demand-plan/<int:pk>/cancel/", views.demand_plan_cancel, name="demand_plan_cancel"),
    path("demand-plan/<int:pk>/resubmit/", views.demand_plan_resubmit, name="demand_plan_resubmit"),
    path("demand-plan/<int:pk>/delete/", views.demand_plan_delete, name="demand_plan_delete"),
    path("api/material-search/", views.material_search_api, name="material_search_api"),
    path("api/demand-filter-options/", views.demand_filter_options_api, name="demand_filter_options"),
    path("api/import-unit-hint/", views.import_unit_hint, name="import_unit_hint"),
    path("import/", views.import_upload, name="import_upload"),
    path("import/template/", views.import_download_template, name="import_download_template"),
    path("import/preview/<str:staging_id>/", views.import_preview, name="import_preview"),
    path("import/confirm/<str:staging_id>/", views.import_confirm, name="import_confirm"),
    path("import/result/<int:plan_id>/", views.import_result, name="import_result"),
    path("import/excluded/<int:batch_id>/", views.import_download_excluded, name="import_download_excluded"),
]
