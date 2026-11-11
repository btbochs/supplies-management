from django.urls import path

from apps.attachments import views

app_name = "attachments"

urlpatterns = [
    path("upload/", views.attachment_upload, name="upload"),
    path("list/", views.attachment_list, name="list"),
    path("<int:pk>/download/", views.attachment_download, name="download"),
    path("<int:pk>/preview/", views.attachment_preview, name="preview"),
    path("<int:pk>/delete/", views.attachment_delete, name="delete"),
]
