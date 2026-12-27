# Site Specification: Running the site

**Status**: Baseline -- describes the system as it works today
**Verified against**: `main` on 2026-10-21; the night deploy's two schedules against branch
nightly-deploy-render-cron on 2026-11-26
**Code**: `cycling_site/settings/` (`base.py`, `prod.py`), `scripts/backup.sh`, `scripts/restore.sh`,
`scripts/restore_smoke_test.sh`, `scripts/deploy_if_behind.py`, `render.yaml`, `.github/workflows/`,
`accounts/management/commands/migrate.py`
**Tests**: `cycling_site/tests.py` (logging, media), `tests/test_media_disk_reserve.py`, `tests/test_media_disk_warning.py`, `accounts/tests.py` (initial superuser, site
host), `tests/test_agent_schedules.py`, `tests/test_deploy_if_behind.py`
**Related**: the `production-access` and `shipping-changes` skills; `README.md` ("Deployment",
backups)

## Overview

The site runs on Render behind Cloudflare. A push to `main` runs CI; the site is deployed at night
(issue #153), migrating the database before it serves. Backups of the database and media can be taken and
restored, locally or onto production.

## User Scenarios

### Story 1 -- Ship a change (P1)

1. **Given** a pull request, **Then** CI runs pre-commit (ruff, mypy, ASCII, requirements export),
   commitizen, the unit tests with coverage of 90% or more, the dependency audit -- the site's packages, the
   agents', and what the desktop app ships, Electron included --, and the browser
   suite on five browser/device combinations -- the checks of what the virtual ride's scenes are
   built of once, in desktop Chromium --, and once per skin without the virtual ride's own tests
   (`skins.md`).
2. **Given** a merge to `main`, **Then** it reaches the site at night. The web service's auto-deploy is
   off. `scripts/deploy_if_behind.py` deploys `main` between 21:00 and 01:00 UTC (02:00-06:00 in
   Almaty), and only when two things hold: the site names another commit at `/api/v1/version/`, and
   every check `main`'s push started is green (CI, the Dropbox check, any added later; not the desktop
   app's release nor its packs, which put nothing on the site). It waits up to 30 minutes for a check
   still running, and a red one holds the deploy, by night or by hand. It then waits until the site
   names the new commit, so a deploy that fails turns the run red.
   - The night run is a Render Cron Job at 21:07 UTC (`render.yaml`). GitHub starts a cron when it
     has capacity: on three nights of the four from 2026-11-22 none of the workflow's hourly runs
     started inside the window. Render e-mails a failed run when the workspace's notifications
     include failures.
   - `.github/workflows/deploy.yml` is the fallback: GitHub is asked for a run at 22:37, 23:37 and
     00:37 UTC, after the Render run has ended, so the two never deploy at once.
   - An urgent change goes out by running the workflow by hand, or with Render's Manual Deploy.
   - Render runs `migrate` as a pre-deploy step while the release before still serves: a new column the code
     writes keeps a default in the database (`db_default`), or that release's rows are refused meanwhile.
   - That pre-deploy runs on a machine of its own without the persistent disk: a
     migration cannot write the disk's files (Render's docs), so the virtual rides' tracks the database held were
     moved to the disk by the running site (#597), and the migration that dropped the database's copy
     (`trainer/migrations/0032_ride_tracks_on_the_disk_alone.py`) checks the marks the move left, never the files:
     a track the database alone still holds stops it, nothing dropped.
   - The site's one gunicorn worker starts a background thread (`gunicorn.conf.py`, `trainer/sending.py`) that
     sends the rides waiting for Strava and intervals.icu; a restart, the nightly deploy's too, loses nothing. A
     round runs under a Postgres advisory lock, and one that fails mails the admins (`cycling_site/logconfig.py`), at
     most once an hour (`trainer/alarms.py`). The background rounds of timing by tracks (`tracking/recount.py`) tell
     them the same way, each of the two with its own letter an hour.
   - The virtual rides' track files are not held to the media disk's reserve: no ride is refused for the
     reserve's sake. One whose track file cannot be written -- the disk full or gone -- is not saved, the admins
     told (`trainer/tracks.py`).
   - Configuration comes from environment variables set on Render.
3. **Given** a reader's request, **Then** it passes through the site's Cloudflare zone -- the apex
   record is proxied -- which adds the visitor location headers the guest's region is read from
   (#332, [calendar](calendar.md)) and gives up on an answer after 100 seconds (the README's
   Deployment section). Its Browser Integrity Check refuses Python's default user agent (403,
   "error code: 1010"), so the import agents name themselves (`agent/site_api.py`); for `/api/`
   the check is to be switched off, since the timing tools in the field send that default.

### Story 2 -- Keep the data safe (P1)

