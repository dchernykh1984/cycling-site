# Plan: the riders table's figures (issue #714)

## Server

- `trainer.models.LiveRider` keeps `w_per_kg`, `heart_rate_bpm` and `ridden_m` (all optional), migration
  `trainer/0047`.
- `PresenceIn` takes them; `RiderOut` answers them, through `trainer.live.figures_for(reader, rider, events)`: W/kg
  and the distance ridden always, the heart rate only when `same_event` -- the two riders' rides or races share an
  event (`live.events_of`), the events of a ride read once a request. Away riders (`away_beside`) carry no figures.

## Page

- `js/board.js` (new, before `js/hud.js`): `BOARD_FIELDS` -- key, unit and column words, averaged or not, its value
  for a rider --, the frame's checkboxes and lists (drawn and read like `js/segments.js` draws its fields), the limit
  of four, the samples kept per rider for the averages, and the table's header and rows.
- `js/hud.js` draws the table through it; `js/group-ride.js` sends W/kg and the heart rate and takes the others'.
- Words in `text/{ru,kk,en}.js`; the table's columns in `virtual-ride.css`.

## Tests

- Unit: `figures_for` (same event, another event, a free rider, a mentor), the presence's new fields both ways.
- e2e: the frame (four at most, defaults), the table's header and columns, a narrow table's three, a bot's dashes, an
  average.
