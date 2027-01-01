"""T1: Django 后台注册。"""

from __future__ import annotations

from django.contrib import admin, messages
from django.http import HttpResponseForbidden

from apps.core.admin_mixins import (
    DeactivateMixin,
    DeleteWithReasonMixin,
    ReadonlyDeletionLogMixin,
)
from apps.core.models import (
    CategoryWarehouseMap,
    DelegationGrant,
    DeletionLog,
    DictCategory,
    DictMaterialTexture,
    DictPressureGrade,
    DictPressurePipeGrade,
    DictTaxRate,
    DictWarehouse,
    DocumentOperationRecord,
    DrawingInfo,
    KeeperWarehouseAssignment,
    MaterialAlias,
    MaterialMaster,
    MaterialVariety,
    MaterialVarietyAlias,
    PlannerKeeperLink,
    Project,
    ResponsibilityTransferLog,
    StandardReference,
    Supplier,
    SystemSetting,
    Team,
    UnitConversion,
)


class SuperuserOnlyAdminMixin:
    """T5e: 人员关系类数据只允许超级用户维护。"""

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser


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


@admin.register(DictMaterialTexture)
class DictMaterialTextureAdmin(DeleteWithReasonMixin, DeactivateMixin, admin.ModelAdmin):
    list_display = ("texture_name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("texture_name",)
    actions = ["deactivate_selected", "delete_with_reason_action"]


@admin.register(DictPressureGrade)
class DictPressureGradeAdmin(DeleteWithReasonMixin, DeactivateMixin, admin.ModelAdmin):
    list_display = ("system", "grade", "is_active")
    list_filter = ("system", "is_active")
    search_fields = ("grade",)
    actions = ["deactivate_selected", "delete_with_reason_action"]


class MaterialAliasInline(admin.TabularInline):
    model = MaterialAlias
    extra = 1


@admin.register(MaterialVariety)
class MaterialVarietyAdmin(DeleteWithReasonMixin, DeactivateMixin, admin.ModelAdmin):
    list_display = (
        "variety_code",
        "name",
        "spec_model",
        "base_unit",
        "site_unit",
        "default_theoretical_weight",
        "status",
    )
    list_filter = ("status", "category")
    search_fields = ("variety_code", "name", "spec_model")
    readonly_fields = ("variety_code", "next_concrete_seq")
    inlines = [MaterialAliasInline]
    change_list_template = "admin/core/materialmaster/change_list.html"
    actions = ["deactivate_selected", "delete_with_reason_action", "insert_after_action"]

    def save_model(self, request, obj, form, change):
        if not change:
            insert_after_id = request.session.pop("insert_variety_after_id", None)
            request.session.pop("insert_variety_after_code", None)
            if insert_after_id:
                try:
                    after_variety = MaterialVariety.objects.get(pk=insert_after_id)
                    obj._insert_after = after_variety
                except MaterialVariety.DoesNotExist:
                    pass
        super().save_model(request, obj, form, change)

    @admin.action(description="在此之后插入新品种", permissions=["add"])
    def insert_after_action(self, request, queryset):
        if queryset.count() != 1:
            self.message_user(request, "请只选择一个品种作为插入位置。", messages.WARNING)
            return
        target = queryset.first()
        request.session["insert_variety_after_id"] = target.pk
        request.session["insert_variety_after_code"] = target.variety_code
        from django.urls import reverse

        return admin.utils.redirect(reverse("admin:core_materialvariety_add"))

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context.update(_material_changelist_context(request))
        return super().changelist_view(request, extra_context=extra_context)


def _material_changelist_context(request):
    groups = request.user.groups.values_list("name", flat=True)
    is_superuser = request.user.is_superuser
    return {
        "show_import_button": is_superuser or "计划员" in groups,
        "show_export_button": is_superuser or "计划员" in groups or "信息管理员" in groups,
    }


@admin.register(MaterialMaster)
class MaterialMasterAdmin(DeleteWithReasonMixin, admin.ModelAdmin):
    list_display = (
        "material_code",
        "variety",
        "material_texture",
        "pressure_grade",
        "standard_reference",
        "effective_theoretical_weight",
        "status",
    )
    list_filter = ("status",)
    search_fields = (
        "material_code",
        "variety__name",
        "variety__spec_model",
        "material_texture__texture_name",
        "pressure_grade__grade",
        "standard_reference__standard_no",
        "variety__aliases__alias_name",
    )
    readonly_fields = ("material_code", "lineage_group_id", "effective_theoretical_weight")
    change_list_template = "admin/core/materialmaster/change_list.html"
    actions = ["delete_with_reason_action"]

    @admin.display(description="生效理论重量(kg/现场单位)")
    def effective_theoretical_weight(self, obj):
        from apps.core.services.material import get_theoretical_weight

        w = get_theoretical_weight(obj)
        return w if w is not None else "—"

    def get_search_results(self, request, queryset, search_term):
        """后台搜索与页面搜索共用同一个函数（T5d 第 6 条）。

        停用的物资在后台也要能搜到，所以 include_disabled=True。
        """
        if not search_term or not search_term.strip():
            return queryset, False

        from apps.core.services.material_search import search_material_ids

        return queryset.filter(pk__in=search_material_ids(search_term, include_disabled=True)), False

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context.update(_material_changelist_context(request))
        return super().changelist_view(request, extra_context=extra_context)


@admin.register(MaterialAlias)
class MaterialAliasAdmin(DeleteWithReasonMixin, DeactivateMixin, admin.ModelAdmin):
    list_display = ("alias_name", "variety", "is_active")
    list_filter = ("is_active",)
    search_fields = ("alias_name", "variety__name", "variety__variety_code")
    actions = ["deactivate_selected", "delete_with_reason_action"]


@admin.register(UnitConversion)
class UnitConversionAdmin(admin.ModelAdmin):
    """单位换算维护入口（T5d：数据即品种规格的换算字段，不另建表）。

    只允许修改现场单位、基本单位、默认理论重量；
    品名、规格、状态请到"品种规格"页面维护；具体物资的覆盖值在"具体物资"页面维护。
    """

    list_display = (
        "variety_code",
        "name",
        "spec_model",
        "unit_pair",
        "default_theoretical_weight",
        "status",
    )
    list_filter = ("status",)
    search_fields = ("variety_code", "name", "spec_model")
    fields = (
        "variety_code",
        "name",
        "spec_model",
        "status",
        "site_unit",
        "base_unit",
        "default_theoretical_weight",
    )
    readonly_fields = ("variety_code", "name", "spec_model", "status")

    @admin.display(description="单位换算（现场→基本）")
    def unit_pair(self, obj):
        return f"{obj.site_unit or '—'} → {obj.base_unit or '—'}"

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions


@admin.register(MaterialVarietyAlias)
class MaterialVarietyAliasAdmin(DeleteWithReasonMixin, DeactivateMixin, admin.ModelAdmin):
    list_display = ("name", "alias_name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "alias_name")
    actions = ["deactivate_selected", "delete_with_reason_action"]


@admin.register(Supplier)
class SupplierAdmin(DeleteWithReasonMixin, admin.ModelAdmin):
    list_display = ("supplier_name", "status", "contact_person", "contact_phone")
    list_filter = ("status",)
    search_fields = ("supplier_name", "credit_code", "contact_person")
    change_list_template = "admin/core/supplier/change_list.html"
    actions = ["deactivate_selected", "delete_with_reason_action"]

    @admin.action(description="停用所选", permissions=["change"])
    def deactivate_selected(self, request, queryset):
        updated = queryset.update(status="disabled")
        self.message_user(request, f"已停用 {updated} 个供应商。", messages.SUCCESS)

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context.update(_supplier_changelist_context(request))
        return super().changelist_view(request, extra_context=extra_context)


def _supplier_changelist_context(request):
    groups = request.user.groups.values_list("name", flat=True)
    is_superuser = request.user.is_superuser
    can_import = is_superuser or "计划员" in groups or "信息管理员" in groups
    can_export = is_superuser or "计划员" in groups or "信息管理员" in groups or "部门主管" in groups
    return {
        "show_supplier_import_button": can_import,
        "show_supplier_export_button": can_export,
    }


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


@admin.register(PlannerKeeperLink)
class PlannerKeeperLinkAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("planner", "keeper", "created_at")
    search_fields = ("planner__username", "keeper__username")
    list_select_related = ("planner", "keeper")

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(KeeperWarehouseAssignment)
class KeeperWarehouseAssignmentAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("keeper", "warehouse", "warehouse_project", "created_at")
    list_filter = ("warehouse__project",)
    search_fields = ("keeper__username", "warehouse__warehouse_name")
    list_select_related = ("keeper", "warehouse", "warehouse__project")

    @admin.display(description="项目")
    def warehouse_project(self, obj):
        return obj.warehouse.project

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(CategoryWarehouseMap)
class CategoryWarehouseMapAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("project", "category_path", "warehouse", "created_at")
    list_filter = ("project",)
    search_fields = ("category__category_code", "category__category_name", "warehouse__warehouse_name")
    list_select_related = ("project", "category", "warehouse")
    change_list_template = "admin/core/categorywarehousmap/change_list.html"

    @admin.display(description="分类")
    def category_path(self, obj):
        parts = [obj.category.category_name]
        node = obj.category.parent
        while node is not None:
            parts.append(node.category_name)
            node = node.parent
        return " / ".join(reversed(parts))

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    def changelist_view(self, request, extra_context=None):
        from apps.core.services.staff import unmapped_category_report

        extra_context = extra_context or {}
        report = unmapped_category_report()
        extra_context["unmapped_report"] = [report[pk] for pk in sorted(report)]
        return super().changelist_view(request, extra_context=extra_context)


@admin.register(DelegationGrant)
class DelegationGrantAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("delegator", "delegate", "role", "start_date", "end_date", "actual_end_date", "is_active_today")
    list_filter = ("role",)
    search_fields = ("delegator__username", "delegate__username")
    list_select_related = ("delegator", "delegate")
    readonly_fields = ("created_by", "created_at")

    @admin.display(description="今日生效", boolean=True)
    def is_active_today(self, obj):
        from django.utils import timezone

        return obj.is_active_on(timezone.localdate())

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(ResponsibilityTransferLog)
class ResponsibilityTransferLogAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("created_at", "from_user", "to_user", "model_name", "object_repr", "reason", "transferred_by")
    list_filter = ("model_name",)
    search_fields = ("object_repr", "from_user__username", "to_user__username")
    change_list_template = "admin/core/responsibilitytransferlog/change_list.html"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions

    def get_urls(self):
        from django.urls import path

        urls = super().get_urls()
        custom = [
            path(
                "transfer/",
                self.admin_site.admin_view(self.transfer_view),
                name="core_responsibilitytransferlog_transfer",
            ),
        ]
        return custom + urls

    def transfer_view(self, request):
        """T5e 调整 C：移交责任（离职交接）。先预览受影响单据，确认后执行。"""
        from django.contrib.auth.models import User
        from django.shortcuts import render as dj_render

        from apps.core.services.roles import PLANNER
        from apps.core.services.transfer import TransferError, compute_transfer, execute_transfer

        if not request.user.is_superuser:
            return HttpResponseForbidden("仅超级用户可以移交责任")

        planners = list(User.objects.filter(groups__name=PLANNER, is_active=True).distinct().order_by("username"))
        context = {
            **self.admin_site.each_context(request),
            "title": "移交责任",
            "planners": planners,
            "opts": self.model._meta,
        }

        if request.method != "POST":
            return dj_render(request, "admin/core/responsibilitytransferlog/transfer.html", context)

        from_id = request.POST.get("from_user")
        to_id = request.POST.get("to_user")
        reason = request.POST.get("reason", "").strip()
        confirm = request.POST.get("confirm") == "1"

        from_user = User.objects.filter(pk=from_id).first()
        to_user = User.objects.filter(pk=to_id).first()
        if from_user is None or to_user is None:
            context["error"] = "请选择移交对象和接收人"
            return dj_render(request, "admin/core/responsibilitytransferlog/transfer.html", context)

        try:
            if confirm:
                count = execute_transfer(from_user, to_user, request.user, reason=reason)
                self.message_user(
                    request, f"已移交 {count} 份单据的责任计划员（{from_user} → {to_user}）", messages.SUCCESS
                )
                from django.shortcuts import redirect as dj_redirect

                return dj_redirect("admin:core_responsibilitytransferlog_changelist")
            result = compute_transfer(from_user, to_user)
        except TransferError as e:
            context["error"] = str(e)
            return dj_render(request, "admin/core/responsibilitytransferlog/transfer.html", context)

        context.update(
            {
                "preview": True,
                "from_user": from_user,
                "to_user": to_user,
                "reason": reason,
                "documents": [label for _key, _obj, label in result["documents"]],
            }
        )
        return dj_render(request, "admin/core/responsibilitytransferlog/transfer.html", context)


@admin.register(DocumentOperationRecord)
class DocumentOperationRecordAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("created_at", "model_name", "object_id", "action", "user")
    list_filter = ("model_name", "action")
    search_fields = ("user__username",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions
