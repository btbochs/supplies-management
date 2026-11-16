"""核心视图 - 登出功能。"""

from __future__ import annotations

from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render


@login_required
def logout_view(request):
    """
    自定义登出视图。

    GET: 显示登出确认页
    POST: 执行登出并重定向到登录页
    """
    if request.method == "POST":
        logout(request)
        return redirect("admin:login")

    return render(request, "core/logout_confirm.html")
