"""The first ready workouts (decision 13, FR-712-021): popular workouts kept with the code -- the maintainer's exception
to keeping live content out of the repository (2026-12-22); the site owner edits them on the site afterwards. Their
words in ru / kk / en come from ready_workouts.json beside this file, escaped to ASCII as every source file here is."""

import json
from pathlib import Path

from django.db import migrations

SEED = Path(__file__).with_name("ready_workouts.json")


def add(apps, schema_editor):
    ready = apps.get_model("training", "ReadyWorkout")
    for row in json.loads(SEED.read_text(encoding="ascii")):
        names, descriptions = row["name"], row["description"]
        ready.objects.create(
            group=row["group"],
            order=row["order"],
            test_rule=row["test_rule"],
            steps=row["steps"],
            name=names["ru"],
            description=descriptions["ru"],
            **{f"name_{lang}": names[lang] for lang in ("ru", "kk", "en")},
            **{f"description_{lang}": descriptions[lang] for lang in ("ru", "kk", "en")},
        )


def remove(apps, schema_editor):
    ready = apps.get_model("training", "ReadyWorkout")
    seeded = [row["name"]["en"] for row in json.loads(SEED.read_text(encoding="ascii"))]
    ready.objects.filter(name_en__in=seeded).delete()


class Migration(migrations.Migration):
    dependencies = [("training", "0001_initial")]

    operations = [migrations.RunPython(add, remove)]
