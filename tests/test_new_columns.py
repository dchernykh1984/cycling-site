"""While a deploy runs, the release before goes on serving over the new database (``specs/site/operations.md``)."""

import pytest
from django.apps import apps
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.operations import AddField, CreateModel
from django.db.models import NOT_PROVIDED

#: The newest migration of each app that had run on the site when this was written (2026-12-25).
RAN = {
    "accounts": 37,
    "assistant": 2,
    "audit": 1,
    "calendar_app": 54,
    "event_photos": 6,
    "gallery": 3,
    "home": 13,
    "knowledge": 12,
    "locations": 18,
    "news": 5,
    "protocols": 9,
    "ratings": 3,
    "registrations": 5,
    "stats": 2,
    "tracking": 19,
    "trainer": 48,
    "training": 3,
}


def _new_operations():
    for (app, name), migration in MigrationLoader(None, ignore_no_migrations=True).disk_migrations.items():
        if "site-packages" not in apps.get_app_config(app).path and int(name[:4]) > RAN.get(app, 0):
            for operation in migration.operations:
                yield app, name, operation


@pytest.mark.django_db  # a package's migration reads the database as it is loaded
def test_a_new_column_keeps_its_default_in_the_database():
    """The release before does not know the column: a row it writes was refused, and its reader met a server error."""
    new_tables = {(app, made.name.lower()) for app, _, made in _new_operations() if isinstance(made, CreateModel)}
    without = [
        f"{app} {name}: {added.model_name}.{added.name}"
        for app, name, added in _new_operations()
        if isinstance(added, AddField)
        and (app, added.model_name.lower()) not in new_tables
        and not (added.field.null or added.field.many_to_many)
        and added.field.db_default is NOT_PROVIDED
    ]
    assert not without, "Give the field db_default beside its default, in the model and in the migration."
