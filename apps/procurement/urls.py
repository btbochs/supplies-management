"""T5a: 采购计划 URL 路由配置。"""

from django.urls import path

from . import views

app_name = "procurement"

urlpatterns = [
    path("plan/", views.procurement_plan_list, name="plan_list"),
    path("plan/<int:pk>/", views.procurement_plan_detail, name="plan_detail"),
]
