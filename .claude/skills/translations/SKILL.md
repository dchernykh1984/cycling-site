---
name: translations
description: Three locales, gettext catalogues and the traps that silently swallow a translation in this repository. Read whenever a change adds or edits a user-visible string.
---

# Translations

`ru` (default), `kk`, `en`. Interface strings live in gettext catalogues under
`cycling_site/locale/<locale>/LC_MESSAGES/django.po`; content lives in per-locale model columns.

## Data fields

Localize reader-facing names, titles, captions and descriptions by default: non-page models use
django-modeltranslation with ru / kk / en columns, and forms and administration expose each one.
Preserve existing text in a data migration; read the active locale with the site's fallback and
write the actual locale columns so a fallback is never copied into an empty translation.
A document such as a knowledge article may instead belong to one locale and be listed only in
that locale. IDs, dates, numbers and URLs are not translated. Record any other exception in the
area's specification. A new field's review checks display, editing, migration and empty locales.

## Adding a string

1. Wrap it: `{% trans "..." %}` in templates, `gettext` / `gettext_lazy` in Python. Source strings
   are English -- the repository is ASCII-only.
2. `.venv/bin/python manage.py makemessages -l ru -l kk --no-obsolete`
3. Fill in `msgstr` for both catalogues.
4. `.venv/bin/python manage.py compilemessages`
5. Commit the `.po` **and** the `.mo`.

## Strings the site's packages bring

django-allauth ships no Kazakh, and Django's own Kazakh lacks the password rules, most form errors
and the page that refuses a form without its CSRF cookie. A string a package leaves untranslated
falls back to Russian, the default language, not to English -- on a `/kk/` page it reads as plain
Cyrillic and passes every other check. Their Kazakh lives in
`cycling_site/locale_third_party/kk/LC_MESSAGES/django.po`, the second entry of `LOCALE_PATHS`.
A string Django's own Russian lacks as well -- Django 6's "- Select an option -", the empty choice
of a select -- shows in English on both; its Russian sits beside it, in `locale_third_party/ru/`.

- `makemessages` writes only to the first entry and never touches this one: edit it by hand (or
  with `polib`), copying each msgid exactly as the package has it -- curly quotes, placeholders and
  line breaks included -- then `compilemessages` and commit the `.po` and the `.mo`.
- The site's own catalogue comes first and wins, so a string it already translates is left out.
- `tests/test_kazakh_account_pages.py` holds the account pages, their errors, the confirmation mail
  and the CSRF refusal against the packages' Russian: a release that brings a new string fails it,
  and the string goes into this catalogue.
- The account mails choose their own language (`accounts.adapters`, FR-ACC-018 in
  `specs/site/accounts.md`): one about the account the visitor is signed in as, or has just signed
  up, comes in the profile's language, else the page's; any other -- a reset asked for signed out --
  in all three, one after another. Russian in such a mail is by design, not a missing string.

## The traps

- **A few strings added by hand go at the catalogue's end, as text.** `polib`'s `save()` wraps every
  entry again at its own width, and `makemessages` writes every reference again: either turns a few
  lines into thousands, and a review drowns in them. Append the `#:` line, the msgid and the msgstr to
  each `.po` as plain text, then `compilemessages`.
- **Fuzzy entries are ignored at runtime.** `makemessages` marks a changed string fuzzy and keeps
  the old translation next to it; gettext then serves the English source. Clear the flag whenever
  you touch an entry (`entry.flags.remove("fuzzy")` if you edit catalogues with `polib`).
- **Never put non-ASCII in source files.** A pre-commit hook rejects python, markdown, yaml, toml,
  shell and json containing it, and ruff flags Cyrillic letters that look like Latin ones. Assert
  against `gettext("...")` under `translation_override` in tests rather than pasting the Russian.
  Where a Cyrillic constant is unavoidable in code, build it from code points and say why.
- **The URL decides the language**, not the browser: `/ru/`, `/kk/`, `/en/`. A test that wants the
  English page must request the English address -- `HTTP_ACCEPT_LANGUAGE` no longer changes
  anything. `tests/language_urls.in_language(url, "en")` does the rewriting.
- **The active language leaks between tests.** A root `conftest.py` fixture resets it; when a test
  queries a modeltranslation field (`name`, not `name_ru`) it is reading whatever language is
  active, which is a common source of confusing failures.
- **Kazakh letters, not their look-alikes.** Write Kazakh with its own letters: a plain Russian
  "k" for "q", "n" for "ng", "u" for "u-straight", or a Latin "i" for the Kazakh one, is a misspelling
  a Kazakh reader sees at once ("Shygu" for log out was one). `tests/test_catalogues.py` checks every
  catalogue for a Latin letter inside a Cyrillic word, a letter typed three times, and a lost
  placeholder or tag; `tests/test_kazakh_catalogue.py` pins the words already put right.
- **One word for one thing.** The Russian catalogue calls an event "meropriyatie" and the Kazakh one
  "is-shara"; a region is "aimaq" in Kazakh. In Kazakh an account is "tirkelgi", a comment "pikir",
  an announcement "anons" ("khabarlama" is a message), and the mail in a sentence "elektrondyq
  poshta" -- a field's label stays "Email". The member's own page is "lichnyi kabinet" in Russian and
  "zheke kabinet" in Kazakh, as the menu names it, in every hint and button that sends a member there;
  what speaks of its data ("Edit profile") keeps "profil'". The catalogue checks guard all of them
  (`tests/test_profile_name.py` the page's name).
- **Chrome has no Kazakh dates.** `toLocaleString('kk-KZ')` writes "M12 24, Thu" there, and a figure with
  a point; Safari writes both right, so a look at one browser does not show it. A page writes them itself:
  `dateWords` and `numF` in the trainer's `js/i18n.js`, `dayWords` in `tracking-map.js`.
- **A package's string is ours to override, by accident too.** The site's catalogues come first in
  `LOCALE_PATHS`, so an entry with a package's msgid renames the package's string as well: translating
  the plain "Profile" as the member's cabinet renamed Wagtail's own "Profile" tab in its admin. A word
  the site uses in its own sense gets a context of its own (`{% trans "Profile" context "a member's
  own page" %}`, `pgettext` in Python), and the plain msgid is left to the package.
