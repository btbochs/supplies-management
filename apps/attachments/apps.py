from django.apps import AppConfig


class AttachmentsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.attachments"
    verbose_name = "附件"

    def ready(self):
        from apps.attachments.register_defaults import register_defaults

        register_defaults()
