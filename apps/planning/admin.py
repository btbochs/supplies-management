"""T3a: 需求计划后台注册。"""

from __future__ import annotations

from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponseForbidden, HttpResponseRedirect
from django.shortcuts import render
from django.urls import path, reverse
from django.utils.html import format_html

from apps.core.models import DictPressurePipeGrade, MaterialMaster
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


class YesNoRadioSelect(forms.RadioSelect):
    """自定义单选框：是/否"""

    def __init__(self, attrs=None):
        choices = (("True", "是"), ("False", "否"))
        super().__init__(attrs=attrs, choices=choices)

    def value_from_datadict(self, data, files, name):
        value = data.get(name)
        if value in ("True", "true", "1", True):
            return True
        elif value in ("False", "false", "0", False):
            return False
        return None


def _material_label(material: MaterialMaster) -> str:
    from apps.core.utils import format_material_display

    return format_material_display(material)


class MaterialChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return _material_label(obj)


class DemandPlanItemInlineForm(forms.ModelForm):
    """需求计划明细行内表单"""

    is_pressure_pipe = forms.TypedChoiceField(
        label="是否压力管道材料",
        choices=(("True", "是"), ("False", "否")),
        widget=YesNoRadioSelect,
        coerce=lambda x: x == "True" or x is True,
        initial=False,
        required=True,
    )

    # 这3个字段用 HiddenInput，不在表格中显示，但会在表单提交时保存
    pressure_pipe_grade = forms.ModelChoiceField(
        queryset=DictPressurePipeGrade.objects.all(),
        required=False,
        widget=forms.HiddenInput,
    )
    required_documents_note = forms.CharField(
        required=False,
        widget=forms.HiddenInput,
    )
    brand_or_special_requirement = forms.CharField(
        required=False,
        widget=forms.HiddenInput,
    )

    class Meta:
        model = DemandPlanItem
        fields = [
            "material",
            "qty",
            "unit",
            "need_date",
            "is_pressure_pipe",
            "pressure_pipe_grade",
            "required_documents_note",
            "brand_or_special_requirement",
            "approval_status",
            "current_submission_no",
        ]


class DemandPlanItemInline(admin.TabularInline):
    model = DemandPlanItem
    form = DemandPlanItemInlineForm
    extra = 1
    fields = (
        "material",
        "qty",
        "unit",
        "need_date",
        "is_pressure_pipe",
        "pressure_pipe_grade",
        "required_documents_note",
        "brand_or_special_requirement",
        "pressure_grade_display",
        "approval_status",
        "current_submission_no",
        "edit_link",
    )
    readonly_fields = ("unit", "edit_link", "pressure_grade_display")

    def edit_link(self, obj):
        if obj.pk:
            url = reverse("admin:planning_demandplanitem_change", args=[obj.pk])
            return format_html('<a href="{}" target="_blank">编辑</a>', url)
        return "—"

    edit_link.short_description = "操作"

    def pressure_grade_display(self, obj):
        if obj.pk and obj.pressure_pipe_grade:
            return obj.pressure_pipe_grade.grade_name
        return ""

    pressure_grade_display.short_description = "等级"

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "material":
            kwargs["form_class"] = MaterialChoiceField
            kwargs["queryset"] = MaterialMaster.objects.filter(status="active").select_related("standard_reference")
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_readonly_fields(self, request, obj=None):
        ro = list(self.readonly_fields)
        if obj and obj.status == DemandPlanStatus.SUBMITTED:
            ro = list(self.fields)
        return ro


class DemandPlanItemForm(forms.ModelForm):
    class Meta:
        model = DemandPlanItem
        fields = [
            "material",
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
        ]
        widgets = {
            "remark": forms.Textarea(attrs={"rows": 2, "style": "height: 40px;"}),
            "required_documents_note": forms.Textarea(attrs={"rows": 2, "style": "height: 40px;"}),
            "brand_or_special_requirement": forms.Textarea(attrs={"rows": 2, "style": "height: 40px;"}),
        }

    material = MaterialChoiceField(
        queryset=MaterialMaster.objects.filter(status="active").select_related("standard_reference"),
        label="物资",
    )


class DemandPlanForm(forms.ModelForm):
    class Meta:
        model = DemandPlan
        fields = "__all__"
        widgets = {
            "remark": forms.Textarea(attrs={"rows": 2, "style": "height: 40px;"}),
        }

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
            for item in plan.items.select_related("material", "material__standard_reference"):
                if item.pk in valid_item_ids:
                    label = f"[已作废] {item}"
                    choices.append((str(item.pk), label))
                else:
                    label = f"{item.pk}: {_material_label(item.material)} 数量={item.qty} {item.unit}"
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


class BatchCancelForm(forms.Form):
    reason_type = forms.ChoiceField(
        choices=CancellationReasonType.choices,
        label="原因类型",
    )
    reason_desc = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 4}),
        label="原因说明",
        required=True,
    )

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data.get("reason_desc", "").strip():
            raise forms.ValidationError("原因说明不能为空")
        return cleaned_data


