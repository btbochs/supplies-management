"""T5a: 采购计划 URL 路由配置。"""

from django.urls import path

from . import views

app_name = "procurement"

urlpatterns = [
    path("plan/", views.procurement_plan_list, name="plan_list"),
    path("plan/new/", views.procurement_plan_new, name="plan_new"),
    path("plan/new/draft/<str:staging_id>/", views.procurement_plan_new_draft, name="plan_new_draft"),
    path("plan/<int:pk>/", views.procurement_plan_detail, name="plan_detail"),
    path("plan/<int:pk>/edit/", views.procurement_plan_edit, name="plan_edit"),
    path("plan/<int:pk>/add/", views.procurement_plan_add, name="plan_add"),
    path("plan/<int:pk>/group-no/", views.procurement_plan_update_group_no, name="plan_update_group_no"),
    path("plan/<int:pk>/report/", views.procurement_plan_report, name="plan_report"),
    path("plan/<int:pk>/complete/", views.procurement_plan_complete, name="plan_complete"),
    path("plan/<int:pk>/void/", views.procurement_plan_void, name="plan_void"),
    path("plan/<int:pk>/delete/", views.procurement_plan_delete, name="plan_delete"),
    path("plan/<int:pk>/export/", views.procurement_plan_export, name="plan_export"),
    path("api/plan-filter-options/", views.procurement_plan_filter_options_api, name="plan_filter_options"),
    path(
        "plan/<int:pk>/source-attachments/", views.procurement_plan_source_attachments, name="plan_source_attachments"
    ),
]
