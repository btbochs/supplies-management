"""T3a: 需求计划后台注册。"""

from __future__ import annotations

from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponseRedirect
from django.urls import path, reverse

from apps.core.services.roles import INFO_ADMIN, PLANNER
from apps.core.utils.project import get_current_project
from apps.planning.models import (
    CancellationReasonType,
    DemandPlan,
    DemandPlanCancellation,
    DemandPlanItem,
    DemandPlanStatus,
)
from apps.planning.services.demand_plan import (
    cancel_plan,
    submit_plan,
)


class DemandPlanItemInline(admin.TabularInline):
    model = DemandPlanItem
    extra = 1
    fields = (
        "material",
        "declared_text",
        "spec_text_snapshot",
        "qty",
        "unit",
        "need_date",
        "is_pressure_pipe",
        "pressure_pipe_grade",
        "required_documents_note",
        "brand_or_special_requirement",
        "approval_status",
        "current_submission_no",
        "remark",
    )
    readonly_fields = ("spec_text_snapshot",)


class DemandPlanForm(forms.ModelForm):
    class Meta:
        model = DemandPlan
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()
        if self.instance.pk and self.instance.status == DemandPlanStatus.SUBMITTED:
            old = DemandPlan.objects.get(pk=self.instance.pk)
            locked = {
                "team": "申报班组",
                "drawing": "图号",
                "submitted_by": "申报人",
                "remark": "备注",
            }
            for field_name, label in locked.items():
                old_val = getattr(old, f"{field_name}_id" if hasattr(old, f"{field_name}_id") else field_name)
                new_val = cleaned_data.get(field_name)
                if hasattr(new_val, "pk"):
                    new_val = new_val.pk
                if old_val != new_val:
                    raise forms.ValidationError(f"已提交的需求计划不允许修改：{label}")
        return cleaned_data


class CancelPlanForm(forms.Form):
    reason_type = forms.ChoiceField(
        choices=CancellationReasonType.choices,
        label="原因类型",
    )
    reason_desc = forms.CharField(
        widget=forms.Textarea,
        label="原因说明",
        required=True,
    )
    item_ids = forms.CharField(
        widget=forms.HiddenInput,
        required=False,
        help_text="逗号分隔的明细 ID，为空表示整份作废",
    )


@admin.register(DemandPlan)
class DemandPlanAdmin(admin.ModelAdmin):
    form = DemandPlanForm
    list_display = ("plan_no", "project", "team", "drawing", "status", "submit_date", "entered_by")
    list_filter = ("status", "project")
    search_fields = ("plan_no", "submitted_by", "group_system_demand_no")
    readonly_fields = ("plan_no", "status", "submit_date", "created_at", "updated_at")
    inlines = [DemandPlanItemInline]

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        project = get_current_project(request)
        if project is not None:
            qs = qs.filter(project=project)
        return qs

    def save_model(self, request, obj, form, change):
        if not change:
            project = get_current_project(request)
            if project is not None:
                obj.project = project
            if not obj.entered_by_id:
                obj.entered_by = request.user
        super().save_model(request, obj, form, change)

    def change_view(self, request, object_id, form_url="", extra_context=None):
        extra_context = extra_context or {}
        plan = self.get_object(request, object_id)
        if plan is not None:
            extra_context["show_submit_button"] = plan.status == DemandPlanStatus.DRAFT
            extra_context["show_cancel_button"] = plan.status == DemandPlanStatus.SUBMITTED
            extra_context["plan_status_display"] = plan.get_status_display()
        return super().change_view(request, object_id, form_url, extra_context=extra_context)

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "<int:object_id>/submit/",
                self.admin_site.admin_view(self.submit_view),
                name="planning_demandplan_submit",
            ),
            path(
                "<int:object_id>/cancel/",
                self.admin_site.admin_view(self.cancel_view),
                name="planning_demandplan_cancel",
            ),
        ]
        return custom_urls + urls

    def submit_view(self, request, object_id):
        plan = self.get_object(request, object_id)
        if plan is None:
            return self._not_found(request)

        groups = request.user.groups.values_list("name", flat=True)
        if PLANNER not in groups and INFO_ADMIN not in groups:
            self.message_user(request, "权限不足", level="error")
            return HttpResponseRedirect(reverse("admin:planning_demandplan_change", args=[object_id]))

        try:
            submit_plan(plan, request.user)
            self.message_user(request, f"需求计划 {plan.plan_no} 已提交")
        except DjangoValidationError as e:
            self.message_user(request, str(e), level="error")
        return HttpResponseRedirect(reverse("admin:planning_demandplan_change", args=[object_id]))

    def cancel_view(self, request, object_id):
        plan = self.get_object(request, object_id)
        if plan is None:
            return self._not_found(request)

        groups = request.user.groups.values_list("name", flat=True)
        if PLANNER not in groups and INFO_ADMIN not in groups:
            self.message_user(request, "权限不足", level="error")
            return HttpResponseRedirect(reverse("admin:planning_demandplan_change", args=[object_id]))

        if request.method == "POST":
            form = CancelPlanForm(request.POST)
            if form.is_valid():
                item_ids_str = form.cleaned_data["item_ids"]
                item_ids = None
                if item_ids_str:
                    item_ids = [int(x.strip()) for x in item_ids_str.split(",") if x.strip()]
                try:
                    cancel_plan(
                        plan,
                        request.user,
                        form.cleaned_data["reason_type"],
                        form.cleaned_data["reason_desc"],
                        item_ids,
                    )
                    self.message_user(request, f"需求计划 {plan.plan_no} 已作废")
                except DjangoValidationError as e:
                    self.message_user(request, str(e), level="error")
                return HttpResponseRedirect(reverse("admin:planning_demandplan_change", args=[object_id]))
        else:
            form = CancelPlanForm()

        from django.shortcuts import render

        return render(
            request,
            "admin/planning/demandplan/cancel_form.html",
            {
                "form": form,
                "plan": plan,
                "title": f"作废需求计划 {plan.plan_no}",
                "opts": self.model._meta,
            },
        )

    def _not_found(self, request):
        self.message_user(request, "需求计划不存在", level="error")
        return HttpResponseRedirect(reverse("admin:planning_demandplan_changelist"))

    def has_delete_permission(self, request, obj=None):
        if obj and obj.status == DemandPlanStatus.DRAFT:
            groups = request.user.groups.values_list("name", flat=True)
            return PLANNER in groups or INFO_ADMIN in groups
        return False


@admin.register(DemandPlanCancellation)
class DemandPlanCancellationAdmin(admin.ModelAdmin):
    list_display = ("demand_plan", "demand_plan_item", "reason_type", "recorded_by", "record_date")
    list_filter = ("reason_type",)
    readonly_fields = (
        "demand_plan",
        "demand_plan_item",
        "reason_type",
        "reason_desc",
        "recorded_by",
        "record_date",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
