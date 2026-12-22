from django.contrib import admin
from django.urls import include, path

from apps.core.views_logout import logout_view

urlpatterns = [
    path("admin/", admin.site.urls),
    path("core/", include("apps.core.urls")),
    path("planning/", include("apps.planning.urls")),
    path("procurement/", include("apps.procurement.urls")),
    path("attachments/", include("apps.attachments.urls")),
    path("logout/", logout_view, name="logout"),
]
