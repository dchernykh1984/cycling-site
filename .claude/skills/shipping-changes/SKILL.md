---
name: shipping-changes
description: How work reaches main in this repository - branches, atomic commits, the review cycles the maintainer expects, and the CI that has to go green. Read before starting any code change.
---

# Shipping a change

## One branch per task, tied to a ticket when there is one

Branch from an up-to-date `main`. Name it after the issue when the work has one
(`275-seo-indexing`), otherwise after the change (`fix/agent-announcement-links`). The maintainer
sometimes says "no ticket needed, just a branch" -- then skip the issue and put the analysis into
the pull request body instead.

Several unrelated tasks may share one pull request when the maintainer asks for it: merging puts the
site down for a few minutes, so they batch. Each task still gets its own commit.

Another agent may be working in the same repository at the same time. Work in a worktree of your own
(`tmp/wt-<name>`), never by switching the branch of the shared checkout; run the tests on a database
of your own (`DATABASE_URL=postgres://localhost/cycling_site_<tag>`); leave the other's branch, pull
request and worktree alone.

## Commits

- **One commit per atomic change.** A task, a fix, a review finding -- each is its own commit.
- **Single line, no body.** No `Co-Authored-By`, no mention of Claude anywhere.
- Types come from commitizen: `build|bump|chore|ci|docs|feat|fix|perf|refactor|revert|style|test`.
  There is no `i18n` type -- translation work is `feat` or `fix` on the area it serves.
- Write what the change does for a reader, not what you edited: `fix(agent): link the post an event
  was announced in`, not `update run.py`.
- pre-commit reformats on commit and then fails; run the same `git commit` again and it passes.

## Review cycles

Every feature gets review cycles (the maintainer, 2026-12-22). They ask for a feature in a
conversation ("please build such-and-such"); the work starts as usual, and the first answer also
asks, unprompted, for whatever of these they have not said: the most cycles, how long one agent
reviews, how many independent agents a cycle takes, and when the series stops. "By default" ("po
umolchaniyu") means:

- five cycles at most;
- each cycle one independent agent, reviewing for about ten minutes;
- the series stops when its last finished cycle found nothing above Low and three Low or fewer:
  those are fixed, the pipeline driven green, the series reported;
- five cycles that do not get there stop all the same, with a report: the next step is the
  maintainer's.

**The exit is checked after every cycle, once its findings are checked against the code (below),
before anything else is done.** A cycle's findings are counted together, all its agents' and parts':
one raised by two agents counts once, and only those that hold count, at the severity they hold at.
A cycle that meets it -- the exit the maintainer named for the task, else nothing above Low and
three Low or fewer -- ends the series there, whatever the series still has in hand: cycles left
under the limit, the seams of a split cycle, the fixes the cycle itself brings. What it found is
fixed, each finding in its own commit with its test, the suite run, the branch pushed, the pipeline
driven green, and the report names those commits as seen by no reviewer. No cycle follows it: no
seams cycle, no safety cycle, none "to check the fixes". The limit is a ceiling, never a count of
cycles to reach. Agents ran on past a met exit more than once (the maintainer, 2026-12-23): a cycle
nobody needed spends their money and their time. What opens review again is the maintainer's word or
new work in the pull request -- a feature added, a rebase onto changed code, a decision of theirs
that changes the code, their answers built after the last cycle --, never the series' own fixes:
such work gets a series of its own, one cycle at least, with the parameters the maintainer gives,
else those of the series before; a small fix added to the pull request is asked about first, as any
small fix is: "a cycle, or none?".

A series runs on their answer, never before it. A small fix that is no feature gets the same
question, put as "a cycle, or none?": without their word it gets none -- the findings already known
are finished, the pipeline driven green, the work reported. Scale a review to the change: a few
numbers on a screen need no cycle after cycle of edge cases -- such findings go to the maintainer as
a list.

They come once, at the end, when every task of the pull request is done, and cover its whole diff;
for a stacked pull request, its top branch against `main`.

A cycle is run by a fresh agent that did not write the code, never by its author:

- Its brief: the diff range, the working tree, the repository's rules (`CLAUDE.md`, the skills the
  change touches), what the maintainer asked for and the decisions they made on the way, its part
  when the work is split (at most two agents in a cycle, each on its own part), its time, the
  earlier cycles' notes -- naming the findings answered on purpose, so that they are not raised
  again --, a test database of its own (`DATABASE_URL=postgres://localhost/cycling_site_<pr>r<cycle>`)
  and what it must not do: read `tmp/tasks.txt` (it holds a secret), start a server, the desktop
  app or an emulator, touch production, comment on GitHub.
