# Site Specification: The events import agents

**Status**: Baseline -- describes the system as it works today
**Verified against**: `main` on 2026-10-21
**Code**: `agent/` (shared pipeline), `telegram_agent/`, their guidance files and source lists
(`events_sources.yaml`, `telegram_channels.yaml`), workflows `agent.yml`, `telegram-agent.yml`
**Tests**: `agent/tests/`, `telegram_agent/tests/`,
`tests/test_agent_schedules.py`
**Related**: [API](api.md), [events](events.md), [locations](locations.md); the `events-agents` skill
holds the operating detail

## Overview

Two scheduled jobs read announcements -- web calendars and organizer sites, and Telegram channels
and groups -- ask a language model to extract concrete upcoming events,
and propose them to the site through the API as a service account. Every event they propose waits
for a human to approve it; so do the regions and cities they add, while a new venue under an
approved city follows the API's rule for the account's role (see [API](api.md)).

## User Scenarios

### Story 1 -- New events arrive for review (P1)

1. **Given** a nightly run, **Then** each source is read in order, events with a real date in the
   text are extracted with titles, descriptions and places in every site language -- and with the
   times of day the text states as their schedule (issue #614): each row its day, its words in every
   site language and the start marked as the text calls it, or the one time it states; no time is
   guessed and no row given a place --, placed on the location tree, checked against everything the
   site knows, and proposed as pending.
2. **Given** a date shown only in an image, **Then** the event is left out rather than guessed; links
   are taken only from the page's real links; coordinates come from the text, or from the first point
   of a GPS track the page links to.
3. **Given** the maintainer reads a run, **Then** its summary names every proposed event with link
   and place, every skipped candidate with its reason, and per-source counts.
4. **Given** a Telegram channel the maintainers gave a city, **Then** a post that names no
   place is filed in that city; one that names a region or a country takes the city only where the
   tree has it there, so a club chat reposting another country's calendar does not file it at home.
5. **Given** an announcement that names a region the tree knows and no town in it, **Then** the
   event takes that region's catch-all city, as the event form files it; a named town that comes to
   nothing, a region the tree lacks or one without a catch-all city leaves the event for a reviewer
   to place.

### Story 2 -- Each event links to itself (P2)

1. **Given** an announcement found on a listing, **Then** the event's link opens that event, never
   the listing, the forum index or the channel feed; for Telegram the post's own address is built in
   code (public or private channel, forum topic included).

### Story 3 -- No duplicates (P2)

1. **Given** a candidate matching an existing or soft-deleted event, **Then** it is not proposed
   again. A match is any of: enough shared title words (most of the shorter title and a fair share
   of the longer: a two-word title inside a nine-word one is not enough), a shared rare word, or
   words equal after transliteration (Cyrillic to Latin) and merging -- and always a start within a
   few days and, when both are known, the same city.
2. **Given** a venue already on the tree under another spelling, **Then** it is reused rather than
   added again.

### Edge Cases

- A run stops once it has proposed its quota; sources are read in a fixed order so small local
  sources are not starved by large aggregators.
- Instagram is not read. Its logged-out endpoint closed in September 2026, and Meta's Graph API
  reads only through a business account, so the Instagram agent was removed on 2026-11-20 (#475);
  an event announced only there is added by hand.
- Scheduled runs drift (GitHub cron is best-effort) or are skipped during Actions incidents.

## Functional Requirements

- **FR-AGT-001**: Agents only read and create through the API (events, locations, the catch-all
  venue of a city or of a region); they never update, approve or delete anything.
- **FR-AGT-002**: A run is started by the schedule or on the maintainer's request only; every run
  costs money at the language-model provider.
- **FR-AGT-003**: The model never supplies a URL, a date or a time of its own: links come from the
  page, dates and times from the text, Telegram addresses from code.
- **FR-AGT-004**: Each source may carry a free-text hint for the model; the maintainer's guidance
  files steer what matters and in what order.
- **FR-AGT-005**: The model is named in code (`DEFAULT_LLM_MODEL` in `agent/config.py`, shared by
  the two agents and the event assistant), not in a secret; the pipeline's `llm-model` job asks the provider's list of
  models on main, spending no tokens, and goes red once the name is gone (pull requests get no key).
- **FR-AGT-006**: Every page and track is fetched over http(s) from public addresses only, at most
  20 MB of it: a link on a page may point at a cloud-metadata endpoint or an internal service.
- **FR-AGT-007**: The agents' jobs hold production secrets (the Telegram session among them), so
  they install only what `uv.lock` names for its `agents` group, each file checked by its hash
  (`pip install --require-hashes -r requirements-agents.txt`); CI checks that file against the lock
  and audits its packages, and `tests/test_workflow_installs.py` holds every job with the secrets to it.
- **FR-AGT-008**: A website drawn in the browser, its page empty without it, names in its entry the
  address its events come from (`read`, such as orient-almaty.kz's calendar API; the maintainer,
  2026-11-30). An answer in JSON is read as a page: a block of "key: value" lines for each object,
  and each address in it a link named after the object's title -- its first address by the title
  alone, the others by the title and their key -- so an event's own page is the one its name
  matches. Its values stay text; any other answer is read as the page it is
  (`agent/tests/test_fetch.py`, `agent/tests/test_sources.py`). Such a source also names where each
  event's details are (`details`, `{page}` standing for the last part of the event page's address):
  an event on its site is enriched from there -- the start time and the start point -- rather than
  from its own empty page (`agent/tests/test_enrich.py`).

## Key Entities

- **Source** (web, Telegram): kind, address, optional hint, and for a website drawn in the browser
  the address it is read from.
- **Candidate event**: titles, descriptions and places per language, dates, links, type and
  disciplines chosen from the site's ids -- each offered to the model with its direction, as several
  directions have their "Relay" or "Other" -- coordinates when known, and its schedule's rows: a day,
  a time of day, words per language, the start.

## Local assumptions

- The extraction prompt ranks sports in code: "cycling first, and also running, triathlon,
  cross-country skiing, orienteering (rogaines included), adventure racing and obstacle course
  racing" (`agent/llm.py`), and asks for exactly ru / kk / en with Russian as the
  fallback text; the site's language list and sport list are not read from settings or data.
- The source order is tuned in code for Kazakh sources first (`agent/sources.py`); the geography
  ladder itself lives in the guidance file, which is data.
- The package describes itself as discovering "cycling events" (`agent/__init__.py`).
- Country names are matched through two tables in code (`agent/locations.py`): Russian spellings
  the tree does not carry (`_COUNTRY_ALIASES`) and two-letter codes for the countries the site sees
  today (`_COUNTRY_CODES`).
- A run's "today" is the site's day: the two workflows pass `SITE_TIME_ZONE`, a repository
  variable that falls back to `Asia/Almaty`, the site's own `TIME_ZONE`; unset outside the
  workflows, it is UTC (`agent/config.py`).

## Open Questions

- None known.
