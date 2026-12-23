# Feature: the riders table's figures, each rider's own choice (issue #714)

The virtual ride's "Nearby" table (`#board`, `js/hud.js`) shows the rider and up to six riders around them. Until now
its row was fixed: a colour dot, the name, the power now and the gap in seconds. Each rider now chooses which figures
the table shows. Decisions: the maintainer, 2026-12-22 and 2026-12-23, on issue #714 (the table of figures and the
answers to its four questions).

## User scenarios

1. A rider opens the setup's section 2 "Mode" (section 6 "Appearance" since 2026-12-23), ticks "W/kg" and "Heart rate"
   in the frame "What the Nearby table shows", leaves "Power" and "Time gap" ticked, and rides: the table has four
   columns in the figures' order, the units in a header row, numbers in the cells.
2. Where the table is narrow -- a window 760 px wide or less, a desktop under 1280 px -- the same rider sees the first
   three of the four ticked, in the figures' order (a tablet held upright, 768 px and more, shows all four); a phone
   shows no table, as before (the maintainer, 2026-12-23).
3. A rider who never chose sees the table as before: the power now and the time gap.
4. Riders of one event's ride or race see one another's heart rate when they ticked it; a free rider beside them, or
   anyone riding without an event, sees a dash in its place.
5. A rider picks "Average over 10 s" for power: the others' powers are averaged over what came of them in the last
   10 s since they came near.

## Requirements

- **FR-714-001**: The figures, in the table's column order, each with its column's unit and whether it can be averaged:
  1 power (W, averaged), 2 W/kg (W/kg, averaged), 3 time gap (s), 4 distance gap (m), 5 height difference (m, "+" when
  the other rider is higher), 6 speed (km/h, averaged), 7 vertical speed (m/h, averaged), 8 cadence (rpm, averaged),
  9 heart rate (bpm, averaged), 10 ridden (km), 11 to the finish (km, only where the ride has a finish), 12 place (a
  race), 13 bib (a race with protocols). A figure a rider has none of shows a dash: a bot's cadence and heart rate, a
  free ride's place and finish.
- **FR-714-002**: The choice is made in section 2 "Mode" (in Appearance, on a plate of its own, since the maintainer
  moved it, 2026-12-23), in a frame "What the Nearby table shows", drawn as "What the segment window shows" is: a
  checkbox a figure, and beside each averaged one a list "Now" (the default), "Average over 3 s", "Average over 10 s",
  "Average over 30 s" -- the words and choices of "Show" in Readings, the Devices block's until 2026-12-23
  (`AVG_CHOICES`, `js/bluetooth.js`). The
  frame shows in every mode, a workout too (a group workout has riders nearby, answer 4 of 2026-12-23).
- **FR-714-003**: At most four figures are ticked; with four, the others cannot be ticked until one is unticked, and
  the last one ticked stays. Where the table has no room for four -- the page's narrow layout (760 px and less, a screen
  held sideways) and a desktop under 1280 px, its table kept off the plates in the middle -- it shows the first three
  ticked, by the figures' order. A phone under 641 px, or held sideways, shows no table, as before.
- **FR-714-004**: A rider who never chose sees power (now) and time gap, as before.
- **FR-714-005**: The columns go in the figures' order; units in a header row, numbers alone in the cells; the rider's
  own row leaves the two gaps and the height difference empty. A browser without subgrid (Chromium 89 to 116) keeps
  the columns in line for figures of up to four characters; one of five -- a distance gap past 999 m, a vertical speed
  past 999 m/h -- moves its own row a few pixels, a wider column for every figure squeezing the names (review).
