# Implementation Plan: Repeat a regular event in a few taps, and a ready text for the chat

**Branch**: `613-quick-repeat` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/613-quick-repeat/spec.md`. Research, the data model and the
contract are kept in this file: the feature adds five fields and two API operations, which fit here.

## Summary

One module, `calendar_app/repeat.py`, holds every rule of a repeat, for the site and the API alike:
who may repeat which event, the default day, the "Repeat" list, a participant's day of copies, and
the copy itself -- the fields, the registration categories and the files, which the copy keeps
without writing them again (decision 3), in one transaction. Three doors use it: the repeat card, a
short page of its own (`/<lang>/calendar/<id>/repeat/`); the full event form, which Clone opened and
the card now links to; and `POST /api/v1/competitions/{id}/repeat`. The add page shows the list when
the member has one. Three fields on the event and two on the member carry the maintainer's rule of
2026-12-07 and their review of the same day: the author's box against repeats by others, the other
member's event a copy was made from, whether that event's author has answered the notice about the
copy, which the site's reminders show them, and the member's own "forbid for all my events" and
"mail me". A copy of someone else's event takes less, waits for review and is repeated by nobody
else (decision 16). The event page's "Share" receives its text from the server, and the share
script hands every share button's text or link to the share sheet on a phone or to the clipboard on
a computer. An event tied to a virtual ride is repeated on the virtual ride page, where its ride and
Discord room are made (decision 14), and the terms of use and the privacy policy get the paragraphs
the spec proposes (decision 15).

## Technical Context

**Language/Version**: Python 3.13 (CI); the site's own JavaScript, no build step

**Primary Dependencies**: Django 6, Wagtail 7, django-ninja (the API), modeltranslation (the three
languages), Bootstrap 5.3 under the skins

**Storage**: PostgreSQL; a migration adds three fields to `Competition`, another two to the member
(data model below). Files
on the media disk through the event's file fields (`cycling_site.storage.MediaStorage`, which refuses
a write that would cut into `MEDIA_DISK_RESERVE_MB`)

**Testing**: pytest with pytest-django and xdist; Playwright under `tests/e2e/` on Chromium, Firefox
and WebKit, a Pixel 7 and an iPhone 15, once per skin

**Target Platform**: Render, behind Cloudflare

**Project Type**: web application (Django templates and a JSON API)

**Performance Goals**: the list reads the member's own events newest first and stops at five rows;
the notice costs a signed-in page one query, as the review requests' reminder does, and the reminder
of the rule one more until it is answered; the text is built from what the event's page already
loads

**Constraints**: ASCII source files; every word in ru, kk and en; one new setting, a participant's
day of copies, beside the file caps

**Scale/Scope**: two new pages (the add page's list, the repeat card), two reminders, one box on the
event form and two in the profile, one endpoint and the profile's two settings in the API, one
change to the share script, the event page's button; the virtual ride page's gather form filled for
a repeat; the moderation page's lines; one mail; a paragraph each in the terms of use and the
privacy policy

## Constitution Check

*Checked before the design and again after it; one exception, under Complexity Tracking.*

- **I (facts)**: the copy carries the original's own data, and the text says only what the event's
  fields say; nothing is composed or guessed.
- **II (the maintainer's decisions)**: who may repeat whose event is the maintainer's decision of
  2026-12-07, which replaces the rule pinned in `specs/site/events.md` and its tests. A repeat only
  adds an event, and the migration rewrites no row: no approved event is changed. The light and dark
  themes are untouched: the new controls are the skins' existing buttons and reminders. The terms of
  use and the privacy policy change by the paragraphs the maintainer asked for, in the words they
  approve.
- **III (tests)**: every rule has a unit test named after its behaviour; browser tests on the phones
  count the taps and press no key; the clone and share tests that pin today's rules change with the
  decision and the answers; coverage stays at 90% or above.
- **IV (languages)**: the new words in the three catalogues; the text in the page's language, its
  months and weekdays from Django's catalogues as the calendar's list of days writes them
  (`calendar_date_words`), so Russian and Kazakh forms come out as they do there. The virtual ride
  page's new line goes into that page's own three texts (`trainer/static/trainer/virtual-ride/text/`).
- **V (small changes)**: one commit per change; the `specs/site/` files below are updated in the same
  pull request.
- **VI (anywhere)**: nothing about a club, a city, a sport or a day of the week is written into the
  code: the weekday is the original's, the place is the event's, the time zone the place's (issue
  #344). "Five rows" is the issue's number and names nothing local. No setting and no "Local
  assumption" is added.
- **VII (API)**: the repeat is one request, `POST /api/v1/competitions/{id}/repeat`, under the site's
  rules, kept once for both (the second answer). The box is read and written with the event, a copy
  names its original (`repeated_from_id`), and the list of events takes `repeated_from_ids`, so a
  program finds the copies of an event as its author's notice names them; the member's two settings
  are read and written at `/api/v1/cabinet/repeats`, and the notices of copies are read at
  `GET /api/v1/cabinet/repeat-notices` and answered at `POST /api/v1/cabinet/repeat-notices/{copy_id}`
  (`forbid` ticks the box), as on the banner.
  The "Repeat" list is a shortcut over the member's own events, which `GET /competitions/` already
  gives them. The chat text is made from fields the API already serves; the API does not carry the
  text itself. An event tied to a virtual ride is the exception: the API refuses it and names the
  page, whose ride a program gathers with `POST /api/v1/virtual-ride/groups` as the page does
  (decision 14, Complexity Tracking).
- **VIII (one fact, one home)**: the event a copy was made from is stored once, on the copy; the
  "Repeat" list still derives its rows from titles, places and weekdays (decision 1), a rule rather
  than a fact; the member's "forbid for all my events" is read where the box is, never written onto
  their events. The rules live once, in `calendar_app/repeat.py`, for the card, the form and the API;
  the text is made once on the server and handed to the script, never rebuilt in JavaScript; the
  day's words come from the helper the calendar's list of days uses.
- **IX (nothing lost)**: the migrations add columns with defaults and rewrite no row. A copy keeps
  the original's files (decision 3), and a file leaves the disk only when no event names it any
  more (`calendar_app/files.py`), so deleting an event or replacing a file never takes one that
  another event keeps; a copy writes no file, so a failed save leaves none behind. The original is
  only read; the box on it changes only by its author's hand. Its virtual ride or race, their riders
  and bibs, and its Discord room are never touched by a copy.
- **X (inputs checked, privacy)**: the day is a date under the form's checks; ids are integers; a
  member asking for someone else's hidden, invite-only or unapproved event they may not open gets a
  404 on the card and in the API, never a sign that it exists. The notice names a copy only once its
  reader may open it, and its maker by the name the site already shows for members
  (`public_display_name`); only the original's author answers it (anyone else: a 404), and its
  return address is followed only when safe, as moderation's is (FR-EVT-006). A copy of someone
  else's event takes no link that would send a reader's registration to another organizer, and its
  registration on the site stays off until its maker turns it on (decision 16); the privacy policy
  says what becomes of a copy (decision 15); the mail goes only to who asked for it (decision 20).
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
  refusal names its cause -- a participant's day of copies with when the next is possible, the
  event already on that day with a link to it, a place no longer usable, an author's box or setting,
  a copy of someone else's event -- and the card offers the full form where that helps. For someone
  else's event the card says what it leaves out and that the description and the picture are the
  author's, to be checked.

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
3. **A copy keeps the original's files** (the maintainer's review). Its file fields name the
   original's stored files, read under the original's row lock, so a deletion running at the same
   time either ends first -- and the copy names nothing it removed -- or waits for the copy. Nothing
   is written. A stored file leaves the disk only when no event's field names it any more:
   `files.forget_on_commit` and `files.delete_event`, the paths that let a file go today (FR-EVT-003,
   FR-EVT-003a), ask that first. The copy shares the stored name, so no hash is needed to know the
   content is the same; hashing every upload would also merge two members' separate uploads of one
   file, which a repeat does not need, and is left out. Writing the bytes again was set aside: a
   weekly ride would take the disk again every week.
4. **Caps and room.** A copy writes no bytes, so its kept files count against neither a participant's
   caps nor the disk's reserve: `files.participant_refusal` refuses only a save that adds bytes. A
   file the full form uploads in place of a kept one counts as uploads do today. A kept file missing
   from the disk is left out, and the card names it.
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
   listed file neither removed nor replaced is kept by decision 3, and the new event names its
   original by decision 16. `?clone=<id>` keeps opening it, for old links.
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
    button then says "Text copied". Every other share button follows the same rule (the third
    answer): on a computer it copies its link and says "Link copied", where today it opens the share
    sheet whenever the browser has one.
11. **Who may repeat.** `Competition.repeat_forbidden` (false by default) is the event's box:
    `SubmitCompetitionForm` offers it to whoever fills the form in, adding or editing, with its line;
    the edit form shows it as the author left it, and a copy of one's own event takes it from its
    original. `User.forbid_repeats` (false) is the profile's "Forbid others to repeat my events" (the
    maintainer's review): read where the box is and never written onto events, it closes the events
    already published as well, and turned off it opens again those whose box is not ticked. While it
    is on, and on an event that names an original (decision 16), the form shows a line in the box's
    place. `repeat.may_repeat(user, event)`: who may edit the event; or a member from participant up,
    on a public event whose box is not ticked, whose author's setting is off and that names no
    original. The API reads and writes the box as an optional field.
12. **The notice.** A copy of someone else's event names its original (`Competition.repeated_from`,
    decision 16) and keeps whether the original's author has answered the notice about it
    (`Competition.repeat_noticed`); a copy its maker makes of their own copy names the same original
    and, once that copy is approved, is made answered, so the original's author hears of each maker
    once; while the copy waits or was rejected, its repeat waits for review too and is told of once
    public (`repeat.as_own`). A context processor,
    `repeat_notices`, gives a signed-in member the copies of their events -- the original not
    deleted -- made by someone else, public, not yet answered: the newest first, three at a time.
    Neither the notice nor the mail (decision 20) goes to a service account
    (`User.is_service_account`, the accounts the events agents post through).
    `_moderation_banner.html`, which every skin's base already includes, draws them in the reminders'
    place and look: each copy as a link with its day and its maker's public name, a line that a copy
    one objects to can be reported as inaccurate from its page (`specs/site/events.md`, Story 4), the
    reminder of the box, and two buttons posting to `<int:pk>/repeat-notice/` (the copy's id) with a
    safe `next`:
    "Forbid others to repeat" ticks the original's box and answers the notice, "Hide" only answers it.
    Anyone but the original's author gets a 404 there.
13. **The API**, `POST /api/v1/competitions/{id}/repeat`, calls `repeat.copy` with the token's member
    (contract below).
14. **An event tied to a virtual ride is repeated on the virtual ride page** (the sixth answer).
    `repeat.ride_of(event)` names the ride its page opens (`virtual_ride`) or the race it holds. For
    such an event every door -- the list's row, "Repeat" under its title, `?repeat=` and `?clone=`
    -- leads to `/<lang>/virtual-ride/?repeat=<event>&ride=<ride>&start=<time>`, the start being the
    copy's day (decision 2) at the ride's wall-clock at the event's place. The page
    (`trainer/static/trainer/virtual-ride/js/group-ride.js`) reads the ride
    (`GET /api/v1/virtual-ride/groups/{id}`), fills the gather form with its route, kind, mode, wind,
    start and finish, checkpoints, gaps and ghosts, sets the start, and ticks "Add it to the calendar
    as an event"; the Discord box stays as the member left it. "Gather" posts `/groups` under its own
    rules -- an hour between a host's rides, `live.MAX_WAITING`, rooms for organizers -- and sends the
    event's draft with `repeat`. `SubmitDraftView` keeps it when `repeat.may_repeat` allows: the draft
    takes the original's registration settings and categories in place of the page's, and the form
    opens as the full form's repeat (decision 8), the original's announcement and regulations files
    kept -- for someone else's event, what decision 16 leaves --, the page's track and picture taken.
    Saving names the original and passes decisions 5, 16 and 17.
    `repeat.copy` refuses such an event, so no door makes a copy that opens no ride while its text
    names the old one.
15. **The terms of use and the privacy policy.** `home/templates/home/terms_page.html` gets the
    spec's paragraph under "Events and content you publish", and `home/templates/home/privacy_page.html`
    one after "Content you publish" (FR-022), each a `blocktrans` of its own, so the paragraphs
    already translated keep their translations; the date at each page's top changes, as each page
    promises.
16. **Someone else's event** (the maintainer's review) is one the member may not edit. `repeat.copy`
    leaves out its `url_announcement`, `url_registration` and `url_regulations` and its
    `file_announcement` and `file_regulations`; sets `registration_enabled` false, the other
    registration settings and the categories coming as from one's own event, so turning registration
    on is one switch on the edit form for a member who may run it (`roles.PUBLISH_EVENTS`); sets the
    status to awaiting review, whoever the member is; and names the original in `repeated_from` --
    or the original's own `repeated_from` when it has one, which is how its maker's repeats of their
    copy name the same original. `may_repeat` lets nobody else repeat an event that names an original
    (decision 11). The card says what is left out, and that the description and the picture are the
    author's, to be checked. Its maker does not review it (the maintainer, 2026-12-08): any organizer
    approves any event (`roles.MODERATE_EVENTS`), so their own look would be a formality.
    `visibility.own_copy` keeps the copy out of its maker's queue and the count above their pages
    (`awaiting_review`), takes "Approve" and "Reject" off its page for them (`moderates`) and refuses
    both at the views; every other moderator sees it in the queue.
17. **A participant's day of copies** (the maintainer's review; the number agreed on 2026-12-08):
    `settings.REPEATS_PARTICIPANT_DAILY` (3, read from the environment as
    `EVENT_FILES_PARTICIPANT_DAILY_MB` is) caps the events a
    participant makes in any 24 hours that name an original -- their copies of other members' events
    and their repeats of such copies --, the file caps' window (`files.DAY`), so no midnight lets twice
    the number through. Past it the card and the API refuse, naming when the next is possible in
    `files.wait_text`'s words. An organizer is not counted, as with the file caps.
18. **The rule, told once** (the maintainer's review): `repeat_notices` also gives a signed-in member
    who has a public event others may repeat (decision 11), and no `repeat_rule` among
    `User.dismissed_hints` (the list the setup hints keep, issue #319), one reminder in the notices'
    place: other members may repeat their public events, unless forbidden on the event or for all of
    them. "Forbid for all my events" turns `forbid_repeats` on, "Let them repeat" only closes it; both add
    `repeat_rule` to the list, posting to `repeat-rule/` with a safe `next`. It is no setup hint: those
    stand one at a time under the menu (`cycling_site/setup_hints.py`), where it would hide the one a
    member needs. It shows from the first page an author opens once the release is live.
19. **The moderators' page** (the maintainer's review): `calendar_app/moderate.html` gives the card of
    an event that names an original -- awaiting review, or among the reported ones, which admins see
    -- a line "A repeat of <original> by <author>", the original as a link and its author by their
    public name; a report whose `reported_by` is the original's author says it is theirs. Nothing is
    stored for it.
20. **The mail** (the maintainer's review): `User.repeat_mail` (false), on the profile's form. When a
    copy of someone else's event is first published -- by `Competition.approve`, or the admin's status
    field, both through `Competition.save` (decision 16) --, and the original's author asked for mails
    and may open the copy, one mail goes once the
    approval is committed, in the author's language, through `send_mail` as the site's other mails go
    (the site's mailbox keeps a copy): the copy as a link, its day, its maker's public name, that a
    copy can be reported from its page, how to forbid repeats, and where in the profile the mails are
    turned off.

## Data model

A migration in `calendar_app` adds three fields to `Competition`, and one in `accounts` two to the
member, each with a default, so no row is rewritten and every event that exists stays open to
repeating, the maintainer's default:

- `Competition.repeat_forbidden`: boolean, false -- the author's box (decision 11).
- `Competition.repeated_from`: the other member's event the copy's content came from (decision 16);
  null for an event added through the form and for repeats of one's own events that name none, and
  set to null should that event's row ever go (it is soft-deleted otherwise, so it stays).
- `Competition.repeat_noticed`: boolean, false -- the original's author has answered the notice
  about this copy, or none is due (decision 12).
- `User.forbid_repeats`: boolean, false -- "Forbid others to repeat my events" (decision 11).
- `User.repeat_mail`: boolean, false -- "Mail me when someone repeats my event" (decision 20).

The reminder of the rule keeps its answer in `User.dismissed_hints`, which exists (decision 18).

`repeat.copy` writes one new `Competition` and its relations:

- **From an event the member may edit**: `title_*`, `description_*`, `preview_text_*`, `event_types`,
  `disciplines`, `location`, `url_announcement`, `url_registration`, `url_route`, `url_regulations`,
  `invite_only`, `repeat_forbidden`, `repeated_from`; the registration settings (the fields
  `_registration_initial` reads) and the `RegistrationCategory` rows not deleted (name, genders, birth
  bounds, laps, bib range, limit, order), as the form saves them for the same member; and
  `preview_image`, `file_announcement`, `file_regulations`, `file_route`, kept (decision 3).
- **From someone else's event** (decision 16): the same, save `url_announcement`, `url_registration`,
  `url_regulations`, `file_announcement` and `file_regulations`, which it leaves out, and
  `registration_enabled`, which it sets false; `repeated_from` names the original, or the original's
  own.
- **Set afresh**: `date_start`, `date_end` and the deadline (decision 2); `submitted_by` the member;
  `status`, `approved_by` and `approved_at` as the form sets them, a copy of someone else's event
  always awaiting review; `repeat_noticed` true where no notice is due (decision 12); `upload_token`
  by its default; `invite_key` by `Competition.save` for an invite-only copy;
  `registration_mode_locked` as the form sets it. The status history records the copy's "added" step
  through the model's own save (FR-EVT-007).
- **Never copied**: `url_results`, `file_results`, materials, comments, entries, favorites, reports,
  ratings, protocols, `is_top`, `is_hidden`, `virtual_ride`, `repeat_noticed`, the people let in.

## Design

1. `calendar_app/repeat.py` (new): `may_repeat(user, event)` -- who may edit the event, or a member
   from participant up on a public event whose box is not ticked; `choices(user)` -- the list
   (decision 1, at most five rows); `next_day(event, today)` (decision 2); `initial(event, user,
   day)` -- the full form's initial data; `copy(event, user, *, day, end=None)` -- the copy
   (decisions 3 to 5, 16 and 17), raising `RepeatRefused` with the reason and, for a duplicate, the
   event already there; `notices(user)`, `rule_reminder(user)` and `answer(copy, user, forbid)`
   (decisions 12 and 18); `ride_of(event)` (decision 14).
2. `calendar_app/share.py` (new): `chat_text(event, link)` (decision 9); the day's words taken out of
   `day_groups` into a helper both use.
3. `calendar_app/models.py` and its migration: the three fields; `Competition.approve`: the mail on
   commit (decision 20). `calendar_app/forms.py`: the box and its line. `calendar_app/files.py`: a
   file leaves the disk only when no event names it (decision 3). `accounts/models.py` and its
   migration: the two settings; the profile's form (`accounts/views.py`,
   `accounts/profile_edit.html`): both, each with its line. `cycling_site/settings/base.py`:
   `REPEATS_PARTICIPANT_DAILY` (decision 17).
4. `calendar_app/views.py`: `RepeatCompetitionView` at `<int:pk>/repeat/` (`competition_repeat`): GET
   draws the card when `may_repeat`, a 404 for an event the member may not open, a 403 for one they
   open but may not repeat; POST copies and redirects to the new event's page, or draws the card again
   with the refusal and the day chosen. `RepeatNoticeView` at `<int:pk>/repeat-notice/`
   (`competition_repeat_notice`, POST only); `RepeatRuleView` at `repeat-rule/`
   (`competition_repeat_rule`, POST only, decision 18). `SubmitCompetitionView`: the list (decision
   7) and the full form's repeat (decision 8) in place of `_clone_source`. The add and edit views save
   the box. `CompetitionDetailView`: `may_repeat` and the share text in the context. `SubmitDraftView`
   and `calendar_app/draft.py`: the draft's `repeat` (decision 14).
5. `cycling_site/context_processors.py`: `repeat_notices` -- the notices and the reminder of the rule
   --, listed in the settings' context processors.
6. Templates: `calendar_app/add.html` (new: the list and "New event"); `calendar_app/repeat.html` (new:
   the title, the place, the picture, the day and the time, what is and is not copied, whose the copy
   will be and who is told, the button, the link to the full form); `calendar_app/detail.html`
   ("Repeat" in place of "Clone" in #611's row under the title, the text on "Share");
   `calendar_app/submit.html` and the edit form (the box; for a repeat, the original's kept files and
   the hidden `repeat`); `cycling_site/templates/_moderation_banner.html` (the notice and the
   reminder of the rule); `cycling_site/templates/_share_button.html` (`data-share-text` and its
   "Text copied"); `calendar_app/moderate.html` (decision 19); the mail's text in
   `calendar_app/templates/calendar_app/mail/` (decision 20).
7. `cycling_site/static/js/cycling_site.js`: decision 10, for every share button.
8. `api/endpoints/competitions.py`: the endpoint, the fields and the filter below;
   `api/endpoints/cabinet.py`: the member's two settings.
9. `locale/{ru,kk,en}/LC_MESSAGES/django.po`: the new words, by the `translations` skill.
10. `specs/site/` in the same pull request: `events.md` (Story 1: the box among the form's fields, and
    scenario 5 becomes the repeat with the add page's list; a story for the notice; FR-EVT-002 says who
    repeats; FR-EVT-003 and FR-EVT-003a: a file leaves the disk when no event names it; the
    moderation page's line; Key Entities: the three fields; Edge Cases: the day and the files),
    `site-shell.md` (Story 4: the text and the device rule, for every share button), `accounts.md`
    (the two settings and the reminder of the rule), `api.md` (Story 1, item 2: the endpoint, the
    fields and the filter; the cabinet's settings), `operations.md` (`REPEATS_PARTICIPANT_DAILY`); in
    `events.md`, Story 1, scenario 6 also names the draft's `repeat`.
11. `trainer/static/trainer/virtual-ride/js/group-ride.js` and its words in
    `trainer/static/trainer/virtual-ride/text/`: the gather form filled for a repeat, with a line naming the
    event repeated (decision 14).
12. `home/templates/home/terms_page.html` and `home/templates/home/privacy_page.html`: decision 15.

## API contract

`POST /api/v1/competitions/{id}/repeat`, with a member's token.

- Body, every field optional: `date_start` (default: decision 2), `date_end` (default: the original's
  length kept); `start_time` once #614 has landed (default: the original's).
- 201: the new event, as `GET /competitions/{id}` gives it (`CompetitionDetailOut`).
- 404: no such event, a deleted one, or one the caller may not see (as `_require_visible_or_404`).
- 403: a caller below participant, or an event they see but may not repeat: someone else's whose box
  or whose author's setting forbids it, or that names an original (decisions 11 and 16).
- 409: the caller already has the event on that day (`existing_id` names it), or its place can no
  longer take an event, or the event is tied to a virtual ride (`virtual_ride_url` names the page it
  is repeated on, decision 14).
- 422: an end before the start; a participant's day of copies, with when the next is possible
  (decision 17).
- Publishing: as on the site (the second answer): a copy of one's own event as the form publishes it
  -- an organizer's at once, unless its geography still awaits approval; a participant's waits --,
  and a copy of someone else's event always waits (decision 16).

Beside it, every one optional, so older clients go on unchanged: `repeat_forbidden` in
`CompetitionIn` and `CompetitionPatchIn` (who may change the event changes it) and in
`CompetitionOut`; `repeated_from_id` in `CompetitionOut`, to whoever may read the copy; and
`repeated_from_ids` on `GET /competitions/`, as `organizer_ids` narrows it. `GET` and
`PATCH /api/v1/cabinet/repeats` read and write the member's `forbid_repeats` and `repeat_mail`;
`GET /api/v1/cabinet/repeat-notices` lists the notices of copies as the banner shows them, and
`POST /api/v1/cabinet/repeat-notices/{copy_id}` answers one, `{"forbid": true}` ticking the box too.

## The maintainer's answers and review (2026-12-07)

Every question is answered (the spec's Clarifications): the second by the site's rules, one module for both
(decision 13); the third by every share button (decision 10); the sixth by the virtual ride page (decision
14). On 2026-12-08 the maintainer answered two of the three points the pull request asked them to look at:
another moderator approves a copy of someone else's event, never its maker (decision 16), and three copies a
day will do (decision 17). The review's remarks are in decisions 3 and 4 (the files kept, not written
again), 11 (the profile's setting), 12 (no notice of a service account's events), 15 (the privacy policy),
16 (someone else's event: what it takes, its review, nobody else repeating it), 17 (a participant's day), 18
(the rule told once), 19 (the moderators' page) and 20 (the mail).

## Tests

Unit, `tests/test_quick_repeat.py` (new), each test named after the behaviour:

- the list: one row for the same title, place and weekday; deleted, hidden, rejected and others' events
  left out; at most five, newest first; a member with none gets the form; a draft, `?new=1`,
  `?repeat=` and a form with an error get the form;
- who: one's own event in any review state; someone else's public event; someone else's with its box
  ticked, or whose author's setting is on -- turned on after the event was published too --, refused,
  its author and an admin not, and open again once the setting is off; an event that names an
  original refused to everyone but who may edit it; someone else's hidden, invite-only or unapproved
  event a 404; a visitor sent to sign in; a guest sent to confirm their address, as the form does;
- the day: last week's to the coming weekday; an event already on the coming weekday to the one
  after; an original on today's weekday to today; a multi-day event's length; the deadline's
  wall-clock at a place whose zone is not the server's;
- the copy of one's own event: what it takes (fields, the box, its original if it names one,
  categories for an organizer and none for a participant, its files kept, a new token and invitation
  key; no results, materials, entries, top mark or virtual race); the status for an organizer, a
  participant and an organizer on a city awaiting approval; the new event's page after the card;
- the copy of someone else's event: no announcement, registration or regulations link or file; the
  route, the picture and the categories there, registration off; awaiting review for an organizer
  too, out of their queue and without "Approve" and "Reject" for them, approved by another
  moderator; its original named, and named again by its maker's repeat of it, which waits and is told
  of while the copy waits, and tells nobody once the copy is approved;
  the card's lines on what is left out and what to check;
- the files: a copy writes no file and counts against no cap; deleting the original leaves the copy's
  files, replacing the copy's route leaves the original's, and the last event to let a file go
  removes it from the disk; a copy made while the original is deleted names no file that is gone; a
  file missing from the disk left out and named;
- a participant's day: the fourth copy of other members' events within 24 hours refused, with when;
  their own repeats and an organizer's copies not counted; the API's 422;
- one copy per day: a second repeat onto the day refused, naming the first;
- the full form: the original's files kept unless removed or replaced; `?clone=` still opens it;
- the box: on the add and edit forms for every author, kept as left, carried by a copy of one's own
  event; a line in its place on a copy of someone else's event and while the author's setting is on;
- the profile: both settings off by default, saved from the form, read and written at
  `/cabinet/repeats`;
- the notice: shown to the original's author for a public copy made by someone else, three at a time,
  newest first, naming the copy, its day and its maker and saying it can be reported; nothing for a
  copy awaiting review, hidden or invite-only, for one's own copies, for a deleted original, or for a
  service account's event; "Hide" answers it; "Forbid others to repeat" ticks the box and answers it;
  anyone else's answer a 404; an unsafe `next` not followed;
- the reminder of the rule: shown once to a member with a public event others may repeat, not to one
  without; "Forbid for all my events" turns the setting on, "Let them repeat" only closes it; neither
  comes back;
- the moderation page: a copy's original and its author, awaiting review and reported; a report by
  the original's author marked;
- the mail: one, on approval, to an author who asked for it, in their language, naming the copy, its
  day, its maker and the ways to report, forbid and stop the mails; none to one who did not ask, to a
  service account, or for a copy its author may not open;
- the text: in ru, kk and en; with and without the start time; without a place; a stand-in venue named
  by its city; an invite-only event's invitation link;
- the API: 201 with the detail; 404; 403 for a ticked box, an author's setting and a copy of someone
  else's event; 409 with `existing_id`; 422; the site's publishing rule; `repeat_forbidden` written
  and read; `repeated_from_id`; `repeated_from_ids`;
- a virtual ride's event: every door leads to the virtual ride page with the ride, the event and the
  start; the API's 409; a draft with `repeat` takes the original's categories and files, names the
  original and refuses a second copy on the day, and someone else's event with its box ticked is
  refused there too; the copy opens its new ride and, an organizer's, holds its new race; the
  original's race keeps its riders and bibs;
- the terms of use and the privacy policy: each paragraph in ru, kk and en, and each page's date;
- the migrations: an event that exists is left open to repeating and names no original; a member
  that exists has both settings off;
- `tests/test_clone_competition.py` and `tests/test_share_button.py` updated to the decision and the
  answers: every share button on a computer copies, the event's its text, the others their link.

Browser, `tests/e2e/test_quick_repeat.py` (new), on every device of the suite and once per skin, the
controls found by role and name:

- on a phone: the calendar's "+", a row, the card's button -- three clicks and no key pressed -- and the
  new event's page with "Share" on the first screen; from an event's page, two clicks;
- "Share": on a phone the share sheet (a stand-in recording what it was handed) receives the text; on a
  computer, and on a phone with the share sheet taken away, the clipboard holds it and the button says
  "Text copied";
- someone else's ride: the card says what is left out and that the copy waits for review; an
  organizer approves it on the copy's page; the author's next page shows the notice, and "Forbid
  others to repeat" leaves the event with no "Repeat" for that member;
- the reminder of the rule: shown on an author's first page, gone after "Let them repeat";
- the list, the card, the notice and the reminder fit a phone's width without sideways scrolling,
  and every control answers a tap across 44 px;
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
calendar_app/models.py, migrations/           the three fields; the mail on approval
calendar_app/forms.py                         the box
calendar_app/files.py                         a file leaves the disk only when no event names it
calendar_app/views.py                         the card, the notice's answers, the add page, the forms
calendar_app/draft.py                         the draft's repeat
accounts/models.py, migrations/               the member's two settings
accounts/views.py, templates/accounts/profile_edit.html  the settings on the profile's form
cycling_site/settings/base.py                 REPEATS_PARTICIPANT_DAILY
trainer/static/trainer/virtual-ride/js/group-ride.js  the gather form filled for a repeat
trainer/static/trainer/virtual-ride/text/           its words
home/templates/home/terms_page.html           the paragraph and the date
home/templates/home/privacy_page.html         the paragraph and the date
calendar_app/urls.py                          <int:pk>/repeat/, <int:pk>/repeat-notice/, repeat-rule/
calendar_app/templates/calendar_app/          add.html and repeat.html (new); detail.html, the forms;
                                              moderate.html; mail/ (new)
cycling_site/context_processors.py            repeat_notices
cycling_site/templates/_moderation_banner.html  the notice, the reminder of the rule
cycling_site/templates/_share_button.html     data-share-text
cycling_site/static/js/cycling_site.js        the device rule, for every share button
api/endpoints/competitions.py                 POST /{id}/repeat, the fields, the filter
api/endpoints/cabinet.py                      GET and PATCH /cabinet/repeats, GET and POST /cabinet/repeat-notices
locale/{ru,kk,en}/LC_MESSAGES/django.po       the new words
specs/site/                                   events, site-shell, accounts, api, operations: kept true
tests/test_quick_repeat.py                    new
tests/e2e/test_quick_repeat.py                new
```

