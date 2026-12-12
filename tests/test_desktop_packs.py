"""The desktop app's asset packs (issue #618, FR-DSK-062): a pack whose files change gets a higher version, and none
goes down -- an app keeping a version never fetches it again, and the newest one listed is the one every app takes."""

import json
import subprocess
from pathlib import Path
from unittest import SkipTest

from django.conf import settings
from django.test import SimpleTestCase

ROOT = Path(settings.BASE_DIR)
SOURCES = "desktop/packs/sources.json"


def _files(pack: dict) -> list[tuple[str, str]]:
    return [(f["name"], f["sha256"]) for f in pack["files"]]


def _breaks(before: dict, now: dict) -> list[str]:
    """What an edit of sources.json does wrong against the packs published before it."""
    wrong = []
    for pack_id, was in before.items():
        if pack_id not in now:
            continue
        version, old = now[pack_id]["version"], was["version"]
        if version < old:
            wrong.append(f"{pack_id}: version {version} below {old}")
        elif version == old and _files(now[pack_id]) != _files(was):
            wrong.append(f"{pack_id}: files changed, version {version} not raised")
    return wrong


class PackVersionsTests(SimpleTestCase):
    def test_a_pack_s_version_rises_when_its_files_change_and_never_goes_down_against_main(self):
        main = subprocess.run(["git", "show", f"origin/main:{SOURCES}"], cwd=ROOT, capture_output=True, text=True)
        if main.returncode:
            raise SkipTest("main has no packs yet, or this checkout has no origin/main")
        now = json.loads((ROOT / SOURCES).read_text(encoding="utf-8"))["packs"]
        self.assertEqual(_breaks(json.loads(main.stdout)["packs"], now), [])

    def test_every_pinned_file_carries_a_licence_the_packs_ship(self):
        """packs/build.mjs refuses any other, and the packs' workflow on main stops there."""
        sources = json.loads((ROOT / SOURCES).read_text(encoding="utf-8"))
        files = [(pack_id, f) for pack_id, pack in sources["packs"].items() for f in pack["files"]]
        self.assertTrue(files)
        other = [
            f"{pack_id}/{f['name']}: {f['licence']}" for pack_id, f in files if f["licence"] not in sources["licences"]
        ]
        self.assertEqual(other, [])

    def test_a_changed_file_without_a_new_version_and_a_version_gone_down_are_caught(self):
        pack = {"version": 2, "files": [{"name": "egg.glb", "sha256": "a" * 64}]}
        changed = {"version": 2, "files": [{"name": "egg.glb", "sha256": "b" * 64}]}
        self.assertEqual(_breaks({"creatures": pack}, {"creatures": {**changed, "version": 3}}), [])
        self.assertEqual(_breaks({"creatures": pack}, {"creatures": pack, "surfaces": pack}), [])
        self.assertEqual(len(_breaks({"creatures": pack}, {"creatures": changed})), 1)
        self.assertEqual(len(_breaks({"creatures": pack}, {"creatures": {**pack, "version": 1}})), 1)
