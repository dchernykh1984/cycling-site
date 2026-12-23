# Skins

Every folder here is a skin a reader can pick from the list behind the moon/sun button in the
navbar (and on their profile). A skin can change the whole look of the site, desktop and phone:
its colours and fonts, any rule of its stylesheet, and the markup itself -- any template of the
site can be replaced by the skin's own copy. Readers who did not pick the skin never see any of it.

`light` and `dark` are the site's own themes. They are also the two base modes every other skin
builds on, and they do not change without the maintainer (see "Checks" below).

## Starting a skin

```
.venv/bin/python manage.py startskin ubt --mode light
```

creates `skins/ubt/` with a manifest and an empty stylesheet, already valid. The folder name is the
skin's key: lowercase letters, digits and dashes, at most 32 characters. Profiles and cookies store
it, so **never rename a folder**. Deleting one is safe: whoever had picked it gets the default skin
(`DEFAULT_SKIN` in `cycling_site/settings/base.py`) until they pick again.

## What a skin is

```
skins/<key>/
    manifest.json   name in three languages, the mode it builds on, its place in the list
    skin.css        its stylesheet
    skin.js         optional: behaviour of its own
    templates/      optional: its own copies of the site's templates
    fonts/          optional: its font files and their licence
```

Only `manifest.json` and `skin.css` are required.

### manifest.json

```json
{
  "name": {"ru": "...", "kk": "...", "en": "..."},
  "mode": "light",
  "order": 30
}
```

- `name` -- shown in the list in the reader's language; all three are required. Write the Russian
  and Kazakh names as they read: the pre-commit hook rewrites them as `\uXXXX` escapes (the
  repository keeps json files ASCII), fails once, and the second commit goes through.
- `mode` -- `light` or `dark`: Bootstrap's colour mode for the page, and everything in
  `skins/<mode>/skin.css` applies before the skin's own stylesheet.
- `order` -- position in the list; light is 10, dark is 20.

### skin.css

Any CSS. It is on the page only while the skin is chosen, after Bootstrap (the Lux theme), the
site's stylesheet and the mode's stylesheet, so it wins any tie. Picking a skin of its own reloads
the page once to bring it in.

A skin on the dark mode can start from the variables the dark mode paints with; they are listed,
with what each paints, at the top of `skins/dark/skin.css`:

```css
:root[data-skin="<key>"] {
    --skin-accent: #fc6104;
    --skin-on-accent: #000;
}
```

Both modes name the colours of an event's route track on its map at the top of their stylesheets:
`--skin-route` for the line and the arrows along it, `--skin-route-halo` for the edge that keeps
them readable on the satellite layer. The map's own tiles stay light in every skin, so the line is
drawn against them, not against the page. A skin on either mode sets its own the same way:

```css
:root[data-skin="<key>"] {
    --skin-route: #0b7285;
}
```

### Protocols drawn from their data

