"""The look of a page is made of the site's own files (the maintainer, 2026-12-24)."""

import re
import shutil
import tempfile
from pathlib import Path

from django.contrib.staticfiles import finders
from django.test import TestCase, override_settings

from cycling_site import skins
from cycling_site.storage import StaticFilesStorage

THEME = "vendor/bootswatch/5.3.3/lux.min.css"


class ThemeFilesTests(TestCase):
    def test_a_page_waits_for_no_other_host_before_it_shows(self):
        """The theme came from a CDN and its first line from Google Fonts: a page showed nothing until both answered."""
        for key in skins.registry():
            with self.subTest(skin=key), override_settings(DEFAULT_SKIN=key):
                page = self.client.get("/ru/accounts/login/").content.decode()
                sheets = re.findall(r'<link rel="stylesheet"[^>]*href="([^"]+)"', page)
                self.assertIn(f"/static/{THEME}", sheets)
                self.assertEqual([sheet for sheet in sheets if not sheet.startswith("/static/")], [])

    def test_the_themes_font_lies_beside_it(self):
        theme = Path(finders.find(THEME))
        files = re.findall(r"""url\((?!["']?data:)([^)]+)\)""", theme.read_text(encoding="utf-8"))
        self.assertEqual(len(files), 4)
        for name in files:
            self.assertTrue((theme.parent / name).is_file(), name)

    def test_production_can_collect_it(self):
        """Its storage names files by their content: a stylesheet naming one that is not there stops a deploy."""
        with tempfile.TemporaryDirectory() as root:
            shutil.copytree(Path(finders.find(THEME)).parent, Path(root) / "theme")
            storage = StaticFilesStorage(location=root, base_url="/static/")
            names = [f"theme/{path.name}" for path in (Path(root) / "theme").iterdir()]
            done = list(storage.post_process({name: (storage, name) for name in names}))
        self.assertEqual([result for *_, result in done if isinstance(result, Exception)], [])
