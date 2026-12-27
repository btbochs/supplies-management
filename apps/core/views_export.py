"""T2: 物资编码导出视图。"""

from __future__ import annotations

from datetime import datetime

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.http import HttpResponse
from django.views import View

from apps.core.services.export_material import export_materials_to_excel


class ExportAllowedMixin(UserPassesTestMixin):
    def test_func(self):
        return self.request.user.groups.filter(name__in=["计划员", "信息管理员", "部门主管"]).exists()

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