**Structure Decision**: the feature lives in `calendar_app`, beside the form it shortens; its notice
in the reminders every page already draws; its API operation in the competitions router.

## Order and dependencies

- #611 is merged (2026-12-07): it opens the event's page after saving and puts Edit and Clone under
  the title. This branch is rebased on it and turns Clone into Repeat.
- #614 adds the optional start time and a migration of its own. Whichever of the two lands second
  wires the time into the card, the text and the API's body, and numbers its migration after the
  other's.

## Cost and risks

- **Disk**: a repeat writes no bytes (decision 3). The risk moves to the paths that let a file go: one
  that forgot to ask whether another event names the file would break the copy, so every such path
  goes through `calendar_app/files.py`, and a test deletes and replaces on each side.
- **The device rule** relies on `(pointer: coarse)`. The suite's Pixel 7 and iPhone 15 emulate a touch
  screen; the first browser test confirms that before the rest is built on it. Every share button now
  copies on a computer, so a computer that had a share sheet (Windows, macOS) loses it there.
- **Repeating is open by default**: a copy of someone else's event waits for review, whoever makes it,
  and another moderator approves it, never its maker; a participant makes at most three a day, so the
  queue grows by what moderators can see. Its author is told, may report the copy, and may forbid
  further repeats on the event or for all their events.
- **The mail** is the site's first mail to a member about someone else's act; it goes only to who
  asked for it, once a copy, and the site's mailbox keeps a copy as of every mail it sends.
- **Virtual rides**: a copy's words are the ride page's, written for the new ride, so edits the author
  made to the original's text are not carried; the page's own rules may refuse the gathering, and
  then nothing is made. The change reaches into the virtual ride page's script.

## Complexity Tracking

- **VII**: the API does not repeat an event tied to a virtual ride; it names the page (decision 14).
  Why: the ride, its room, the event's words and its picture are made by the virtual ride page, the
  words in that page's own texts. Set aside, as the maintainer chose on 2026-12-07: the site gathering
  the ride and writing those words too, which keeps them twice (VIII).
