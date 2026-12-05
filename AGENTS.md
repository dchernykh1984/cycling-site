# cycling-site

A platform that helps people organize sport and the activities around it wherever people move --
cycling, running, skiing, hiking and more: announcing an event, registration, timing and live
protocols, with a knowledge base and news. It began in Almaty and is meant for anyone, anywhere.
Django 6 + Wagtail, three locales (ru / kk / en), deployed on Render at universalbicycle.team.

## Rules that are not negotiable

- **Never merge a pull request** unless the maintainer asks for it in the message you are answering.
  Drive the pipeline green and stop.
- **Never run an events agent** (`agent.yml`, `telegram-agent.yml`) without
  being asked: every run spends money on the LLM provider.
- **Never invent facts.** Announcements, articles and event data carry only what the source says.
  When a source is contradictory, transcribe it and say so rather than tidying it into a guess.
- **Localize reader-facing data fields by default.** Names, titles, captions and descriptions
  have ru / kk / en values. A document such as a knowledge article may instead belong to one
  locale and appear only in that locale's listings. IDs, dates, numbers and URLs are not translated.
- **An API by default.** What a participant or an organizer reads or changes on the site is also
  available through `/api/v1/`, with the site's permission rules; a new feature ships its API
  operations and their tests. What is still missing is listed under "API gaps" in `specs/site/`.
- **Approved events belong to the maintainer.** A cleanup that would change one -- its links, its
  location, its dates -- needs their explicit go-ahead first.
- Commit messages are **one line**, no body, and never mention Codex or co-authorship.
- Source files are **ASCII only** (a pre-commit hook enforces it for python, markdown, yaml, toml,
  shell and json). Russian belongs in translation catalogues and in the agents' guidance files.
- Write files as **UTF-8**. A PowerShell redirect, `Set-Content` or `Out-File` defaults to UTF-16,
  and the ASCII hook then rejects a file whose text looks perfectly plain in an editor -- the bytes
  are the problem, not the characters. `file <path>` says which encoding you actually wrote.

## Pending follow-up

- **Ride tracks still in the database.** Since the pull request that moved the virtual rides' tracks to the disk
  (#597, branch `rides-to-services`), the running site moves each `RideTrack` the database still holds to its file and
  marks it `on_disk` (`trainer/tracks.py` `move`, run by `trainer/sending.py`); the database keeps its copy
  meanwhile. Once that pull request is deployed and the maintainer has had the move checked on production
  (read-only, on their word: every `RideTrack` `on_disk`, its file there), open a pull request whose migration stops
  unless every `RideTrack` is `on_disk` -- Render's pre-deploy has no disk, so it checks the marks, never the files
  -- and then drops `RideTrack.points` and `RideTrack.rr`; the same pull request removes the database's fallbacks in
  `trainer/tracks.read` and `trainer/tracks.keep` (a track whose file cannot be written is kept in the database
  meanwhile: ask the maintainer what it becomes), `move` and its call, and this item, from `CLAUDE.md` and
  `AGENTS.md` both.

## Where the details live

| Skill | What it covers |
| --- | --- |
| `working-with-the-maintainer` | how they work, what to ask first, what the default task shape is |
| `shipping-changes` | branches, commits, review cycles, the pipeline, what CI runs |
| `site-content` | publishing and editing articles, news and events on the live site |
| `production-access` | reaching production: shell, database, media, logs |
| `events-agents` | the two import agents, their schedules, their logs |
| `calendar-curation` | filling and fixing the calendar by hand |
| `locations` | the four-level geography tree and the rules that keep it clean |
| `data-validation` | checking and correcting what is already on the site: duplicates, starts, dates, names |
| `translations` | three locales, gettext, and the traps in this repo |
| `search-visibility` | per-language URLs, sitemap, structured data, feeds, IndexNow |
| `protocols` | how a results file is served, and what may appear inside one |
| `skins` | the look of the site: light and dark kept as they are, designers' skins, their checks |
| `specs` | spec-driven development: the constitution, `specs/site/`, a feature from issue to spec, plan and code |
| `interface` | how a page should look and behave -- phone first, nothing that jumps, qualities and patterns of the look, tap targets, fit, contrast -- and its checks |
| `virtual-members` | people without accounts a member adds: the member's word, limits, adding hundreds from a list in one request, entering them for races, naming their bibs and handing them over to their own account or to another mentor |
| `virtual-ride-routes` | building a route for the virtual ride as the real place is: the roads it meets and turns on, widths and lanes, the rider on the right, buildings and their floors, relief and the far view, tunnels, bridges, water and trees, sources and checks |
| `virtual-ride-kits` | a team's kit for the virtual ride's riders: from its photos, its name on the back above a race's number as well as the front, both figures, its place in the list, its tests |

## Quick facts

- Tests: `.venv/bin/python -m pytest -n 10` (xdist; a serial run is too slow to iterate on).
  End-to-end Playwright tests live in `tests/e2e/` and are excluded by default.
- Lint and format: `ruff` via pre-commit; `mypy` runs there too.
- Every reader-facing URL carries a language prefix (`/ru/`, `/kk/`, `/en/`); machine-facing ones
  (`/api/v1/`, admin, media, sitemap, robots) do not.
- A merged change goes live at night: a Render Cron Job (`render.yaml`) runs
  `scripts/deploy_if_behind.py` at 02:07 in Almaty (21:07 UTC), which deploys `main` when
  `/api/v1/version/` names another commit; `.github/workflows/deploy.yml` is its fallback at 03:37,
  04:37 and 05:37, inside the window that closes at 06:00 (01:00 UTC). Run that workflow only on
  the maintainer's word -- every deploy takes the site down for up to a minute.

## Coding agent context

Codex reads this file at startup. The skills named in the table above are files:
`.agents/skills/<name>/SKILL.md`. Read the one that covers the task before starting it --
nothing loads them automatically.

Claude keeps the same guidance under `CLAUDE.md` and `.claude/skills/`, byte for byte apart
from the agent's own name. A convention that changes has to change in both, or the next
session with the other tool works from the old rules.

`.codex/hooks.json` runs `.codex/hooks/post_edit.py` after `apply_patch` (and after a plain
editor tool): it formats edited Python with `ruff` and reports non-ASCII bytes using the same
patterns as the pre-commit gate, kept in `.codex/hooks/checks.json`. It reports a finished
edit rather than preventing one, and a file written straight from the shell never reaches it --
only the commit gate catches that. Its tests live in `tests/test_codex_hook.py`, because
pytest does not look inside a directory whose name starts with a dot.
