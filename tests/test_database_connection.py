"""A kept database connection is tried before a request reuses it (2026-12-03): the night deploy's update_index took
the database down, and the next visitor's page on each worker was a 500, "connection already closed"."""

import importlib
import tempfile
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase

# the two ways a host names its database: one address, or its parts (the production module reads either)
_ADDRESS = {"DATABASE_URL": "postgres://user:secret@db.example.com/site"}
_PARTS = {"DATABASE_URL": "", "DB_NAME": "site", "DB_USER": "user", "DB_PASSWORD": "secret", "DB_HOST": "db"}


def _production_database(env: dict[str, str]) -> dict:
    """The production module's database, loaded with ``env`` -- loaded, not grepped: a line overwritten further down
    reads the same to a grep and differently to Django."""
    with tempfile.TemporaryDirectory() as logs:
        base = {"SECRET_KEY": "test-only", "VIRTUAL_HOST": "example.com", "LOG_DIR": logs}
        with mock.patch.dict("os.environ", {**base, **env}, clear=False):
            prod = importlib.import_module("cycling_site.settings.prod")
            importlib.reload(prod)
    return prod.DATABASES["default"]


class ConnectionHealthTests(SimpleTestCase):
    def test_production_tries_a_kept_connection_before_reusing_it_whichever_way_its_host_names_the_database(self):
        for env in (_ADDRESS, _PARTS):
            db = _production_database(env)
            self.assertEqual((db["CONN_MAX_AGE"], db["CONN_HEALTH_CHECKS"]), (600, True), env)

    def test_the_site_tries_its_connection_too(self):
        self.assertIs(settings.DATABASES["default"]["CONN_HEALTH_CHECKS"], True)
