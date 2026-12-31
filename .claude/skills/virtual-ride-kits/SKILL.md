---
name: virtual-ride-kits
description: A team's kit for the virtual ride's riders - drawn from the team's photos, its name on the back above a race's number as well as on the front, both figures, its place in the list, and the tests that pin it. Read before adding or changing a kit.
---

# Virtual ride kits

The kits a rider wears in the virtual ride are `KITS` in `trainer/static/trainer/virtual-ride/data/riders.js`. The jersey
is painted by `jerseyTex` in `js/riders.js`, the sleeves by `sleeveTex`, the shorts by `legTex` and the socks by
`shinTex`. The teams' kits come first, in the maintainer's order; a new one goes where the maintainer says (Almaty
BroTeam after Dakam, 2026-12-03; Almaty's own team after it, 2026-12-31). Each kit is offered on a woman's figure and a man's.

## What a team's kit carries

- **What its riders' photos show**: the colours, the panels and the pattern, and the team's name as the jersey spells
  it. Leave out any sponsor's logo. When the photos show only one side, say what was left out.
- **The name on the back as well as the front.** The riders behind see the back; a name on the chest alone, as
  Almaty BroTeam's first was, nobody in the bunch reads (the maintainer, 2026-12-03).
- **Above a race's number.** In a race the number (`setBib`) hangs on the middle third of the back: 60 px either side
  of the spine and 85 to 171 px down the jersey's 512 x 256 canvas. A word on the back stays above it, its letters
  clear of 85 px, within 90 px of the spine (the canvas's two edges are the spine).
- **The figure's chest.** Where the chest is not the jersey's main colour, `bust` gives a woman's figure that colour.
- **Its bike and helmet, chosen over by some.** A rider may take a colour of their own for the bike, the helmet, the
  glasses (`RIDE_COLOURS`, the maintainer, 2026-12-25) and the gloves (2026-12-30, #803; on the hands before the eyes too):
  the kit's stay until they do, and the glasses and the gloves, which no kit brings,
  dark; every kit's are among the colours offered -- a new kit's colour that the eye tells from all of them joins the
  list, with its name in three languages. An id is never renamed: it is kept in members' settings and goes to the riders
  beside.
- **Letters and ornament of its own.** A name in no known typeface, or an ornament, is traced off the photo, never put into
  the nearest font: the photo's part straightened, its colour cut out, `potrace`, the outline rounded to whole units of 400
  across and kept in `js/riders.js` (`LETTERED`, `HEART`), painted by `paintLettered` and `heartStrip`. Hold it over the photo
  before it goes in: a zip had cut Almaty's "m" in two.
- **One side alone.** What one leg or each arm's outside alone carries -- Almaty's word down the right leg, its flags -- is
  that limb's own picture: `legTex(ch, right)`, `sleeveTex(ch, right)`. In the app the right one is made a part of its own
  (`desktop/page/riders.js` `RIGHT`, `rightApart`): the figures' files have both in one.

## The canvas

The 512 x 256 canvas wraps the torso: its middle (256) is the chest, its two edges the spine, its top the collar, and
the rider's left lies right of the middle. A word on the back is painted at both edges (x 0 and 512), so it is whole
across the seam. Paint words with `paintWord`; a kit that needs a new look gets a case of its own in `jerseyTex` and
its fields listed in the comment above `KITS`.

The app's figures lay the canvas otherwise than the page's: down the back it is squeezed toward the spine, to a half
between the shoulders and to a sixth at the waist, and what is drawn down the spine runs out in a wedge. A kit with a
strip or a picture there says `trueBack` (`acrossBack` in `desktop/page/riders.js`). On a leg, the last third toward the hip
stretches: a word ends before 90 px of the 128. A sleeve of another colour than the jersey's meets it along the model's
triangles, in saw teeth over the shoulder: where the photo shows no sharp change there, `sleeveFade` carries one over.

## Tests

In `tests/e2e/test_virtual_ride_kits.py`:

- `_KITS` and `_TEAMS` give the count and the order.
- `test_every_team_s_kit_names_its_team_on_the_back_above_a_race_s_number` catches every word as the canvas draws
  it, painted through `paintWord` or not. `_NAME_UNDER_THE_NUMBER` lists the kits that broke the rule before it came
  in; the list only shrinks, and is empty since UBT's orange moved its flag down to where the number hangs
  (2026-12-03): a new kit never goes in it.
- `test_no_team_s_word_on_the_back_hangs_where_a_race_s_number_covers_it` checks that no word sits under the number.
- `test_a_woman_s_figure_wears_a_team_s_jersey_colour_where_its_bust_is` checks a woman's chest colour.
- `test_every_colour_the_riders_and_kits_wear_is_offered` (`tests/e2e/test_virtual_ride_colours.py`)
  fails where a new kit's bike or helmet, or a rider's lens, has no like among the colours offered.
- A kit's own test names what its photos asked for (Almaty BroTeam's: "Almaty" over "BroTeam", front and back).
- A name drawn as an outline is no text to the canvas: the tests of the words on the back catch `paintLettered` too.

Look at the kit before calling it done, on the page and in the desktop app alike: their figures differ. Take a picture of
the preview turned to show the front, the back and both sides, and the kit picker, on both figures, beside the photos.
