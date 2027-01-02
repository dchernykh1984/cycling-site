# Site Specification: Accounts, roles and the profile

**Status**: Baseline -- describes the site as it works today
**Verified against**: `main` on 2026-10-21; managing another member's registrations (issue #315) against branch `315-managing-registrations` on 2026-10-28, its card and banner against `353-event-assistant` on 2026-10-29; the role checks in one module
against branch `roles-in-one-module` on 2026-10-31; people without accounts and the privacy question (issue #438)
against branch `438-virtual-members` on 2026-11-05; changing the sign-in address and handing a person over
to a mentor against branch `profile-change-email` on 2026-11-12; the profile's name and its place in the menu against
branch feat/menu-my-account on 2026-11-21, on a desktop's row too against branch
menu-cabinet-desktop-deploy-schedule on 2026-11-22; the order of the profile's sections and its theme line against
branch cabinet-section-order on 2026-12-06; the cabinet's one card of people and one table of submissions against
branch cabinet-people-and-submissions on 2026-12-06; its folding sections against branch feat/cabinet-sections-fold on
2026-12-07; the settings on repeating one's events (issue #613) against branch 613-quick-repeat on 2026-12-08; a member
deleting their own account against branch feat/delete-own-account on 2026-12-29
**Code**: `accounts/` (models, roles, views, adapters, access, signals, managing),
`accounts/templatetags/roles.py`, `cycling_site/templates/allauth/`, `accounts/deletion.py`,
`api/endpoints/managing.py`, `accounts/virtual_members.py`, `accounts/transfers.py`, `accounts/forms.py`,
`accounts/middleware.py`, `api/endpoints/virtual_members.py`, `trainer/services.py`, `trainer/sending.py`,
`trainer/limits.py`, `trainer/tracks.py`, `accounts/cabinet.py`, `accounts/templatetags/cabinet.py`,
`api/endpoints/cabinet.py`
**Tests**: `accounts/tests.py`, `tests/test_role_request.py`, `tests/test_user_display.py`, `tests/test_profile_name.py`,
`tests/test_menu_profile_link.py`, `tests/e2e/test_menu_profile.py`,
`tests/test_oauth_callback.py`, `tests/test_save_filter_preferences.py`, `tests/test_skin_choice.py`,
`tests/e2e/test_api_token_profile.py`, `tests/e2e/test_profile_preferences.py`, `tests/e2e/test_signin_connect.py`,
`tests/test_signin_kept_data.py`, `tests/test_services_api.py`, `tests/test_virtual_ride_strava.py`,
`tests/test_services_sending.py`, `tests/test_ride_tracks.py`,
`tests/e2e/test_theme_choice.py`, `tests/test_virtual_ride_api.py`, `tests/e2e/test_virtual_ride.py`,
`tests/test_virtual_ride_intervals.py`,
`tests/test_virtual_ride_workouts.py`, `tests/e2e/test_virtual_ride_workouts.py`,
`tests/test_managing.py`, `tests/test_managing_api.py`, `tests/e2e/test_managing.py`, `tests/test_signing_out.py`,
`tests/test_roles.py`, `tests/test_role_matrix.py`, `tests/test_virtual_members.py`,
`tests/test_privacy_consent.py`, `tests/e2e/test_virtual_members.py`, `tests/e2e/test_privacy_consent.py`,
`tests/test_virtual_member_transfer.py`, `tests/e2e/test_virtual_member_transfer.py`,
`tests/test_change_email.py`, `tests/e2e/test_change_email.py`, `tests/e2e/test_role_ladder.py`,
`tests/test_sign_in_limits.py`, `tests/test_admin_sign_in.py`, `tests/test_account_mail_safety.py`,
`tests/test_account_mail_language.py`, `tests/test_signup_goes_back.py`, `tests/test_sign_in_kept.py`, `tests/test_profile_sections.py`, `tests/test_cabinet_sections.py`,
`tests/e2e/test_cabinet_sections.py`, `tests/test_quick_repeat.py`, `tests/e2e/test_quick_repeat.py`,
`tests/test_account_deletion.py`, `tests/e2e/test_account_deletion.py`, `tests/e2e/test_password_eye.py`
**Related**: [setup hints](site-shell.md), [skins](skins.md), [registrations](registrations.md), [ratings](ratings.md) (the agents' service account, marked by an owner)

## Overview

Anyone can read the site. Signing in -- by e-mail and password, or with Google, GitHub or Strava
-- makes a member, whose rights grow along a ladder of five roles. The profile is the member's
cabinet: their data for race registration, their events and registrations, the defaults the
calendar opens with, their skin, their API token, and the ways to reach the site's owners.
Russian and Kazakh call the page so -- "Lichnyi kabinet", "Zheke kabinet" -- in the menu, in its heading,
in every hint and button that sends a member there and in the privacy policy's lines on where a member
changes what is kept; English keeps "Profile", as its hints do. What
speaks of the profile's data ("Edit profile", "complete your profile to register") keeps the word in
every language. A member opens the page from the menu's link right before Search, the menu's last, on
a phone and on a desktop, and from their menu at the right ([site shell](site-shell.md)).

## User Scenarios

### Story 1 -- Join and confirm (P1)

A visitor signs up with an e-mail and a password, or through a provider, and can use the site at
once; confirming the address unlocks everything that writes.

1. **Given** a visitor signs up with an e-mail, **When** the form is sent, **Then** they are signed
   in as a **guest** and a confirmation mail is sent.
2. **Given** the address is already registered, **When** someone signs up with it, **Then** the
   form says the address is taken and no second account is made. With optional confirmation allauth
   cannot hide it: a new address signs the visitor in at once, a taken one cannot. The maintainer
   kept it so on 2026-11-20: hiding it would add a step to every sign-up and still leave a check in
   two steps. Signing in and asking for a password reset answer a taken address and a free one alike.
3. **Given** a guest confirms their address -- on the mail's page, which names it once --, **Then** they become a **participant**; a higher role
   is never lowered by a confirmation. The mail's link leads on to the page the sign-up was begun from -- a race's entry, the
   app waiting to be allowed --, on whatever device it is opened and in a mail asked for again too (maintainer, 2026-12-24);
   with no such page, home. The menu's and the hint's "Create account" keep the page they are pressed on, as "Log in" does.
4. **Given** a provider returns a verified e-mail, **Then** the member becomes a participant at
   once; an unverified or missing e-mail leaves them a guest, and the address -- typed on the form that asks for it
   when the provider gives none, as Strava -- gets the confirmation mail of 1, leading back as in 3 (2026-12-26).
   Google signs nobody in from a browser built into another app, a chat's: there the sign-in and the sign-up pages say
   so over the providers' buttons, and the profile over Google's "Connect" (2027-01-02; `tests/test_signup_page.py`).
5. **Given** a guest asks for the confirmation again, **Then** one mail goes out at most once a
   minute, to the address the profile shows even if a provider gave several (2026-12-27); a guest with no address, whom a
   provider gave none, is offered "Add email" in its place (2026-12-27; `accounts/0038` took out the empty ones the button had
   left on file); a failed send frees the slot again. The desktop app's allow page asks for it itself, with the same
   button and the profile's "Change email" beside it, and the mail to either address leads back to it (2027-01-02;
   `specs/618-desktop-client/` FR-DSK-010); other pages that wait for a confirmed address send to the profile. A mail that cannot be sent stops neither the sign-up nor a change of the
   address (Story 3.6): the page says it did not go, and it can be asked for again (2026-12-27).
6. **Given** a visitor signs up with an e-mail (issue #438), **Then** the form asks last "I agree
   with the privacy policy", the policy opening in a tab of its own, and says under the box that
   without the yes there is no signing up; without the tick no account is made, and with it the
   account keeps when it was given (`privacy_accepted_at`).
7. **Given** a provider makes a new account, **Then** no form asked the question, so its first
   sign-in opens a page asking it, with the same line under the box, before any other page
   (`accounts.middleware`), and the page asked for opens after the answer; the policy, the terms,
   signing out, the API, the admin and files stay open meanwhile. Whoever does not agree goes no
   further: the page offers to delete the account instead (FR-ACC-023), and no other way. Members from before the
   question are never asked.

### Story 2 -- Keep the data registration needs (P1)

1. **Given** a member edits their profile, **Then** first and last name, gender, birth date, team,
   city, Strava link and sports achievements (a rank or category, or the like, in their own words) are
   saved and shown on the profile. No registration form takes the achievements (the maintainer,
   2026-11-06).
2. **Given** a member signed up with Strava, **Then** their Strava profile link is filled from the
   athlete id, unless they already set one.
3. **Given** a date of birth to enter -- the member's own, a person's without an account, the card's span of
   dates -- **Then** it is typed as DD.MM.YYYY in every language: the dots come as the digits are typed, a dot,
   slash, dash, comma or space between the parts is taken, and so is ISO. A "Calendar" button beside the field
   opens the browser's calendar on the date typed and writes the date picked back. A date that cannot be read,
   or one before 1900 or after today, is named under the field in the page's language when the reader leaves
   it, the form waits for it, and the server refuses it in the same words (the coaches through the maintainer,
   2026-11-26: typing into the browser's date field failed for many, and its calendar opened on this month).
4. **Given** a signed-in member, their address confirmed or not, **When** they press "Delete account" across from
   "Edit profile", **Then** a page says what goes with the account and what stays, and asks for the password -- or,
   of an account that has none, for a tick -- before the account is deleted at once: the member is signed out and
   told so on the home page. "Cancel" leads back to the profile (FR-ACC-023; the maintainer, 2026-12-29).

### Story 3 -- Sign-in methods and connected services (P2)

1. **Given** a member opens the profile, **Then** its main block offers, beside the address, changing
   it and the password -- "set" for a member without one; a member without an address is asked to add
   one first (the maintainer, 2026-12-05) --, and one card, "Connected services", connects every service
   the site works with (the maintainer, 2026-12-05: two places to connect them confused members): every
   configured sign-in provider (in settings order), then intervals.icu for a confirmed member where the
   site offers it, each connected or not, each with a line saying what connecting it gives -- signing in;
   Strava's also the virtual rides sent there and the live segments (FR-ACC-007); intervals.icu's the
   workouts planned there on the virtual ride and the rides sent there (FR-ACC-015). Connecting is one
   button a service, disconnecting one more, with no settings besides. A Strava sign-in from before its
   connection took the rides says they are not sent and offers connecting it again. intervals.icu's
   button opens the field for the member's own API key; the others go to the service's own page. Through
   the API (`tests/test_services_api.py`) `GET /api/v1/services/` reads the card as the profile shows it --
   the providers with whose each linked account is, Strava's `rides`, intervals.icu, `can_disconnect`, the
   services `connected` as the card's header counts them --
   and `DELETE /api/v1/services/accounts/{id}` takes a linked sign-in back as the card's button does: 409
   while it is the member's only way in, 404 for one not theirs, Strava's taking its grant with it.
   A linked account is named -- allauth's own word for it (Google's address, GitHub's login), a
   Strava athlete's first and last name -- with a link to its page at the provider, and a
   "Disconnect" button of its own takes it back on the spot (allauth's form and checks, without its
   page of radio buttons). A provider not connected is connected straight from the card, back to it
   afterwards, with a line saying that the account signed in on the provider's site in this browser
   is the one linked; Strava is asked to show its page every time (`approval_prompt=force`,
   `SOCIALACCOUNT_CONNECT_AUTH_PARAMS`), since its default sends an athlete who allowed the site
   before straight back -- someone else's too -- unseen. The message after connecting names the
   account and the way back, in the language of the page it returns to (the maintainer,
   2026-12-03: a member linked someone else's Strava, removed it and got it again each time).
2. **Given** a member tries to disconnect their last way in, **Then** it is refused: a password
   counts only together with an e-mail address, and each linked account is a way in of its own --
   two of one provider too, either of which may go while the other stays. The card says so in words
   in place of the button.
3. **Given** a provider callback, **Then** the address sent to and received from the provider has
   no language prefix, whatever language the sign-in started from; what follows it -- the form that asks for an
   address, the mail, the messages, the page of a sign-in cancelled or failed -- is in the language of the page it
   leads back to, else of the page it began on, as the provider's "Continue" page before it is (2026-12-27).
4. **Given** a member signs in on a page in one language without a page to return to,
   **Then** they land on the home page in that language, not in the one their browser asks for;
   a reader who chose a language -- in their profile or with the language buttons -- lands in that
   one, as on any address without a language.
5. **Given** a member signs out, **Then** they stay on the page they were on; a page a guest may
   not open -- one that asks to sign in, refuses or is not found, such as the profile, an
   organizer's tools or their own event under review -- gives way to the home page in the page's
   language, whatever a profile or the language cookie names: signed out, the reader is a guest,
   and the profile no longer speaks for them (`cycling_site.middleware.SignedOutMiddleware`).
6. **Given** a member with an address opens the profile, **Then** a button beside the address opens
   its change: the new address is sent a link and replaces the old one only once confirmed. Until
   then a confirmed old address still signs in and the change can be cancelled, while an unconfirmed
   one -- a guest's, every one if a provider gave several (2026-12-27) -- is dropped at once: the profile shows the
   address waiting, marked so, and the button stays; a link sent for a change asked for
   again confirms nothing; an address another account has confirmed is never taken over, and a guest
   who confirms the new one becomes a participant.
7. **Given** a member asks for a password reset, **Then** the link mailed to them works for an hour, and the page
   that says the password is changed has a button to log in (the maintainer, 2026-12-24). The reset ends what was
   connected before it, as it ends the browsers' sessions: the API token, the desktop app on every computer, the
   tracker's phones; the page says so to a member who had any. A phone signed in again gets its key for an entry
   again, unless it had been taken back by hand. A password changed by a member who knows it leaves them. A reset's
   mail that cannot be sent is said on the page, which stays for another try, in the same words for an address without
   an account (2026-12-27). Asked for from a sign-in some page needed, the reset keeps that page, as a sign-up does: its
   mail's link leads, once the new password is set, to the sign-in and from it back there -- a race's entry, the app
   waiting to be allowed (2027-01-02, `tests/test_signup_goes_back.py`).
   **Given** a password is changed, set or reset, or an address changed or removed, **Then** the member
   is told by mail -- of an address change, at the old address -- with the visitor's address, browser and
   time; a notice that cannot be sent does not stop the change (2026-12-27). A service connected or disconnected
   is not mailed: the member did it on their own profile (the maintainer, 2026-12-05).
8. **Given** the site mails a member about the account they are signed in as, or have just signed up,
   **Then** the mail is in the language of their profile, else of the page. **Given** a mail anybody
   could cause about anybody's address -- a reset asked for without signing in and its notice, a
   reset for an address without an account, the notice of an address change confirmed through a link
   opened signed out --, **Then** it comes in every language of the site, one after another, each
   part's links opening the page in its own language.

### Story 4 -- The role ladder (P2)

1. **Given** a participant opens the profile, **Then** they see all five roles weakest first,
   their own in bold, and a button to ask for another one (higher or lower); a guest sees the
   ladder without the button. Each role is named for what it is on this site -- Guest, Participant,
   Event organizer, Site administrator, Site owner -- with a line on what it may do
   (`accounts.roles.DESCRIPTIONS`; maintainer, 2026-11-12: a parent asked for the owner's role to
   look after a child's account). The name is in the page's text colour, the line below it smaller
   and muted, so the two never read alike.
2. **Given** a member asks for a role, **Then** the page offers every other role with the same line,
   a reason is required, the owners get a mail (in English whatever the page language), nothing is
   granted, and further requests wait a minute.

### Story 5 -- Reach the owners (P3)

1. **Given** a participant writes to the owners, **Then** the message (required, up to 5000
   characters; subject up to 200, newlines collapsed) is mailed to the owners' mailbox in English;
   a second message within a minute is refused with a countdown on the button; a mail-server
   failure is logged, shows a message, and frees the slot.
2. **Given** a guest or a visitor, **Then** the contact form is not offered.

### Story 6 -- Defaults, skin and API (P3)

1. **Given** a member saves preferred locations, directions/disciplines and event types, **Then**
   the calendar, list and map open with them; clearing a picker clears that preference. The places
   are kept as the calendar's filter sends them, a level whole under the one above left out, at
   most 100 below the countries (the form says so past it), and the profile names five of the
   places and five of the sports and counts the rest (the maintainer, 2026-12-04: a few hundred
   places stretched the profile and broke the calendar).
2. **Given** "always save the filter" is on, **Then** a filter changed on a calendar page is saved
   as the preference straight away instead of offering a save button, and "Reset" saves the cleared
   filter before the page leaves (three seconds at most), so the old one cannot stay behind.
3. **Given** a participant or higher, **Then** the profile shows an API section where a token can
   be generated; regenerating invalidates the old one; guests get no API section.
4. **Given** a member picks a skin, **Then** it is kept in their profile (see [skins](skins.md)).
5. **Given** a member has finished rides on the virtual ride page, **Then** the profile shows their
   totals, the latest rides and the way to Training's Records (issue #712, FR-712-082), where their best time per
   route with attempts -- every whole lap ridden on the route, two in one ride two attempts
   (the maintainer, 2026-12-14) --, peak power over 5, 10 and 30 s, 1, 2, 3, 4, 5, 8, 10, 15, 20,
   30 and 60 min (the maintainer, 2026-12-18: the lengths interval sessions are made of; 4 and 15 min, 2026-12-19;
   rides saved before them given theirs from their tracks by `manage.py peaks_from_tracks`, and those whose page
   counted an hour's seconds short of 3600 their hour, issue #827), a race's cool-down in them
   as in the totals (the maintainer, 2026-12-31; the races saved before given theirs by `manage.py
   cooldowns_from_tracks`) and a ride whose power its rider or their mentor counts no more left out of them (FR-712-083)
   are. No top speed is
   shown, which a second of a steep descent makes and says nothing of the rider (the maintainer, 2026-12-13; the ride
   page's own records keep it). The latest rides are each named by what it was -- a race, a workout, a free ride, or its group's kind: a ride
   together, a group race, a time trial, an event's race with the event's title in quotes; demo rides are listed
   but never count, in the totals either (the maintainer, 2026-12-09: their kilometres were not ridden), a ride
   with wind is marked "wind" and sets a best time only in a wind of up to 10 m/s, and a ride from further on says the kilometre it
   started at, a race the kilometres of its cool-down beside its own ([site shell](site-shell.md), `tests/test_virtual_ride_kinds.py`, `tests/test_virtual_ride_api.py`). The card
   lists the latest five; past them "All rides" opens every ride on a page of its own
   (`/<lang>/accounts/profile/virtual-rides/`), twenty a page, newest first, each row as the card draws it (the
   maintainer, 2026-12-08; `tests/test_virtual_ride_api.py`, `tests/e2e/test_virtual_ride.py`). A row of a ride
   whose track is kept ends with "Download file" beside its services' links (the maintainer, 2026-12-14): the file
   Strava and intervals.icu get of it, from `GET /api/v1/virtual-ride/rides/{id}/file`; a ride in demo mode or saved
   without a track has none (`tests/test_virtual_ride_file.py`). Its "Route" field
   finds a ride by the name it was saved with (its route's id when it has none) and its route's names in every
   language of the maps (`trainer.records.route_names`), in either script, every word typed found in them ("med"
   finds Medeu written in Cyrillic); demo rides are left out until "Show demo rides" is ticked, which sends the form,
   and the pager's links keep both. An empty page says why: no rides yet, beside "Ride"; only demo rides behind the
   box; or nothing found for the route typed. The API finds and leaves out the same way (`q`, `demo=false`). An
   unconfirmed account, which has no card, is sent from that page to confirm its address.
5a. **Given** a member let the virtual ride's desktop app ride for them (issue #618), **Then** the "Virtual rides" card
   lists each computer's app -- its name, when it was allowed and last used -- with "Revoke", a POST that stops it at
   once, and links to the app's downloads (`DESKTOP_RELEASES_URL`), what it gives over the page in a line, here and
   over the ride (the maintainer, 2026-12-26), the reader's system and processor and the
   release's file for them named under the link, as under the virtual ride page's own (the maintainer, 2026-12-25: most
   people do not know which processor they have; `static/trainer/app-platform.js`, `tests/e2e/test_app_platform.py`):
   what the browser tells -- where it keeps the processor to itself, the file for each --, a Mac's by its macOS too
   (issue #833): one older than the app's engine takes has a file made for it with an Intel processor, with an Apple
   chip it is to be updated, and where the browser tells neither, all three files are named, each with its Mac, and
   where a Mac says which it is; a system the app has no file for, as a phone's, said not to be supported yet -- a
   phone's and a tablet's on this card alone: over the ride, which works there, it read as the ride's own (riders'
   letters, 2026-12-26) --, one the browser does not name left out -- its room kept until its words come, on either
   page: nothing under it moves; the API lists and revokes them as well
   ([api](api.md) Story 1, 7a, `tests/test_virtual_ride_app_tokens.py`).
5b. **Given** a member whose phones send their tracks for their entries (issue #447), **Then** a "Tracker phones"
   card after the virtual rides lists each -- the event, when it was allowed and last used -- with "Revoke", a POST
   that stops it at once; the API lists and revokes them as well ([tracking](tracking.md) Story 2).
6. **Given** Strava or intervals.icu connected on the "Connected services" card (issue #471), **Then**
   every ride the member saves goes there: no box turns it off (the maintainer, 2026-12-05) -- the member
   connects a service when and as they need it; Strava's boxes, which members of before had all left on,
   went with intervals.icu's. The rides saved before it was connected go there too: the site sends what waits for
   a service itself (`trainer/sending.py`, `tests/test_services_sending.py`; the maintainer, 2026-12-05).
   - Not connected yet, the service's line on the card says how many rides go there once it is.
   - Connected, a thread in the site's process (started by gunicorn, `gunicorn.conf.py`) sends the rides that wait
     for it every `SERVICES_SEND_EVERY_S`, and at once on connecting or "Send again", newest first: those saved
     before, those it refused -- tried `SERVICES_SEND_RETRIES` times more, each a round after the last, then only
     by "Send again", which connecting the service also counts as -- and those its limits held back. A ride saved
     in the last two minutes is its saving request's to send. A ride the service has, or a Strava account the
     member connected before had, is never sent again: a round checks each ride again before sending it, and an
     upload takes its ride in one statement -- Strava's record turned to processing, intervals.icu's to sending.
     A resend spends a try whatever comes of it, Strava mostly refusing later, in its answer to how the upload
     went; intervals.icu's asking to wait spends none. A Strava upload keeps the athlete it went to and is asked
     about with that athlete's grant only: one still processing when the member comes to another Strava account,
     however they come to it, stays the first account's. A ride goes in the language of the page it was saved on
     (`VirtualRide.language`; a profile's own choice still first). The queue is the database itself, so the
     nightly restart loses nothing; an upload a restart cut off, one Strava no longer knows and one it said
     nothing of for a day are sent again, Strava naming the copy it has. A round runs under a Postgres lock, so
     two workers never send together; a failing round or track file mails the admins once an hour for its kind.
     The results' "Send again" for one ride gives it its tries anew, so a ride answered "queued" does go.
   - A service the site does not offer now -- its key gone from the settings -- is left alone by the rounds: its
     connections are kept for when the key is back.
   - The line says how many rides wait and how many it refused, with a small "Send again" beside them. Past
     `STRAVA_LIMIT_SHARE` of any of Strava's request limits -- the overall one and the read one, a quarter of an
     hour's and a day's, as its answers report them -- the rides' sending, uploads and the questions how they
     went, waits until that window starts anew (`trainer/limits.py`): the rest stays for signing in with Strava
     and the live segments. The line then says until when -- with its day when that is not today: a day's limit
     ends at midnight UTC -- and offers no button. intervals.icu's "too many requests" holds its rides back until
     the next round.
   - Through the API, `GET /api/v1/virtual-ride/services` gives each service's `on_connect`, `waiting`,
     `failed` and `paused_until`; `POST /api/v1/virtual-ride/services/{service}/resend` is "Send again" (409
     for a service not connected, 429 a second time within a minute); a ride that waits answers `queued`, with
     `resume_at` when its limits say.
   - A recent ride on the "Virtual rides" card links to its activity on each service that has it.
   - Once intervals.icu is connected, the workouts planned there for today and the next seven days
     are offered on the virtual ride's plan screen and ridden by their power ([site shell](site-shell.md)).
7. **Given** a member -- a guest too -- taps a section's header in the cabinet, **Then** the section folds or
   opens, and their account keeps it so: another browser, another day shows it the same (FR-ACC-020).
8. **Given** a member, **Then** the profile's form has "Repeating your events" with two settings, both off by
   default: "Forbid others to repeat my events" -- on, other members repeat none of their events, those already
   published included, and an event's form shows a line in place of its box -- and "Mail me when someone repeats
   my event" (FR-ACC-021, [events](events.md)).
9. **Given** a member with a public event others may repeat, **When** they open a page and have not been told,
   **Then** the reminders' banner says once that other members may repeat their public events, with "Forbid for
   all my events", which turns the setting on, and "Let them repeat"; either ends it (FR-ACC-021).

### Story 7 -- Manage another member's registrations, photos and training (P2)

A coach, a parent or a team captain looks after other members' registrations and race photos, with
their consent. Not a role: a link between two accounts (issue #315; the decisions are in
`specs/315-managing-registrations/spec.md`).

1. **Given** a confirmed member, **Then** the profile shows one card, "Managing registrations,
   photos and training", of the people whose registrations and photos the member handles -- members with an account
   and the people without one (story 8) in one list, each marked "With an account" or "Without an
   account" (the maintainer, 2026-12-06) -- and after it, only while anybody manages the member or asks
   to, a small card "Who may manage my registrations, photos and training" (Training, issue #712: a mentor plans the
   member's workouts and sees their progress and records; the mentors from before Training are named once, beside
   them and on Training, until closed in either place); nothing names a role. The card's two
   buttons are the two ways in: "Create link" and "Add a person". While nobody manages the member the card says that
   the link for it comes from their mentor (the maintainer, 2026-12-26).
2. **Given** "Create link", **Then** the member (the manager) gets a link with a key, valid for 30
   days, with the site's share button; "New link" makes the old one stop working and "Delete link"
   removes it; neither, nor its running out, rejects a request waiting. A link run out says when.
   A member with no first and last name in the profile is asked for them first: whoever opens the
   link has to see who asks.
3. **Given** someone opens the link, **Then** a visitor signs in first and comes back, and an
   unconfirmed account is told, on the page, to confirm the address and open the link again (sent
   away to the profile, it would lose the link); the page names the manager, what they may do
   (register the member, change and cancel their registrations, see their race photos and mark
   them) and what they will see (last name, first name, date of birth, gender, city, team, and the
   Strava link an event's form may take -- not the e-mail), and asks by an "Allow" button. Opening
   it grants nothing. A key that is not valid or ran out: a 404 saying so; one's own link, a
   manager already, a request already waiting: a plain message.
4. **Given** "Allow", **Then** the request waits at the top of the manager's list, under a line "Waiting for
   your answer", marked "Waiting for confirmation", with the member's last name, first name, team and year of
   birth -- nothing more, not even in the page's markup; the manager accepts or rejects each, or all at once. A
   rejected request disappears and may be sent again. The member sees it waiting, with "Withdraw".
   While any request waits, every page shows the manager a banner under the menu, beside the
   moderation queue's ("Waiting for your answer", the count, "Answer"), whose button opens the
   list on the profile (`#managing-waiting`); it goes when the last one is accepted or rejected.
5. **Given** an accepted link, **Then** the manager sees the member's last name, first name, date
   of birth, gender, city and team, and acts for them in registrations
   ([registrations](registrations.md)) and race photos ([event photos](event-photos.md)); never on
   the profile.
6. **Given** either side removes the other, **Then** nothing is left: the former manager sees and
   may do nothing of the member's; the registrations they submitted stay the member's.
7. Rights never pass along a chain (A manages B and B manages C: A has nothing of C's); two members
   may manage each other; nobody manages themselves. No mail is sent anywhere in this.

### Story 8 -- People without an account (P2)

A coach or a parent enters people who have no account -- the children of a section, a family -- for
races and looks after their race photos (issue #438). They exist only in the member's profile and in
`/api/v1/virtual-members/`, and never become an account by themselves: a person may be handed over to
an account of their own, or to another mentor, staying without one (8 and 9 below).

1. **Given** a confirmed member, **Then** the people without an account are in the managing card's one
   list (story 7, the maintainer, 2026-12-06), marked "Without an account"; the card folds by its
   header as every section of the cabinet does, the account keeping the fold, and opens again for a link
   into it (FR-ACC-020). Its filters are folded until the member opens them, their header counting those
   in force.
2. **Given** the member has not given their word, **Then** "Add a person" opens what it is for and the
   button "I am authorized to handle their personal data", not the form; the word is given once, by
   the button or through the API, is never taken back, and brings the member back to the form, open.
   A role that may add nobody (a guest) cannot give it. The link and the list need no word.
3. **Given** the word, **Then** the card counts the people added -- against the limit, where the role
   has one: an admin or an owner adds any number, an organizer 1000, a participant 100
   (`roles.virtual_members_limit`) -- lists them with "Edit" and "Delete", and has a form to add one
   more, folded under its button "Add a person" and open again when sent back with a mistake: last
   name, first name, gender, date of birth, team, city, Strava link, sports achievements; a person
   added is where the page comes back. The same names and date of birth (letters' case aside) are
   refused as a person added already. With every place taken the button gives way to a line saying so.
4. **Given** anybody in the list, **Then** filters narrow it: a last or first name typed in any
   script, a team, the kind (with an account or without), and a span of dates of birth from and to,
   which leaves out a request waiting (it shows its year alone); a line counts those shown.
5. **Given** the API (`/api/v1/virtual-members/`), **Then** a member lists the people with their
   word, limit and room, gives the word, adds up to 1000 people a request -- whole or not at all,
   each row's mistakes named, somebody added already left as they are, `dry_run` saving nothing --
   and changes or deletes one. The `virtual-members` skill tells an agent how to add a list.
6. **Given** a person is deleted, **Then** their entries in races that have not started are cancelled
   and the others -- past races, a race run today, a stage race under way -- stay, with the names they
   were made with; a member's account deleted cancels their own entries by the same rule and takes
   the people they added with it. Changing a person changes their entries from then on, never one made already.
7. **Given** a person added, **Then** the member enters them for races ([registrations](registrations.md))
   and looks after their photos and names their bib ([event photos](event-photos.md)), as for a
   member they manage.
8. **Given** a person who has an account of their own (maintainer, 2026-11-06), **Then** the member
   hands them over: "Hand over to the owner" by the person makes a link to send -- one per person, a new
   one, of either kind, stops the old and drops a request waiting, it lasts a week and takes one request.
   A live link is named for whom it is -- the owner or a mentor --, and while it is live the two buttons
   give way to "Cancel the link", which takes it back (it stops working) and brings them back; a request
   waiting is answered instead. The account that opens
   it signed in sees who hands whom over and the names, not the values, of its empty profile fields
   that get filled, may tick -- unticked at first -- to let the member go on managing its registrations
   and photos, and asks by a button; the member's own link, or an account whose address is not
   confirmed, is told why it cannot. Nothing moves until the member confirms in the card ("Confirm",
   or "Reject", which drops the request with its link). Then the person's entries go to the account --
   an event both were entered for keeps both entries --, so do their named bibs (a number the account
   named at the same event once, a different one as a second), the account's empty profile fields
   are filled from the person, the box ticked makes the member its manager, and the person leaves the
   member's list. An account may take over several people, from several members.
9. **Given** a person who is to stay without an account but go to another coach or a parent
   (maintainer, 2026-11-12), **Then** "Hand over to a mentor" makes a link of the same kind. The member
   who opens it signed in sees who hands whom over -- the names alone, as for the owner: nothing of the
   person's data before the member confirms --, gives their word about such people's data on the page
   where they have not given it yet, and asks by "Accept"; a full list or a person already in it (the
   same names and date of birth) is told why it
   cannot. Once the member confirms, the person -- with their entries and named bibs, which stay theirs --
   is in the mentor's list instead, and the mentor enters them, looks after their photos and sees the
   invite-only events they are entered for; nothing of the mentor's own profile changes. A mentor whose
   list filled up, or came to hold the person, since asking is refused at the confirmation, and the
   request stays to be rejected. Through the API, `POST /{id}/transfer?to=mentor` makes the link,
   `DELETE /{id}/transfer` takes back one nobody has asked through, the claim takes the word given before
   (`POST /consent`, else 403), and each link says what it is for (`to`).

### Edge Cases

- An unverified member (guest) can open the profile, but sees a minimal cabinet: profile data with the
  account's deletion, the confirmation block, the card of connected services and the role ladder (without the
  request button); the theme line and the contact, registrations, race photos, virtual ride, managing, submissions
  and API sections are hidden.
- The managing card shows each person and each request as a line of a list, their details under the name and
  their buttons below, at every width: the profile's column is too narrow for a table's columns even on a
  desktop.
- Anything that writes -- submitting, registering, commenting, contacting the owners, the API --
  sends a guest to their profile with a message asking to confirm the address.
- A member's public name never exposes their e-mail; where a name is shown to them (the sign-in
  greeting) it is the profile name, then the sign-in address, then the username.

## Functional Requirements

- **FR-ACC-001**: Roles, weakest first: guest, participant, organizer, admin, owner. A new account
  is a guest. An owner is always staff and superuser, and neither once given a lower role. A role can do everything
  the roles below it
  can: a right is granted to a role and every role above it ("admin and above"), never to one role
  alone, so whatever admins see, owners see too.
  - Every role check asks `accounts/roles.py`: `at_least`, where a superuser holds every role, or
    `role_at_least`, the role alone. A rule checked in more than one place has a name there
    (`MODERATE_EVENTS`, `MANAGE_NEWS`, `APPROVE_PLACES`, ...), so one line moves it; templates ask
    the same through `{% load roles %}`, naming the constant (`ROLES.MODERATE_EVENTS`), and a query
    of the members who hold a role through `holding` (the team on the statistics page). Whose an
    object is stays with the object's area (`calendar_app/visibility.py`,
    `assistant/conversations.py`).
  - `tests/test_role_matrix.py` pins what a visitor, a guest, each role and a superuser whose role
    was never set may do; `tests/test_roles.py` refuses a role compared anywhere else, except in a
    designer's skin, whose templates are its designers' (the orange skin's home page still asks
    `request.user.role == 'owner'` itself).
- **FR-ACC-002**: A guest becomes a participant when an e-mail is confirmed or a provider returns a
  verified e-mail. No other role is granted automatically.
- **FR-ACC-003**: Only organizer and above assign roles, and only up to their own rank; the
  participant role is assigned by hand only by admin and above; a superuser may assign any role.
  A member manages only users of rank not above their own. The last owner who can sign in keeps the role until somebody
  else has it, and is neither deleted -- alone or with every other owner picked together -- nor switched off
  (`roles.leaving_refusal`): nobody on the site could give it back (the maintainer, 2026-12-24, 2026-12-30). Whoever is
  lowered to a guest loses their API token
  with the role (`User.save`): made again, it takes a participant. Django admin and the site's own list of members in
  Wagtail's admin enforce the same rules (no escalation to owner or superuser by an admin; no copy view); Wagtail's
  own Users section, which asks no role, is open to an owner alone.
- **FR-ACC-004**: Role groups follow the role: participant and above have a managed group of that
  role, guests none; a role change swaps the group.
- **FR-ACC-005**: Writes are open to participant and above (`ParticipantRequiredMixin`); a guest is
  redirected to the profile with the confirmation message.
- **FR-ACC-006**: One mail per member per minute across the confirmation resend, the contact form
  and the role request; the slot is reserved before sending and released on failure.
- **FR-ACC-007**: One Strava connection does everything the site does with Strava (the maintainer, 2026-12-05):
  signing in, uploading the virtual rides and the live segments. Signing in with Strava and connecting it -- the
  card's own "Connect with Strava" button, or the trainer page's, which still adds `?segments=1` -- are one round
  trip through allauth asking for all of it at once, `read,activity:write,activity:read_all`; connecting shows
  Strava's page of permissions every time (`approval_prompt=force`), so a member who connected before a permission
  was added gets it by connecting again (the maintainer, 2026-11-29). The grant it brings is kept
  (`trainer.strava.keep`, called by `accounts.adapters` as allauth brings the member back, and for a new member once
  their account is made): its tokens in `trainer.StravaConnection`, sealed with `INTEGRATIONS_ENCRYPTION_KEY`
  (`trainer.secret_box`), refreshed when they expire, with the scope Strava answered. The athlete the member signs
  in as is theirs: a grant for another athlete they held goes, revoked at Strava, and connecting a second athlete
  beside the linked one is refused with its name, to disconnect first. A grant that does not allow uploading is
  kept by nobody -- the live segments come with the rides' connection --, and the member who turned uploading off on
  Strava's page loses the one they held; connecting says what Strava did not allow, a sign-in says nothing. A
  connection cancelled on Strava's page, or one Strava does not answer, goes back to the page it started from and
  says so in that page's language. An
  athlete whose rides already go to another member is not kept again (the two would refresh one grant from under
  each other), and connecting says so. Disconnecting Strava, on the card or through the API, removes both signing
  in with it and the grant, revoked at Strava, refused while Strava is the member's only way in (Story 3.2);
  revoking sends the grant's refresh token to `/oauth/revoke`, which ends it and its access tokens; Strava's
  `/oauth/deauthorize`, used before, ended every grant the application held for the athlete (another program's on
  the same application too) and is retired on 2027-06-01. Without the key the site neither keeps a grant nor shows
  Strava's own button (a startup warning names a Strava application left without it), and Strava signs in alone,
  through allauth's connect; a grant the key cannot open is dropped as one Strava refused. Of the public profile
  Strava sends the sign-in keeps the athlete's id and name only (`SOCIALACCOUNT_KEPT_DATA`, held on every save of a
  link by `accounts.signals`; links made before were trimmed by migration 0033), as the privacy page says. Google's
  and GitHub's links keep likewise only the identifier there, the name and what the profile's card names and links
  them by -- Google's address, GitHub's login and page (migration 0034 trimmed the links made before). With
  `activity:read_all` the site reads, for the member's own page only and keeping none of it, their starred segments,
  each one's line and their own efforts on it; nothing else reads the member's Strava activities. When the one
  connection came (trainer migration 0025), a member whose rides went to Strava without signing in with it was
  given that athlete's sign-in, and a grant for another athlete than the member's sign-in, or for one another
  member signs in as, was dropped -- none on 2026-12-05.
- **FR-ACC-008**: The profile lists what the member sent -- their events, articles and news in one table,
  those still to be seen to first (FR-ACC-019) -- and their registrations: open entries as cards with approval and payment badges as their
  event requires, each under its participant's name -- the member's own, whoever they entered, the members they
  manage -- and every own
  entry in a table below that marks only the rejected, waiting and unpaid ones (see
  [registrations](registrations.md)); other registrations, those of deleted events, or not tied to a
  user are not shown.
- **FR-ACC-009**: A member's chosen interface language is remembered when they switch language.
- **FR-ACC-010**: Every form and API request string is length-bounded or validated elsewhere
  (`tests/test_input_length_limits.py` keeps the registry complete).
- **FR-ACC-011**: Managing (issue #315): one link per manager, valid for 30 days from when it was
  made; a request (`ManagedMember`) waits until the manager accepts it and gives rights only then
  (`accounts.managing.acts_for`); rejecting it, or either side ending an accepted one, deletes it.
  Every rule lives in `accounts/managing.py`, which the pages and `/api/v1/managing/` share.
- **FR-ACC-012**: People without accounts (issue #438): each belongs to one member and is reached
  only through them (`accounts.virtual_members.of`, `find`); adding one takes the member's word
  (`virtual_members_consent_at`) and room under the role's limit; a person is one per last name,
  first name and date of birth for a member (`virtual_members.key`). The pages, the registration
  page and the photos share `accounts/virtual_members.py` (`who` tells an account from a person
  without one), and so does `/api/v1/virtual-members/`. Handing a person over is
  `accounts/transfers.py` (`VirtualMemberTransfer`, its kind in `to`): to the owner, `hand_over` moves
  every table that points at a person, and a test fails when a field or a table is added that it does
  not name; to a mentor, `move_to_mentor` changes only the person's member.
- **FR-ACC-013**: The privacy question (issue #438): the sign-up form's last field
  (`accounts.forms.SignupForm`, `ACCOUNT_SIGNUP_FORM_CLASS`) or, for an account a provider made, the
  page `account_privacy_consent` that `accounts.middleware.PrivacyConsentMiddleware` sends its first
  sign-in to while `privacy_consent_pending`; a `next` to another site leads to the profile instead, and
  whoever says no deletes the account there and then.
- **FR-ACC-014**: One sign-in address per member (allauth's change mode, `ACCOUNT_CHANGE_EMAIL`):
  a new address waits beside the old one until the link sent to it is opened, then replaces it.
  An address written without allauth (`createsuperuser`, the admin) gets its record, unconfirmed, as
  the page opens (allauth's `sync_user_email_address`), so the page shows it and it changes the same way.
- **FR-ACC-015**: intervals.icu (issue #471) is connected from the profile or through
  `/api/v1/virtual-ride/services/intervals` with the member's own API key.
  - The key is checked with intervals.icu (`GET /api/v1/athlete/0`) and kept sealed with the site's
    `INTEGRATIONS_ENCRYPTION_KEY` in `trainer.IntervalsConnection`. It is never returned or shown
    again, and is deleted when the member disconnects or their account goes.
  - Without that setting intervals.icu is not offered. A key the site can no longer read, or that
    intervals.icu no longer takes, drops the connection.
  - A member tries at most five keys in ten minutes; the next is held back before intervals.icu is
    asked (the API answers 429), since every try comes from the site's one address. A key not
    connected is told in the member's language: refused, not checkable just now, or too many tries.
  - With the key the site also reads, for the virtual ride, the member's cycling workouts planned for
    eight days from their own today (`GET /api/v1/virtual-ride/intervals/workouts?oldest=`) and one
    workout's steps and cues (`.../intervals/workouts/{id}`): the ZWO file intervals.icu hands out,
    its shares of FTP turned into watts with the FTP intervals.icu gives the workout, else the indoor
    FTP of the member's ride settings, else their FTP (`trainer/zwo.py`). Nothing of them is kept.
    A member reads at most sixty times in ten minutes (429); a workout intervals.icu does not have,
    or one a bike does not ride, is 404; one without steps, or by power with no FTP, is 422;
    intervals.icu failing is 503; a key it no longer takes drops the connection and answers 409.
- **FR-ACC-016**: Sign-in, sign-up, password resets and confirmation mails are held to allauth's own
  rates, which count each visitor and each address apart; the site sets none of its own. A visitor
  is the address the proxy in front of the site names in the header the deployment sets
  (`CLIENT_IP_HEADER`), an IPv6 one by its /64 (a subscriber is handed a whole /64); without a
  header, or with a value that is no address, the connection's address counts. Each process logs
  once, cut to the network, where it read the address from (`accounts.adapters`). Rates of the
  site's own, counted by the connection alone, held the whole site back while every request came
  from one proxy address.
- **FR-ACC-017**: Both admins -- Wagtail's at `/admin/` and Django's at `/django-admin/` -- and
  Wagtail's sign-in for pages kept to members (`/<lang>/_util/login/`) sign in through the site's own
  sign-in and its limits (FR-ACC-016), with the way back to the page asked for: their own sign-in
  pages check no password, a password sent to them included (`cycling_site.urls.admin_sign_in`). A member already signed in goes on to the admin if they may
  enter it and is refused (403) if not, rather than sent round between the two sign-ins. Wagtail's
  own password reset is off (`WAGTAIL_PASSWORD_RESET_ENABLED`); the site's own, held to its limits,
  remains. Their own forms took any number of passwords, Wagtail's for any member, and its reset
  any number of mails. Nor does Wagtail's account page (`/admin/account/`) change an address or a password
  (`WAGTAIL_EMAIL_MANAGEMENT_ENABLED`, `WAGTAIL_PASSWORD_MANAGEMENT_ENABLED`): it did both at once, with no link
  to the new address and no notice (FR-ACC-018); the cabinet does them.
- **FR-ACC-018**: The account mails, allauth's through `accounts.adapters.AccountAdapter`:
  - A password reset link works for an hour (`PASSWORD_RESET_TIMEOUT`): a copy of the mail kept
    anywhere -- the site's mailbox keeps one of every mail it sends -- is worth nothing after it.
  - Every change to how a member signs in is told to them (`ACCOUNT_EMAIL_NOTIFICATIONS`), an
    address change at the old address.
  - A mail goes in one language -- the profile's, else the page's -- only when the visitor is signed
    in as the account it is for, or has just signed it up (`email_confirmation_signup`). Any other goes
    in every language of `LANGUAGES`, the subjects joined by " / " and the bodies by a line of dashes,
    each part's links in its own language (`translate_url`): anybody could have asked for it, so
    nothing the account holds chooses its language.
- **FR-ACC-019**: The profile's sections come in the maintainer's order (2026-12-06), each shown to whom it was
  before: the profile's data -- "My details" --, its last line the theme (the skin chooser, which had a card of its own); contacting
  the owners; active registrations; race photos; all registrations; the member's places in the participants' rating
  -- theirs and their people's, while there are any (issue #436) --; the virtual ride; managing registrations and
  photos -- with an account or without, one card --, then who may manage the member's, while anybody does;
  connected services; the role; the submissions -- events, articles and news in one table, each with its type, an
  article's or a news item's with its language, the event's date its own and the others' the day they were sent;
  waiting ones and an event turned down first, an article or a news item turned down by its date with the rest;
  API access; the owners' service accounts. The confirmation block stays above them and Log out below.
- **FR-ACC-020**: The cabinet's sections look alike and fold (the maintainer, 2026-12-07): every one is a card that
  folds by its header (`<details class="card cabinet-section">`, its header the `<summary>` holding the title as an
  `h2`), a list's header with its count -- active registrations, race photos (the photos, not the races), all
  registrations, the virtual rides that count (not those ridden in demo), the services connected (a service once,
  however many of its accounts are linked), the people managed, who may manage the member's, what they added. Each is open until the member
  folds it; the filters of the people they manage are folded until opened, their header counting the filters in
  force, the list narrowed and its "Shown" line kept when folded. The account keeps each fold
  (`User.cabinet_sections`, only what differs from the default; the keys are `accounts.cabinet.Section`) and the page
  renders it: nothing moves after loading.
  - The page keeps a fold as the member taps a header -- a browser opening a section for a link into it or for its
    find in the page keeps nothing -- through `PUT /api/v1/cabinet/sections/{section}` `{"open": bool}` (422 for a
    key the cabinet has not), which answers that one fold and takes a guest's session too: their own view of their
    own page. A section's folds go one after another, so two quick taps keep the last.
    `GET /api/v1/cabinet/sections` reads them all for a confirmed member's token or session, as the rest of the API.
  - A link into a folded section -- a page loaded at its anchor, as a redirect lands, the anchor changed, or the
    link to the anchor the address names already tapped again -- opens it and every fold around its target, the
    kept folds unchanged. The form to add a person opens the managing card when asked for or sent back with
    mistakes.
  - `tests/test_profile_sections.py` fails a section drawn any other way.

- **FR-ACC-021**: Repeating (issue #613, `calendar_app/repeat.py`): `User.forbid_repeats` is read wherever an
  event's own box is (`repeat.refusal`) and never written onto the events, so turning it off opens again those whose
  box is not ticked -- but for an account deleted with it on: its events, left without an author, get their own box
  ticked, so the rule outlives it (the maintainer, 2026-12-10); `User.repeat_mail` asks for the mail of [events](events.md). Both are on the profile's form and
  at `GET`/`PATCH /api/v1/cabinet/repeats` (a confirmed member's token or session; a setting left out stays as it
  is). The reminder of the rule (`repeat.rule_reminder`) is answered at `repeat-rule/` -- a safe `next` followed --
  and kept as `repeat_rule` among `dismissed_hints`: no setup hint, which stands one at a time under the menu.
- **FR-ACC-022**: A sign-in lasts two weeks (`SESSION_COOKIE_AGE`) from the member's last day on the site, not from
  the day they signed in (`cycling_site.middleware.KeptSignInMiddleware`; maintainer, 2026-12-24): the first page of a
  day writes the session anew, for its whole age. A script's request, an API call and a guest's visit write nothing.
- **FR-ACC-023**: A member deletes their own account (`accounts/deletion.py`; the maintainer, 2026-12-29) at
  `profile/delete/`, and by `DELETE /api/v1/cabinet/account` with `{"password": "..."}` or, for an account without a
  password, `{"sure": true}` (a confirmed member's token or session; 422 without the right answer, 409 for the last
  owner). It is what an owner's delete in the admin is: at once, with nothing kept to restore it from and no mail sent.
  - Goes with it: the profile, its addresses and every sign-in; the grants of Strava, revoked there too, and of
    intervals.icu; virtual rides, training and race tracks with their files; comments and drafts not yet published;
    the people without an account the member added; the entries for races to come, theirs and those people's; the
    upload tokens of their events, each given a new one for the admins to see ([events](events.md), the maintainer,
    2026-12-30); and the picture one of the team put up in the admin.
  - Stays, tied to nobody: entries for past races with the details they were made with, the mark of a virtual one
    ridden in demo mode among them ([ratings](ratings.md)), and their published results; events, published or not,
    news and articles, only admins' to change from then on; the log of changes; what else a member made for others
    (`STAYS` in `tests/test_account_deletion.py`).
  - Wrong passwords are held to the sign-in's own limit. The last owner who can sign in is refused: nobody would be
    left to run the site.
  - The privacy policy and the terms say so in the reader's language ([site shell](site-shell.md), FR-SHL-002): a new
    kind of data kept of a member goes with the account, or the policy says that it stays -- a test fails until then.
- **FR-ACC-024**: Every password field of the site's own pages -- signing in and up, a password changed, set, reset or
  asked for again, an account deleted -- ends in an eye (`_password_eye.html`, issue #838): a press shows what is typed
  there, the next hides it, the caret and what was selected staying as they were. Shown, it is no text to a phone's
  keyboard or a browser's spelling check, and is hidden again as the form is sent or the page left: a browser keeps
  what is sent from a field of text among the words typed there. Without scripts the fields have no eye. The two
  admins' own forms are as Django and Wagtail draw them; the key of intervals.icu is no password and is shown as typed.

## Key Entities

- **User**: the cabinet's folds (`cabinet_sections`), how they like Training shown (`training_display`), role, profile data (names, gender, birth date, team, city, Strava link, sports achievements), preferred
  locations / directions / disciplines / event types, autosave flag, skin (`theme`), preferred
  language, API token, dismissed setup hints and reminders, whether others may repeat their events
  (`forbid_repeats`) and whether they are mailed about repeats (`repeat_mail`), time of the last mail sent on their
  behalf; when they
  agreed to the privacy policy and whether a provider's account still waits to be asked; when they
  gave their word for the people without accounts they add.
- **Person without an account** (`accounts.VirtualMember`): the member who added them, last name,
  first name, gender, date of birth, team, city, Strava link, sports achievements; deleted with that member's account.
- **E-mail address / social account** (allauth): the ways a member signs in.
- **Virtual ride** (`trainer.VirtualRide`): one finished ride with its route key and name, kind
  (race, cadence plan, free ride), times, distance, power and its source, place, peak powers, whether its power
  counts; the records are computed from these, never stored. Its track -- a point a second: time, the route's
  place on the map, height, distance, speed, power, cadence, pulse, the gear a shifter told, and
  the heart's RR intervals when the page wrote them -- is a packed file on the media disk's private part
  (`trainer.tracks`),
  `trainer.RideTrack` marking that the ride has one; and what became of it at Strava
  (`trainer.StravaUpload`: processing, the activity, or the reason).
- **Strava connection** (`trainer.StravaConnection`): the member's upload grant, one per member.
- **Manager's link** (`accounts.ManagerInvite`): a member's key for the people they will manage, one
  per member, and when it was made.
- **Managed member** (`accounts.ManagedMember`): manager, member, when asked, when accepted (empty
  while it waits); one per pair, never one's own.

## Local assumptions

Where the code still assumes a place, a brand or a sport (constitution, principle VI):

- **Accepted** (maintainer, 2026-10-21: Strava is the sport's de facto standard; a general tracker connector may come later, not as a fix). Strava is the one activity-tracking service the profile knows: a "Strava link" field, filled from
  a Strava sign-in (`accounts/adapters.py`), and a setup hint asking for it. Other trackers
  (Garmin Connect, Polar, Suunto and the like) have no place yet.
- The sign-in providers (Google, GitHub, Strava) come from settings, which is as it should be.

## API gaps

- Editing the profile (names, gender, birth date, team, city, Strava link).
- Asking for another role and writing to the owners.
- **Exception**: signing up -- the privacy question at a provider's first sign-in included --,
  signing in, confirming the address, changing it, connecting sign-in providers,
  connecting Strava for uploads (a browser round trip through Strava) and generating the API token. They establish who an API caller is, so they come before the API
  rather than through it.
- **Exception**: the skin, saved calendar filters and dismissed setup hints, "Got it" under a refused entry included.
  They only change how the site's own pages look and open, so a program has nothing to do with them.

## Open Questions

- A superuser whose role was never set (one `createsuperuser` makes) holds every role almost
  everywhere, but a few places ask the role alone and refuse them: creating an event or a knowledge
  draft through the API, adding a knowledge article on the site, commenting on a news page, the
  profile's role request, its contact card and theme line, editing the home page; and the profile
  takes their address for unconfirmed unless it is. Whether they should count there too is the
  maintainer's to decide; `role_at_least` marks each place.
