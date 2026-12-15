# Quickstart: how to prove it works

For whoever builds or reviews a slice. Commands are the site's usual ones
(`.venv/bin/python -m pytest -n 10`, Playwright in `tests/e2e/`). Each scenario names the story it proves.

## 1. A track over a bad link (US1; slices 2-3)

- First, on real phones of the lowest and the newest Android the app runs on: the button on the event's page,
  the scanned code and the app's own sign-in each end with the app holding a key (slice 2's first task).
- A test sender (`tests/tracking_sender.py`, written with slice 3) plays a recorded ride against the local site
  through a link that drops requests at random and cuts bodies in the middle.
- Send ten hours of a ride with the pieces shuffled, a third of them twice, some after a pause.
- Expect: the track file holds every position once; `held` named the missing pieces at each step; the same run
  again changes nothing (SC-001, SC-002).

## 2. Gates and crossings (US2, US3; slice 4)

- An event with a start gate, two either-way gates numbered 1/4 and 2/3 on an out-and-back road, a circle of
  50 m, a finish gate.
- Send a ride that passes them all, out and back.
- Expect in the event's timing streams, device `online-judge`: the finish line's and each control point's
  lines for the rider's bib at the moments the positions pass (within a second at a position a second,
  SC-003), the four control points in order (SC-004); no line for a pass against a one-way gate, none across a
  break; the same pieces again add none.
- Hold back the pieces round a gate and send the rest: no line at that gate; send the held pieces: one line, at
  the moment the positions pass. Two phones of one rider: one line a passing, the first phone's.
- Move a gate: the lines follow after the recount, and the streams, the maps and a call are not held back while it
  runs.
- A group's start (FR-021): eight riders of a category of ten cross the start gate within W seconds, two warm up
  across it an hour before: the start is the burst's first crossing, not a warming-up rider's; one rider who stops
  on an either-way gate and drifts across it and back gives one mark.
- Read the streams with FinishProtocolGenerator ("Get data from site") and make a protocol: a brevet with no
  judge (the generator's own quickstart).

## 3. Priorities (slice 1)

- Upload finish times from two devices with priorities 1 and 2; read them back: each device carries its
  number; an upload without the field reads 50; the joined `items` are as before.

## 4. Who sees the riders (US4; slice 6)

- Three riders sending; four readers: an editor, a rider of the event, a reader with the secret link, a
  stranger -- under each of the four settings.
- Expect: exactly the readers the setting names see marks; the editor sees them now, the others late by the
  event's delay; with movement only, a rider camped for two hours is shown an hour of riding before the camp;
  a rider who started the app far from the start is not shown until within 500 m of it; with movement only, a
  rider whose last hour of pieces has not arrived is shown no nearer than the track the site holds (with a
  plain delay the positions ahead of it count too); a rider of a three-lap category stays shown through the
  first two passes of the finish gate after their start; a rider early at a start on the finish line of a
  one-lap loop is not shown as finished there; a rider whose finish's piece has not arrived, their newest
  position past the finish, is shown no further than the finish; one hidden by the editor is gone from
  the reader's map; a rider who ends the recording at a camp, with movement only, is never shown at it; a
  rider whose group has no start gate is not shown to readers; with no delay a reader sees the newest position
  sent ahead of the track.
- Replace the secret key: the link's reader sees nothing. On an invite-only event the link lets in no one the
  event does not.
- A delay of an hour and a rider who rides from home to the start: a reader sees nothing of the ride from home,
  with the plain delay and with movement only; a front-row rider already past a start-and-finish line at the gun
  finishes after their laps, not one early.
- On a phone 360 px wide: the full-screen button fills the screen and gives it back (Playwright, every
  browser of the pipeline).

## 5. The silent and the call (US5, US7; slices 6-7)

- Stop one rider's sender: past the event's limit the map and the watch list mark them.
- Send a call for help twice: one call; the editor has a banner on any page and an e-mail; every reader who
  sees the rider sees the mark, a late reader with the words that the place is late; answered, or called off
  by the rider, both go, the call staying in the event's list.
- Postpone the event by two weeks after riders took their keys: the keys still send, and a call is heard.

## 6. A rider's file (US6; slice 8)

- For a rider with half a track upload the other half as a GPX: it adds, nothing is replaced.
- Delete a rider's entry: the track stays in the watch as "entry deleted", its lines leave the streams, readers
  see nothing of it, the phone is told 401; entered again, the rider's new pieces make a new track.
- Upload a file while the rider's phone sends: the phone's pieces are answered at once, or `later`/`busy`, never
  held for the file's reading.
- Upload a ride in another city for the same hours: left as `differs`, nothing changed, until the organizer's
  yes (`.../file/{file}/replace`); then it is the track for the hours it covers.
- As the rider, or a stranger: no upload.

## 7. Load (SC-005, SC-006)

- 300 test senders at a piece a minute each and 300 readers polling the map, on a copy of production data, with
  the event's delay of an hour and movement only: the site's home page and an event's page answer within a tenth
  of their time with nobody sending; a crossing is in the streams within a minute; a full disk answers the pieces
  `later`/`disk_full` and still takes a call.
- On the production disk, before the first event: the time of one piece's append with its sync; and, with the
  senders throttled to a few kilobits a second, how many of the site's four threads they keep busy.

- Under the same load, move a gate mid-race: the re-analysis and the recount go a track at a time, pages answer
  within SC-006, and the streams are written within a minute.

- A time trial on a loop, StartProtocolMaker's start list (`0 00:29:00.000`) uploaded after the ride began: each
  rider's own start delay counts, and no rider is finished at their own start; the list sent again with one rider's
  delay changed sets back that rider's track alone. Every phone stopped with a delay of an hour: readers still reach
  the riders' finishes as the hour passes, and a rider silent past the limit gets the mark on the editors' map and watch list, never in a delayed reader's
  answer; a start-list line of three laps for a category of none: the rider is finished at the third pass; P of a
  start gate raised: the group's start moves in the streams; a chronometer's group line in a zone's summer: placed
  by the zone's standard time. The event's last day moved a day later after a phone's `whole`: the waiting
  pieces make `whole` false, the phone sends them within a day, and their crossings are counted.

## 8. The assistant (FR-004)

- Ask the event assistant for an event of three days, and for one of a discipline marked to suggest it: it asks
  whether timing by tracks is wanted and sets the form's box by the answer; for a one-day event of another kind it
  does not ask.

## 9. In the field (before the first event)

- A ride with the real app over the phone's satellite link, by the maintainer: the pieces' size and the pause
  between tries are set from it.
