# Site Specification: Registration and the participant list

**Status**: Baseline -- describes the site as it works today
**Verified against**: `main` on 2026-10-21; a member's manager (issue #315) against branch `315-managing-registrations` on 2026-10-28; people without accounts, the folded details and the filters of the page for several, and the entries API (issues #438-#440) against branch `438-virtual-members` on 2026-11-05
**Code**: `registrations/` (models, forms, registering, views), registration settings on `calendar_app.Competition`,
`api/endpoints/registrations.py`
**Tests**: `registrations/tests.py`, `tests/test_profile_registration_actions.py`, `tests/e2e/test_typed_date.py`,
`tests/test_bib_numbers.py`, `tests/test_additional_info_label.py`, `tests/test_additional_info_birth_date.py`,
`tests/test_list_site_registration.py`, `calendar_app/tests.py` (registration open/limits),
`calendar_app/test_timezones.py`,
`tests/e2e/test_participant_list.py`, `test_relay_registration.py`, `test_profile_registrations.py`,
`test_registration_category_filter.py`, `tests/test_managing_registrations.py`,
`tests/test_managing_register_many.py`, `tests/e2e/test_managing.py`, `tests/test_virtual_members.py`,
`tests/test_registrations_api.py`, `tests/e2e/test_virtual_members.py`, `tests/test_refused_entry.py`
**Related**: [events](events.md), [accounts](accounts.md), [API](api.md) (participants for the
timing apps)

## Overview

An organizer can take entries for an event on the site. Riders register themselves or -- in free
mode -- anybody; entries can wait for the organizer's approval and payment; the public participant
list groups riders by category with start numbers; the timing apps fetch the same list.

## User Scenarios

### Story 1 -- Enter a race (P1)

1. **Given** registration is open, **When** a participant opens the form, **Then** team, city and
   birth date come prefilled from their profile. A date of birth is typed as DD.MM.YYYY whatever the language,
   the dots put in as the digits come, with the browser's calendar on a button beside it opening on the date
   typed (`cycling_site/typed_date.py`) -- on the registration page, the organizer's add and edit pages, and the
   additional field that collects it; the categories offered follow the date as it is typed.
