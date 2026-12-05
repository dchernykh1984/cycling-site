from django.db import migrations


def one_connection(apps, schema_editor):
    """Strava's sign-in and its grant for the rides become one connection (the maintainer, 2026-12-05).

    A member whose rides went to Strava without signing in with it signs in as that athlete from now on.
    A grant for another athlete than the one the member signs in as goes -- the sign-in's athlete counts --
    as does one for an athlete another member signs in as. Nothing is revoked at Strava from here: a
    migration calls no one, and a grant left there is the athlete's to see and end in their Strava settings.
    """
    StravaConnection = apps.get_model("trainer", "StravaConnection")
    SocialAccount = apps.get_model("socialaccount", "SocialAccount")
    # the earliest first: of two members holding one athlete (none on 2026-12-05), the first to connect keeps it
    for connection in StravaConnection.objects.order_by("connected_at", "pk"):
        uid = str(connection.athlete_id)
        mine = SocialAccount.objects.filter(user_id=connection.user_id, provider="strava")
        if not connection.athlete_id or mine.filter(uid=uid).exists():
            continue
        if mine.exists() or SocialAccount.objects.filter(provider="strava", uid=uid).exists():
            connection.delete()
            continue
        first, _, last = connection.athlete_name.partition(" ")
        SocialAccount.objects.create(
            user_id=connection.user_id,
            provider="strava",
            uid=uid,
            extra_data={"id": connection.athlete_id, "firstname": first, "lastname": last},
        )


class Migration(migrations.Migration):
    dependencies = [
        ("trainer", "0024_intervals_send_box_gone"),
        ("socialaccount", "0006_alter_socialaccount_extra_data"),
    ]

    operations = [
        migrations.RunPython(one_connection, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name="stravaconnection",
            name="send_rides",
        ),
    ]