1. **Given** `scripts/backup.sh` (`--production` for the live site), **Then** a timestamped backup
   holds the database dump and the media files (pulled over SSH from the Render disk) -- the virtual rides'
   tracks among them, under the disk's private part (`trainer/tracks.py`). Render also snapshots the disk once a
   day and keeps a snapshot seven days.
2. **Given** `scripts/restore.sh`, **Then** a backup is restored into the local database, or onto
   production with `--production-restore` (schema reset, then restore, then migrate); a live host is
   restored in two passes -- the database while the service is suspended, then the media
   (`--media-only`) once it runs again.
3. **Given** a change touching many rows, **Then** the practice is to try it first against a
   restored backup in a scratch database (the `production-access` skill).

### Story 3 -- Look into production (P2)

1. **Given** the maintainer's SSH access, **Then** a shell on the running container runs management
   scripts; the application log of the current container is at `logs/django.log`; HTTP access logs
   are in Render's dashboard.
2. **Given** a server error, **Then** it is mailed to the admins (not in debug); a connection Gunicorn reports as a socket's error with its
   peer gone -- a write timed out, a connection refused or aborted -- is only logged (`cycling_site/logconfig.py`),
   while one reset or broken Gunicorn itself logs below the site's level.

### Edge Cases

- Media lives on a mounted disk (`/var/media`) that survives deploys; the site serves it itself.
- Every upload leaves that disk `MEDIA_DISK_RESERVE_MB` (500) free, one setting for all of them
  (`cycling_site/storage.py`): the media storage refuses a file that would cut into it -- the events' files and
  materials, the gallery, protocols, Wagtail's images and documents -- and event photos' thumbnails, written by
  hand, ask the same. The site's forms say so on the form; the API answers 507 with the reason; anything else
  (Wagtail's admin) gets a page that says so, 507, and nothing of the file is kept. Wagtail's renditions, the
  smaller copies a page makes of a picture already kept, alone may go below it: refusing one would fail a
  reader's page (the maintainer, 2026-12-02).
- Below `MEDIA_DISK_WARN_MB` (1024) free on that disk, the address the site sends its mail from
  (`DEFAULT_FROM_EMAIL`) gets one letter a day, in Russian, Kazakh and English: how much is free of how much,
  that uploads stop at the reserve, and where to make the disk larger (`stats/disk.py`). A web process looks
  at the disk an hour of requests apart (`stats.middleware.DiskWarningMiddleware`); the site is asked something
  every day -- the nightly deploy asks its version at least -- so the letter comes whether anything is uploaded
  or not. The day is kept in the database (`stats.DiskWarning`), so deploys and processes send it once; a
  letter the mail server refuses is tried again. 0 sends none; a mark at or below the reserve is reported by
  `manage.py check` (`stats.W001`). Both marks sit side by side in the settings (the maintainer, 2026-12-02).
- A participant makes at most `REPEATS_PARTICIPANT_DAILY` (3) copies of other members' events -- repeats of such
  copies included -- in any 24 hours, read from the environment beside the file caps; an organizer has no such cap
  ([events](events.md) FR-EVT-002b, issue #613). Each such copy waits for a moderator, so the number sets how fast
  the queue can grow.
- On deploy the default Wagtail/Django site's host is synced from the primary host setting.
- The events agents run on GitHub Actions on their own schedules, independent of deploys.

## Functional Requirements

- **FR-OPS-001**: Secrets come from the environment, never from the repository; so do the hosts,
  apart from the site's own names listed under "Local assumptions". The secrets of GitHub Actions
  are the `production` environment's, whose deployment branches are `main` only: no workflow on
  another branch receives them, and none is a repository secret. The deploy, the agents and the
  Dropbox check run by hand, or run again, for the repository's owner only.
- **FR-OPS-002**: Dependencies are locked with uv; `requirements.txt` is exported from the lock, and
  so is `requirements-agents.txt`, with hashes, for the agents' jobs (FR-AGT-007 in events-agents.md).
- **FR-OPS-003**: An upload opened at its `/media/` address cannot act as a page of the site
  (`cycling_site/urls.py`, `serve_media`): every file but a PDF carries `Content-Security-Policy:
  sandbox` (a browser's PDF viewer may refuse a sandboxed document), and HTML and XML are downloaded
  rather than shown. The private prefix and the protocol folders are not served there at all. Any
  other file opens for whoever has its address, one of a hidden, invite-only or unpublished event
  too -- its page alone is shut (the maintainer, 2026-12-24) --; only a file still waiting for its
  form has an address nobody can guess.

## Key Entities

- None of its own.

## Local assumptions

- Production settings list the site's own host names in code (`cycling_site/settings/prod.py`:
  `universalbicycle.team`, `www.universalbicycle.team`) beside those read from the environment.
- Production settings name Cloudflare's `CF-Connecting-IP` as the header holding a visitor's address
  (Render passes every request through Cloudflare); `CLIENT_IP_HEADER` in the environment names
  another host's header, or none.

## Open Questions

- None known.
