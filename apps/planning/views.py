"""T3a: 项目选择视图。"""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.core.models import Project, ProjectStatus
from apps.core.utils.project import set_current_project


@require_http_methods(["GET", "POST"])
@login_required
def project_select(request):
    projects = Project.objects.filter(status=ProjectStatus.ACTIVE)

    if request.method == "POST":
        project_id = request.POST.get("project_id")
        try:
            project = projects.get(pk=project_id)
            set_current_project(request, project)
            next_url = request.GET.get("next", reverse("admin:index"))
            return HttpResponseRedirect(next_url)
        except Project.DoesNotExist:
            pass

    return render(request, "planning/project_select.html", {"projects": projects})
