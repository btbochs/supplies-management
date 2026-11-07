"""T2: 物资编码导入视图。"""

from __future__ import annotations

import json

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views import View

from apps.core.forms_import import ImportUploadForm
from apps.core.services.import_material import (
    ImportValidationError,
    confirm_import,
    validate_import_file,
)


class PlannerRequiredMixin(UserPassesTestMixin):
    def test_func(self):
        return self.request.user.groups.filter(name="计划员").exists()

    def handle_no_permission(self):
        return render(self.request, "core/permission_denied.html", {"required_role": "计划员"})


class MaterialImportUploadView(LoginRequiredMixin, PlannerRequiredMixin, View):
    def get(self, request: HttpRequest) -> HttpResponse:
        form = ImportUploadForm()
        return render(request, "core/material_import_upload.html", {"form": form})

    def post(self, request: HttpRequest) -> HttpResponse:
        form = ImportUploadForm(request.POST, request.FILES)
        if not form.is_valid():
            return render(request, "core/material_import_upload.html", {"form": form})

        uploaded = request.FILES["file"]
        try:
            result = validate_import_file(uploaded)
        except ImportValidationError as e:
            form.add_error("file", str(e))
            return render(request, "core/material_import_upload.html", {"form": form})

        request.session["import_validation"] = json.dumps(_serialize_result(result))
        return render(request, "core/material_import_preview.html", {"result": result})


class MaterialImportConfirmView(LoginRequiredMixin, PlannerRequiredMixin, View):
    def post(self, request: HttpRequest) -> HttpResponse:
        validation_json = request.session.get("import_validation")
        if not validation_json:
            return redirect("material_import_upload")

        result = json.loads(validation_json)
        result = _deserialize_result(result)

        try:
            confirm_import(result)
        except ImportValidationError as e:
            return render(request, "core/material_import_result.html", {"error": str(e)})
        finally:
            del request.session["import_validation"]

        stats = _compute_stats(result)
        return render(request, "core/material_import_result.html", {"success": True, "stats": stats})


def _serialize_result(result: dict) -> dict:
    serialized = {"sheets": {}, "has_errors": result["has_errors"]}
    for sheet_name, sheet_data in result["sheets"].items():
        rows = []
        for row in sheet_data["rows"]:
            row_copy = {
                "row_num": row["row_num"],
                "status": row["status"],
                "data": _serialize_data(row.get("data", {})),
            }
            if "errors" in row:
                row_copy["errors"] = row["errors"]
            if "diffs" in row:
                row_copy["diffs"] = row["diffs"]
            if "supplements" in row:
                row_copy["supplements"] = row["supplements"]
            if "existing_material" in row:
                row_copy["existing_material_pk"] = row["existing_material"].pk
            if "materials" in row:
                row_copy["material_pks"] = [m.pk for m in row["materials"]]
            if "pending_name" in row:
                row_copy["pending_name"] = row["pending_name"]
            rows.append(row_copy)
        serialized["sheets"][sheet_name] = {"rows": rows}
    return serialized


def _serialize_data(data: dict) -> dict:
    result = {}
    for k, v in data.items():
        if v is None:
            result[k] = None
        elif hasattr(v, "isoformat"):
            result[k] = v.isoformat()
        else:
            result[k] = str(v) if not isinstance(v, (str, int, float, bool)) else v
    return result


def _deserialize_result(result: dict) -> dict:
    from apps.core.models import MaterialMaster

    for _sheet_name, sheet_data in result["sheets"].items():
        for row in sheet_data["rows"]:
            if "existing_material_pk" in row:
                try:
                    row["existing_material"] = MaterialMaster.objects.get(pk=row["existing_material_pk"])
                except MaterialMaster.DoesNotExist:
                    row["status"] = "error"
                    row["errors"] = ["物资已被删除"]
                del row["existing_material_pk"]
            if "material_pks" in row:
                row["materials"] = list(MaterialMaster.objects.filter(pk__in=row["material_pks"]))
                del row["material_pks"]
    return result


def _compute_stats(result: dict) -> dict:
    stats = {}
    for sheet_name, sheet_data in result["sheets"].items():
        counts = {"new": 0, "existing": 0, "supplement": 0, "diff": 0, "error": 0}
        for row in sheet_data["rows"]:
            status = row["status"]
            if status in counts:
                counts[status] += 1
        stats[sheet_name] = counts
    return stats
