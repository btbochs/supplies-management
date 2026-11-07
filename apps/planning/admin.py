"""T3a: 需求计划后台注册。"""

from __future__ import annotations

from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponseRedirect
from django.shortcuts import render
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
    create_resubmission_draft,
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

    def get_readonly_fields(self, request, obj=None):
        ro = list(self.readonly_fields)
        if obj and obj.status == DemandPlanStatus.SUBMITTED:
            ro.extend(["declared_text", "spec_text_snapshot"])
        return ro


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
    CANCEL_ENTIRE = "entire"
    CANCEL_PARTIAL = "partial"
    cancel_scope = forms.ChoiceField(
        choices=[(CANCEL_ENTIRE, "整份作废"), (CANCEL_PARTIAL, "部分作废（勾选明细）")],
        widget=forms.RadioSelect,
        label="作废范围",
        initial=CANCEL_ENTIRE,
    )
    reason_type = forms.ChoiceField(
        choices=CancellationReasonType.choices,
        label="原因类型",
    )
    reason_desc = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 4}),
        label="原因说明",
        required=True,
    )
    selected_items = forms.MultipleChoiceField(
        widget=forms.CheckboxSelectMultiple,
        label="选择要作废的明细",
        required=False,
    )

    def __init__(self, *args, plan=None, **kwargs):
        super().__init__(*args, **kwargs)
        if plan is not None:
            valid_item_ids = set(
                DemandPlanCancellation.objects.filter(
                    demand_plan=plan,
                    demand_plan_item__isnull=False,
                ).values_list("demand_plan_item_id", flat=True)
            )
            choices = []
            for item in plan.items.all():
                if item.pk in valid_item_ids:
                    label = f"[已作废] {item}"
                    choices.append((str(item.pk), label))
                else:
                    mat_code = item.material.material_code if item.material_id else "无物资"
                    label = f"{item.pk}: {mat_code} 数量={item.qty} {item.unit}"
                    choices.append((str(item.pk), label))
            self.fields["selected_items"].choices = choices

    def clean(self):
        cleaned_data = super().clean()
        scope = cleaned_data.get("cancel_scope")
        selected = cleaned_data.get("selected_items", [])
        if scope == self.CANCEL_PARTIAL and not selected:
            raise forms.ValidationError("部分作废时必须至少勾选一条明细")
        if not cleaned_data.get("reason_desc", "").strip():
            raise forms.ValidationError("原因说明不能为空")
        return cleaned_data


def _user_can_operate(user) -> bool:
    groups = user.groups.values_list("name", flat=True)
    return PLANNER in groups or INFO_ADMIN in groups


