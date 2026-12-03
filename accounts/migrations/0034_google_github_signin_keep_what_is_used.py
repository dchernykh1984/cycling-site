"""Google and GitHub sign-ins linked before keep only what the site uses of the profile the service sent, as the privacy
page says (the maintainer, 2026-12-03): the identifier there, the name, and what the profile's card names and links the
account by -- Google's address, GitHub's login and page. ``accounts.signals`` keeps it so for every link from now on;
Strava's were trimmed by 0033. What is dropped cannot come back: there is nothing to undo."""

from django.db import migrations

#: as ``SOCIALACCOUNT_KEPT_DATA`` named them when this ran
KEPT = {"google": ("sub", "email", "name"), "github": ("id", "login", "name", "html_url")}


def keep_what_is_used(apps, schema_editor):
    SocialAccount = apps.get_model("socialaccount", "SocialAccount")
    for account in SocialAccount.objects.filter(provider__in=KEPT):
        kept = {key: value for key, value in (account.extra_data or {}).items() if key in KEPT[account.provider]}
        if kept != account.extra_data:
            account.extra_data = kept
            account.save(update_fields=["extra_data"])


class Migration(migrations.Migration):
    dependencies = [("accounts", "0033_strava_signin_keeps_id_and_name")]

    operations = [migrations.RunPython(keep_what_is_used, migrations.RunPython.noop)]
