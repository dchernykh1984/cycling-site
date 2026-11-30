"""Parse events_sources.yaml into fetchable Source objects.

The file groups sources by type (``aggregators`` / ``organizers`` / ``telegram_public`` /
``telegram_account`` / ``telegram_private``); each entry is a bare string (URL or @handle) or a
mapping with ``url`` plus optional ``hint`` / ``enabled``. Public Telegram channels are read through
the t.me/s/<channel> web preview (no account). A website drawn in the browser, its page empty
without it, names the address its events come from as ``read`` -- an API's JSON, read as a page
(agent.fetch) -- and where each event's details come from as ``details``. ``telegram_account``
(public groups/chats or a user -- no invite, but an account) and ``telegram_private`` (t.me/+invite,
t.me/c/...) cannot be read without a logged-in account, so they are marked and the run skips and
logs them.
"""

from __future__ import annotations

import re

import yaml

from agent.models import Source, SourceKind

_HANDLE = re.compile(r"@?([A-Za-z0-9_]{3,})")
_TME_PATH = re.compile(r"t\.me/(\S+)", re.IGNORECASE)
_URL = re.compile(r"https?://[^\s()]+", re.IGNORECASE)

# events_sources.yaml section -> Source.kind
# Sources are scanned in this order, and a run stops as soon as it has proposed its quota, so the
# order is a coarse first pass at guidance.md's geography ladder -- it cannot express the ladder on
# its own, because the organizers section holds Kazakh, Kyrgyz *and* Russian sites in one list.
# The public Telegram channels go first: all four are Kazakh, they are small, and they carry the
# local starts nothing else announces. The aggregators go last -- Russian and worldwide calendars
# with dozens of rows each, which would otherwise spend every slot of a run before a single local
# source was read. The account/private Telegram sections are unreadable and merely reported.
_SECTION_KIND = {
    "telegram_public": SourceKind.TG_PUBLIC,
    "organizers": SourceKind.ORGANIZER,
    "aggregators": SourceKind.AGGREGATOR,
    "telegram_account": SourceKind.TG_ACCOUNT,
    "telegram_private": SourceKind.TG_PRIVATE,
}


def _entry_fields(entry: object) -> tuple[str, str, bool, str, str]:
    """(ref, hint, enabled, read, details) from a bare-string or mapping entry; ref is "" for a malformed one."""
    if isinstance(entry, str):
        return entry.strip(), "", True, "", ""
    if isinstance(entry, dict):
        ref = str(entry.get("url") or entry.get("ref") or "").strip()
        read, details = (str(entry.get(key) or "").strip() for key in ("read", "details"))
        return ref, str(entry.get("hint") or "").strip(), bool(entry.get("enabled", True)), read, details
    return "", "", True, "", ""


def _tg_channel(ref: str) -> str | None:
    """The public channel name from a t.me URL / @handle, or None for a private / unparseable ref."""
    ref = ref.strip()
    tme = _TME_PATH.search(ref)
    if tme:
        path = tme.group(1).strip("/")
        path = path.removeprefix("s/")  # a pasted t.me/s/<channel> web-preview URL
        if path.startswith(("+", "c/")):
            return None  # private invite link or internal channel id -- not web-readable
        channel = path.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]  # drop /<post_id>, query, frag
        return channel or None
    match = _HANDLE.fullmatch(ref)
    return match.group(1) if match else None


def _build_source(kind: str, ref: str, hint: str, read: str = "", details: str = "") -> Source | None:
    """Build one Source, or None when the ref carries no fetchable URL / channel; a website's read
    from the address it names as `read` where it has one."""
    if kind == SourceKind.TG_PUBLIC:
        channel = _tg_channel(ref)
        if channel is not None:
            return Source(SourceKind.TG_PUBLIC, ref, f"https://t.me/s/{channel}", hint=hint)
        return Source(SourceKind.TG_PRIVATE, ref, None, hint=hint)  # an invite/internal link mis-filed as public
    if kind in (SourceKind.TG_ACCOUNT, SourceKind.TG_PRIVATE):
        return Source(kind, ref, None, hint=hint)  # public group / private chat: needs a logged-in account
    match = _URL.search(read) or _URL.search(ref)
    details = details if _URL.fullmatch(details) else ""
    return Source(kind, ref, match.group(0).rstrip(".,;"), hint=hint, details=details) if match else None


def parse_sources(text: str) -> list[Source]:
    """Return the de-duplicated sources declared in the events_sources.yaml text."""
    data = yaml.safe_load(text)
    if not isinstance(data, dict):  # empty file or a malformed top level (list/scalar) -> no sources
        return []
    sources: list[Source] = []
    seen: set[str] = set()

    def add(source: Source) -> None:
        key = f"{source.kind}:{source.fetch_url or source.ref.lower()}"
        if key not in seen:
            seen.add(key)
            sources.append(source)

    for section, kind in _SECTION_KIND.items():
        for entry in data.get(section) or []:
            ref, hint, enabled, read, details = _entry_fields(entry)
            if not ref or not enabled:
                continue
            source = _build_source(kind, ref, hint, read, details)
            if source is not None:
                add(source)
    return sources