- It edits no code. It writes its progress to one file as it goes, `tmp/tasks-reviews/pr<N>-cycle-<K>.md`
  -- "Checked" (each item done, with its verdict), "Findings" (each added the moment it is found:
  severity, `file:line`, what goes wrong and when, how it was verified) and "Next" (the item it is
  on) -- so an agent cut off and started again goes on from "Next".
- The author checks every finding against the code and fixes each one that holds in a **separate**
  commit, with a test that fails without the fix where it has behaviour -- shown failing, by running
  it once without the fix. One that does not hold is said out loud, with why, never dropped in
  silence; one that holds and is kept as a known limit says so in a `shortcut:` comment in the code.

**A second finding in a place mended already is not mended alone** (the maintainer, 2026-12-25). Seven cycles
running brought one Medium each from the same two places -- the marks a stage's protocol is given, the place a
rider is told after the line --, each mend right for its case and wrong for the next one. List every combination
the place can meet (who, when, silent for how long, back or not), put them all into one test that holds what the
code does against what a person should get, or against a simpler case known to be right (an event of that one day),
and mend everything it shows at once -- looking first for the one simpler rule under which the cases are no longer
cases. Break the rule on purpose in a few ways and see the test catch each. Thousands of combinations ride in
seconds inside one test (`tests/test_tracking_stages.py`, `tests/e2e/test_virtual_ride_places.py`); measure what it
adds to the run and say so.

Cycles run one after another, one agent at a time, unless the maintainer allows more at once.
Questions for the maintainer that come up on the way are put once the next reviewer is running, not
before it is launched (the maintainer, 2026-12-22): the review goes on while they answer. Between
two cycles, which come only after a cycle that did not meet the exit: the fixes committed, the unit
suite run locally (CI queues are slow), the cycle's row added to the table in the pull request's
body -- the chain's top one --, the branch pushed, then the next agent briefed. A decision of the
maintainer that changes the code in the middle of a series is built first; a new series then reviews
the whole diff with the same parameters. Merging stays the maintainer's.

While a reviewer runs, the files it reads stay as they are -- the worktree, and the skills it was
told to follow: a change asked for meanwhile is made in a scratch copy and lands as the first thing
once the reviewer is back, before its findings are fixed.

A cycle that finds a High shows the review had a hole: with the maintainer's word, the next cycle
is a full one again, over the whole diff, its row in the table before it runs. When that full cycle
does not meet the exit, a short safety cycle on its fixes follows, its row added then; when it does,
the series ends there, as after any cycle.

Cycles split into parts (the site, the app, its page) leave the seams between them: when such a
cycle does not meet the exit, the next one reviews the whole diff with no part of its own -- the
calls one part makes to another, what the parts' agents said they did not reach, and the fixes the
cycles themselves brought. A split cycle that meets the exit ends the series as any other does.

