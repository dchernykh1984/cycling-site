from django.db import migrations, models


def races_keep_their_time(apps, schema_editor):
    """A race ridden whole before the route time was kept has its own time on its route, as the records counted it:
    from the route's start to its own finish, not a ride together, not a race of an event's laps."""
    ride_model = apps.get_model("trainer", "VirtualRide")
    member_model = apps.get_model("trainer", "GroupRideMember")
    several = set(member_model.objects.filter(registration__category__laps__gt=1).values_list("group_id", "user_id"))
    races = ride_model.objects.filter(kind="race", start_m=0, finish_m__isnull=True).exclude(group__kind="ride")
    for pk, group_id, user_id, duration in races.values_list("pk", "group_id", "user_id", "duration_s"):
        if (group_id, user_id) not in several:
            ride_model.objects.filter(pk=pk).update(route_time_s=duration)


class Migration(migrations.Migration):
    dependencies = [
        ("registrations", "0005_registration_virtual_member"),
        ("trainer", "0037_group_shape_version"),
    ]

    operations = [
        migrations.AddField(
            model_name="virtualride",
            name="route_time_s",
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.RunPython(races_keep_their_time, migrations.RunPython.noop),
    ]
