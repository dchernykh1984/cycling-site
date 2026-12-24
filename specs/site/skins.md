# Site Specification: Skins (the look of the site)

**Status**: Baseline -- describes the site as it works today
**Verified against**: `main` on 2026-10-21
**Code**: `skins/`, `cycling_site/skins.py`, `cycling_site/templates/_skin_select.html`,
`cycling_site/static/js/cycling_site.js`, `cycling_site/templates/_skin_offer.html`,
`home/management/commands/startskin.py`,
`scripts/demo_seed.py`
**Tests**: `tests/test_skins.py`, `tests/test_skin_choice.py`, `tests/test_skin_templates.py`,
`tests/test_skin_offer.py`, `tests/e2e/test_skin_offer.py`, `tests/test_signing_out.py`,
`tests/e2e/test_sign_out_stays.py`,
`tests/test_startskin.py`, `tests/e2e/test_theme_choice.py`, `test_skin_of_its_own.py`,
`test_skin_contrast.py`, `test_contrast_helper.py`; CI `e2e-skin` jobs
**Related**: [accounts](accounts.md), [site shell](site-shell.md); `skins/README.md` for designers and
the `skins` skill for agents (issue #324)

## Overview

The look of the site is a skin, one folder each under `skins/`. Light and dark are the site's own
and the two base modes; designers add skins of their own -- any CSS, a script, fonts, their own
copies of any template -- without touching the site's code. A reader picks a skin from the list
behind the moon/sun button. Two skins carry the team's look: UBT Almaty (`orange`, on the light
mode) and Dark UBT (`ubt-dark`), the same pages, fonts and orange on the dark mode, with copies of
UBT Almaty's templates of its own.

## User Scenarios

### Story 1 -- Pick a look (P1)

1. **Given** the button in the navbar (or on the profile), **Then** it shows the mode the page is in
   -- a moon in a dark skin, a sun in a light one -- and opens the list of all skins, named in the
   reader's language; on a phone the list opens to the right of the button and stays on screen.
2. **Given** a reader switches between light and dark, **Then** the page changes in place; going into
   or out of any other skin reloads the page once saved.
3. **Given** a member, **Then** the choice is kept in their profile; **given** a guest, in a `skin`
   cookie (an old choice left in the browser's storage is carried over on the first visit, and a
   page drawn in a skin with templates of its own is drawn again in the choice, not recoloured).
   **Given** a member signs out, **Then** their skin goes into the cookie, over any choice made there
   as a guest, and a skin on offer they tried is not offered again: the page keeps its look.
4. **Given** a key no folder answers to any more, **Then** the page is drawn in `DEFAULT_SKIN`
   and the stored choice is left as it is.
5. **Given** a first visit, or a new member, **Then** the site opens in `DEFAULT_SKIN`: UBT Almaty
   (`orange`). Tests never rely on it -- each sets the skin it checks, the browser suite light
   unless `E2E_SKIN` names another; making the default follow the most used skin is issue #347.
6. **Given** `SKIN_OFFER` names a skin (now `DEFAULT_SKIN`, UBT Almaty) and a reader is in another
   one, **Then** a line under the menu asks them to try it, with a button that switches to it.
   Once a page has been drawn in that skin -- by the button or the menu -- the line never shows to
   them again, whatever skin they go back to: a member's profile keeps it (`tried_skins`), a
   guest's `skin_offer` cookie -- noted on a page read, never on the API, a file or a form post. A first visit opens in the skin on offer and is never asked. A new skin worth
   recommending is a new `SKIN_OFFER`.

### Story 2 -- A designer adds a skin (P1)

1. **Given** `manage.py startskin <key> --mode light|dark`, **Then** a valid skin folder is laid out.
2. **Given** a skin's `templates/<path>`, **Then** it replaces the site's template at that path for
   that skin's readers only; the template cache keeps one copy per skin, and `runserver` picks up an
   edit without a restart.
3. **Given** a skin's `skin.css` and `skin.js`, **Then** they are on the page only while it is chosen.

### Story 3 -- Nothing breaks unnoticed (P1)

1. **Given** every skin but light, **Then** the site's browser tests run again with it as the
   starting skin, including the contrast check; a change that turns a skin red does not merge until
   the skin is green again. The virtual ride's own tests stay out of a skin's run: the trainer is a
   static file no skin reaches. The site's page that frames it (`/<lang>/virtual-ride/`) takes the
   skin, so a test that opens it, or any other page the site draws, is marked `site_pages` and stays;
   one that opens such a page unmarked in the test's own browser context fails in the light run
   (`tests/e2e/conftest.py`), and one that looks at a page fetched another way is marked by hand.

### Edge Cases

- Fonts of a skin are named `skin-<key>-<role>`, present in `fonts/` and licensed, or the registry
  refuses the folder.
- A skin's key is at most 32 characters (the profile field); the manifest's ru/kk/en names are
  stored as ASCII escapes by a pre-commit hook.
- Contrast is judged as drawn: colours of any format, transparency and opacity blended over what
  lies beneath; filters, blend modes and background images under text are refused, not guessed.

## Functional Requirements

- **FR-SKN-001**: A skin is `skins/<key>/manifest.json` (names in the site's languages, base mode,
  order) and `skin.css`; optional `skin.js`, `templates/`, `fonts/`.
- **FR-SKN-002**: Light and dark stylesheets are always on the page; a designer's skin adds its own
  after them only while chosen.
- **FR-SKN-003**: Text in a designer's skin is at least 4.5:1 against what it is drawn on (3:1 for
  large text) at rest, under the pointer and in focus; light and dark keep their recorded shortfalls
  as floors.
- **FR-SKN-004**: At most one skin is on offer at a time (`settings.SKIN_OFFER`; empty for none),
  asked once of readers in any other skin until they have been in it.
- **FR-SKN-005**: The theme and every font of a page, the virtual ride's too, are the site's own files
  (`cycling_site/static/vendor/bootswatch/`, `trainer/static/trainer/virtual-ride/fonts/`): a page waits for no
  other host before it shows, and Google Fonts is asked for nothing (the maintainer, 2026-12-24;
  `tests/test_theme_files.py`, `desktop/test/fonts.test.js`).

## Key Entities

- **Skin** (from the registry): key, mode, order, names, whether it has a script.
- **User.theme** / the `skin` cookie: the chosen key.

## Local assumptions

- **Accepted** (maintainer, 2026-10-22: asked for UBT Almaty as the default). A first-time guest and a
  new member, wherever they are, see the UBT Almaty skin -- the team's brand, an Almaty home page
  -- because `DEFAULT_SKIN` is `orange`.
- **Accepted** (maintainer, 2026-10-21: the three languages are deliberate and a fourth is not planned -- it would mean translating every event and article, beside which naming the three in code costs nothing). A manifest must name its skin in exactly Russian, Kazakh and English: the list is a constant in
  `cycling_site/skins.py` (`LANGUAGES`), not the site's `LANGUAGES` setting.

## Open Questions

- None known.
