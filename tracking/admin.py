from django.contrib import admin

from .models import EventTracking, TrackerKey


@admin.register(EventTracking)
class EventTrackingAdmin(admin.ModelAdmin):
    list_display = ("competition", "enabled", "priority", "audience", "delay_s")
    list_filter = ("enabled", "audience")
    raw_id_fields = ("competition",)


@admin.register(TrackerKey)
class TrackerKeyAdmin(admin.ModelAdmin):
    """A key's secret is never kept, only its hash: the admin can see a key and take it back, not use it."""

    list_display = ("user", "registration", "installation", "created_at", "used_at", "revoked_at")
    raw_id_fields = ("user", "registration")
    readonly_fields = ("digest", "installation", "created_at", "used_at")
