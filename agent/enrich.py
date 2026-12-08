"""Pure helpers for the second, enrichment pass (no I/O, unit-tested).

After the first pass extracts an event and the organizer's own event-page URL, a second pass may
fetch that page and re-read it to improve the event. This module decides whether a page is worth
fetching and merges the refined event onto the original, keeping the original wherever the refined
version is empty -- so a failed or partial enrichment never loses what we already had.
"""

from __future__ import annotations

from dataclasses import fields, replace
from urllib.parse import quote, urlsplit

from agent.models import Candidate
from agent.pipeline import event_days

_EMPTY: tuple[object, ...] = (None, "", [])


def details_address(page_url: str, sources: list) -> str:
    """Where to read an event's details, its own page drawn in the browser and empty without it (pure).

    A source on the page's own site that names its events' ``details`` -- such as an API answering
    for one event -- gives that address, ``{page}`` standing for the last part of the page's
    address: orient-almaty.kz's /event/new-year-2026 is read from its API's event_details for
    new-year-2026. Any other page is read as it is: "" here.
    """
    parts = urlsplit((page_url or "").strip())
    page = parts.path.rstrip("/").rsplit("/", 1)[-1]
    host = parts.netloc.lower().removeprefix("www.")
    if not page or not host:
        return ""
    for source in sources:
        template = getattr(source, "details", "")
        if template and urlsplit(template).netloc.lower().removeprefix("www.") == host:
            return template.replace("{page}", quote(page, safe=""))
    return ""


def should_enrich(candidate: Candidate) -> bool:
    """Whether the candidate points at a real, specific web page worth fetching for more detail."""
    url = (candidate.source_url or "").strip()
    if not url:
        return False
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return False
    return bool(parts.path.strip("/"))  # a specific page, not a bare homepage / channel root


def merge_candidate(base: Candidate, refined: Candidate) -> Candidate:
    """Overlay the refined event's non-empty fields onto ``base`` (``base`` wins where empty)."""
    updates = {f.name: getattr(refined, f.name) for f in fields(base) if getattr(refined, f.name) not in _EMPTY}
    # Keep the announcement page we enriched from rather than whatever the refine step echoed back.
    updates["source_url"] = base.source_url or refined.source_url
    merged = replace(base, **updates)
    # A schedule's rows within the merged event's days (issue #614): the refined dates may be fewer than the rows the
    # first reading kept for its own, and the site refuses an event with a row on a day it does not have.
    days = event_days(merged.date_start, merged.date_end)
    return replace(merged, schedule=[row for row in merged.schedule if row.get("day", 1) <= days])
