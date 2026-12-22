from django.contrib import admin

from calendar_app import schedule
from calendar_app.models import Competition

from .models import GroupRide, GroupRideMember, VirtualRide


@admin.register(VirtualRide)
class VirtualRideAdmin(admin.ModelAdmin):
    list_display = ("user", "route", "kind", "duration_s", "distance_m", "power_source", "finished_at")
    list_filter = ("kind", "power_source", "route")
    search_fields = ("user__email", "user__first_name", "user__last_name", "route")
    raw_id_fields = ("user", "group")


class GroupRideMemberInline(admin.TabularInline):
    model = GroupRideMember
    raw_id_fields = ("user",)
    extra = 0


@admin.register(GroupRide)
class GroupRideAdmin(admin.ModelAdmin):
    """A ride's start is set once, on the virtual ride page, and shown here, not changed: another start is another
    ride, and its event's schedule reads it (issue #614). Nor is it cancelled here: cancelled on the page, its event's
    last ride asks first and takes the event with it (specs/716-invite-only-virtual-rides). Tying it to an event is
    followed by its event as the virtual ride page's changes are."""

    list_display = ("route", "host", "start_at", "cancelled")
    list_filter = ("cancelled", "route")
    raw_id_fields = ("host",)
    inlines = (GroupRideMemberInline,)

    def get_readonly_fields(self, request, obj=None):
        # a ride added here is given its start, as the page gives one; it is not changed afterwards
        return ("start_at", "cancelled") if obj is not None else ("cancelled",)

    def save_model(self, request, obj, form, change):
        before = (
            GroupRide.objects.filter(pk=obj.pk).values_list("competition_id", flat=True).first() if change else None
        )
        super().save_model(request, obj, form, change)
        schedule.follow_ride(obj)
        if before is not None and before != obj.competition_id:
            # the event it was untied from follows the rides it has left
            for event in Competition.objects.filter(pk=before):
                event.follow_rides()