def _user_can_operate(user) -> bool:
    """检查用户是否可以执行后台操作（计划员、信息管理员或超级用户）"""
    if user.is_superuser:
        return True
    groups = user.groups.values_list("name", flat=True)
    return PLANNER in groups or INFO_ADMIN in groups


def _can_operate_plan(user, plan) -> bool:
    """T5e：后台操作也要过归属关（共用函数）。"""
    from apps.core.services.access import can_edit

    return _user_can_operate(user) and can_edit(user, plan)


@admin.register(DemandPlan)
class DemandPlanAdmin(admin.ModelAdmin):
    form = DemandPlanForm
    list_display = (
        "plan_no",
        "project",
        "team",
        "drawing_display",
        "status",
        "submit_date",
        "entered_by",
        "responsible_planner",
    )
    list_filter = ("status", "project")
    search_fields = ("plan_no", "submitted_by", "group_system_demand_no")
    readonly_fields = ("plan_no", "status", "submit_date", "created_at", "updated_at")
    inlines = [DemandPlanItemInline]
    change_form_template = "admin/planning/demandplan/change_form.html"
    change_list_template = "admin/planning/demandplan/change_list.html"

    fieldsets = (
        (
            None,
            {
                "fields": (
                    ("plan_no", "project", "team", "drawing"),
                    ("submitted_by", "entered_by", "responsible_planner", "status", "submit_date"),
                    ("group_system_demand_no", "origin_plan"),
                    "remark",
                )
            },
        ),
        ("时间戳", {"fields": ("created_at", "updated_at"), "classes": ("collapse",)}),
    )

    class Media:
        css = {"all": ("css/admin_planning.css",)}

    actions = ["action_submit", "action_cancel"]

    @admin.display(description="图号")
    def drawing_display(self, obj):
        from apps.core.utils import format_drawing_display

        return format_drawing_display(obj.drawing, obj.usage_location)

    @admin.action(description="提交选中的草稿")
    def action_submit(self, request, queryset):
        if not _user_can_operate(request.user):
            self.message_user(request, "权限不足：只有计划员和信息管理员可以提交需求计划", level="error")
            return
        success_count = 0
        error_count = 0
        skipped = 0
        for plan in queryset.filter(status=DemandPlanStatus.DRAFT):
            if not _can_operate_plan(request.user, plan):
                skipped += 1
                continue
            try:
                submit_plan(plan, request.user)
                success_count += 1
            except DjangoValidationError as e:
                error_count += 1
                self.message_user(request, f"{plan.plan_no}: {e}", level="error")
        if skipped:
            self.message_user(request, f"{skipped} 份计划不属于你负责，已跳过", level="warning")
        if success_count:
            self.message_user(request, f"成功提交 {success_count} 份需求计划，状态已更新为'已提交'")
        elif not error_count and not skipped:
            self.message_user(request, "未选中任何草稿，或选中的计划不是草稿状态", level="warning")

    @admin.action(description="作废选中的已提交计划")
    def action_cancel(self, request, queryset):
        if not _user_can_operate(request.user):
            self.message_user(request, "权限不足：只有计划员和信息管理员可以作废需求计划", level="error")
            return
        plans = [p for p in queryset.filter(status=DemandPlanStatus.SUBMITTED) if _can_operate_plan(request.user, p)]
        if not plans:
            self.message_user(request, "未选中任何已提交且属于你负责的计划", level="warning")
            return
        if "apply_cancel" in request.POST:
            form = BatchCancelForm(request.POST)
            if form.is_valid():
                success_count = 0
                for plan in plans:
                    try:
                        cancel_plan(
                            plan,
                            request.user,
                            form.cleaned_data["reason_type"],
                            form.cleaned_data["reason_desc"],
                        )
                        success_count += 1
                    except DjangoValidationError as e:
                        self.message_user(request, f"{plan.plan_no}: {e}", level="error")
                if success_count:
                    self.message_user(request, f"成功作废 {success_count} 份需求计划")
                return HttpResponseRedirect(request.get_full_path())
        else:
            form = BatchCancelForm()
        return render(
            request,
            "admin/planning/demandplan/batch_cancel.html",
            {
                "title": "批量作废需求计划",
                "plans": plans,
                "form": form,
                "opts": self.model._meta,
                "action_checkbox_name": admin.helpers.ACTION_CHECKBOX_NAME,
            },
        )

    def get_queryset(self, request):
        from apps.core.services.access import visible_queryset

        qs = visible_queryset(request.user, DemandPlan, super().get_queryset(request))
        project = get_current_project(request)
        if project is not None:
            qs = qs.filter(project=project)
        return qs

    def save_formset(self, request, form, formset, change):
        instances = formset.save(commit=False)
        for obj in instances:
            if obj.material and not obj.unit:
                obj.unit = obj.material.variety.base_unit
            obj.save()
        for obj in formset.deleted_objects:
            obj.delete()

    def save_model(self, request, obj, form, change):
        from django.core.exceptions import PermissionDenied

        if change and not _can_operate_plan(request.user, obj):
            raise PermissionDenied("只能修改自己负责或自己录入的需求计划")
        if not change:
            project = get_current_project(request)
            if project is not None:
                obj.project = project
            if not obj.entered_by_id:
                obj.entered_by = request.user
        super().save_model(request, obj, form, change)

    def change_view(self, request, object_id, form_url="", extra_context=None):
        if not self.has_view_permission(request):
            return HttpResponseForbidden("权限不足")

        plan = self.get_object(request, object_id)
        if plan is not None:
            if plan.status == DemandPlanStatus.DRAFT:
                return HttpResponseRedirect(reverse("planning:demand_plan_edit", args=[plan.pk]))
            return HttpResponseRedirect(reverse("planning:demand_plan_detail", args=[plan.pk]))
        self.message_user(request, "需求计划不存在", level="error")
        return HttpResponseRedirect(reverse("admin:planning_demandplan_changelist"))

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
            path(
                "item/<int:item_id>/edit/",
                self.admin_site.admin_view(self.item_edit_view),
                name="planning_demandplanitem_change",
            ),
            path(
                "api/pressure-pipe-grades/",
                self.admin_site.admin_view(self.pressure_pipe_grades_api),
                name="planning_pressure_pipe_grades_api",
            ),
        ]
        return custom_urls + urls

    def submit_view(self, request, object_id):
        plan = self.get_object(request, object_id)
        if plan is None:
            return self._not_found(request)

        if not _can_operate_plan(request.user, plan):
            self.message_user(request, "权限不足：只能提交自己负责或自己录入的需求计划", level="error")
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

        if not _can_operate_plan(request.user, plan):
            self.message_user(request, "权限不足：只能作废自己负责或自己录入的需求计划", level="error")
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
        for item in plan.items.select_related("material", "material__standard_reference"):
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

        if not _can_operate_plan(request.user, plan):
            self.message_user(request, "权限不足：只能重报自己负责或自己录入的需求计划", level="error")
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

    def item_edit_view(self, request, item_id):
        try:
            item = DemandPlanItem.objects.select_related("demand_plan", "material").get(pk=item_id)
        except DemandPlanItem.DoesNotExist:
            self.message_user(request, "明细不存在", level="error")
            return HttpResponseRedirect(reverse("admin:planning_demandplan_changelist"))

        plan = item.demand_plan
        is_readonly = plan.status != DemandPlanStatus.DRAFT

        if not _can_operate_plan(request.user, plan):
            self.message_user(request, "权限不足：只能修改自己负责或自己录入的需求计划", level="error")
            return HttpResponseRedirect(reverse("admin:planning_demandplan_change", args=[plan.pk]))

        if request.method == "POST" and not is_readonly:
            form = DemandPlanItemForm(request.POST, instance=item)
            if form.is_valid():
                updated_item = form.save(commit=False)
                if updated_item.material:
                    updated_item.unit = updated_item.material.variety.base_unit
                updated_item.save()
                self.message_user(request, f"明细 {item.pk} 已保存")
                return HttpResponseRedirect(reverse("admin:planning_demandplan_change", args=[plan.pk]))
        else:
            form = DemandPlanItemForm(instance=item)

        return render(
            request,
            "admin/planning/demandplan/item_edit.html",
            {
                "form": form,
                "item": item,
                "plan": plan,
                "is_readonly": is_readonly,
                "title": f"编辑明细 - {plan.plan_no}",
                "opts": DemandPlan._meta,
                "has_view_permission": True,
            },
        )

    def pressure_pipe_grades_api(self, request):
        """API endpoint to fetch pressure pipe grades"""
        from django.http import JsonResponse

        from apps.core.models import DictPressurePipeGrade

        grades = DictPressurePipeGrade.objects.all().values("id", "grade_name", "default_required_documents")
        return JsonResponse(list(grades), safe=False)

    def _not_found(self, request):
        self.message_user(request, "需求计划不存在", level="error")
        return HttpResponseRedirect(reverse("admin:planning_demandplan_changelist"))

    def has_delete_permission(self, request, obj=None):
        # 只有超级用户才能删除
        return request.user.is_superuser and (obj is None or obj.status == DemandPlanStatus.DRAFT)

    def has_module_permission(self, request):
        # 只有超级用户才能在后台看到需求计划菜单
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        # 只有超级用户才能查看
        return request.user.is_superuser

    def has_add_permission(self, request):
        # 只有超级用户才能添加
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        # 只有超级用户才能修改
        return request.user.is_superuser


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

    def has_module_permission(self, request):
        # 只有超级用户才能在后台看到需求计划菜单
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        # 只有超级用户才能查看
        return request.user.is_superuser
