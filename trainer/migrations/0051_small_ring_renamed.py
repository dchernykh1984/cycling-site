from django.db import migrations

ROUTE = "small-ring"
# its names in Russian, Kazakh and English before and after (the maintainer, 2026-12-28), as the map gives them
RENAMED = {
    "\u041c\u0430\u043b\u044b\u0439 \u043a\u0440\u0443\u0433": "\u041c\u0430\u043b\u044b\u0439 \u043a\u0440\u0443\u0433 \u0410\u043b\u043c\u0430\u0442\u044b",
    "\u041a\u0456\u0448\u0456 \u0430\u0439\u043d\u0430\u043b\u044b\u043c": "\u0410\u043b\u043c\u0430\u0442\u044b\u043d\u044b\u04a3 \u043a\u0456\u0448\u0456 \u0430\u0439\u043d\u0430\u043b\u044b\u043c\u044b",
    "Small Ring": "Almaty Small Ring",
}


def rides_bear_the_new_name(apps, schema_editor):
    """A ride and a group ride keep the route's name they were saved with, which is what their pages show."""
    for model in ("VirtualRide", "GroupRide"):
        for old, new in RENAMED.items():
            apps.get_model("trainer", model).objects.filter(route=ROUTE, route_name=old).update(route_name=new)


class Migration(migrations.Migration):
    dependencies = [("trainer", "0050_liverider_glasses_colour")]

    operations = [migrations.RunPython(rides_bear_the_new_name, migrations.RunPython.noop)]
