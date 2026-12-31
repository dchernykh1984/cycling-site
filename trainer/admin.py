from django.contrib import admin

from calendar_app import schedule

from .models import GroupRide, GroupRideMember, VirtualRide


@admin.register(VirtualRide)
class VirtualRideAdmin(admin.ModelAdmin):
    list_display = ("user", "route", "kind", "duration_s", "distance_m", "power_source", "finished_at")
    list_filter = ("kind", "power_source", "route")
    search_fields = ("user__email", "user__first_name", "user__last_name", "route")
    raw_id_fields = ("user", "group")
    readonly_fields = ("power_counts",)  # changed on Training, where what is made of the power is made anew (#813)


class GroupRideMemberInline(admin.TabularInline):
    model = GroupRideMember
    raw_id_fields = ("user",)
    extra = 0


@admin.register(GroupRide)
class GroupRideAdmin(admin.ModelAdmin):
    """A ride's start is set once, on the virtual ride page, and shown here, not changed: another start is another
    ride, and its event's schedule reads it (issue #614). Nor is it cancelled here: cancelled on the page, its event's
    last ride asks first and takes the event with it. Nor tied to another event, or untied: the link between a ride
    and its event is set once, and a closed event's race moved or set loose would be everybody's
    (specs/716-invite-only-virtual-rides)."""

    list_display = ("route", "host", "start_at", "cancelled")
    list_filter = ("cancelled", "route")
    raw_id_fields = ("host",)
    inlines = (GroupRideMemberInline,)

    def get_readonly_fields(self, request, obj=None):
        # a ride added here is given its start and its event, as the page gives them; neither changes afterwards
        return ("start_at", "competition", "cancelled") if obj is not None else ("cancelled",)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        schedule.follow_ride(obj)
