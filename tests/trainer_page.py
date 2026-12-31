"""The virtual ride's trainer page as the tests read it: the page and, in its order, the files it loads."""

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings

PAGE = Path(settings.BASE_DIR) / "trainer" / "static" / "trainer" / "virtual-ride.html"
MAPS = PAGE.parent / "virtual-ride" / "maps"
# The words of the world that stand as they are in every language: logos
LOGOS = {"FLOW PARK", "DOMILLION", "HISAN", "Royal Tulip", "compass"}
# The page's folder under an address of its own, for a test that loads some of its files on a blank page
ADDRESS = "https://trainer.test"


def _attribute(attributes: str, name: str) -> str | None:
    found = re.search(rf'(?<![\w-]){name}="([^"]*)"', attributes)
    return found.group(1) if found else None


def _own(ref: str) -> bool:
    """A file of the page's own, not a CDN's: no scheme, not //."""
    return not re.match(r"[a-z]+:|//", ref)


def local_files() -> list[Path]:
    """The page's own stylesheets and scripts, in the order the page loads them."""
    refs = []
    for tag, attributes in re.findall(r"<(script|link)\b([^>]*)>", PAGE.read_text(encoding="utf-8")):
        if tag == "link" and _attribute(attributes, "rel") != "stylesheet":
            continue
        ref = _attribute(attributes, "src" if tag == "script" else "href")
        if ref and _own(ref):
            refs.append(ref)
    return [PAGE.parent / ref for ref in refs]


def maps() -> dict[str, dict]:
    """The maps the page loads, by folder, in its order: the data each map's file hands to ``addMap(...)``, a route's
    surroundings kept apart from it (``"apart": true``) put back onto the route."""
    found = {}
    for path in local_files():
        if path.parent.parent == MAPS:
            call = re.fullmatch(
                r"'use strict';\n(?:/\*.*?\*/\n)?addMap\((\{.*\})\);\n", path.read_text(encoding="utf-8"), re.DOTALL
            )
            if call is None:
                raise ValueError(f"{path} is not one addMap() of the map's data")
            found[path.parent.name] = json.loads(call.group(1))
            for route in found[path.parent.name]["routes"]:
                if route.get("apart"):
                    route.update(surroundings(path.parent / f"{route['id']}.js"))
    return found


def surroundings(path: Path) -> dict:
    """What a route's file beside its map's hands to ``addSurroundings(...)``, the route it names being the file's."""
    call = re.fullmatch(
        r"'use strict';\n(?:/\*.*?\*/\n)?addSurroundings\(\"([a-z0-9-]+)\", (\{.*\})\);\n",
        path.read_text(encoding="utf-8"),
        re.DOTALL,
    )
    if call is None or call.group(1) != path.stem:
        raise ValueError(f"{path} is not one addSurroundings() of the route it is named after")
    return json.loads(call.group(2))


def scripts() -> list[str]:
    """The code the page runs, in its order: its own files and any script written into the page."""
    code = []
    for attributes, written in re.findall(
        r"<script\b([^>]*)>(.*?)</script>", PAGE.read_text(encoding="utf-8"), re.DOTALL
    ):
        src = _attribute(attributes, "src")
        if src is None:
            code.append(written)
        elif _own(src):
            code.append((PAGE.parent / src).read_text(encoding="utf-8"))
    return code


def source() -> str:
    """The page, then the code it runs, in the order it runs it."""
    return "\n".join([PAGE.read_text(encoding="utf-8"), *scripts()])


def texts() -> dict:
    """The page's words, a ``const TEXT_RU = {...};`` per language, as Python: ``{"ru": {...}, ...}``."""
    found = re.findall(r"^const TEXT_(RU|KK|EN) = (\{.*?^\});$", source(), re.DOTALL | re.MULTILINE)
    return {lang.lower(): json.loads(block) for lang, block in found}


def blank_page_with_three(page) -> None:
    """A blank page with three.js as the trainer page has it (js/boot.js: the global THREE), for a test that loads
    some of the page's files by themselves. three.js is a module, loaded by its address: the page's folder is
    served under ``ADDRESS``, as a page written in place (``page.set_content``) has none."""

    def serve(route) -> None:
        path = urlsplit(route.request.url).path
        if path == "/":
            route.fulfill(body="<!doctype html><title>trainer</title>", content_type="text/html")
        else:
            route.fulfill(path=PAGE.parent / path.lstrip("/"))

    page.route(f"{ADDRESS}/**", serve)
    page.goto(f"{ADDRESS}/")
    page.add_script_tag(url=f"{ADDRESS}/virtual-ride/js/boot.js", type="module")
    page.wait_for_function("window.THREE")
