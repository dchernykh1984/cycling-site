# Site Specification: Geography (locations and the map)

**Status**: Baseline -- describes the site as it works today
**Verified against**: `main` on 2026-10-21
**Code**: `locations/` (models, views, `maps.py`), the location cascade in
`calendar_app/templates/calendar_app/_location_cascade.html` and `_location_filter.html`
**Tests**: `locations/tests.py`, `locations/test_maps.py`, `calendar_app/tests.py` (location proposals
in the event form, map resolution), `tests/e2e/test_location_cascade.py`, `test_locations_map.py`,
`test_location_proposal.py`, `test_location_filter.py`, `tests/test_event_schedule.py` (the map's point);
`search/tests.py` (places in the site
search)
**Related**: [events](events.md), [calendar](calendar.md); the `locations` skill holds the rules for
keeping the tree clean by hand

## Overview

Every event sits on a four-level tree: country, region, city (any settlement), venue -- the actual
start point. Members propose new places; admins approve geography. A public map page shows the
places, and lets managers maintain the tree.

## User Scenarios

### Story 1 -- Place an event (P1)

1. **Given** the event form, **Then** country, region, city and venue are four menus with a search
   box, one place in each, and a mini-map of existing venues; picking a marker selects that venue.
   - Any level can be searched before the ones above it, in any of its names and either script, as
     the calendar's place filter searches; picking a place fills in every level above it (a city
     found first gives its region and country) and keeps a place below only if it lies under it.
   - A level lists only what lies under the nearest level picked above it, or its whole depth when
     none is: a menu draws its first 200 places and counts the rest, which its search reaches.
   - "--" unpicks a level and those below; Enter in a search box picks the first place found.
   - A city with no venue picked stands for its catch-all, which the venue menu shows as picked; a
     region or a country alone gives the catch-all of its "other" city.
2. **Given** a city without the right venue, **Then** the member may propose a new one with a point
   on the mini-map and its name in each language -- Russian required, a language left empty stays
   empty and reads as the Russian one; a participant's proposal waits for approval, an organizer's
   is approved -- unless the city above it is itself still pending.
3. **Given** the start point is unknown, **Then** the event is attached to the city's hidden
   catch-all venue ("Other location", named in every language). The map pins it at its city and it
   offers no map links, even if a point was given to it; keeping it without one is a rule of
   curation (the `locations` skill), not something the code enforces.

### Story 2 -- Approve geography (P1)

1. **Given** an admin, **Then** pending locations are listed for moderation and may be approved or
   rejected; approving also approves pending ancestors; approving a city approves its catch-all.
2. **Given** an organizer approves an event on a pending branch, **Then** the geography stays
   pending and the approval is refused until an admin approves the branch.
3. **Given** a proposed city is rejected, **Then** its branch is dropped and its events are moved to
   the "other location" -- refused when a published event or registrations or an approved location
   still depend on it.

### Story 3 -- Maintain the tree (P2)

1. **Given** a participant, **Then** they may propose a venue only, which waits for approval; an
   organizer's venue is approved at once (unless its city is pending), while a region or city they
   create is a proposal; an admin creates any node, approved directly, and only admins create
   countries.
2. **Given** an admin, **Then** they may edit names (per language), move a node (a level change only
   when it has no children and no events; never under its own descendant), hide it (twice restores),
   and soft-delete it -- refused while active descendants or events depend on it, an event's schedule row
   naming it among them (issue #614); the catch-all can be
   neither moved, unhidden nor deleted.
3. **Given** the page of places, "Places" in the menu -- the calendar's own "Map" is of events (the
   maintainer, 2026-12-24) --, **Then** a visitor sees markers for places with points -- gathered into
   numbered clusters where they crowd, as on the calendar's map ([calendar](calendar.md)); a participant
   and up also gets an "add a location" button; an admin also sees a paginated, filterable hierarchy
   table with edit/hide/delete actions that keep the filter -- on a phone its names break and its
   buttons wrap rather than pushing the page sideways -- and an edit link in marker popups. The
   filter is the calendar's place filter: a venue is typed into its own field straight away, without
   its country, region and city picked first ([calendar](calendar.md), Story 2), and a tick past its
   limit of 100 places is taken back (Story 6 there): the form sends a parameter a place.
   An event's schedule links a row's place here: a venue by the filter's `location`, a point by
   `?point=<lat>,<lng>` -- the map opens there, close in, with a pin of its own named "a point on the
   map"; a `point` that is not two numbers on the earth is ignored (issue #614, `locations.models.asked_point`).
