from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("core/", include("apps.core.urls")),
    path("planning/", include("apps.planning.urls")),
    path("attachments/", include("apps.attachments.urls")),
]
