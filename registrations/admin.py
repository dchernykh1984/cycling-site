from typing import ClassVar

from django.contrib import admin

from .models import CompetitionRegistration, RegistrationCategory, Team


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "is_deleted", "created_at")
    list_filter = ("is_deleted",)
    search_fields = ("name",)
    actions: ClassVar[list[str]] = ["mark_deleted"]  # type: ignore[misc]

    @admin.action(description="Mark selected teams as deleted")
    def mark_deleted(self, request, queryset):
        queryset.update(is_deleted=True)


def _follow_rides(*event_ids) -> None:
    """The events whose race gained or lost a category here follow their rides again, as on the event's edit page:
    categories starting apart, one more or fewer moves its last start, maybe past midnight (issue #614)."""
    from calendar_app.models import Competition

    for event in Competition.objects.filter(pk__in=[pk for pk in event_ids if pk]):
        event.follow_rides()


@admin.register(RegistrationCategory)
class RegistrationCategoryAdmin(admin.ModelAdmin):
    list_display = ("competition", "name", "male", "female", "is_deleted")
    list_filter = ("is_deleted",)
    raw_id_fields = ("competition",)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change or {"competition", "is_deleted"} & set(form.changed_data):
            _follow_rides(obj.competition_id, form.initial.get("competition"))

    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        _follow_rides(obj.competition_id)

    def delete_queryset(self, request, queryset):
        events = list(queryset.values_list("competition_id", flat=True))
        super().delete_queryset(request, queryset)
        _follow_rides(*events)


@admin.register(CompetitionRegistration)
class CompetitionRegistrationAdmin(admin.ModelAdmin):
    list_display = (
        "competition",
        "last_name",
        "first_name",
        "gender",
        "category",
        "is_approved",
        "is_paid",
        "is_rejected",
    )
    list_filter = ("is_approved", "is_paid", "is_rejected")
    raw_id_fields = ("competition", "user", "registered_by", "category", "team")