4. **Given** a place drawn at an ancestor's marker -- a city's catch-all, a venue or a city without a
   point of its own -- **Then** the marker's popup lists it under its own name, with the places
   between the two when it lies deeper ("Other location (Town)"): the catch-all first, then the
   rest by id, five shown and a button saying how many more. An admin gets an edit link for each,
   which opens that place, never the marker's; a hidden place is listed only for an admin, marked
   hidden -- the catch-all excepted, listed for everybody. A link to such a place (`?location=<id>`)
   opens on its marker with the popup open, listing only that place.

### Edge Cases

- A hidden node is never a marker; a hidden venue resolves to its city's point, or the region's,
  and is listed in that marker's popup as Story 3 says.
- New nodes sort after the real ones and before the catch-all; ties fall back to creation order.
- Concurrent tree mutations are serialised so a node is never orphaned or nested too deep.
- Map links (the services the deployment offers, with local brand names) appear only for a venue
  with its own point -- never for a city, region, country, catch-all or hidden venue.

## Functional Requirements

- **FR-LOC-001**: Exactly four levels; an event attaches at a venue (depth 4); nothing nests under a
  venue.
- **FR-LOC-002**: Approving or rejecting geography is admin and up only; event moderation (organizer
  and up) never approves geography on its own.
- **FR-LOC-003**: Pending locations are visible only to their proposer and to admins.
- **FR-LOC-004**: Deletion is soft; redirects after an action follow only a same-origin `next`.
- **FR-LOC-005**: All embedded maps use the shared `_map_layers.html` component, which disables
  Leaflet's flag-bearing attribution prefix. Map and satellite layers keep their provider credits
  visible, including when the reader switches layers.
- **FR-LOC-006**: A point is on the globe -- latitude from -90 to 90, longitude from -180 to 180 --
  and has both numbers or neither, in the location form, a venue proposed with an event and the
  API (422).
- **FR-LOC-007**: A form that chooses a place does not carry the tree in its page. It loads the public
  tree as a script (`calendar/places.js`) whose address names the tree's version, so the browser keeps
  it for a year and fetches it anew once any place changes; an address naming another version is
  answered but not kept. The page itself carries only what the script may not hold: the member's own
  places still under review and the place already chosen. When the script does not load, the form says
  so instead of showing empty menus.

## Key Entities

- **Location**: tree node with names per language, coordinates (optional), hidden / deleted flags,
  sort order; the catch-all mapping (**LocationFallback**) per city.
- **LocationProposal**: a pending node, its proposer and status.

## Configuration

- `MAP_SERVICES`: the catalogue of map services an event's start point can be opened in -- for each,
  its label (translated where it is shown), its URL with `{lat}`, `{lng}` and `{zoom}` filled in, and
  for a service that captions its pin, the parameter that carries the place's name. Another service
  is another entry; the catalogue knows 2GIS, Yandex, Google, Apple and OpenStreetMap.
- `MAP_LINK_SERVICES` (environment, comma-separated): which of them an event page offers, in this
  order. By default the services that work everywhere -- Google, Apple, OpenStreetMap. The
  deployment currently lists 2GIS and Yandex first, then Google, Apple and OpenStreetMap
  (`cycling_site/settings/prod.py`). A name the catalogue does not describe is skipped and reported
  at startup (`locations.W001`); a catalogue entry that cannot be filled in -- no label, or a URL
  naming anything but `{lat}`, `{lng}` and `{zoom}` -- is an error that stops `migrate`, and with it
  the deploy (`locations.E001`).

## Local assumptions

Where the code still assumes a place, a brand or a sport (constitution, principle VI):

- The location cascade's mini-map, the locations map page and the location form's coordinate
  picker open over Central Asia (`[48.0, 68.0]`, zoom 5) when there is nothing to fit to.
- **Accepted** (maintainer, 2026-10-21: the three languages are deliberate and a fourth is not planned -- it would mean translating every event and article, beside which naming the three in code costs nothing). The catch-all venue is named by looping over a literal `("ru", "kk", "en")`
  (`locations/models.py`), and the location form names each language's field.

## Open Questions

- None known.