- **FR-714-006**: There are no whole-ride averages: another rider's average is of what came of them since they came
  near (the page's samples), the rider's own of their own last seconds.
- **FR-714-007**: The choice is kept with the ride's settings (`settings.board`) and goes to the account with them
  through `GET/PUT /api/v1/virtual-ride/settings`, as the segment window's fields do: no API operation of its own.
- **FR-714-008**: A rider's page sends with its presence (`POST /api/v1/virtual-ride/presence`) its W/kg -- its power
  over its own weight, never the weight -- to a tenth, as the table shows it, and over the weight rounded to an even
  kilogram, its heart rate, when it reads one, and the distance it has ridden from its own start (`ridden_m`): a rider
  who joined later shows their own ridden distance, not the route's. With the power beside it, the W/kg tells the
  weight only to a kilogram or so, however long one watches (an exact W/kg, second after second, told it to a tenth of
  a kilogram): W/kg is everyone's to see, as the maintainer chose. The drag area the presence carries (`cda`) is of
  the weight to an even kilogram too, and to a hundredth: to a thousandth of the exact weight, beside the height, it
  told the weight to under a kilogram, and of the exact weight beside the W/kg, it narrowed the W/kg's two kilograms
  for one rider in four (the maintainer, 2026-12-23; review). The rider's own ride keeps the exact drag area. An app
  older than protocol 3 sends the drag area of the exact weight: the site keeps the default for it (review).
- **FR-714-009**: One function of the site decides which of a rider's figures a reader gets
  (`trainer.live.figures_for`; #715 takes the same): W/kg and the distance ridden to everyone; the heart rate only to
  a rider of the same event -- both riding a ride or a race held by one event --; never in a free ride without one,
  and a mentorship gives no more (answers 2 and 3 of 2026-12-23). Everything else the presence already carried stays
  as it was.
- **FR-714-010**: The words exist in ru, kk and en; the desktop app shows the same table (its page is the site's).
- **FR-714-011**: Each figure shows in each kind of ride as the table below says (from `js/board.js`; the kinds are
  `rideMode` and `groupRide` in `js/race.js` and `js/group-ride.js`). "Yes" is the figure; a dash is shown where it has
  no meaning. In every kind: the rider's own row leaves the gaps and the height difference empty; a finished rider shows
  no power and no W/kg; a bot has no cadence and no heart rate; an older page sends no W/kg, heart rate or metres ridden
  (a dash).

| Figure | Free ride | Workout, alone or together | Race with bots | Group race | Time trial | Ride together |
| --- | --- | --- | --- | --- | --- | --- |
| Power, W/kg, speed, vertical speed | yes | yes | yes | yes | yes | yes |
| Time gap, distance gap | nearer way round the loop | nearer way round the loop | laps counted | laps counted | laps counted | nearer way round the loop |
| Height difference | on the road | on the road | on the road | on the road | on the road | on the road |
| Cadence | yes | yes | own only | yes | yes | yes |
| Heart rate | own only | same event only | own only | same event only | same event only | same event only |
| Ridden | from each one's own start | the same | the same | the same | the same | the same |
| To finish | dash | dash | yes | yes, own category | yes, own category | dash: it rides on |
| Place | dash | dash | yes | within own category | dash | dash |
| Bib | dash | dash | dash | from the event's start list | the same | dash: no event's list |

The gaps (the maintainer, 2026-12-23; `roadGap`): a race counts the laps between two riders -- who leads by a lap
leads -- and orders its rows so; any other ride gives the nearer way round the loop, those ahead on the road above, and
the seconds over each rider on the road alike: a rider 100 m ahead read +1692 s in a ride, the laps between counted.

"Own category": in a race with categories -- started in waves or together -- the distance to the finish and the place
are of the rider's own category; a rider of another category shows a dash (review).

- **FR-714-012**: A line said over the road keeps clear first of what it must never cover -- the figures and a
  workout's target at the top, the segments' windows, a workout's list of steps, the map card -- then of the table, by
  the room the page measures the table takes (`js/board.js` `boardRoom`, `--board-room`: its width and 12 px either
  side, none while it is hidden), not by copies of its width rule; with no table the line stands as before. On a
  screen 521 to 719 px tall it is centred in the room the table leaves on the left, right of a segment's window or a
  workout's list (`#hud.plan-on`); narrower than 960 px and from 600 px tall, in a race or a ride, it goes above a
  segment's window while the table shows (`#hud.board-on`). Where those leave it less than 200 px beside the table, it
  keeps 200 px and runs over the table's rows, as before; under 600 px tall in a workout, whose target fills the top,
  it keeps its width right of the list, over the table's rows. Those rows may be any of the table's, the rider's own
  among them -- at 1024 by 560 with four figures in a workout, the rider's own row and two more (review): the table
  comes last, as it did before, where it was covered as well. `tests/e2e/test_virtual_ride_board_matrix.py` holds this
  from 641 to 1920 px wide and 560 to 900 px tall, with one to four figures, in a race and in a workout, with no
  window, one and a row of them, and alone.

## Out of scope

- Whole-ride averages; a figure not in the list (a step's target in a workout together is #715's).
- Hiding one's own W/kg: shown to everyone, no opt-out (the maintainer, 2026-12-22).
