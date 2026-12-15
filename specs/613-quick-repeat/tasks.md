# Tasks: Repeat a regular event in a few taps, and a ready text for the chat

1. [x] The fields and the rule's names: `Competition.repeat_forbidden`, `repeated_from` and `repeat_noticed`;
   `User.forbid_repeats` and `repeat_mail`; their migrations, which rewrite no row; `roles.REPEAT_EVENTS`;
   `settings.REPEATS_PARTICIPANT_DAILY` beside the file caps (`cycling_site/settings/base.py`).
2. [x] A file leaves the disk only when no event names it any more (`calendar_app/files.py`:
   `forget_on_commit`, `delete_event`), with tests deleting and replacing on each side.
3. [x] `calendar_app/repeat.py`: who may repeat which event and why not, the day, the "Repeat" list, the full
   form's initial data, the copy (one's own event, someone else's, the files kept, the categories, the
   status, one copy a day, a participant's day of copies), the event's virtual ride; unit tests in
   `tests/test_quick_repeat.py`.
4. [x] The add page's "Repeat" list and "New event" (`calendar_app/add.html`), and the repeat card at
   `<int:pk>/repeat/` (`calendar_app/repeat.html`), with tests.
5. [x] The full form's repeat (`?repeat=<id>&day=<date>`; `?clone=` still opens it): the original's files kept
   unless removed or replaced, the hidden `repeat`, the save by the rules of task 3.
6. [x] The event page: "Repeat" under the title in place of "Clone", for whoever may repeat the event.
7. [x] The box "Forbid others to repeat" on the add and edit forms, and the line in its place on a copy of
   someone else's event and while the profile forbids repeats; the profile's two settings.
8. [x] The notice to an original's author and the reminder of the rule: `repeat_notices`, the reminders'
   banner, the answers at `<int:pk>/repeat-notice/` and `repeat-rule/`.
9. [x] The moderation page's line on a copy and on its original's author's report; the mail on approval.
10. [x] The chat text (`calendar_app/share.py`) and one rule for every share button (`_share_button.html`,
    `cycling_site.js`), with their tests.
11. [x] The API: `POST /api/v1/competitions/{id}/repeat`, `repeat_forbidden`, `repeated_from_id`,
    `repeated_from_ids`, `GET` and `PATCH /api/v1/cabinet/repeats`, `GET /api/v1/cabinet/repeat-notices` and
    `POST /api/v1/cabinet/repeat-notices/{copy_id}`, with tests.
12. [x] An event tied to a virtual ride: every door leads to the virtual ride page, which fills its gather
    form from the ride (`trainer/static/trainer/virtual-ride/js/group-ride.js` and its texts), and the draft's
    `repeat` makes the copy by the rules (`SubmitDraftView`, `calendar_app/draft.py`); the API's 409.
13. [x] The terms of use and the privacy policy: each paragraph in ru, kk and en, and each page's date.
14. [x] Every new word in Russian and Kazakh (the `translations` skill).
15. [ ] Browser tests, `tests/e2e/test_quick_repeat.py`, on every device of the suite and once per skin; the
    clone and share tests brought to the new rules.
16. [x] `specs/site/` kept true: events, site shell, accounts, API, operations.
17. [x] Review: three cycles of our own, then `/code-review max` against `upstream/main`; each accepted finding
    its own commit, listed in the pull request's review table.
18. [ ] By hand, once: WhatsApp and Telegram receive the whole text with its link from the share sheet on a
    real Android phone and an iPhone.
