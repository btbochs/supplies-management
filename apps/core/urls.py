"""T2: core app 路由。"""

from django.urls import path

from apps.core.views_api import (
    generate_from_variety_api,
    generate_options_api,
    variety_search_api,
)
from apps.core.views_export import (
    MaterialExportView,
    MaterialTemplateDownloadView,
    SupplierExportView,
    SupplierTemplateDownloadView,
)
from apps.core.views_import import (
    MaterialImportConfirmView,
    MaterialImportUploadView,
    SupplierImportConfirmView,
    SupplierImportUploadView,
)

urlpatterns = [
    path("api/variety-search/", variety_search_api, name="variety_search_api"),
    path("api/generate-options/", generate_options_api, name="generate_options_api"),
    path(
        "api/materials/generate-from-variety/",
        generate_from_variety_api,
        name="generate_from_variety_api",
    ),
    path("material/import/", MaterialImportUploadView.as_view(), name="material_import_upload"),
    path("material/import/confirm/", MaterialImportConfirmView.as_view(), name="material_import_confirm"),
    path("material/export/", MaterialExportView.as_view(), name="material_export"),
    path("material/template/", MaterialTemplateDownloadView.as_view(), name="material_template_download"),
    path("supplier/import/", SupplierImportUploadView.as_view(), name="supplier_import_upload"),
    path("supplier/import/confirm/", SupplierImportConfirmView.as_view(), name="supplier_import_confirm"),
    path("supplier/export/", SupplierExportView.as_view(), name="supplier_export"),
    path("supplier/template/", SupplierTemplateDownloadView.as_view(), name="supplier_template_download"),
]
