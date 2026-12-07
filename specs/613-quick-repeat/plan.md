# Implementation Plan: Repeat a regular event in a few taps, and a ready text for the chat

**Branch**: `613-quick-repeat` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/613-quick-repeat/spec.md`. Research, the data model and the
contract are kept in this file: the feature adds three fields and one API operation, which fit here.

## Summary

One module, `calendar_app/repeat.py`, holds every rule of a repeat: who may repeat which event, the
default day, the "Repeat" list, and the copy itself -- the fields, the registration categories and the
files, each file copied as a file of its own, in one transaction. Three doors use it: the repeat card,
a short page of its own (`/<lang>/calendar/<id>/repeat/`); the full event form, which Clone opened and
the card now links to; and `POST /api/v1/competitions/{id}/repeat`. The add page shows the list when
the member has one. Three fields on the event carry the maintainer's rule of 2026-12-07: the author's
box against repeats by others, the event a copy was made from, and whether that event's author has
answered the notice about the copy, which the site's reminders show them. The event page's "Share"
receives its text from the server, and the share script hands it to the share sheet on a phone or to
the clipboard on a computer. An event tied to a virtual ride is repeated on the virtual ride page,
where its ride and Discord room are made (decision 14), and the terms of use get the paragraph the
spec proposes (decision 15).

## Technical Context

**Language/Version**: Python 3.13 (CI); the site's own JavaScript, no build step

**Primary Dependencies**: Django 6, Wagtail 7, django-ninja (the API), modeltranslation (the three
languages), Bootstrap 5.3 under the skins

**Storage**: PostgreSQL; one migration adds three fields to `Competition` (data model below). Files
on the media disk through the event's file fields (`cycling_site.storage.MediaStorage`, which refuses
a write that would cut into `MEDIA_DISK_RESERVE_MB`)

**Testing**: pytest with pytest-django and xdist; Playwright under `tests/e2e/` on Chromium, Firefox
and WebKit, a Pixel 7 and an iPhone 15, once per skin

**Target Platform**: Render, behind Cloudflare

**Project Type**: web application (Django templates and a JSON API)

**Performance Goals**: the list reads the member's own events newest first and stops at five rows;
the notice costs a signed-in page one query, as the review requests' reminder does; the text is built
from what the event's page already loads

**Constraints**: ASCII source files; every word in ru, kk and en; no new setting

**Scale/Scope**: two new pages (the add page's list, the repeat card), one reminder, one box on the
event form, one endpoint, one change to the share script, the event page's button; the virtual ride
page's gather form filled for a repeat; a paragraph in the terms of use

## Constitution Check

*Checked before the design and again after it; one exception, under Complexity Tracking.*

- **I (facts)**: the copy carries the original's own data, and the text says only what the event's
  fields say; nothing is composed or guessed.
- **II (the maintainer's decisions)**: who may repeat whose event is the maintainer's decision of
  2026-12-07, which replaces the rule pinned in `specs/site/events.md` and its tests. A repeat only
  adds an event, and the migration rewrites no row: no approved event is changed. The light and dark
  themes are untouched: the new controls are the skins' existing buttons and reminders. The terms of
  use change by the paragraph the maintainer asked for, in the words they approve.
- **III (tests)**: every rule has a unit test named after its behaviour; browser tests on the phones
  count the taps and press no key; the clone and share tests that pin today's rules change with the
  decision and the answers; coverage stays at 90% or above.
- **IV (languages)**: the new words in the three catalogues; the text in the page's language, its
  months and weekdays from Django's catalogues as the calendar's list of days writes them
  (`calendar_date_words`), so Russian and Kazakh forms come out as they do there. The virtual ride
  page's new line goes into that page's own three texts (`trainer/static/trainer/alatau/text/`).
- **V (small changes)**: one commit per change; the `specs/site/` files below are updated in the same
  pull request.
- **VI (anywhere)**: nothing about a club, a city, a sport or a day of the week is written into the
  code: the weekday is the original's, the place is the event's, the time zone the place's (issue
  #344). "Five rows" is the issue's number and names nothing local. No setting and no "Local
  assumption" is added.
- **VII (API)**: the repeat is one request, `POST /api/v1/competitions/{id}/repeat`, under the site's
  rules (the second question settles who publishes at once). The box is read and written with the
  event, a copy names its original (`repeated_from_id`), and the list of events takes
  `repeated_from_ids`, so a program finds the copies of an event as its author's notice names them.
  The "Repeat" list is a shortcut over the member's own events, which `GET /competitions/` already
  gives them. The chat text is made from fields the API already serves; the API does not carry the
  text itself. An event tied to a virtual ride is the exception: the API refuses it and names the
  page, whose ride a program gathers with `POST /api/v1/virtual-ride/groups` as the page does
  (decision 14, Complexity Tracking).
- **VIII (one fact, one home)**: the event a copy was made from is stored once, on the copy; the
  "Repeat" list still derives its rows from titles, places and weekdays (decision 1), a rule rather
  than a fact. The rules live once, in `calendar_app/repeat.py`, for the card, the form and the API;
  the text is made once on the server and handed to the script, never rebuilt in JavaScript; the
  day's words come from the helper the calendar's list of days uses.
- **IX (nothing lost)**: the migration adds columns with defaults and rewrites no row. Files are
  copied, never shared (decision 3), so deleting an event or replacing a file removes only that
  event's own (`calendar_app/files.py`). The copies are written in the transaction that writes the
  row; when it fails, the copies already written are deleted, so no file is left that no row names.
  The original is only read; the box on it changes only by its author's hand. Its virtual ride or
  race, their riders and bibs, and its Discord room are never touched by a copy.
- **X (inputs checked, privacy)**: the day is a date under the form's checks; ids are integers; a
  member asking for someone else's hidden, invite-only or unapproved event they may not open gets a
  404 on the card and in the API, never a sign that it exists. The notice names a copy only once its
  reader may open it, and its maker by the name the site already shows for members
  (`public_display_name`); only the original's author answers it (anyone else: a 404), and its
  return address is followed only when safe, as moderation's is (FR-EVT-006).
- **XI (API promises)**: one new endpoint, optional fields and a filter; nothing existing changes.
- **XII (any screen)**: the rows and buttons answer a tap across 44 px and carry words; the card's
  button and "Share" are on a phone's first screen; focus is visible; browser tests find the controls
  by role and name.
- **XIII (ask once)**: the card asks for the day (and the time, #614) and nothing else; the event's
  registration settings, categories, picture and files come along; a refused card keeps the day
  chosen; the box is asked once, on the form, and kept with the event and its copies.
- **XIV (explain)**: the card says what will be copied and what will not and, for someone else's
  event, that the author will be told; its button names what happens -- "Publish" or "Submit for
  review"; the box has a line saying what it does; the notice's two buttons say what each does. A
  refusal names its cause -- a participant's caps with when the files would fit, a full disk, the
  event already on that day with a link to it, a place no longer usable, an author's box -- and the
  card offers the full form where that helps.

## Decisions

1. **The list is derived.** It groups the member's events by their titles (in every language,
   ignoring case and spaces at the ends), their place and their weekday. That groups the events
   cloned before this feature too, which the stored original (decision 12) cannot: they have none. A
   retitled event starts a row of its own; the old row falls off as newer ones come.
2. **The day.** `next_day(event, today)`: "today" at the event's place
   (`timezone.localdate(timezone=event.timezone)`, issue #344); the first date on or after it that
   falls on the original's weekday and comes after the original's first day. The end keeps the
   length; the registration deadline moves by the same number of days, as a wall-clock at the place;
   the start time (#614) stays.
3. **Files are copied byte for byte.** Each is read through the storage and saved under its field's
   own folder with the storage's own free name (`FieldFile.save(name, file, save=False)`). The picture
   was normalised on its way in (`calendar_app/preview_image.py`), so the copy needs no second pass. A
   file missing from the disk is skipped, and the card names it. Sharing one stored name between two
   events was set aside: deleting an event or replacing a file removes the file at once (FR-EVT-003,
   FR-EVT-003a), which would break the other event.
4. **Caps and room are counted before anything is written.** For a participant the copies count as an
   upload of their size: their total against the event's cap and, through `files.day_refusal`, the
   day's (`files.participant_refusal` reads a form, so the copy gets its own small check beside it),
   then `files.record_uploads` once committed. For everyone the copies together must leave the disk its
   reserve (`storage.has_room`). A refusal writes nothing and says why in the form's words.
5. **One copy per day.** In the transaction the member's own row is locked (`select_for_update`)
   before the check, so two taps or two retries cannot both pass: an event of the member's, not
   deleted, with the same titles at the same place on the same first day refuses the repeat and is
   named.
6. **The card is a page of its own**, not a dialog: it works without the script, can be linked to and
   tested, and its button sends an ordinary form.
7. **The add page.** `SubmitCompetitionView.get` draws the list (`calendar_app/add.html`) when the
   member has rows and the address asks for no form; "New event" is `?new=1`. A draft (`?draft=1`), a
   repeat in the full form (`?repeat=<id>`) and a form sent back with an error open the form as today,
   and the form's address and its POST are unchanged, so the event assistant and the virtual ride's
   draft go on working.
8. **The full form (the old Clone).** `?repeat=<id>&day=<date>` fills the form by the card's rule
   (`repeat.initial`) and lists the original's files under their fields as the edit form lists kept
   files (`_kept_file.html`, with "Remove"); a hidden `repeat` field names the original. On save, each
   listed file neither removed nor replaced is copied by decision 3 and counted by decision 4, and the
   new event names its original. `?clone=<id>` keeps opening it, for old links.
9. **The text is made on the server** (`calendar_app/share.py`, `chat_text(event, link)`), in the page's
   language, and handed to the button in `data-share-text`. Its lines: the first day as the calendar's
   list of days heads it ("13 December, Sunday"; a multi-day event's days as that list names them),
   with the start time when there is one (#614); the venue's and the city's own names (`place_name`
   leaves out a stand-in nobody named), else the nearest place above with a name of its own; the title
   in the page's language; the link `_share_url` gives today. A line with nothing in it is left out.
   The list's rows name the place in the same words.
10. **The device decides**, in `cycling_site/static/js/cycling_site.js`: a touch screen
    (`matchMedia('(pointer: coarse)')`) opens the share sheet, a computer copies, and so does a touch
    screen whose browser has no share sheet. The text goes as `navigator.share({text})`, the link
    inside it rather than beside it, so the message arrives as the site wrote it; on a computer the
    button then says "Text copied". With the third question answered "every button", the buttons
    that share an address follow the same rule and say "Link copied" as today; answered "the event's
    alone", they keep today's rule -- the share sheet wherever the browser has one.
11. **The box.** `Competition.repeat_forbidden` (false by default). `SubmitCompetitionForm` offers it to
    whoever fills the form in, adding or editing, with its line; the edit form shows it as the author
    left it, and a copy takes it from its original. `repeat.may_repeat` reads it; the API reads and
    writes it as an optional field.
12. **The notice.** Every copy names its original (`Competition.repeated_from`) and keeps whether the
    original's author has answered the notice about it (`Competition.repeat_noticed`). A context
    processor, `repeat_notices`, gives a signed-in member the copies of their events -- the original
    not deleted -- made by someone else, public, not yet answered: the newest first, three at a time.
    `_moderation_banner.html`, which every skin's base already includes, draws them in the reminders'
    place and look: each copy as a link with its day and its maker's public name, a line that a copy
    one objects to can be reported as inaccurate from its page (`specs/site/events.md`, Story 4), the
    reminder of the box, and two buttons posting to `<int:pk>/repeat-notice/` (the copy's id) with a
    safe `next`:
    "Forbid others to repeat" ticks the original's box and answers the notice, "OK" only answers it.
    Anyone but the original's author gets a 404 there.
13. **The API**, `POST /api/v1/competitions/{id}/repeat`, calls `repeat.copy` with the token's member
    (contract below).
14. **An event tied to a virtual ride is repeated on the virtual ride page** (the sixth question).
    `repeat.ride_of(event)` names the ride its page opens (`virtual_ride`) or the race it holds. For
    such an event every door -- the list's row, "Repeat" under its title, `?repeat=` and `?clone=`
    -- leads to `/<lang>/virtual-ride/?repeat=<event>&ride=<ride>&start=<time>`, the start being the
    copy's day (decision 2) at the ride's wall-clock at the event's place. The page
    (`trainer/static/trainer/alatau/js/group-ride.js`) reads the ride
    (`GET /api/v1/virtual-ride/groups/{id}`), fills the gather form with its route, kind, mode, wind,
    start and finish, checkpoints, gaps and ghosts, sets the start, and ticks "Add it to the calendar
    as an event"; the Discord box stays as the member left it. "Gather" posts `/groups` under its own
    rules -- an hour between a host's rides, `live.MAX_WAITING`, rooms for organizers -- and sends the
    event's draft with `repeat`. `SubmitDraftView` keeps it when `repeat.may_repeat` allows: the draft
    takes the original's registration settings and categories in place of the page's, and the form
    opens as the full form's repeat (decision 8), the original's announcement and regulations files
    kept, the page's track and picture taken. Saving names the original and passes decisions 4 and 5.
    `repeat.copy` refuses such an event, so no door makes a copy that opens no ride while its text
    names the old one.
15. **The terms of use.** `home/templates/home/terms_page.html` gets the spec's paragraph under
    "Events and content you publish" as a `blocktrans` of its own, so the paragraphs already
    translated keep their translations, and the date at its top changes, as the page promises.

## Data model

One migration in `calendar_app` adds three fields to `Competition`, each with a default, so no row is
rewritten and every event that exists stays open to repeating, the maintainer's default:

- `repeat_forbidden`: boolean, false -- the author's box (decision 11).
- `repeated_from`: the event the copy was made from; null for an event added through the form, and
  set to null should that event's row ever go (it is soft-deleted otherwise, so it stays).
- `repeat_noticed`: boolean, false -- the original's author has answered the notice about this copy.

`repeat.copy` writes one new `Competition` and its relations:

- **From the event repeated, whoever's it is**: `title_*`, `description_*`, `preview_text_*`,
  `event_types`, `disciplines`, `location`, `url_announcement`, `url_registration`, `url_route`,
  `url_regulations`, `invite_only`, `repeat_forbidden`; the registration settings (the fields
  `_registration_initial` reads) and the `RegistrationCategory` rows not deleted (name, genders, birth
  bounds, laps, bib range, limit, order), as the form saves them for the same member -- from someone
  else's event too (the fifth answer); and `preview_image`, `file_announcement`, `file_regulations`,
  `file_route` as copies (decision 3).
- **Set afresh**: `date_start`, `date_end` and the deadline (decision 2); `submitted_by` the member;
  `repeated_from` the original; `status`, `approved_by` and `approved_at` as the form sets them (the
  API by the second question); `upload_token` by its default; `invite_key` by `Competition.save` for an
  invite-only copy; `registration_mode_locked` as the form sets it. The status history records the
  copy's "added" step through the model's own save (FR-EVT-007).
- **Never copied**: `url_results`, `file_results`, materials, comments, entries, favorites, reports,
  ratings, protocols, `is_top`, `is_hidden`, `virtual_ride`, `repeat_noticed`, the people let in.

## Design

1. `calendar_app/repeat.py` (new): `may_repeat(user, event)` -- who may edit the event, or a member
   from participant up on a public event whose box is not ticked; `choices(user)` -- the list
   (decision 1, at most five rows); `next_day(event, today)` (decision 2); `initial(event, user,
   day)` -- the full form's initial data; `copy(event, user, *, day, end=None, publish)` -- the copy
   (decisions 3 to 5), raising `RepeatRefused` with the reason and, for a duplicate, the event
   already there; `notices(user)` and `answer(copy, user, forbid)` (decision 12); `ride_of(event)`
   (decision 14).
2. `calendar_app/share.py` (new): `chat_text(event, link)` (decision 9); the day's words taken out of
   `day_groups` into a helper both use.
3. `calendar_app/models.py` and its migration: the three fields. `calendar_app/forms.py`: the box.
4. `calendar_app/views.py`: `RepeatCompetitionView` at `<int:pk>/repeat/` (`competition_repeat`): GET
   draws the card when `may_repeat`, a 404 for an event the member may not open, a 403 for one they
   open but may not repeat; POST copies and redirects to the new event's page, or draws the card again
   with the refusal and the day chosen. `RepeatNoticeView` at `<int:pk>/repeat-notice/`
   (`competition_repeat_notice`, POST only). `SubmitCompetitionView`: the list (decision 7) and the
   full form's repeat (decision 8) in place of `_clone_source`. The add and edit views save the box.
   `CompetitionDetailView`: `may_repeat` and the share text in the context. `SubmitDraftView` and
   `calendar_app/draft.py`: the draft's `repeat` (decision 14).
5. `cycling_site/context_processors.py`: `repeat_notices`, listed in the settings' context processors.
6. Templates: `calendar_app/add.html` (new: the list and "New event"); `calendar_app/repeat.html` (new:
   the title, the place, the picture, the day and the time, what is and is not copied, whose the copy
   will be and who is told, the button, the link to the full form); `calendar_app/detail.html`
   ("Repeat" in place of "Clone" in #611's row under the title, the text on "Share");
   `calendar_app/submit.html` and the edit form (the box; for a repeat, the original's kept files and
   the hidden `repeat`); `cycling_site/templates/_moderation_banner.html` (the notice);
   `cycling_site/templates/_share_button.html` (`data-share-text` and its "Text copied").
7. `cycling_site/static/js/cycling_site.js`: decision 10.
8. `api/endpoints/competitions.py`: the endpoint, the fields and the filter below.
9. `locale/{ru,kk,en}/LC_MESSAGES/django.po`: the new words, by the `translations` skill.
10. `specs/site/` in the same pull request: `events.md` (Story 1: the box among the form's fields, and
    scenario 5 becomes the repeat with the add page's list; a story for the notice; FR-EVT-002 says who
    repeats; Key Entities: the three fields; Edge Cases: the day and the files), `site-shell.md`
    (Story 4: the text and the device rule), `api.md` (Story 1, item 2: the endpoint, the fields and
    the filter); in `events.md`, Story 1, scenario 6 also names the draft's `repeat`.
11. `trainer/static/trainer/alatau/js/group-ride.js` and its words in
    `trainer/static/trainer/alatau/text/`: the gather form filled for a repeat, with a line naming the
    event repeated (decision 14).
12. `home/templates/home/terms_page.html`: decision 15.

## API contract

`POST /api/v1/competitions/{id}/repeat`, with a member's token.

- Body, every field optional: `date_start` (default: decision 2), `date_end` (default: the original's
  length kept); `start_time` once #614 has landed (default: the original's).
- 201: the new event, as `GET /competitions/{id}` gives it (`CompetitionDetailOut`).
- 404: no such event, a deleted one, or one the caller may not see (as `_require_visible_or_404`).
- 403: a caller below the role the second question settles, or an event they see but may not repeat:
  someone else's with its box ticked.
- 409: the caller already has the event on that day (`existing_id` names it), or its place can no
  longer take an event, or the event is tied to a virtual ride (`virtual_ride_url` names the page it
  is repeated on, decision 14).
- 422: an end before the start; a participant's caps, with the reason.
- 507: no room on the disk, as `POST /uploads/` answers.
- Publishing: as on the site (an organizer's copy at once, unless its geography still awaits approval;
  a participant's waits) or as `POST /competitions/` (organizers only; an organizer's waits, an
  admin's is published) -- the second question.

Beside it, every one optional, so older clients go on unchanged: `repeat_forbidden` in
`CompetitionIn` and `CompetitionPatchIn` (who may change the event changes it) and in
`CompetitionOut`; `repeated_from_id` in `CompetitionOut`, to whoever may read the copy; and
`repeated_from_ids` on `GET /competitions/`, as `organizer_ids` narrows it.

## The open questions, and what each answer changes

The first, the fourth and the fifth questions were answered by the maintainer on 2026-12-07; the
spec's numbering is kept.

2. **The API's rule.** The site's: the endpoint takes participants and publishes an organizer's copy at
   once. The API's: organizers only, and an organizer's copy waits. Either is one argument to
   `repeat.copy`.
3. **Every share button.** Yes: one rule in the script, and the calendar's, the news' and the other
   pages' "Share" copy the address on a computer. No: the device rule only where the button carries a
   text.
6. **Virtual rides.** On the virtual ride page, as drafted: decision 14 -- an address the page reads,
   its form filled, and the draft's `repeat`. The site itself: `repeat.copy` gathers the ride under
   `/groups`' rules, opens the room, writes the copy's ride link, room line and link-preview line
   anew and draws its picture -- the ride page's words kept a second time, in Python -- and the API
   repeats such an event too.

## Tests

Unit, `tests/test_quick_repeat.py` (new), each test named after the behaviour:

- the list: one row for the same title, place and weekday; deleted, hidden, rejected and others' events
  left out; at most five, newest first; a member with none gets the form; a draft, `?new=1`,
  `?repeat=` and a form with an error get the form;
- who: one's own event in any review state; someone else's public event; someone else's with its box
  ticked refused, its author and an admin not; someone else's hidden, invite-only or unapproved event
  a 404; a visitor sent to sign in; a guest sent to confirm their address, as the form does;
- the day: last week's to the coming weekday; an event already on the coming weekday to the one
  after; an original on today's weekday to today; a multi-day event's length; the deadline's
  wall-clock at a place whose zone is not the server's;
- the copy: what it takes from one's own event and from someone else's alike (fields, the box,
  categories for an organizer and none for a participant, files under new names, its original named,
  a new token and invitation key; no results, materials, entries, top mark or virtual race); the
  status for an organizer, a participant and an organizer on a city awaiting approval; the new
  event's page after the card;
- the files: deleting the original leaves the copy's files, replacing the copy's route leaves the
  original's; a file missing from the disk skipped and named; a participant past the day's cap refused
  with when; a full disk refused; a failed save leaves no copied file;
- one copy per day: a second repeat onto the day refused, naming the first;
- the full form: the original's files copied unless removed or replaced; `?clone=` still opens it;
- the box: on the add and edit forms for every author, kept as left, carried by a copy;
- the notice: shown to the original's author for a public copy made by someone else, three at a time,
  newest first, naming the copy, its day and its maker and saying it can be reported; nothing for a
  copy awaiting review, hidden or invite-only, for one's own copies, or for a deleted original; "OK"
  answers it; "Forbid others to repeat" ticks the box and answers it; anyone else's answer a 404; an
  unsafe `next` not followed;
- the text: in ru, kk and en; with and without the start time; without a place; a stand-in venue named
  by its city; an invite-only event's invitation link;
- the API: 201 with the detail; 404; 403 for a ticked box; 409 with `existing_id`; 422; 507; the
  publishing rule of the second question; `repeat_forbidden` written and read; `repeated_from_id`;
  `repeated_from_ids`;
- a virtual ride's event: every door leads to the virtual ride page with the ride, the event and the
  start; the API's 409; a draft with `repeat` takes the original's categories and files, names the
  original and refuses a second copy on the day, and someone else's event with its box ticked is
  refused there too; the copy opens its new ride and, an organizer's, holds its new race; the
  original's race keeps its riders and bibs;
- the terms of use: the paragraph in ru, kk and en, and the date at the top;
- the migration: an event that exists is left open to repeating and names no original;
- `tests/test_clone_competition.py` and `tests/test_share_button.py` updated to the decision and the
  answers.

Browser, `tests/e2e/test_quick_repeat.py` (new), on every device of the suite and once per skin, the
controls found by role and name:

- on a phone: the calendar's "+", a row, the card's button -- three clicks and no key pressed -- and the
  new event's page with "Share" on the first screen; from an event's page, two clicks;
- "Share": on a phone the share sheet (a stand-in recording what it was handed) receives the text; on a
  computer, and on a phone with the share sheet taken away, the clipboard holds it and the button says
  "Text copied";
- the notice: another member's repeat is published, the author's next page shows it, and "Forbid
  others to repeat" leaves the event with no "Repeat" for that member;
- the list, the card and the notice fit a phone's width without sideways scrolling, and every control
  answers a tap across 44 px;
- a virtual race's event: "Repeat" opens the virtual ride page filled in; "Gather a race", then the
  form's button, make the copy, whose page opens its own race, while the original's still opens its
  own;
- `tests/e2e/test_share_button.py` updated to the third answer.

By hand, once, on a real Android phone and an iPhone: WhatsApp and Telegram receive the whole text with
its link from the share sheet. A browser test cannot see what an app does with what the sheet gives it.

## Project Structure

### Documentation (this feature)

```text
specs/613-quick-repeat/
  spec.md     what and why
  plan.md     this file
  tasks.md    after the maintainer's review (/speckit-tasks)
