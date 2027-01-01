from django.db import migrations

# The routes up a climb and back were named for the climb alone: a time on the whole of one read as the climb's (issue
# 827). Each one's names in Russian, Kazakh and English before and after, as its map gives them
RENAMED = {
    "medeu": {
        "\u041f\u043e\u0434\u044a\u0451\u043c \u043d\u0430 \u041c\u0435\u0434\u0435\u0443": "\u041c\u0435\u0434\u0435\u0443",
        "\u041c\u0435\u0434\u0435\u0443\u0433\u0435 \u04e9\u0440\u043b\u0435\u0443": "\u041c\u0435\u0434\u0435\u0443",
        "Climb to Medeu": "Medeu",
    },
    "ushkonyr": {
        "\u041f\u043e\u0434\u044a\u0451\u043c \u043d\u0430 \u0423\u0448\u043a\u043e\u043d\u044b\u0440": "\u0423\u0448\u043a\u043e\u043d\u044b\u0440",
        "\u04ae\u0448\u049b\u043e\u04a3\u044b\u0440\u0493\u0430 \u04e9\u0440\u043b\u0435\u0443": "\u04ae\u0448\u049b\u043e\u04a3\u044b\u0440",
        "Climb to Ushkonyr": "Ushkonyr",
    },
    "olympus": {
        "\u041f\u043e\u0434\u044a\u0451\u043c \u043d\u0430 \u041e\u043b\u0438\u043c\u0431\u043e\u0441": "\u041e\u043b\u0438\u043c\u0431\u043e\u0441",
        "\u041e\u043b\u0438\u043c\u0431\u043e\u0441\u049b\u0430 \u04e9\u0440\u043b\u0435\u0443": "\u041e\u043b\u0438\u043c\u0431\u043e\u0441",
        "Climb to Olympus": "Olympus",
    },
}


def rides_bear_the_new_names(apps, schema_editor):
    """A ride and a group ride keep the route's name they were saved with, which is what their pages show."""
    for model in ("VirtualRide", "GroupRide"):
        for route, names in RENAMED.items():
            for old, new in names.items():
                apps.get_model("trainer", model).objects.filter(route=route, route_name=old).update(route_name=new)


class Migration(migrations.Migration):
    dependencies = [("trainer", "0054_liverider_gloves_colour")]

    operations = [migrations.RunPython(rides_bear_the_new_names, migrations.RunPython.noop)]
