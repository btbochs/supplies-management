"""T1: Django 后台注册。"""

from __future__ import annotations

from django import forms
from django.contrib import admin

from apps.core.models import (
    DictCategory,
    DictPressurePipeGrade,
    DictWarehouse,
    DrawingInfo,
    MaterialAlias,
    MaterialMaster,
    MaterialUnitConversion,
    Project,
    StandardReference,
    Supplier,
    SystemSetting,
    Team,
)
from apps.core.services.material import _check_duplicate


class MaterialMasterForm(forms.ModelForm):
    """物资编码表单，在 clean() 阶段做规范化重复检查。"""

    class Meta:
        model = MaterialMaster
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()
        if not self.errors:
            name = cleaned_data.get("name", "")
            spec_model = cleaned_data.get("spec_model", "")
            material_texture = cleaned_data.get("material_texture", "")
            standard_reference = cleaned_data.get("standard_reference")
            exclude_pk = self.instance.pk if self.instance else None
            try:
                _check_duplicate(name, spec_model, material_texture, standard_reference, exclude_pk=exclude_pk)
            except forms.ValidationError as e:
                raise forms.ValidationError(str(e)) from e
        return cleaned_data


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("project_code", "project_name", "status", "start_date", "end_date")
    list_filter = ("status",)
    search_fields = ("project_code", "project_name")


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("team_name", "project", "leader", "discipline")
    list_filter = ("discipline", "project")
    search_fields = ("team_name", "leader")


@admin.register(DictCategory)
class DictCategoryAdmin(admin.ModelAdmin):
    list_display = ("category_code", "category_name", "parent", "level")
    search_fields = ("category_code", "category_name")


@admin.register(DictWarehouse)
class DictWarehouseAdmin(admin.ModelAdmin):
    list_display = ("warehouse_name", "project")
    list_filter = ("project",)
    search_fields = ("warehouse_name",)


@admin.register(StandardReference)
class StandardReferenceAdmin(admin.ModelAdmin):
    list_display = ("standard_no", "standard_name", "status", "replaces_standard")
    list_filter = ("status",)
    search_fields = ("standard_no", "standard_name", "standard_family_code")


class MaterialAliasInline(admin.TabularInline):
    model = MaterialAlias
    extra = 1


class MaterialUnitConversionInline(admin.TabularInline):
    model = MaterialUnitConversion
    extra = 1


@admin.register(MaterialMaster)
class MaterialMasterAdmin(admin.ModelAdmin):
    form = MaterialMasterForm
    list_display = ("material_code", "name", "spec_model", "material_texture", "standard_reference", "status")
    list_filter = ("status", "category")
    search_fields = ("material_code", "name", "spec_model", "material_texture", "aliases__alias_name")
    readonly_fields = ("material_code", "lineage_group_id")
    inlines = [MaterialAliasInline, MaterialUnitConversionInline]
    change_list_template = "admin/core/materialmaster/change_list.html"

    def get_search_results(self, request, queryset, search_term):
        queryset, use_distinct = super().get_search_results(request, queryset, search_term)
        return queryset.distinct(), use_distinct

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        groups = request.user.groups.values_list("name", flat=True)
        extra_context["show_import_button"] = "计划员" in groups
        extra_context["show_export_button"] = "计划员" in groups or "信息管理员" in groups
        return super().changelist_view(request, extra_context=extra_context)


@admin.register(MaterialAlias)
class MaterialAliasAdmin(admin.ModelAdmin):
    list_display = ("alias_name", "material")
    search_fields = ("alias_name", "material__name", "material__material_code")


@admin.register(MaterialUnitConversion)
class MaterialUnitConversionAdmin(admin.ModelAdmin):
    list_display = ("material", "site_unit", "base_unit", "theoretical_weight_per_site_unit")
    search_fields = ("material__name", "material__material_code")


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("supplier_name", "status", "contact_person", "contact_phone")
    list_filter = ("status",)
    search_fields = ("supplier_name", "credit_code", "contact_person")


@admin.register(DrawingInfo)
class DrawingInfoAdmin(admin.ModelAdmin):
    list_display = ("drawing_no", "drawing_version", "purpose", "project")
    list_filter = ("project",)
    search_fields = ("drawing_no", "purpose")


@admin.register(DictPressurePipeGrade)
class DictPressurePipeGradeAdmin(admin.ModelAdmin):
    list_display = ("grade_code", "grade_name")
    search_fields = ("grade_code", "grade_name")


@admin.register(SystemSetting)
class SystemSettingAdmin(admin.ModelAdmin):
    list_display = ("key", "value")
    search_fields = ("key",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
