"""T5a/T5b: 采购计划与采购合同 URL 路由配置。"""

from django.urls import path

from . import views, views_contract, views_summary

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
    path("contract/", views_contract.contract_list, name="contract_list"),
    path("contract/new/", views_contract.contract_new, name="contract_new"),
    path("contract/<int:pk>/", views_contract.contract_detail, name="contract_detail"),
    path("contract/<int:pk>/edit/", views_contract.contract_edit, name="contract_edit"),
    path("contract/<int:pk>/void/", views_contract.contract_void, name="contract_void"),
    path("api/contract/supplier/", views_contract.contract_supplier_api, name="contract_supplier_api"),
    path("api/contract/plan-items/", views_contract.contract_plan_items_api, name="contract_plan_items_api"),
    path(
        "api/contract/material-search/",
        views_contract.contract_material_search_api,
        name="contract_material_search_api",
    ),
    path(
        "api/contract-filter-options/",
        views_contract.contract_filter_options_api,
        name="contract_filter_options",
    ),
    path("summary/", views_summary.procurement_summary_view, name="summary"),
    path("summary/export/", views_summary.procurement_summary_export, name="summary_export"),
    path(
        "api/summary-filter-options/",
        views_summary.summary_filter_options_api,
        name="summary_filter_options",
    ),
]