Look for: a case the code gets wrong (nulls, ordering, empty input), behaviour that contradicts the
docstring, a test that asserts the implementation rather than the behaviour, and duplication that
already has a home elsewhere. Also a rule about data kept in one view that another path goes round
-- the admin, Wagtail, the API --, where the model's signals would hold it for every path that saves
or deletes through the model (`trainer/pairs.py`); a queryset's `update()` and bulk writes send no
signal and need a look of their own. And a look followed by a write ("is this the event's last
ride?", then delete it) with no row locked between, which two requests at once both pass; two such
writers locking the same rows in different orders meet in a deadlock, a 500 -- an insert of a row that names
another takes a share of that one for its foreign key, and counts in the order. A rule read from data its subject
may still edit ("an event is over by its days") holds only where no edit undoes it: the edit is asked too, after
everything it moves (its own rows, its rides), and before a file is written where it can be.

For a new field a person fills in, also ask who reads it before readers do (a moderator who never
sees it cannot reject it), and what each locale shows when only one was filled; then check that
the form's hint text says what the tests pin.

For a feature that works only once the person does something first, also ask whether the site tells them
so: "A feature a person has to switch on says so", below.

After a set of cycles, report them as a table, to the maintainer and in the pull request's body:
one row per cycle with how many findings it fixed, how many of each severity and the most notable
one, and a last row that adds them up. A cycle that found nothing is a row of zeros, not a missing
row -- it shows the review running dry. High: data lost or exposed, a page or the pipeline broken.
Medium: wrong behaviour a person meets. Low: rough edges, wording, speed.

| Cycle | Findings | High | Medium | Low | Most notable |
| --- | --- | --- | --- | --- | --- |
| 1 | 3 | 0 | 1 | 2 | two members finishing together could both be first |
| **All** | 3 | 0 | 1 | 2 | |

## The pipeline

`ci.yml` runs pre-commit (ruff, mypy, ASCII check, requirements export), commitizen, the unit tests
with coverage (the gate is 90%), and a dependency audit (the site's packages, the agents', and what the
desktop app ships). `e2e.yml` runs Playwright on five
browser/device combinations -- the tests of what the virtual ride's scenes are built of, read off by numbers
and marked `scenes`, once, in a desktop Chromium job of their own: they took half an hour of each of the five
(2026-12-27) --, and once more in desktop Chromium for every skin under `skins/` but
light (`E2E_SKIN`) -- there without the virtual ride's own tests, whose trainer, a static page, no
skin reaches (one that opens a page the site draws as well, the one around the trainer included, is
marked `site_pages` and stays). Every check must be green before you report the work done.

A change to the site that breaks a designer's skin -- its `e2e-skin (<key>)` job goes red -- does
not merge until that skin is green: the pull request waits for the skin's designers, or fixes the
skin itself (`skins/<key>/`) in a commit of its own.

Read that verdict from the rollup rather than from `gh pr checks`. The per-check status the latter
reports lags, and can still say `pending` long after a job has finished -- on a pipeline this wide
that reads like a hung check, and waiting on it wastes the time it appears to be saving:

```bash
gh pr view <n> --json statusCheckRollup \
  --jq '[.statusCheckRollup[] | {name:(.name//.context), s:(.conclusion//.state)}]'
```

Locally: `.venv/bin/python -m pytest -n 10 -q --ignore=tests/e2e` for the unit suite, and
`.venv/bin/python -m pytest tests/e2e -q` when the change touches templates or JavaScript.

A red `audit` job usually means a new CVE in a dependency rather than anything you wrote: bump the
patch release (`uv lock --upgrade-package "django==6.0.8"`), re-export requirements, run the suite.
When the package has no fixed release yet, say so to the maintainer; on their word the advisory is passed over in
`scripts/audit_ignores.py`, with why the site is safe meanwhile. The job then fails by itself once a fix is released:
bump the package and drop the advisory there in one pull request. CI and the weekly `audit.yml` read this one list, so
that ends it in both.

## Migrations

A model change needs `makemigrations`, the migration committed with the change, and a moment's
thought about whether it is safe on live data. `manage.py makemigrations --check --dry-run` is what
CI effectively asks; run it before opening the pull request.

A constraint added to live data (a unique one, a check) fails the night's deploy if a row already
breaks it. Count such rows on production first -- read only, on the maintainer's word
(`production-access`) --, say what was found in the pull request, and count again right before the
deploy: rows can appear between the review and the merge.

## Every change carries its tests

A bug fix gets a regression test that fails without the fix: a Django unit test for backend
behaviour, a Playwright test in `tests/e2e/` for anything a person sees in a browser. Name tests
after the behaviour, not the function.

A bug a user meets in a browser or a system the suite does not run brings a basic test of the page as
it is there -- it opens, and does the main thing (the maintainer, 2026-12-26). Where the browser itself
cannot run in CI, as those of the App Store, what sets it apart is stood in for in the engine it is
built on (`tests/e2e/test_virtual_ride_iphone.py`). The stand-in refuses what the real one refuses:
look first for what others met on real devices. Bluefy's took a service named by a number, which the
real one does not, and the test passed while no rider could connect a trainer (2026-12-26). And a test
lets a browser off only for the one thing it lacks: "the page did not start" skipped every test of the
ride where the page was broken.

A test checks the answer of every call that sets its scene, not only of the one it is about: a
setup refused unseen (a start past the field's limit answering 422) leaves the test passing for a
reason nobody meant, until a change elsewhere shows it (2026-12-22). A rule that makes a state
unreachable from now on leaves the rows that reached it before on production: the tests of how such
rows show build the state directly, saying so, rather than through the flow that no longer leads
there.

A browser test never aims the mouse while the page scrolls: every skin scrolls smoothly
(`scroll-behavior: smooth` in Bootswatch's Lux), and a click sent meanwhile lands beside its mark, most
often in WebKit on a busy runner -- a race fixed one test at a time in #461, #464, #664 and #740. So
`tests/e2e/conftest.py` makes the pages of every test jump instead. A context a test opens itself
(`browser.new_context`) still scrolls smoothly: there it presses by the keyboard, `press("Enter")`. A mark on
a map not whole on the screen misses its press in WebKit, by `page.mouse.click` and by the mark's own
`.click()` alike, which brings the mark into view and not its map: the map takes the focus, and WebKit scrolls
it whole into view from under the pointer. Scroll the map there first, then press.

No day is written into a test (one of a workout planned for 24 December failed from the 25th on): days are
counted from today, or the clock is stopped. A test that compares pages names the period it opens, for what
opens by default is not the same in a month's last week. A browser test that answers a page's requests itself
(`page.route`) stops doing so before it leaves the page (`page.unroute_all()`), or the page's last request is
lost.

## The tests every new thing comes under

An audit of the whole site (2026-12-24) found some 170 defects with a dozen causes: one rule kept at one door and
not at the next, a state, a size, a language or a day nobody had looked at. So these tests go over the whole
site by themselves, and what is made anew is under them the same day. One that meets something it does not know
fails and says what to add: add it, never an exception, unless the reason stands beside it.

| Made anew | Under | What to add |
| --- | --- | --- |
| A page | `tests/test_every_page.py`: it opens for the owner, a rider and a guest, and speaks one language | an address's new parameter: a part in `World.address` (`tests/whole_site.py`) |
| A form | the same file: sent as it stands and emptied, it answers in words or by a change to be seen. `tests/test_refused_forms.py`: refused, it holds all that was typed | -- |
| A list | `tests/test_list_queries.py`: as many queries with six rows as with two | its row in `World.grow` |
| A list, feed, map or search of events | `tests/test_days_of_events.py`: an event over, in the third of its days, today, tomorrow, of a mistyped year | its line in `SHOWN` |
| An API operation | `tests/test_api_who.py`: who may call it. `tests/test_api_bad_values.py`: nonsense is refused, never a 500. `tests/test_api_described.py`: what it gives is described. `tests/test_service_refusals.py`: a service outside it asks refuses, a 503 that mails nobody | its line in `WHO`, and in `doors` if it asks a service |
| A column | `tests/test_new_columns.py`: one that may not be empty has a `db_default`, for the release before goes on writing while the new one's migrations run | -- |
| A script that asks the site | `tests/test_scripts_say_when_they_fail.py`: it has a handler of no answer | -- |
| A sentence of the privacy policy or the terms | `tests/test_quick_repeat.py`, `TermsAndPrivacyTests`: the page's "Last updated" moved on with it | the new date, on the page and there |
| A plate or a state of the ride's screen | `tests/e2e/test_virtual_ride_every_plate.py`: at every size and in every language it lies on no other and nothing is cut | the state that shows it |
| A route of the ride | `tests/e2e/test_virtual_ride_surroundings.py`: nearly every check there goes over every route (`virtual-ride-routes` names those that do not) | -- |

What no test can ask for you:

- **A rule has one function, and every door calls it**: the page, the API, the tracker's and the desktop app's
  own operations, the admin. Its test knocks at each of them.
- **An action ends in one of three answers**: done, not done and why, no connection. A press that says nothing is
  taken for one not felt, or for one that worked.
- **A new state is looked at in the old ones**: in the three languages, on a phone and on a computer, by a guest,
  a rider and an organizer, on a day the event is over.
- **Slow is measured on a slow machine**: with the processor held back (`Emulation.setCPUThrottlingRate`), with the
  rows production has, with the messages coming as fast as a device sends them.

## Specifications stay current

A change that alters behaviour described in `specs/site/` updates that file in the same pull request;
a feature with its own issue carries its `specs/<issue>-<name>/` folder. Review cycles check both,
and check that nothing local or sport-specific was written into the code (constitution, principle
VI). See the `specs` skill.

## A feature a person has to switch on says so

Some features do nothing until the person does something: signs in, connects a service, fills a field,
ticks a box, adds people, asks for a role, installs an app, puts a sensor on. One who is never told takes
the feature for missing: a ride's results said nothing of Strava and intervals.icu to a member who had
connected neither (#765). So every review asks of each feature the change adds or touches (the
maintainer, 2026-12-26): what must a person do before it works, and what does the site say to one who
has not done it yet? It should say what the feature gives and how to switch it on, where they would look
for it.

- **It says nothing, and the place is plain** -- the page the feature lives on, an empty list, the line
  under a field, a setup hint (below): the author adds it in the same pull request, with its
  translations and a test.
- **It says nothing, and the place is not plain** -- several would do, or it would stand in the way of
  those it is not for: the author asks the maintainer where, offering places of their own with the
  advised one named, and adds nothing until they answer.
- A reviewer edits no code: such a silence is a finding like any other, with the place, or the places to
  choose from, that they would offer.

Before offering a hint (the maintainer, 2026-12-26, answering the first review made by this rule):

- **First put the thing itself where people look for it** -- the field on the form they fill in, the button, a menu
  kept in sight. A hint is for where that cannot be done.
- **None for what the page shows anyway** (a volume slider), **nor for what is plain to whoever has the device** (the
  size of their own wheel).
- **None that crowds a page busy with something else** (a race's entry form), and none for a minor feature.
- **Each reader is told what is true of them**: a guest to sign in, a member whose address is not confirmed to
  confirm it, one without the role a feature takes how to ask for it. One text for them all misleads some.

## Setup hints stay current

The line under the menu that tells a reader what to set up (`cycling_site/setup_hints.py`, issue
#319) is part of a feature, not decoration. When a change:

- **makes a feature depend on something the member sets up** -- a new preference, new profile data,
  a new sign-in requirement -- add a hint for it, in its place in the order, with its translations
  and a test;
- **removes such a dependency, moves the setting, or changes how "set up" is checked** -- update or
  remove the hint in the same pull request.

Hints are about setting the site up, one at a time. They are not a channel for announcing new
features: a line that changes every week gets closed by reflex, which defeats the ones that matter.

## Opening the pull request

`gh pr create --base main` with a body that explains what was wrong, what changed, and what is
deliberately out of scope. Say what you measured rather than what you assume.

Then **stop**. Merging is the maintainer's; when they do merge, it is `--rebase` so every commit
survives and the history stays linear.

## More than 99 commits

GitHub's "Rebase and merge" takes at most 100 commits: over that it refuses, and says the branch "cannot be rebased
due to conflicts" (`gh api repos/<owner>/<repo>/pulls/<n> --jq .rebaseable` is `false`) though nothing conflicts. So
a pull request holds at most 99 commits (the maintainer, 2026-12-16). Count `git log --oneline <base>..HEAD` before
each push; the 100th commit starts the next branch from the current tip -- `<branch>-2`, then `-3` -- with a pull
request whose base is the previous pull request's branch, so the pull requests form a chain, and later commits go on
the newest branch. A branch already past 99 is split without rewriting it: a branch at its 99th commit with a pull
request into `main`, and the old pull request's base moved onto it (#666 and #657). Each body says its part ("Part 2
of 3") and the order: the first into `main` by rebase; then the next one's base becomes `main`, it is rebased on it,
and so on. Review cycles still cover the whole change: the top branch against `main`.

## After the merge

A merged change reaches the site at night: a Render Cron Job (`render.yaml`) runs
`scripts/deploy_if_behind.py` at 02:07 in Almaty (21:07 UTC), which deploys `main` when the site
names another commit at `/api/v1/version/` and `main`'s checks passed (issue #153).
`.github/workflows/deploy.yml` is its fallback: GitHub is asked for a run at 03:37, 04:37 and 05:37,
inside the window that closes at 06:00 (01:00 UTC). To see a change live sooner, run
`gh workflow run deploy.yml` -- on the maintainer's word only, since every deploy takes the site
down for up to a minute, and not from 02:07 to 03:00, while the night run may still be deploying --
and check that `/api/v1/version/` names the merged commit.
