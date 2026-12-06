"""The tracks' database copy goes: since #597 every track is a file on the media disk, those the database held moved
there by the running site, each marked ``on_disk`` once its file read back the same (production, checked read-only on
2026-12-06: 36 tracks of 36, every file the same as its copy).

Render's pre-deploy, where this runs, has no disk: it checks the marks, never the files. A track the database alone
still holds stops it, nothing dropped -- a site that skips #597's release moves its tracks with that release first.
"""

from django.db import migrations


def _every_track_is_on_the_disk(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        # the table held from the count to the drop: a track the release still serving saves meanwhile, its file
        # failing, would be in a transaction the count cannot see, and dropped unseen (review, 2026-12-06)
        schema_editor.execute("LOCK TABLE trainer_ridetrack IN ACCESS EXCLUSIVE MODE")
    left = apps.get_model("trainer", "RideTrack").objects.filter(on_disk=False, points__isnull=False).count()
    if left:
        raise RuntimeError(
            f"{left} ride track(s) are kept in the database alone, not yet as files on the media disk: nothing is "
            "dropped. Move them with a release from #597 on, before this migration (commit 70922397, say), where "
            "the disk is: under gunicorn its worker moves them a minute after it starts; elsewhere -- runserver, "
            "say -- run `python manage.py shell -c 'from trainer import tracks; print(tracks.move())'` on it. "
            "Then migrate again."
        )


def _every_track_a_file(apps, schema_editor):
    """Back before the drop: every track there is a file, and the release before reads a track marked so."""
    apps.get_model("trainer", "RideTrack").objects.update(on_disk=True)


class Migration(migrations.Migration):
    dependencies = [
        ("trainer", "0031_a_strava_upload_knows_its_athlete"),
    ]

    operations = [
        migrations.RunPython(_every_track_is_on_the_disk, _every_track_a_file),
        migrations.RemoveField(model_name="ridetrack", name="points"),
        migrations.RemoveField(model_name="ridetrack", name="rr"),
        migrations.RemoveField(model_name="ridetrack", name="on_disk"),
    ]
