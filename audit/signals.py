from django.conf import settings
from django.db.models.signals import post_delete, post_save, pre_delete
from django.dispatch import receiver

from .middleware import get_current_user, set_current_user

# Model import strings - resolved lazily to avoid circular imports at module load time.
# Each entry: (app_label, model_name)
_WATCHED_MODELS = [
    ("calendar_app", "Competition"),
    ("knowledge", "KnowledgeArticle"),
    ("news", "NewsPage"),
    ("news", "NewsArticle"),
    ("registrations", "CompetitionRegistration"),
    ("knowledge", "DraftSubmission"),
]


def _log(object_type: str, instance, action: str, changes: str = "") -> None:
    from .models import AuditLog

    AuditLog.objects.create(
        user=get_current_user(),
        action=action,
        object_type=object_type,
        object_id=str(instance.pk),
        object_repr=str(instance)[: AuditLog._meta.get_field("object_repr").max_length],
        changes=changes,
    )


@receiver(pre_delete, sender=settings.AUTH_USER_MODEL)
def _name_nobody_deleted(sender, instance, **kwargs):
    """Whoever deletes their own account is named by no entry on what goes with it: such an entry would point at a row
    that is gone, and the database would refuse the whole deletion."""
    if get_current_user() == instance:
        set_current_user(None)


def _make_save_handler(object_type):
    def handler(sender, instance, created, **kwargs):
        from .models import AuditLog

        update_fields = kwargs.get("update_fields")
        changes = ", ".join(sorted(update_fields)) if update_fields else ""
        _log(object_type, instance, AuditLog.ACTION_CREATED if created else AuditLog.ACTION_UPDATED, changes)

    handler.__name__ = f"audit_save_{object_type}"
    return handler


def _make_delete_handler(object_type):
    def handler(sender, instance, **kwargs):
        from .models import AuditLog

        _log(object_type, instance, AuditLog.ACTION_DELETED)

    handler.__name__ = f"audit_delete_{object_type}"
    return handler


def connect_signals():
    """Connect post_save and post_delete signals for all watched models."""
    from django.apps import apps

    for app_label, model_name in _WATCHED_MODELS:
        try:
            model = apps.get_model(app_label, model_name)
        except LookupError:
            continue

        object_type = f"{app_label}.{model_name}"

        post_save.connect(
            _make_save_handler(object_type),
            sender=model,
            dispatch_uid=f"audit_save_{object_type}",
            weak=False,
        )
        post_delete.connect(
            _make_delete_handler(object_type),
            sender=model,
            dispatch_uid=f"audit_delete_{object_type}",
            weak=False,
        )
