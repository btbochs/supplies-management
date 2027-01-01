"""T10b: 后台删除与停用 mixin。"""

from __future__ import annotations

from django.contrib import admin, messages
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse

from apps.core.services.deletion import delete_with_reason


class DeleteWithReasonMixin(admin.ModelAdmin):
    """
    替换 Django 默认删除功能，改为带原因的删除。

    - 移除 delete_selected action
    - 添加 delete_with_reason_action
    - 对象详情页的删除也走带原因确认
    """

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions

    @admin.action(description="带原因删除所选", permissions=["delete"])
    def delete_with_reason_action(self, request, queryset):
        if request.POST.get("post") == "yes":
            reason = request.POST.get("reason", "").strip()
            if not reason or len(reason) < 2:
                self.message_user(request, "删除原因不能为空，且至少 2 个字。", messages.ERROR)
                return None

            deleted = 0
            failed = []
            for obj in queryset:
                try:
                    delete_with_reason(obj, request.user, reason)
                    deleted += 1
                except (ValueError, PermissionError) as e:
                    failed.append(f"{obj}: {e}")

            if deleted:
                self.message_user(request, f"成功删除 {deleted} 条记录。", messages.SUCCESS)
            if failed:
                for msg in failed:
                    self.message_user(request, f"删除失败：{msg}", messages.ERROR)
            return None

        context = {
            **self.admin_site.each_context(request),
            "title": "确认删除",
            "objects_name": self.model._meta.verbose_name_plural,
            "queryset": queryset,
            "opts": self.model._meta,
            "action_checkbox_name": admin.helpers.ACTION_CHECKBOX_NAME,
        }
        return render(request, "admin/delete_with_reason.html", context)

    def delete_view(self, request, object_id, extra_context=None):
        obj = self.get_object(request, object_id)
        if obj is None:
            return HttpResponseRedirect(reverse("admin:index"))

        if request.method == "POST" and request.POST.get("reason"):
            reason = request.POST["reason"].strip()
            try:
                delete_with_reason(obj, request.user, reason)
                self.message_user(request, f"成功删除 {obj}。", messages.SUCCESS)
                return HttpResponseRedirect(
                    reverse(f"admin:{self.model._meta.app_label}_{self.model._meta.model_name}_changelist")
                )
            except (ValueError, PermissionError) as e:
                self.message_user(request, f"删除失败：{e}", messages.ERROR)

        context = {
            **self.admin_site.each_context(request),
            "title": f"确认删除 {self.model._meta.verbose_name}",
            "object": obj,
            "opts": self.model._meta,
        }
        return render(request, "admin/delete_single_with_reason.html", context)


class DeactivateMixin(admin.ModelAdmin):
    """为基础数据添加"停用所选"动作。"""

    @admin.action(description="停用所选", permissions=["change"])
    def deactivate_selected(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f"已停用 {updated} 条记录。", messages.SUCCESS)
        return HttpResponseRedirect(request.get_full_path())


class ReadonlyDeletionLogMixin(admin.ModelAdmin):
    """DeletionLog 后台：只读，不可增删改。"""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser or self._is_planner(request.user)

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        return {}

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    def _is_planner(self, user):
        from apps.core.services.access import has_role

        return has_role(user, "计划员")
