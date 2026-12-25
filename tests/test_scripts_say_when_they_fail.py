"""A page's script that asks the site for something must think of no answer at all: a press that fails for want of a
connection and says nothing looks like a press not felt, or like one done (audit, 2026-12-24).

What is said and where is for each page's own browser test. This one only sees to it that every request of a script has
a handler of its failure at the end of its own chain, or stands here with who has it, or why nobody does.
"""

import re
from pathlib import Path

ROOT = Path(__file__).parents[1]

#: By the script and the address its request goes to.
NOT_ITS_OWN = {
    # handled by whoever asked
    "accounts/profile.html: url + section.dataset.section": "the chain it is returned into",
    "gallery/event-picker.js: url": "awaited in a try",
    "js/site.js: API_BASE + path": "awaited in a try",
    "training/training.js: url": "each of its callers ends in failed()",
    # by nobody
    "calendar_app/_save_filter.html: url": "its button goes on offering to save, or the next change saves it",
    "calendar_app/_upload_on_pick.html: cfg.url + hidden.value": "an upload nobody saves is swept away by the site",
    "js/cycling_site.js: document.body.dataset.themeUrl": "the page wears the look picked, the next one the kept",
    "registrations/_person_script.html: `${url}?q=${encodeURIComponent(q)}`": "suggests under a field that takes any",
    "tracking/gates-editor.js: data.api": "the list after a gate is saved: there once the page is opened again",
    "tracking/tracking-help.js: banner.dataset.api": "asks again by itself in a while",
    "tracking/tracking-map.js: data.gates": "the riders are shown without them",
    "tracking/tracking-map.js: data.positions": "asks again by itself; what is drawn stays, its age beside it",
    "tracking/tracking-map.js: data.tracks + registration": "the rider's mark stays, and opens it at another tap",
}


def _code(script: str) -> str:
    """The script without its comments and with its strings empty: the brackets in them are no brackets."""
    words = r"""//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*\""""
    return re.sub(words, lambda found: " " if found[0][0] == "/" else "''", script, flags=re.S)


def _parts(code: str, opens: int) -> tuple[list[str], int]:
    """What stands between the bracket at ``opens`` and its pair, by its commas, and where the pair closes."""
    depth, parts = 0, [""]
    for at in range(opens, len(code)):
        depth += (code[at] in "([{") - (code[at] in ")]}")
        if not depth:
            return [part.strip() for part in parts], at + 1
        if code[at] == "," and depth == 1:
            parts.append("")
        elif at > opens:
            parts[-1] += code[at]
    raise AssertionError("a bracket is never closed")


def _requests(code: str) -> dict[str, bool]:
    """Each ``fetch`` by the address it asks, and whether its chain has a handler of its failure: a ``catch``, or a
    second function in a ``then``."""
    found: dict[str, bool] = {}
    for request in re.finditer(r"\bfetch(?=\()", code):
        (address, *_), end = _parts(code, request.end())
        handled = False
        while step := re.compile(r"\s*\.\s*(\w+)\s*(?=\()").match(code, end):
            given, end = _parts(code, step.end())
            handled = handled or step[1] == "catch" or (step[1] == "then" and len(given) > 1)
        found[address] = handled and found.get(address, True)
    return found


def test_every_request_of_a_script_has_a_handler_of_its_failure():
    scripts = [path for kind in ("templates/**/*.html", "static/**/*.js") for path in ROOT.glob(f"*/{kind}")]
    code = {
        "/".join(path.parts[-2:]): _code(path.read_text(encoding="utf-8"))
        for path in scripts
        if "vendor" not in path.parts
    }
    asked = {f"{name}: {address}": ok for name, text in code.items() for address, ok in _requests(text).items()}
    assert len(asked) > len(NOT_ITS_OWN), "the scripts have moved: nothing was looked at"
    assert {request for request, handled in asked.items() if not handled} == set(NOT_ITS_OWN)
    # the older way of asking tells its failure by an event: "loadend" comes whatever the end
    older = {name for name, text in code.items() if "new XMLHttpRequest" in text}
    assert older == {"calendar_app/_upload_on_pick.html"}


def test_a_request_without_its_handler_is_found():
    asked = _requests(
        _code("""
        fetch(a, { body: "(" }).then(show, function () { say('no, (really)'); });  // the failure's: said
        fetch(b).then(function (r) { return r.json().catch(function () { return null; }); }).then(show);
        fetch(`${c}?q=${encodeURIComponent(q)}`)
          .then(show)
          .catch(say);
        """)
    )
    assert asked == {"a": True, "b": False, "`${c}?q=${encodeURIComponent(q)}`": True}
