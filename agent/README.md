# Events agent

A scheduled tool that discovers cycling events from a curated list of websites and calendars and proposes them to the
site as **pending** competitions for a human moderator to approve. It is one of several ways events
get added - the normal GUI/API flows for real users are unchanged.

## How it works (one run)
1. Reads `events_sources.yaml` (repo root, re-read every run) and `agent/guidance.md`.
2. Asks the site API for what it already knows: approved + its own pending (to avoid duplicates)
   and its own **rejected** events with reasons (to avoid re-proposing similar ones). Both lists,
   plus events accepted earlier in the same run, are shown to the LLM so it can skip near-duplicates
   that the exact-match dedup would miss.
3. Fetches each source, handled by its type (see **Sources** below): organizer sites, event
   **aggregators**/calendars (more of the page's links are surfaced so the model can follow each
   race to its own page), and **public** Telegram channels via the `t.me/s/<channel>` web preview.
   Telegram that needs an account (public groups/users, and private `t.me/+invite` / `t.me/c/...`
   chats) is skipped and logged for now.
4. An LLM (DeepSeek by default, any OpenAI-compatible endpoint) extracts event candidates.
5. Drops anything already known or previously rejected, keeps only valid future events, and
   proposes at most `MAX_EVENTS_PER_RUN` (default **25**) via `POST /api/v1/competitions/`
   (organizer token -> status `pending_approval`).
6. **Second pass (enrichment):** before posting, for each accepted event that links to its own
   specific web page, the agent fetches that page and asks the LLM to refine the event (formatted
   description, exact date, route/registration links, location). Any failure falls back to the
   first-pass data. Toggle with `AGENT_ENRICH_DETAILS` (default on). It cannot run JavaScript, so
   JS-only pages add little.

The agent is **stateless**: the site itself is its memory (it re-derives "already there" and
"rejected, don't repeat" from the API each run).

## Sources (`events_sources.yaml`)
The source list lives in `events_sources.yaml` at the repo root, grouped by type. Each entry is a
bare string (URL or `@handle`) or a mapping with `url` plus optional `hint` (a free-text nudge for
the model), `enabled: false` (to pause a source) and `read` (for a site drawn in the browser, its
page empty without it: the address its events come from, such as its calendar API -- JSON there is
read as a page, each object's address a link named after its title) and `details` (where each
event's details are when its own page is as empty, `{page}` standing for the last part of the
page's address: the event is enriched from there). Types:
- **aggregators** - calendars/platforms listing many organizers' races; the model is told to link
  each race's own page as `source_url` (never the aggregator), and more of the page's links are
  surfaced so it can find them.
- **organizers** - a single organizer's own website, scanned for their upcoming races.
- **telegram_public** - public broadcast channels read via the `t.me/s/<channel>` preview (no login).

Anything needing a logged-in Telegram account -- private channels (`t.me/+...`, `t.me/c/...`) and
public groups without a `t.me/s/` feed -- lives in `telegram_channels.yaml` instead and is read by
the Telegram agent (`telegram_agent/`, see its README for the service account, the secrets and the
privacy notes). Entries of those kinds left in this agent's file are still skipped, with a pointer.

## Guardrails
- Hard cap of `MAX_EVENTS_PER_RUN` proposals per run, and of `MAX_EVENTS_PER_SOURCE` (default **5**)
  from any single source, so one endless calendar cannot take the whole run.
- Dedup against existing + past rejections: exact (title+date) plus fuzzy, so a near-duplicate of
  an existing event -- same words, close date, worded differently, or in **another language** (the
  ru/kk/en titles are compared per-locale) -- is dropped too.
- Every page and track is fetched over http(s) from public addresses only: a link a page carries may
  point anywhere, a cloud-metadata endpoint or an internal service among them (`agent/fetch.py`).
- `AGENT_DRY_RUN=true` (or the workflow's `dry_run` input) logs candidates without posting.
- `SITE_TIME_ZONE` (an IANA name; the workflows give the site's own) is where a run's "today" is read;
  unset, it is the runner's UTC day, which for a night run east of Greenwich is still yesterday.
- A human moderator approves everything - nothing goes public automatically.

## Running locally
```
SITE_BASE_URL=https://universalbicycle.team \
AGENT_API_TOKEN=... LLM_API_KEY=... LLM_BASE_URL=https://api.deepseek.com \
MAX_EVENTS_PER_RUN=10 AGENT_DRY_RUN=true \
AGENT_ENRICH_DETAILS=true \
python -m agent.run
```
(only `beautifulsoup4` is needed beyond the standard library)

## Secrets (GitHub -> Settings -> Environments -> `production`)
The environment's deployment branches are `main` only, so no other branch's workflow receives them.
- `AGENT_API_TOKEN` (secret) - API token of a dedicated **organizer** account (the "bot").
- `LLM_API_KEY` (secret) - DeepSeek (or other) API key.
- `LLM_BASE_URL` (secret) - e.g. `https://api.deepseek.com`.
- `SITE_BASE_URL` (secret, optional) - the site to post to, e.g. `https://universalbicycle.team`
  (defaults to the production URL if unset).

The model is no secret: it is named in code, `DEFAULT_LLM_MODEL` in `agent/config.py`, shared by the
two agents, and a provider renaming its models is a one-line change there. `LLM_MODEL` in the
environment overrides it, to try another model in a local run. The pipeline's `llm-model` job asks
the provider's list of models (`python -m agent.check_model`, no tokens spent) on main, where the
key is, and goes red when the name is no longer on it.

Runs on the schedule in `.github/workflows/agent.yml` (its comment says why that slot), and on
demand via the **Run workflow** button (owner only). Scheduled runs only fire from the default
branch (`main`).
