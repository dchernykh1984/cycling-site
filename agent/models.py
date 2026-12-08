"""Plain data structures shared across the agent (no I/O, so they are easy to unit-test)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class SourceKind(StrEnum):
    """What a source is, which decides how it is read and how the model is told to read it."""

    AGGREGATOR = "aggregator"
    ORGANIZER = "organizer"
    TG_PUBLIC = "tg_public"
    TG_ACCOUNT = "tg_account"
    TG_PRIVATE = "tg_private"
    TELEGRAM = "telegram"


@dataclass
class Source:
    """One place to look for events. ``fetch_url`` is None for sources we cannot read yet."""

    kind: str  # a SourceKind
    ref: str  # the original URL / handle from events_sources.yaml (for logging)
    fetch_url: str | None = None  # normalized URL the fetcher should GET
    hint: str = ""  # optional per-source nudge from the YAML, passed to the model
    # where an event's details come from when its own page is drawn in the browser: {page} stands for the
    # last part of the page's address (events_sources.yaml `details`)
    details: str = ""


@dataclass
class Candidate:
    """An event the LLM proposes from a source's text."""

    title: str
    date_start: str  # ISO YYYY-MM-DD
    date_end: str | None = None
    description: str = ""
    source_url: str = ""  # link to the announcement (-> url_announcement)
    # Which message announced it, for sources that are message streams rather than pages: the
    # Telegram agent turns this into the link to that one post. Empty everywhere else.
    source_message_id: int | None = None
    url_route: str = ""  # link to the route / GPS track, e.g. a Strava segment (-> url_route)
    url_registration: str = ""  # link to the registration / signup page (-> url_registration)
    event_type_id: int | None = None
    discipline_ids: list[int] = field(default_factory=list)
    # Free-text location hints from the LLM, resolved to a site location_id at create time:
    country: str = ""
    region: str = ""
    city: str = ""
    venue: str = ""  # the specific start venue / address, if the announcement gives one
    lat: float | None = None
    lng: float | None = None
    # Kazakh / English translations (the ru value lives in the base field above); the site stores
    # every event and venue name in all three locales.
    title_kk: str = ""
    title_en: str = ""
    description_kk: str = ""
    description_en: str = ""
    venue_kk: str = ""
    venue_en: str = ""
    # A region/city the site does not have yet is created from these, so one spelling per locale
    # keeps the same place from arriving twice when the next source names it in another language.
    region_kk: str = ""
    region_en: str = ""
    city_kk: str = ""
    city_en: str = ""
    # The event's times its source states (issue #614), as the site's API takes them: each row a day (1 for the
    # first), a time of day, its words in three locales and whether it is the start -- one at most.
    schedule: list[dict] = field(default_factory=list)

    @property
    def titles(self) -> list[str]:
        """The title in every locale that has one, as the site's known events list them."""
        return [title for title in (self.title, self.title_kk, self.title_en) if title]


@dataclass
class Taxonomy:
    """The site's event types and disciplines, for the LLM to classify against and for validation."""

    event_types: list[dict] = field(default_factory=list)  # [{"id", "name"}]
    disciplines: list[dict] = field(default_factory=list)  # [{"id", "name", "category"}]

    @property
    def event_type_ids(self) -> set[int]:
        return {item["id"] for item in self.event_types}

    @property
    def discipline_ids(self) -> set[int]:
        return {item["id"] for item in self.disciplines}


@dataclass
class KnownEvents:
    """What the site already knows, used to avoid re-proposing.

    ``existing_keys`` covers approved + the agent's own pending events (for the pipeline's exact
    dedup); ``existing`` is the same events as readable title/date pairs, shown to the LLM so it can
    also skip near-duplicates worded differently. ``rejected`` lists the agent's past rejections
    (with reasons) so the run can both skip them and feed the reasons to the LLM as "do not propose
    things like these".
    """

    existing_keys: set[str] = field(default_factory=set)
    # [{"title","titles","date_start"}] -- "title" is shown to the LLM, "titles" (all locales) feeds
    # the fuzzy cross-language dedup so a ru proposal can match an en event already on the site.
    existing: list[dict] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)  # [{"key","title","titles","date_start","reason"}]
    # How many entries across both lists above came from the site's deleted events. Logged at the
    # start of a run: a deleted event leaves no other trace in the output (it simply never comes
    # back), so this is what shows the blind spot is closed rather than merely quiet.
    deleted_count: int = 0


@dataclass
class RunReport:
    """Summary of one run, for logging and assertions."""

    accepted: list[Candidate] = field(default_factory=list)  # passed all checks (posted or dry-run)
    skipped_candidates: list[tuple[str, str]] = field(default_factory=list)  # (title, reason)
    skipped_sources: list[tuple[str, str]] = field(default_factory=list)  # (ref, reason)
    post_errors: list[tuple[str, str]] = field(default_factory=list)  # (title, error)
    extracted: list[tuple[str, int]] = field(default_factory=list)  # (source ref, raw candidate count)
    proposed_by_source: dict[str, int] = field(default_factory=dict)  # ref -> events it contributed
    source_capped: list[str] = field(default_factory=list)  # refs that reached their own budget
    capped: bool = False
    dry_run: bool = False
