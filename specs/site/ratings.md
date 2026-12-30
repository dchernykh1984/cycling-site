# Site Specification: Ratings

**Status**: Baseline -- describes the site as it works today
**Verified against**: branch `436-organizer-ratings` on 2026-11-06; the participants' rating against branch
`436-participant-ratings` on 2026-12-12
**Code**: `ratings/` (models, form, rules, scores, digest, views, templates, template tags; the participants' rating:
`strength.py`, `results.py`, `participants.py`, `config.py`, `wagtail_hooks.py`),
`api/endpoints/ratings.py`, `accounts/service_accounts.py`, `api/endpoints/service_accounts.py`,
`cycling_site/context_processors.py` (`review_requests`, `service_account_missing`),
`cycling_site/templates/_moderation_banner.html`
**Tests**: `tests/test_ratings_reviews.py`, `tests/test_ratings_organizers.py`, `tests/test_ratings_digest.py`,
`tests/test_service_accounts.py`, `tests/test_role_matrix.py` (`SERVICE_ACCOUNTS`), `tests/e2e/test_ratings.py`,
`tests/test_organizer_filter.py` (an organizer's name opens their events); the participants' rating:
`tests/test_ratings_strength.py`, `tests/test_ratings_participants.py`, `tests/test_ratings_participant_pages.py`,
`tests/test_ratings_participants_api.py`, `tests/test_role_matrix.py` (`PARTICIPANTS_RATING`),
`tests/test_profile_sections.py` ("My ratings"), `tests/e2e/test_ratings_participants.py`
**Related**: [events](events.md), [accounts](accounts.md), [protocols](protocols.md),
[event photos](event-photos.md) (the bibs a start list gives); `specs/436-ratings/spec.md` (the decisions)

## Overview

The members who took part in an event rate it, anonymously, from the day after it; the organizer --
the member who posted it -- gets a public rating from their participants' scores, and the people who
edit an event read what its participants think: the figures and a digest the language model writes.
Nothing keeps who wrote a review.

The participants' rating says who is stronger -- who is the likelier to finish ahead of whom in a race of both
-- from the results the site draws itself and ties to its own entries by their bibs. Each race scores every
finisher against its field; a person's rating is the average of all their race scores, the recent weighing
more. It is kept for each rating group of disciplines, and listed by sex, age group and place.

## User Scenarios

### Story 1 -- Rate an event one took part in (P1)

1. **Given** a member whose own entry -- or the entry of a person without an account they added --
   has an active bib from the start list, and that bib in the event's protocol data with a result or
   any mark but `dns`, **When** the event's last day is over
   where it took place, **Then** every page shows "Rate the events you took part in" with the event,
   "Rate" and "Do not rate", until they answer; either answer brings them back to the page they were
   on. The banner holds two events at a time, the latest first; the rest come up as these are answered. On a phone each button takes a tap across 44 px, and in every skin reads 4.5:1 on the banner.
2. **Given** "Rate", **Then** a page asks an overall score from 1 to 5 (required) and a comment
   (optional), says the review is anonymous and so cannot be changed or deleted, and sends it or
   refuses; refusing is as final as a review and leaves the same mark, and the page opened again after either
   answer sends its member to the event's page, which says that they have answered. The chosen score shows as a
   pressed button, 3:1 apart from the others in every skin.
3. **Given** an event the site's agents posted, an event with HTML protocols only, a `dns`, a
   rejected entry or a bib in conflict, **Then** nobody is asked; for people without an account, the
   member who added them is asked once for the event, however many of them started. The event's
   author who entered it and started is asked as anyone else.
4. **Given** the API, **Then** `GET /ratings/pending` lists the events the caller may rate,
   `POST /ratings/events/{id}/review` takes `{"answers": {"overall": 1-5, "comment": ""}}` (422 for
   a wrong score, 409 when not allowed or answered) and `POST .../decline` refuses.

### Story 2 -- An organizer's rating (P1)

1. **Given** an organizer whose events' reviews hold three scores or more, **Then** the Ratings tab
   -- in the menu right after Calendar, in every skin -- lists them, the best average first, with the
   number of scores and of events, and each of their events' pages shows "Organizer's rating" with
   the average and the number of scores; with fewer, nothing shows. The average is of all their
   scores, each weighing the same whatever the size of its event. An organizer's name opens the
   calendar's list of all their events, past and to come (the Organizer filter, [calendar](calendar.md)).
2. **Given** a hidden, deleted or unapproved event, or one the site's agents posted, **Then** its
   reviews do not count. An event by invitation (issue #313) asks its participants and counts as any
   other.
3. **Given** the API, **Then** `GET /ratings/organizers` (no token) gives the same list.

### Story 3 -- What the participants think (P2)

1. **Given** someone who edits the event (its author, an admin, an owner), **Then** "What the
   participants think" by its edit buttons opens a page with the number of reviews and, from two
   reviews, the average, the spread of scores and a digest; anybody else finds no page.
2. **Given** "Write the digest", **Then** the language model the assistant uses gets the scores and
   comments shuffled, with nothing of their authors, and writes the points participants liked and
   would improve in the page's language; the digest is kept and written again only once more reviews
   came -- until then a request to write it gives the kept one, and the model is not asked. A model
   that does not answer leaves a message and nothing kept.
3. **Given** the API, **Then** `GET` and `POST /ratings/events/{id}/summary?language=` give and write
   it (403 for anyone else, 409 below two reviews, 503 when the model does not answer).
4. **Given** a member who posted events with two reviews or more, **Then** under the organizers'
   ratings the Ratings tab lists those events, the latest first, each with its number of reviews, a
   note when it has no digest yet or reviews came since, and a link to what its participants think;
   only one's own events, whatever the role. `GET /ratings/mine?language=` gives the same list.

### Story 4 -- The agents' account (P2)

1. **Given** an owner, **Then** the profile's "Service accounts" card offers the accounts with an
   API token, and those marked, and marks exactly the ticked ones; until one is marked, every page
   asks the owners to. The API has `GET /service-accounts/` and `PUT`/`DELETE /service-accounts/{id}`.

### Story 5 -- The participants' rating (P1)

1. **Given** the Ratings tab, **Then** it opens on the organizers' part, and a switch over both parts --
   "Organizers", "Participants", the part on screen marked (`aria-current`) and filled -- opens the other
   (`/ratings/participants/`).
2. **Given** an event's protocols, **Then** the rating reads a section's absolute protocol (else each table of
   its group protocol) when it is a structured document -- never an HTML file --, final (not live), not a
   cup's standings (`generator.name` CupProtocolGenerator), of an approved event neither deleted nor hidden; an
   invite-only event counts. A row is a person's only through its bib: the `IssuedBib` the event's start list
   gave an entry, not rejected, not a relay team's -- the entry's account, or its person without an account. An
   account often has no name, half of one, its fields swapped or another script: an entry is its holder's unless
   its first name, in one Latin spelling, shares no beginning of three letters with either of the account's names
   (or the account has no name and its entries name two people), or its sex, or its year of birth more than a year
   apart, is not the account's -- a child entered under a parent's account; such an entry is a person of its own
   (`u<id>-<digest>`): its address carries the number of the account that entered it, which the card and the API
   name to the admins alone (the maintainer, 2026-12-24). A row nobody can be named by -- no such bib, the account or the person deleted -- holds its place in the
   field and gets no rating; a DNF, a DNS or a DSQ counts for nothing, and so does a virtual race's row whose
   rider saved their ride of it in demo mode, its power set by hand -- the others move up, their places too, as if
   it never raced; the race's membership keeps the mark, so a deleted ride changes nothing (the maintainer,
   2026-12-18; `ratings/results.py`), and the entry takes it on when the rider's account, or the race for good, is
   deleted (2026-12-30; `trainer/pairs.py`), asked while it is in no other race of that event: one held again counts as
   it was ridden anew. Categories of the entries riding different
   numbers of laps (`RegistrationCategory.laps`) are different races; the entries of a category that tells none
   are then one more race together, and a row without an entry holds a place in none of them.
3. **Given** a race, **Then** it rates in the group of its kind of event when one rates on its own (a virtual
   race), else in the group of the discipline its section was given ([protocols](protocols.md), story 4.5) -- in
   none when that discipline rates nowhere; one the event has dropped since decides nothing -- else in the group of
   its event's disciplines when those that rate are all in one; else it is not rated.
   Whoever may edit the event reads under its timing token what the race has and lacks for it, each with its mark
   in words -- its riders' bibs from a start list, a final protocol with a table of places the site draws, and, where
   its disciplines rate apart, a discipline for each section, those there are before any protocol -- or one line that
   it has them all; nothing on an event that no rating takes, or a hidden or unapproved one (the maintainer,
   2026-12-26; `ratings.results.needs`, `ratings/_needs.html`; `rating_needs` of `GET /api/v1/competitions/{id}`).
4. **Given** the races of a group, **Then** each scores every finisher against its field: the level and spread of
   the ratings of the finishers who raced elsewhere too (three at least; else of the whole field), and the
   place's normal score read against where those finishers stood (the IOF's MP + SP * (MT - RT) / ST, the place
   for the time; tied places share their score). A person's rating is the weighted average of ALL their race
   scores: a result weighs half as much after the half-life of the person's age group (children's sooner), a
   score further than 400 from the person's level weighs proportionally less, and a prior worth a quarter of a
   race holds the average. People linked by races ridden together, directly or through others, are a pool, each
   on a scale of its own: 1000 its average, 200 its spread. A rating from fewer than two races is provisional
   ("?"). Everything is worked out again from the protocols whenever they, the start lists, the events, the
   sections or the rating's data change, or an hour passes.
