"""A guest with no address who pressed "Resend confirmation email" was left an empty one on file (until 2026-12-27): they
read as a guest with an address, and the page to add one showed it waiting. Nothing writes them now, nothing to undo."""

from django.db import migrations


def drop_empty_addresses(apps, schema_editor):
    apps.get_model("account", "EmailAddress").objects.filter(email="").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("account", "0009_emailaddress_unique_primary_email"),
        ("accounts", "0037_managedmember_training_told"),
    ]

    operations = [migrations.RunPython(drop_empty_addresses, migrations.RunPython.noop)]
