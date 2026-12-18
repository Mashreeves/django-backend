from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
    verbose_name = "Authentication & Authorization"

    def ready(self):
        # Register OpenAPI authentication schema extensions
        from . import schema  # noqa: F401
