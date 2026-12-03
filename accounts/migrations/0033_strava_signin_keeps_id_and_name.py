"""Strava sign-ins linked before keep only the athlete's id and name of the public profile Strava sent, as the privacy
page says (the maintainer, 2026-12-03); ``accounts.signals`` keeps it so for every link from now on. What is dropped
cannot come back: there is nothing to undo."""

from django.db import migrations

#: as ``SOCIALACCOUNT_KEPT_DATA`` named them when this ran
STRAVA_KEPT = ("id", "firstname", "lastname")


def keep_id_and_name(apps, schema_editor):
    SocialAccount = apps.get_model("socialaccount", "SocialAccount")
    for account in SocialAccount.objects.filter(provider="strava"):
        kept = {key: value for key, value in (account.extra_data or {}).items() if key in STRAVA_KEPT}
        if kept != account.extra_data:
            account.extra_data = kept
            account.save(update_fields=["extra_data"])


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0032_role_names"),
        ("socialaccount", "0006_alter_socialaccount_extra_data"),
    ]

    operations = [migrations.RunPython(keep_id_and_name, migrations.RunPython.noop)]