```

### Source Code (repository root)

```text
calendar_app/repeat.py                        new: the rules, the copy, the notices
calendar_app/share.py                         new: the chat text
calendar_app/models.py, migrations/           the three fields
calendar_app/forms.py                         the box
calendar_app/views.py                         the card, the notice's answers, the add page, the forms
calendar_app/draft.py                         the draft's repeat
trainer/static/trainer/alatau/js/group-ride.js  the gather form filled for a repeat
trainer/static/trainer/alatau/text/           its words
home/templates/home/terms_page.html           the paragraph and the date
calendar_app/urls.py                          <int:pk>/repeat/, <int:pk>/repeat-notice/
calendar_app/templates/calendar_app/          add.html and repeat.html (new); detail.html, the forms
cycling_site/context_processors.py            repeat_notices
cycling_site/templates/_moderation_banner.html  the notice
cycling_site/templates/_share_button.html     data-share-text
cycling_site/static/js/cycling_site.js        the device rule
api/endpoints/competitions.py                 POST /{id}/repeat, the fields, the filter
locale/{ru,kk,en}/LC_MESSAGES/django.po       the new words
specs/site/events.md, site-shell.md, api.md   the baseline, kept true
tests/test_quick_repeat.py                    new
tests/e2e/test_quick_repeat.py                new
```

**Structure Decision**: the feature lives in `calendar_app`, beside the form it shortens; its notice
in the reminders every page already draws; its API operation in the competitions router.

## Order and dependencies

- #611 is merged first: it opens the event's page after saving and puts Edit and Clone under the
  title. This pull request rebases on it and turns Clone into Repeat.
- #614 adds the optional start time and a migration of its own. Whichever of the two lands second
  wires the time into the card, the text and the API's body, and numbers its migration after the
  other's.

## Cost and risks

- **Disk**: a repeat with files writes their bytes again: a weekly ride with a 1 MB track and a 0.3 MB
  picture adds about 70 MB a year. Organizers have no cap; the disk's reserve and its warning below
  `MEDIA_DISK_WARN_MB` stand guard (`specs/site/operations.md`).
- **The device rule** relies on `(pointer: coarse)`. The suite's Pixel 7 and iPhone 15 emulate a touch
  screen; the first browser test confirms that before the rest is built on it.
- **Repeating is open by default**: an organizer's copy of another's ride is published at once under
  their own name. Its author is told, may report the copy as inaccurate and may tick the box; a
  participant's copy waits for review.
- **Virtual rides**: a copy's words are the ride page's, written for the new ride, so edits the author
  made to the original's text are not carried; the page's own rules may refuse the gathering, and
  then nothing is made. The change reaches into the virtual ride page's script.

## Complexity Tracking

- **VII**: the API does not repeat an event tied to a virtual ride; it names the page (decision 14).
  Why: the ride, its room, the event's words and its picture are made by the virtual ride page, the
  words in that page's own texts. Set aside: the site gathering the ride and writing those words too,
  which keeps them twice (VIII) -- the sixth question's other answer.
