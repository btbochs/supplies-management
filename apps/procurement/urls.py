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
]