5. **Given** the participants' part, **Then** it says what the rating is and where to tell the owners of a
   mistake, and lists one group for one sex -- the strongest first, each row with the person's races and the
   last one's day --, every age ("Overall") or one age group, anywhere or where the person raced, and one pool:
   the biggest the filter reaches, the others linked apart. The places are the calendar's own filter -- country,
   region, city, location, several ticked at each, the deepest ticked counting (`?location=`). A choice shows its
   list at once, with no button: a sport or an age group as it is picked, a place as it is ticked, the other sex
   by its link (the sex on screen filled, in every skin). On a phone the places fold behind the calendar's own
   Filters button, with its count and its chips of what is in force. A rating is said in points ("1508 points"),
   with no mark after it; a card and the cabinet say a provisional one in a word. A bare visit opens the group of a discipline or a
   direction the reader keeps in their calendar's preferences and their own sex, and is sent on to the reader's
   places as the calendar's is: a member's saved ones, a guest's region once a visit (never a crawler's, kept by
   no shared cache); a link opens what it names. A member's own row is marked "You", with a link to it above the
   list. People whose last race is more than two years old leave the lists and keep their card.
6. **Given** a person's card (`/ratings/participants/<key>/`), **Then** it shows each group they rate in: the
   rating, their place in their sex's list overall and in their age group, and every race with its place of the
   field and the race score it gave, the latest first; an unknown person is a 404. A race's event is named and
   linked only to a reader who may see it in a listing: an invite-only event's race reads "A closed event" to anyone
   else, its day, place and score kept (specs/716-invite-only-virtual-rides).
