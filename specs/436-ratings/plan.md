# Implementation Plan: the participants' rating (issue #436)

**Spec**: `spec.md` (decisions 12-31); the site's behaviour: `specs/site/ratings.md`, story 5.

## Constitution Check

- **VI, no local or sport-specific code**: which disciplines rate together, the age groups and their half-lives
  are data (`RatingGroup`, `AgeGroup`), kept in the admin and through the API; the defaults are a file sent after
  the deploy. The code names one program, CupProtocolGenerator, the timing tools' own (a local assumption, listed).
- **IV, three languages**: groups and age groups are named in ru, kk and en; every string is translated.
- **VII, the API**: lists, cards, a member's own and the data have their operations.

## Data model

- `ratings.RatingGroup` (name ru/kk/en, order, disciplines, event types), `ratings.AgeGroup` (name ru/kk/en,
  age from and to, half-life in months, order); `protocols.ProtocolSection.discipline` and `updated_at`.

## Modules

| Module | What it does |
| --- | --- |
| `ratings/strength.py` | the arithmetic: race scores, ratings, pools; pure Python (`statistics.NormalDist`) |
| `ratings/results.py` | what counts and whom a row names: documents, entries by bib, groups, laps |
| `ratings/participants.py` | the snapshot (kept in the cache under a stamp of what it is made of, an hour at most), lists, cards, a member's own |
| `ratings/config.py` | the groups and age groups replaced as one, checked |
| `ratings/views.py`, templates | the participants' part, a card; `accounts`: "My ratings" |
| `api/endpoints/ratings.py`, `api/endpoints/protocols.py` | the operations; a section's discipline |

## Rollout

1. Deploy (migrations: `ratings.0003`, `protocols.0008`).
2. An admin sends `rating-defaults.json` with `PUT /api/v1/ratings/config` (on the maintainer's word).
3. Organizers of events of several disciplines choose their sections' disciplines when they want them rated.
