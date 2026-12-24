---
name: site-content
description: Publishing and editing what readers see - knowledge articles, news and events - on the live site. Covers the API and who may edit what through it, the three locales, images, and the traps in the markup.
---

# Site content

Three kinds of content: **knowledge articles** (`/knowledge/`), **news** (`/news/`) and **events**
(`/calendar/`). All are edited on the site by people; you edit them through the API or the ORM when
the maintainer asks.

## Publishing through the API as an administrator

The admin token belongs to a user, not to the environment, so read it on the instance rather than
carrying it around:

```python
admin = User.objects.filter(role__in=[User.Role.OWNER, User.Role.ADMIN]).exclude(api_token=None).first()
requests.post(url, json=payload, headers={"Authorization": f"Bearer {admin.api_token}"})
```

Run that from the production shell (see `production-access`) so the token never leaves the box.

- `POST /api/v1/knowledge/` -- one article per locale, each with its own slug and URL.
- `PATCH /api/v1/knowledge/{id}` -- partial update; send only what changes.
- The lists, `GET /api/v1/knowledge/` and `GET /api/v1/news/`, carry no texts: read an item's `body` by its id.
- `POST /api/v1/news/` and `/api/v1/competitions/` follow the same shape.
- A news item's cover, the picture its card in the list and its page show: `POST /api/v1/news/{id}/hero-image`
  with the file as multipart `image` (the cover before it leaves the disk), `DELETE` there to remove it;
  reads give its address as `hero_image_url`. Downscale it first, to about 1200 px wide: the list and the
  page show the file as it was sent.
- `/api/v1/gallery/` -- albums (`POST /albums/`, `PATCH`/`DELETE /albums/{id}`, titles per
  locale, an empty title or date taken from the linked event), photos uploaded as multipart
  `photos` to `POST /albums/{id}/photos/`, captions with `PATCH /photos/{id}`. Admins only.

## Who may edit an event through the API

The recipe above uses an administrator's token because that is the account you act through. It is
not the rule: **an organizer edits their own events through the API without anyone's help.** The
check on `PATCH`, `DELETE` and `resubmit` is ownership, not rank -- `submitted_by` is the author,
and the author passes whatever their role is. Rank is asked for once, on creation, where ORGANIZER
or higher is required. Whoever could create the event can go on editing it.

Any confirmed account gets a token from its own profile, the **API access** card: *Generate token*,
then `Authorization: Bearer <token>`. The button waits until the email is confirmed.

- `POST /api/v1/competitions/` -- ORGANIZER or above. A non-admin's event arrives
  `pending_approval`, as it does from the site.
- `PATCH /api/v1/competitions/{id}` -- the author or an admin. Send only what changes.
- `DELETE /api/v1/competitions/{id}` -- the same rule while the event is ahead or on; once its last day is gone
  at its place, an admin alone (403 for its author: its riders' protocols and photos stay). The row is
  soft-deleted, its files leave the disk and its virtual rides and races are cancelled.
- `POST /api/v1/competitions/{id}/resubmit` -- the same rule, and only from `rejected`; anything
  else answers 409.

Where an organizer is stopped:

- **Someone else's event.** Ownership and moderation are different things: an organizer who may
  approve an event on the site still cannot edit it through the API. An event they are allowed to
  see answers 403; one that is pending or hidden and not theirs answers 404, so the API never
  confirms that an invisible event exists.
- **`is_hidden`.** Admins only -- "Only admins can change visibility".
- **`status`.** Not a field of the patch. It moves on its own: re-pointing a published event at
  geography still under review sends it back to `pending_approval`, because publishing it would
  publish that branch too and then it could never be rejected (see `locations`).
- **`location_id`.** It has to be a depth-4 venue that still exists when the write lands; a node
  removed or moved underneath the request answers 409.

## Three locales, every time

Everything a reader sees exists in **ru, kk and en**. Knowledge articles are three separate rows,
one per locale. Events and news carry `_ru` / `_kk` / `_en` columns on one row. Publishing only
Russian leaves two thirds of the site empty, and the language a reader gets is decided by the URL
prefix, not by their browser.

Translate faithfully rather than transliterating, and keep the same structure in all three.

## Names in Russian

Korean surnames -- Kim, Pak, Li, Tsoy, Ten, Ogay, Yugay, Khan, Shin and the like -- and the
maintainer's surname, Chernykh, keep one form in Russian: "spasibo Olegu Kim", "s Denisom
Chernykh", never "Kimu" or "Chernykhom". The first name declines as usual. (Transliterated here:
this file is ASCII; write them in Cyrillic on the site.) Check every Russian text you publish or
edit -- news, events, articles; two news items thanked "Olegu Kimu" until 2026-10-30.