2. **Given** self-only mode, **Then** a rider registers only themselves, needs a first and a last name, a gender
   and a birth date in their profile -- what is missing is named above the form, with a link to fill it in, the
   button off till then, and an entry sent without it is refused (a relay asks no names: they are its members') --,
   and their identity fields (names, birth, gender) are locked to the
   profile; **given** free mode, **Then** any person can
   be entered by name and birth year/date, and a rider whose profile lacks a gender or a birth date is asked above
   the form to fill it in, the entry going through without it (the maintainer, 2026-12-24: the next entry is then
   filled in from the profile).
2a. **Given** a person who cannot pick a category where their profile picks it -- an event that takes one's own
    data, not a relay (a relay's category is its team's; an event open to anyone takes the person as the form gives
    them, and says under the menu when no category takes the gender and the birth typed) --, **Then** the page
    says why, never an empty menu alone
   (`registrations/registering.py`, `tests/test_managing_register_many.py::WhyNoCategoryTests`): their profile
   lacks a gender or a date of birth, which an event with categories needs to choose one -- named, with a link
   to fill them in the profile (on the page for several, a list of each person and what they lack, with whom
   to ask); none of the categories takes their gender and year of birth; the ones that do are full, named; or,
   with registration closed for it, every place of the event is taken (how many).
3. **Given** the same rider (self-only: the same account; free: the same name, case-insensitive, and
   birth year) is entered twice, **Then** the second entry is refused, unless the event allows
   several registrations (free mode only).
4. **Given** approval or payment is not required, **Then** a new entry is approved or paid at once;
   otherwise it waits: said before the entry is made, on the event's page under the deadline and on the form over
   its button (the maintainer, 2026-12-24), and to its rider in their own row of the participant list. An entry sent,
   changed or cancelled is said on the page that opens after it.
5. **Given** a relay event, **Then** the form takes member names (one to the event's maximum, rows
   added and removed in place) instead of first and last name, and skips the duplicate check.
6. **Given** a member who manages other members' registrations ([accounts](accounts.md), issue
   #315) and an event that is not a relay, **Then** the page lists them first and then the members by
   last name, each with a checkbox; ticked, a person gets the event's form filled in from their own
   profile, and what the manager adds goes into the registration only. Whoever is entered already is
   left out, unless the event takes several entries from one person; in a self-only event a person
   whose profile lacks a name, a gender or a birth date has no checkbox and a note to complete the
   profile (to ask the member to); in free mode "Another person" can be typed in as before. People are entered from the
   top, as many as can be: those entered lose their checkbox, the others keep it with the reason. A
   member's entry is theirs (`user`), submitted by the manager (`registered_by`), with the member's
   own profile data in a self-only event. In an invite-only event a manager who was let in may enter
   a member, who is then let in as though they had opened the invitation. With no members, or in a
   relay, the page is the page for one.
7. **Given** a member who added people without accounts ([accounts](accounts.md), issue #438),
   **Then** the page for several lists them after the members, each marked "no account", and enters
   them as it enters a member -- in a self-only event too, from their own names, gender and date of
   birth; the entry keeps the person (`virtual_member`) and, as who submitted it (`registered_by`),
   the member -- no account of its own -- and lets nobody into an invite-only event. Entered
   themselves, the member still finds "Register others" on the event page, as a manager of members
   does, and as anyone does where the event takes anybody's data.
8. **Given** the page for several (issue #439), **Then** a tick only chooses a person: their details
   stay folded under a button of their own ("Show details", `aria-expanded`), and a person ticked and
   never opened is entered with their profile's data; the category they go into stands beside the
   name and follows their list. After a send, the details of whoever could not be entered come back
   open with the reason; without a script every person's details stand open.
9. **Given** six people or more on that page (`registering.FILTERED_FROM`, issue #440), **Then**
   filters above the list narrow it: a last or first name typed in any script
   (`window.cascadeSearchWords`), a team, and the event's open categories as the calendar's menu of
   boxes (a person shows when they fit any one ticked). The filters change what is shown, never what
   is sent: a line counts the people ticked and, of them, those the filters hide.
   With two people or more to tick, an "All" box heads the list: it ticks or clears everyone shown --
   those the filters leave, never "another person" -- and is half ticked while only some are.
10. **Given** a member's own token, **Then** `/api/v1/registrations/` does what the page for several
   does: `POST` enters a list of people (`me`, `member:<id>`, `virtual:<id>`, or `other` where anyone
   may be entered) one after another, each with its own answer, filling in what an entry leaves out
   from the person, the first category they fit included; `GET` lists the member's entries and those
   of the people they enter, a rejected one with the organizer's reason; `PATCH` changes an entry's own data as the participant's form does, and
   `DELETE` cancels it, while registration is open. 404 for an event the member cannot see, 409 while
   registration is closed or for a relay.

### Story 2 -- Change or withdraw an entry (P2)

1. **Given** the rider's own, not rejected entry, while registration is open by deadline, **Then**
   they may edit it (not its category or service flags; identity only in free mode) or cancel it;
   editing an approved entry returns it to waiting for approval. A change of the gender or the birth their category
   does not take is refused, naming the category and the organizer to ask, and so is one into the name and birth year
   of another entry where one person enters once (the maintainer, 2026-12-24). Whoever manages the rider's
   registrations does the same on the same terms; once that link ends, they no longer may.
2. **Given** the profile, **Then** open entries get a card with edit and cancel buttons, nearest race
   first; ridden or closed ones leave the section but stay in the table, which shows the race date,
   most recent first, and a badge only when an entry is rejected, waiting or unpaid.

### Story 3 -- Run the field (P1)

1. **Given** a manager of the event, **Then** they may approve, reject (with a note), mark paid -- the list
   opening again at the entry just answered (maintainer, 2026-12-24) --,
   delete, add entries by hand (free mode only), edit any entry, and export the list as a CSV, marked as UTF-8 for
   Excel on Windows, or as an Excel file (the maintainer, 2026-12-24), where an entry starting with =, +, - or @ is
   kept as text (in the CSV by a leading apostrophe), not run as a formula, and the registration times are at the
   event's place, as its other times. Rejecting tells the rider, or who added a person
   without an account, by a line over the site's pages until they press "Got it" ([site-shell](site-shell.md), Story 3).
2. **Given** the participant list, **Then** riders are grouped by category, each group numbered from
   its category's bib range (from 1 by default); uncategorised riders come last; the total and the
   limit stand by the title; a manager gets approve/reject and paid columns only when the event
   requires approval or payment; an entry submitted by someone other than its participant (a
   member's manager, or an organizer adding it by hand) says who under its registration date.

### Story 4 -- Read the field (P2)

1. **Given** anyone (a visitor included), **Then** the public list leaves out rejected entries, and
   -- where the event requires approval or payment -- unapproved or unpaid ones unless the organizer
   chose to show them; approval and payment status columns, and the additional-info column, appear
   to the public only when the organizer turned them on. Where that column collects the date of birth, the entry
   form says under the field that everyone will see it in the list.
2. **Given** a screen narrower than 1200px, **Then** the list stacks into cards with a sticky
   category band under the navbar; from 1200px it is a table whose headings are never split inside
   a word, at 12px, the free-text column headed "Info" unless the organizer named the field.

### Edge Cases

- A cancelled or deleted entry is erased, not soft-deleted; its event's categories are
  soft-deleted.
- Registration is open only for an approved event with registration enabled, before its deadline
  (date and time at the event's place), or without a deadline until the end of the event's last day
  there, and below the overall and per-category limits -- an event whose every category is full is full;
  a full field still lets its riders edit their entries.
- A manager keeps the entry buttons after the deadline.
- The event page shows the deadline in the event's zone with its UTC offset, and again in the
  reader's zone when the two offsets differ at that moment (issue #344).
- A pending event takes no entries: its registration form and its participant list are 404 to
  everyone but its managers, and registration stays closed even for them until it is approved.
- Relay member names are escaped on save and never rendered as HTML.
- The city autocomplete suggests only cities of entries that count in approved, visible events.
- A refused entry shows the page again whole: the category list keeps following the gender and the
  birth year, a relay team keeps the members typed in; the reason is in the page's language.
- A member's manager sees the member's entry in the participant list even where the event hides
  entries until approved or paid, as the member does.
- On the page for several, a box ticked for anyone other than the reader, their members, the people
  without accounts they added, or another person where anyone may be entered is refused whole (403).
- A person without an account deleted by the member who added them, and a member whose account is
  deleted (the maintainer, 2026-12-24), take their entries in races that have not started with them; the others -- a race run today or under way included -- stay, with the
  names they were made with.

## Functional Requirements

- **FR-REG-001**: Registration modes: self only (linked to the account) and free (any person); the
  mode locks once registration is first enabled, and at the first entry, a manager's manual one
  included; the event's form says so under the choice while it is open (the maintainer, 2026-12-24).
- **FR-REG-002**: Birth is asked as a year or a full date, as the organizer chooses; categories
  match by gender and an inclusive birth-date range (an open bound matches everything). The event's form refuses, by
  its name, a category that takes nobody: neither gender ticked, or a range of years, dates or bibs the wrong way
  round (the maintainer, 2026-12-24). A date of
  birth lies from 1900 to today and a year from 1900 to this year, counted when the form is sent;
  the member's profile holds its date to the same bounds.
- **FR-REG-003**: Additional info: off, free text, a Strava link (prefilled from the profile,
  with a banner when the profile has none), or the date of birth in full, for an event that asks
  only the year: a typed date filled in from the person's account -- a member's or a person's
  without one -- kept as ISO, from 1900 to today, without a calendar where it is the account's; where the event takes only one's own data it is
  the account's, whatever the form says, and the participant's own edit leaves it; optional or required; the organizer may name the field,
  and that wording reaches the form, the list column and the export (the built-in name follows the
  reader's language, and the list heads the column "Info" instead of the built-in free-text name;
  the export header stays English).
- **FR-REG-004**: Start numbers are unique across the whole event: categories sharing a range take
  numbers in order, a lower range after a higher one keeps its own, a rider who does not count
  consumes no number, an empty category reserves none. A range that has run out is numbered on past its end, and its
  manager reads under the category's name that it has and how many numbers stand past it (the maintainer, 2026-12-24).
- **FR-REG-005**: An entry counts when it is not rejected, and approved and paid where the event
  requires it; counting entries fill the limits and get start numbers. The event's page tells a member
  "You are registered" only of an entry that counts; of any other it says what the cabinet does: rejected, with
  the organizer's note, waiting, not paid.
- **FR-REG-006**: Only participant and up register; guests are sent to confirm their address.
- **FR-REG-007**: The organizer's manual add page and the edit page name every field and the
  gender choices in the page's language, as the registration page does
  (`registrations/tests.py::FormLabelsInThePageLanguageTests`).
- **FR-REG-007a**: A person's fields stand in one order wherever they are typed -- entering a race, by hand,
  changing an entry, the cabinet: last name, first name, gender, birth, category, city, team, the event's own field
  (the maintainer, 2026-12-24). A rider changing their entry reads its category above the fields; it is the
  organizer's to change.
- **FR-REG-008**: An event with categories puts every entry in one. The page for one asks it of the
  browser; `registering.register_one` refuses an entry without one whatever sent it -- a person
  folded on the page for several, the API -- and says when no open category takes the person's
  gender and birth (issue #439). An event without categories takes no entries, on the page and by the API,
  and says so (the maintainer, 2026-12-24); registration switched on in the event's form begins with a category that
  takes anybody, "Everyone" in the page's language, its cross beside it. Only the organizer's manual add may leave an
  entry without a category: it stands under "No category" until the organizer gives it one (the maintainer, 2026-12-24).

## Key Entities

- **CompetitionRegistration**: event, user (optional in free mode), the person without an account it
  is for (issue #438; empty once that person is deleted), registered-by (who submitted it:
  the participant, their manager, or an organizer adding it by hand), names or relay
  member names/years/cities, birth date, gender, category, team, city, additional info, approved /
  paid / rejected flags, rejection note and whether its rider has yet to read of the rejection, whether its virtual
  race was ridden in demo mode, kept here once the membership of that race is gone ([ratings](ratings.md)),
  registration time.
- **RegistrationCategory**: event, name, genders, birth-date range, laps, bib range, limit, order,
  soft delete.
- **Team**: shared names, restored rather than duplicated (case-insensitive).

## Local assumptions

Where the code still assumes a place, a brand or a sport (constitution, principle VI):

- **Accepted** (maintainer, 2026-10-21: Strava is the sport's de facto standard; a general tracker connector may come later, not as a fix). The additional-info field knows one service by name: a Strava link (`AdditionalInfoMode.STRAVA`).
- Payment is a yes/no flag; no currency or amount is modelled, so nothing local is assumed there.

## API gaps

- Running the field: approving, rejecting, marking paid, deleting, adding and editing entries, and
  exporting the list. `/participants/` serves the timing tools with the event's upload token, not a
  manager with their own token.
- Reading the public participant list.

## Open Questions

- None known.