7. **Given** a member with places in the rating, theirs or those of the people they answer for -- the people
   without an account they added and the entries they made in another name --, **Then** the cabinet's "My
   ratings", after "My registrations", lists each with their groups, ratings in points ("1222 points", a
   provisional one said in a word) and places overall.
8. **Given** the API, **Then** `GET /ratings/participants?group=&sex=&age=&location=&pool=` gives a list (the
   places as the page's filter sends them, ids of any level joined by commas, the deepest counting; `place=` still
   takes one of the places the answer offers; without
   a group, or with one nobody is in, the group with the most people, as the page opens; without a sex, the
   caller's, else the one with more people) and what
   it may be asked by, as the page's filters offer it -- the groups somebody is in, the age groups and the places
   the group's races were run in, with their names (`groups`, `age_groups`, `places`), `GET
   /ratings/participants/{key}` a card (to the admins, with `entered_by_user_id` for an entry made in another name
   under an account; a race's `competition_id` null to a reader its event is not open to, as a list row's
   `last_competition_id`), `GET /ratings/participants/mine` a member's own; the admins read and
   replace the groups and the age groups with `GET`/`PUT /ratings/config`: a group or an age group sent with its
   id keeps it, one left out is deleted, every discipline and kind of event rates in one group at most and the age
   groups cover every age once, the youngest first (422 otherwise). The admin's snippets "Rating groups" and
   "Rating age groups" edit them one by one; the defaults are `specs/436-ratings/rating-defaults.json`.

## Functional Requirements

- **FR-RAT-001**: A review (`Review`) keeps a random UUID, its event, the form version and the answers;
  an account keeps one `ReviewMark` per event answered, with no time; neither is in the audit log, and
  no page or admin screen shows a review as written.
- **FR-RAT-002**: The questions are `ratings.form.QUESTIONS`, versioned by `form.VERSION`; the score
  of the question that `counts` makes the organizer's rating.
- **FR-RAT-003**: Thresholds: an organizer's rating from `scores.PUBLIC_FROM` (3) scores; an event's
  figures and digest from `digest.DIGEST_FROM` (2) reviews.
- **FR-RAT-004**: The participants' rating's constants are in `ratings.strength` (`AVERAGE` 1000, `SPREAD` 200,
  `PRIOR_WEIGHT` 0.25, `OUTLIER` 400, `KNOWN_FROM` 3, `CONFIRMED_FROM` 2, `ROUNDS` 10) and `ratings.participants`
  (`SHOWN_FOR_DAYS` 730, `KEPT_SECONDS` 3600); the groups and the age groups -- their half-lives too -- are data.
- **FR-RAT-005**: The rating reads nothing but protocol documents and the start lists' bibs: no HTML, no names, no
  Strava links (the maintainer, 2026-12-12).

## Key Entities

- **ReviewMark**: account, event (unique together).
- **Review**: UUID, event, form version, answers (JSON by question key).
- **ReviewSummary**: event, language, the number of reviews it was written from, text, when written.
- **User.is_service_account**: the account the site's agents post through.
- **RatingGroup**: name in every language, order, disciplines, kinds of event; when it changed.
- **AgeGroup**: name in every language, age from and to (either open), the half-life of its results in months,
  order; when it changed.

## Local assumptions

- The cup standings are told by the program that wrote them: `CupProtocolGenerator`, the timing tools' own.

## API gaps

- None: rating, refusing, the organizers' list, the digest, the service accounts and the participants' rating
  all have their operations.

## Open Questions

- A member who manages other members' accounts (issue #315) is not asked for them, as they have
  accounts to answer with; only people without an account are answered for.