A protocol uploaded as a structured document (issue #310) is drawn by the site itself, in
`protocols/static/protocols/protocol.css`, from the theme's Bootstrap variables -- so it already
takes a skin's colours. To restyle it further, target these classes from `skin.css`:

| Class | What it is |
| --- | --- |
| `.protocol-doc` | the whole protocol |
| `.protocol-header`, `.protocol-footer` | the conditions above the tables (in a box), the officials below them (one line) |
| `.protocol-field`, `.protocol-field--<key>` | one labelled line (`weather`, `referee`, ...) |
| `.protocol-panel`, `.protocol-search`, `.protocol-groups`, `.protocol-groups-label`, `.protocol-toggle`, `.protocol-columns`, `.protocol-column-set`, `.protocol-mode` | search, category chips and their "Category:" label, the document's switches, the "Columns:" chips and the all-columns chip last |
| `.protocol-table`, `.protocol-group-row` | a table and its row of column groups |
| `.protocol-row`, `.protocol-row.status-<s>` | a competitor's row; `<s>` is `dnf`, `dns`, `dsq`, ... |
| `.protocol-cell-sub` | a cell's second lines (gap, laps) |
| `.protocol-line` | a second line a switch shows and hides (a lap's statistics) |
| `.protocol-note` | the always-visible note under a row (reasons for a DSQ) |
| `.protocol-row-expand`, `.protocol-details` | the button and the row of columns that do not fit |
| `.protocol-ladder`, `.protocol-ladder-stages`, `.protocol-ladder-stage`, `.protocol-ladder-stage-title`, `.protocol-ladder-slot`, `.protocol-ladder-heat`, `.protocol-ladder-heat-title`, `.protocol-ladder-join`, `.protocol-ladder-vacant` | a knockout: its stages, a heat's place in a stage, the lines between heats, a heat nobody is seated in yet |

Do not hide columns from a skin: which columns a phone shows is the protocol's choice (column
priorities), and the header groups are recounted only for columns the script hides.

### templates/

A file at `skins/<key>/templates/<path>` replaces the site's template at the same `<path>`, for
readers of this skin only. To change a page, find its template -- `cycling_site/templates/` holds
the shared ones (`base.html` is the frame of every page), each app keeps its own under
`<app>/templates/` -- copy it into the skin at the same path and edit the copy. What a template
can show is what its original uses; new data on a page is a change to the site's core, for the
maintainer.

Two things to keep in a copy:

- **The parts the site's tests work through.** The site's browser tests run in every skin (see
  "Checks"), so a button or a field they can no longer find fails them -- the failure names the
  missing element.
- **Translations.** Keep `{% trans %}` / `{% blocktrans %}` around the text; a new phrase needs its
  Russian and Kazakh in the translation catalogues, which is the maintainer's part.

When the maintainer later changes a template the skin has copied, the copy does not change with
it; the tests running in the skin show where it fell behind. A change that turns a skin's tests red
is not merged until the skin is green again: either its designers fix the skin, or the same pull
request fixes it.

### skin.js and fonts/

`skin.js` is loaded after the site's own script, only while the skin is chosen.

A font of the skin's own goes into `fonts/` with its licence (`LICENSE...` or `OFL.txt`), and its
`@font-face` family is named `skin-<key>-<role>` -- `skin-ubt-heading`, `skin-ubt-body` -- so two
skins never mean each other's font:

```css
@font-face {
    font-family: "skin-ubt-heading";
    src: url("fonts/heading.woff2") format("woff2");
}
```

## Looking at a skin locally

A database of its own, filled with sample events, news, registrations and accounts:

```
createdb skins_demo
export DATABASE_URL=postgres://localhost/skins_demo
.venv/bin/python manage.py migrate
.venv/bin/python manage.py shell < scripts/demo_seed.py
.venv/bin/python manage.py runserver
```

Then pick the skin from the list. Signed-in pages: sign in as `member_light@example.com` (a
participant) or `admin_light@example.com` (an admin), password `visual-pass-1`.

## Checks

On every pull request, and locally:

- `.venv/bin/python -m pytest tests/test_skins.py -n 0` -- every folder is a valid skin: manifest
  complete, key short enough, names escaped, fonts named for the skin, present and licensed.
- `E2E_SKIN=<key> .venv/bin/python -m pytest tests/e2e` -- the site's browser tests with the skin
  as everyone's starting skin, including `test_skin_contrast.py`: text at least 4.5:1 against what
  it is drawn on (3:1 for large text), at rest, under the pointer and in focus. The virtual ride's
  own tests stay out: the trainer, a static page in a frame, takes no skin. The site's page around
  it does, and the tests that open it, or another page the site draws, stay. CI runs this for every
  skin in its own job.
- `E2E_SKIN=<key> .venv/bin/python -m pytest tests/e2e/test_interface_rules.py -n 8` -- the part of
  that suite a skin most often breaks: the header of the calendar, the list and the map measured by
  the interface rules (`.claude/skills/interface/SKILL.md`) -- every control big enough to tap,
  every label inside its control, text and borders that can be seen, the selected choice plainly
  selected. The list of breaks known when a rule came in (`KNOWN`) can excuse a colour only in light
  and dark, the maintainer's skins: a designer's skin answers for its own colours.
