"""T2: core app 路由。"""

from django.urls import path

from apps.core.views_export import MaterialExportView
from apps.core.views_import import MaterialImportConfirmView, MaterialImportUploadView

urlpatterns = [
    path("material/import/", MaterialImportUploadView.as_view(), name="material_import_upload"),
    path("material/import/confirm/", MaterialImportConfirmView.as_view(), name="material_import_confirm"),
    path("material/export/", MaterialExportView.as_view(), name="material_export"),
]