## Body markup

The body is sanitized on save. Surviving tags: `p, br, hr, blockquote, h2, h3, h4, ul, ol, li,
strong, b, em, i, u, s, sub, sup, span, code, pre, a, table, thead, tbody, tr, th, td` -- plus `img`
with an http(s) or data source.

- `h1` is the page title, so sections start at `h2`.
- Paragraphs are `<p>`; stripping them and relying on `<br>` collapses the text into one block.
- Every `h2` and `h3` of a knowledge article or a news item is drawn with an anchor made of its
  words: `<h2>2. Participants</h2>` is `#section-2-participants`, and a Cyrillic heading keeps its
  letters. Nothing is stored; the sanitizer drops ids an author sends.
- A paragraph holding `[toc]` alone, `<p>[toc]</p>`, is drawn as the article's contents: a box of
  links to its `h2`, with its `h3` under them, titled in the article's language. Put it after the lead;
  only the first marker counts, and an article without one shows no contents.
- Django templates do not support multi-line `{# #}` comments -- use `{% comment %}` (there is a
  test that enforces this).

## Images

Upload the file to `/var/media/<folder>/` (see `production-access`) and reference it as
`https://universalbicycle.team/media/<folder>/<name>.jpg`. Downscale to about 1000 px first.

Give every `<img>` `width` and `height` attributes: without them the browser cannot reserve space
before the file arrives, and in an embedded protocol the iframe measures the page too short.

The article's column is narrow (32em, about 530px on a computer). A picture floated beside the text
-- `style="float: right; width: 100%; max-width: 48%"` -- sits beside it on a computer and stands
alone, as wide as the column, on a screen narrower than 768px; a section starts below the pictures
of the one before. A screenshot of the site reads best taken at phone width.

Only use photographs you are allowed to publish. Wikimedia Commons under CC BY-SA works if the
caption names the author, the licence and links to the file page; product shots from a shop's
website do not. When nothing suitable exists, say so and ask the maintainer for their own photo
rather than substituting a lookalike.

Instagram is never named, linked, or used as an image source anywhere on the site.

## Categories and slugs

The knowledge category is free text, not a vocabulary: the filter chips are simply the strings
somebody typed. Current set, per locale:

Four exist today, each with a spelling per locale: **Tools** (software), **Equipment**
(hardware), **Refereeing** and **Training**. This file is ASCII, so the Russian and Kazakh spellings
are not reproduced here -- read them off an existing article in that locale and copy them character
for character, or a duplicate chip appears next to the real one.

Slugs are generated from the title, and a Cyrillic-only title yields `article-N` because the
generator is ASCII-only. That is existing behaviour, not a fault of your publish -- mention it, do
not silently invent a different scheme.

## Events

An event's body carries a short description only: the start point belongs in the location, the
categories and the sport in their own structured fields. When a source announcement contradicts
itself, transcribe what it says and flag the contradiction to the maintainer instead of resolving it
yourself.

## The photo gallery

`/<lang>/gallery/` is the club's showcase: a few beautiful photos per race, ride or camp, chosen by
the people who run the site. Only admins and the owner create albums, upload photos and pick covers;
organizers and everybody else only look (`gallery/permissions.py`).

- **Photos are kept as uploaded**, byte for byte -- never resized or re-compressed; only a 1000px
  card thumbnail is derived. Do not "optimise" a photo before uploading it, and do not add a step
  that shrinks the originals: the point of the gallery is that they are the real thing.
- **Originals keep their metadata**, a phone's location included. Strip the location yourself when
  the shot was taken somewhere private.
- **The media disk is 2 GB and shared** with event posters, news pictures and protocols. Any upload that
  would leave less than `MEDIA_DISK_RESERVE_MB` (500) free is refused, below `MEDIA_DISK_WARN_MB` (1024)
  the site's own address gets a letter a day, and one
  submission takes at most 90 MB (`GALLERY_MAX_BATCH_MB`: Cloudflare refuses more). Check
  `df -h /var/media` on the instance (see `production-access`) before a large upload.
- An album may point at a public event (never an invite-only or hidden one); the event page then
  lists it. There is no API for the gallery: albums are made on the site.

The specification is `specs/site/gallery.md`.
