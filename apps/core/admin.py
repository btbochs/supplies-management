"""T1: Django 后台注册。"""

from __future__ import annotations

from django import forms
from django.contrib import admin, messages

from apps.core.admin_mixins import (
    DeactivateMixin,
    DeleteWithReasonMixin,
    ReadonlyDeletionLogMixin,
)
from apps.core.models import (
    DeletionLog,
    DictCategory,
    DictPressurePipeGrade,
    DictTaxRate,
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
class ProjectAdmin(DeleteWithReasonMixin, DeactivateMixin, admin.ModelAdmin):
    list_display = ("project_code", "project_name", "status", "start_date", "end_date")
    list_filter = ("status",)
    search_fields = ("project_code", "project_name")
    actions = ["deactivate_selected", "delete_with_reason_action"]

    @admin.action(description="停用（归档）所选", permissions=["change"])
    def deactivate_selected(self, request, queryset):
        from django.utils import timezone

        updated = queryset.update(status="archived", archived_at=timezone.now())
        self.message_user(request, f"已归档 {updated} 个项目。", messages.SUCCESS)


@admin.register(Team)
class TeamAdmin(DeleteWithReasonMixin, DeactivateMixin, admin.ModelAdmin):
    list_display = ("team_name", "project", "leader", "discipline", "is_active")
    list_filter = ("discipline", "project", "is_active")
    search_fields = ("team_name", "leader")
    actions = ["deactivate_selected", "delete_with_reason_action"]


@admin.register(DictCategory)
class DictCategoryAdmin(DeleteWithReasonMixin, DeactivateMixin, admin.ModelAdmin):
    list_display = ("category_code", "category_name", "parent", "level", "is_active")
    list_filter = ("is_active",)
    search_fields = ("category_code", "category_name")
    actions = ["deactivate_selected", "delete_with_reason_action"]


@admin.register(DictWarehouse)
class DictWarehouseAdmin(DeleteWithReasonMixin, DeactivateMixin, admin.ModelAdmin):
    list_display = ("warehouse_name", "project", "is_active")
    list_filter = ("project", "is_active")
    search_fields = ("warehouse_name",)
    actions = ["deactivate_selected", "delete_with_reason_action"]


@admin.register(StandardReference)
class StandardReferenceAdmin(DeleteWithReasonMixin, admin.ModelAdmin):
    list_display = ("standard_no", "standard_name", "status", "replaces_standard")
    list_filter = ("status",)
    search_fields = ("standard_no", "standard_name", "standard_family_code")
    actions = ["deactivate_selected", "delete_with_reason_action"]

    @admin.action(description="停用（废止）所选", permissions=["change"])
    def deactivate_selected(self, request, queryset):
        updated = queryset.update(status="abolished")
        self.message_user(request, f"已废止 {updated} 个标准号。", messages.SUCCESS)


class MaterialAliasInline(admin.TabularInline):
    model = MaterialAlias
    extra = 1


class MaterialUnitConversionInline(admin.TabularInline):
    model = MaterialUnitConversion
    extra = 1


@admin.register(MaterialMaster)
class MaterialMasterAdmin(DeleteWithReasonMixin, admin.ModelAdmin):
    form = MaterialMasterForm
    list_display = ("material_code", "name", "spec_model", "material_texture", "standard_reference", "status")
    list_filter = ("status", "category")
    search_fields = ("material_code", "name", "spec_model", "material_texture", "aliases__alias_name")
    readonly_fields = ("material_code", "lineage_group_id")
    inlines = [MaterialAliasInline, MaterialUnitConversionInline]
    change_list_template = "admin/core/materialmaster/change_list.html"
    actions = ["delete_with_reason_action", "insert_after_action"]

    def get_search_results(self, request, queryset, search_term):
        queryset, use_distinct = super().get_search_results(request, queryset, search_term)
        return queryset.distinct(), use_distinct

    def save_model(self, request, obj, form, change):
        if not change:
            insert_after_id = request.session.pop("insert_material_after_id", None)
            request.session.pop("insert_material_after_code", None)
            if insert_after_id:
                try:
                    after_material = MaterialMaster.objects.get(pk=insert_after_id)
                    obj._insert_after = after_material
                except MaterialMaster.DoesNotExist:
                    pass
        super().save_model(request, obj, form, change)

    @admin.action(description="在此之后插入新物资", permissions=["add"])
    def insert_after_action(self, request, queryset):
        if queryset.count() != 1:
            self.message_user(request, "请只选择一个物资作为插入位置。", messages.WARNING)
            return
        target = queryset.first()
        request.session["insert_material_after_id"] = target.pk
        request.session["insert_material_after_code"] = target.material_code
        from django.urls import reverse

        return admin.utils.redirect(reverse("admin:core_materialmaster_add"))

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        groups = request.user.groups.values_list("name", flat=True)
        extra_context["show_import_button"] = "计划员" in groups
        extra_context["show_export_button"] = "计划员" in groups or "信息管理员" in groups
        return super().changelist_view(request, extra_context=extra_context)


@admin.register(MaterialAlias)
class MaterialAliasAdmin(DeleteWithReasonMixin, DeactivateMixin, admin.ModelAdmin):
    list_display = ("alias_name", "material", "is_active")
    list_filter = ("is_active",)
    search_fields = ("alias_name", "material__name", "material__material_code")
    actions = ["deactivate_selected", "delete_with_reason_action"]


@admin.register(MaterialUnitConversion)
class MaterialUnitConversionAdmin(DeleteWithReasonMixin, DeactivateMixin, admin.ModelAdmin):
    list_display = ("material", "site_unit", "base_unit", "theoretical_weight_per_site_unit", "is_active")
    list_filter = ("is_active",)
    search_fields = ("material__name", "material__material_code")
    actions = ["deactivate_selected", "delete_with_reason_action"]


@admin.register(Supplier)
class SupplierAdmin(DeleteWithReasonMixin, admin.ModelAdmin):
    list_display = ("supplier_name", "status", "contact_person", "contact_phone")
    list_filter = ("status",)
    search_fields = ("supplier_name", "credit_code", "contact_person")
    actions = ["deactivate_selected", "delete_with_reason_action"]

    @admin.action(description="停用所选", permissions=["change"])
    def deactivate_selected(self, request, queryset):
        updated = queryset.update(status="disabled")
        self.message_user(request, f"已停用 {updated} 个供应商。", messages.SUCCESS)


@admin.register(DrawingInfo)
class DrawingInfoAdmin(DeleteWithReasonMixin, DeactivateMixin, admin.ModelAdmin):
    list_display = ("drawing_no", "drawing_version", "purpose", "project", "is_active")
    list_filter = ("project", "is_active")
    search_fields = ("drawing_no", "purpose")
    actions = ["deactivate_selected", "delete_with_reason_action"]


@admin.register(DictPressurePipeGrade)
class DictPressurePipeGradeAdmin(DeleteWithReasonMixin, DeactivateMixin, admin.ModelAdmin):
    list_display = ("grade_code", "grade_name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("grade_code", "grade_name")
    actions = ["deactivate_selected", "delete_with_reason_action"]


@admin.register(DictTaxRate)
class DictTaxRateAdmin(DeactivateMixin, admin.ModelAdmin):
    list_display = ("rate", "is_active", "is_default")
    list_filter = ("is_active", "is_default")
    actions = ["deactivate_selected"]

    def has_module_perms(self, request):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions

    def delete_view(self, request, object_id, extra_context=None):
        from django.http import HttpResponseRedirect
        from django.urls import reverse

        return HttpResponseRedirect(reverse("admin:core_dicttaxrate_changelist"))


@admin.register(SystemSetting)
class SystemSettingAdmin(admin.ModelAdmin):
    list_display = ("key", "value")
    search_fields = ("key",)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions


@admin.register(DeletionLog)
class DeletionLogAdmin(ReadonlyDeletionLogMixin, admin.ModelAdmin):
    list_display = ("deleted_at", "object_type", "object_name", "reason", "deleted_by")
    list_filter = ("object_type",)
    search_fields = ("object_name", "reason")
    ordering = ("-deleted_at",)
