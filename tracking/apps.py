from django.apps import AppConfig


class TrackingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "tracking"
    verbose_name = "Timing by tracks"

    def ready(self):
        from . import signals  # noqa: F401 -- registers what marks the online judge's points
