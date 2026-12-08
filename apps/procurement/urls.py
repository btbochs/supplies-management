"""T5a: 采购计划 URL 配置"""

from django.urls import path

from . import views

app_name = "procurement"

urlpatterns = [
    # 列表页
    path("plan/", views.procurement_plan_list, name="procurement_plan_list"),
    
    # 新建：选择需求页
    path("plan/new/", views.procurement_plan_new, name="procurement_plan_new"),
    
    # 编辑页（草稿）
    path("plan/<int:plan_id>/edit/", views.procurement_plan_edit, name="procurement_plan_edit"),
    
    # 追加来源页
    path("plan/<int:plan_id>/add/", views.procurement_plan_add, name="procurement_plan_add"),
    
    # 详情页（已上报及以后）
    path("plan/<int:plan_id>/", views.procurement_plan_detail, name="procurement_plan_detail"),
    
    # 状态流转
    path("plan/<int:plan_id>/report/", views.procurement_plan_report, name="procurement_plan_report"),
    path("plan/<int:plan_id>/complete/", views.procurement_plan_complete, name="procurement_plan_complete"),
    path("plan/<int:plan_id>/void/", views.procurement_plan_void, name="procurement_plan_void"),
    path("plan/<int:plan_id>/delete/", views.procurement_plan_delete, name="procurement_plan_delete"),
    
    # 导出 Excel
    path("plan/<int:plan_id>/export/", views.procurement_plan_export, name="procurement_plan_export"),
]
