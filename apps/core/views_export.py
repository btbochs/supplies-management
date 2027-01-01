"""T2: 物资编码导出视图。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.http import FileResponse, HttpResponse
from django.views import View

from apps.core.services.export_material import export_materials_to_excel
from apps.core.services.export_supplier import export_suppliers_to_excel, generate_supplier_template

SEED_FILE = Path(__file__).resolve().parent.parent.parent / "docs" / "seed" / "物资编码种子数据.xlsx"


class ExportAllowedMixin(UserPassesTestMixin):
    def test_func(self):
        from apps.core.services.access import has_any_role
        from apps.core.services.roles import DEPARTMENT_MANAGER, INFO_ADMIN, PLANNER

        return has_any_role(self.request.user, PLANNER, INFO_ADMIN, DEPARTMENT_MANAGER)

    def handle_no_permission(self):
        from django.shortcuts import render

        return render(self.request, "core/permission_denied.html", {"required_role": "计划员、信息管理员或部门主管"})


class MaterialExportView(LoginRequiredMixin, ExportAllowedMixin, View):
    def get(self, request) -> HttpResponse:
        excel_bytes = export_materials_to_excel()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"物资编码_{timestamp}.xlsx"

        response = HttpResponse(
            excel_bytes,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class MaterialTemplateDownloadView(LoginRequiredMixin, ExportAllowedMixin, View):
    def get(self, request) -> FileResponse:
        if not SEED_FILE.exists():
            return HttpResponse("模板文件不存在", status=404)
        return FileResponse(
            open(SEED_FILE, "rb"),
            as_attachment=True,
            filename="物资编码导入模板.xlsx",
        )


class SupplierExportView(LoginRequiredMixin, ExportAllowedMixin, View):
    def get(self, request) -> HttpResponse:
        excel_bytes = export_suppliers_to_excel()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"供应商_{timestamp}.xlsx"

        response = HttpResponse(
            excel_bytes,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class SupplierTemplateDownloadView(LoginRequiredMixin, ExportAllowedMixin, View):
    def get(self, request) -> HttpResponse:
        excel_bytes = generate_supplier_template()
        response = HttpResponse(
            excel_bytes,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="供应商导入模板.xlsx"'
        return response
