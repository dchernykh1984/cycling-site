"""A page's script that asks the site for something must think of no answer at all: a press that fails for want of a
connection and says nothing looks like a press not felt, or like one done (audit, 2026-12-24).

What is said and where is for each page's own browser test. This one only sees to it that a script with a request has
a handler of its failure, or stands here with why it needs none.
"""

import re
from pathlib import Path

ROOT = Path(__file__).parents[1]

SILENT = {
    "registrations/_person_script.html": "suggests cities and teams under a field that takes any",
    "tracking/tracking-help.js": "asks again by itself in a while",
    "tracking/tracking-map.js": "asks again by itself in a while; what is drawn stays, its age beside it",
}


def test_every_request_of_a_script_has_a_handler_of_its_failure():
    scripts = [path for kind in ("templates/**/*.html", "static/**/*.js") for path in ROOT.glob(f"*/{kind}")]
    asking = {path: path.read_text(encoding="utf-8") for path in scripts if "vendor" not in path.parts}
    asking = {path: text for path, text in asking.items() if re.search(r"\bfetch\(|XMLHttpRequest", text)}
    assert len(asking) > len(SILENT), "the scripts have moved: nothing was looked at"
    unhandled = {"/".join(path.parts[-2:]) for path, text in asking.items() if "catch" not in text}
    assert unhandled == set(SILENT)