@admin.register(DemandPlan)
class DemandPlanAdmin(admin.ModelAdmin):
    form = DemandPlanForm
    list_display = ("plan_no", "project", "team", "drawing", "status", "submit_date", "entered_by")
    list_filter = ("status", "project")
    search_fields = ("plan_no", "submitted_by", "group_system_demand_no")
    readonly_fields = ("plan_no", "status", "submit_date", "created_at", "updated_at")
    inlines = [DemandPlanItemInline]
    change_form_template = "admin/planning/demandplan/change_form.html"

    class Media:
        css = {"all": ("css/admin_planning.css",)}

    actions = ["action_submit"]

    @admin.action(description="提交选中的草稿")
    def action_submit(self, request, queryset):
        if not _user_can_operate(request.user):
            self.message_user(request, "权限不足：只有计划员和信息管理员可以提交需求计划", level="error")
            return
        success_count = 0
        error_count = 0
        for plan in queryset.filter(status=DemandPlanStatus.DRAFT):
            try:
                submit_plan(plan, request.user)
                success_count += 1
            except DjangoValidationError as e:
                error_count += 1
                self.message_user(request, f"{plan.plan_no}: {e}", level="error")
        if success_count:
            self.message_user(request, f"成功提交 {success_count} 份需求计划，状态已更新为'已提交'")
        elif not error_count:
            self.message_user(request, "未选中任何草稿，或选中的计划不是草稿状态", level="warning")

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
            can_operate = _user_can_operate(request.user)
            extra_context["show_submit_button"] = can_operate and plan.status == DemandPlanStatus.DRAFT
            extra_context["show_cancel_button"] = can_operate and plan.status == DemandPlanStatus.SUBMITTED
            extra_context["show_resubmit_button"] = can_operate and plan.status == DemandPlanStatus.SUBMITTED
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
            path(
                "<int:object_id>/resubmit/",
                self.admin_site.admin_view(self.resubmit_view),
                name="planning_demandplan_resubmit",
            ),
        ]
        return custom_urls + urls

    def submit_view(self, request, object_id):
        plan = self.get_object(request, object_id)
        if plan is None:
            return self._not_found(request)

        if not _user_can_operate(request.user):
            self.message_user(request, "权限不足：只有计划员和信息管理员可以提交需求计划", level="error")
            return HttpResponseRedirect(reverse("admin:planning_demandplan_change", args=[object_id]))

        if request.method != "POST":
            return HttpResponseRedirect(reverse("admin:planning_demandplan_change", args=[object_id]))

        try:
            submit_plan(plan, request.user)
            self.message_user(request, f"需求计划 {plan.plan_no} 已提交成功")
        except DjangoValidationError as e:
            if hasattr(e, "message_dict"):
                for msg_list in e.message_dict.values():
                    for msg in msg_list:
                        self.message_user(request, msg, level="error")
            elif hasattr(e, "messages"):
                for msg in e.messages:
                    self.message_user(request, msg, level="error")
            else:
                self.message_user(request, str(e), level="error")

        return HttpResponseRedirect(reverse("admin:planning_demandplan_change", args=[object_id]))

    def cancel_view(self, request, object_id):
        plan = self.get_object(request, object_id)
        if plan is None:
            return self._not_found(request)

        if not _user_can_operate(request.user):
            self.message_user(request, "权限不足", level="error")
            return HttpResponseRedirect(reverse("admin:planning_demandplan_change", args=[object_id]))

        if request.method == "POST":
            form = CancelPlanForm(request.POST, plan=plan)
            if form.is_valid():
                scope = form.cleaned_data["cancel_scope"]
                item_ids = None
                if scope == CancelPlanForm.CANCEL_PARTIAL:
                    item_ids = [int(x) for x in form.cleaned_data["selected_items"]]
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
            form = CancelPlanForm(plan=plan)

        valid_item_ids = set(
            DemandPlanCancellation.objects.filter(
                demand_plan=plan,
                demand_plan_item__isnull=False,
            ).values_list("demand_plan_item_id", flat=True)
        )
        items_data = []
        for item in plan.items.all():
            items_data.append(
                {
                    "item": item,
                    "is_cancelled": item.pk in valid_item_ids,
                }
            )

        return render(
            request,
            "admin/planning/demandplan/cancel_form.html",
            {
                "form": form,
                "plan": plan,
                "items_data": items_data,
                "title": f"作废需求计划 {plan.plan_no}",
                "opts": self.model._meta,
                "has_view_permission": True,
            },
        )

    def resubmit_view(self, request, object_id):
        plan = self.get_object(request, object_id)
        if plan is None:
            return self._not_found(request)

        if not _user_can_operate(request.user):
            self.message_user(request, "权限不足", level="error")
            return HttpResponseRedirect(reverse("admin:planning_demandplan_change", args=[object_id]))

        if plan.status != DemandPlanStatus.SUBMITTED:
            self.message_user(request, "只有已提交的计划才能重报", level="error")
            return HttpResponseRedirect(reverse("admin:planning_demandplan_change", args=[object_id]))

        new_plan = create_resubmission_draft(plan, request.user)
        self.message_user(
            request,
            f"已创建重报草稿 {new_plan.plan_no}（关联原计划 {plan.plan_no}）。提交新计划时必须同时作废原计划。",
        )
        return HttpResponseRedirect(reverse("admin:planning_demandplan_change", args=[new_plan.pk]))

    def _not_found(self, request):
        self.message_user(request, "需求计划不存在", level="error")
        return HttpResponseRedirect(reverse("admin:planning_demandplan_changelist"))

    def has_delete_permission(self, request, obj=None):
        if obj and obj.status == DemandPlanStatus.DRAFT:
            return _user_can_operate(request.user)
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
