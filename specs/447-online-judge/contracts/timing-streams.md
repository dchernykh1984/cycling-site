# Contract: what changes in the timing programs' exchange

The exchange is `api/endpoints/timings.py` as it is: `group-times`, `finish-times`, `remote-points`, authorized
by the event's token, each device's stream a snapshot with a `client_revision` that only grows.

## Uploads: one optional field

`POST /api/v1/finish-times/`, `/remote-points/`, `/group-times/` take `"priority": <1..99>` beside
`competition_token`, `device_id`, `items`, `client_revision`. An upload without it sets the stream's priority
to 50. A priority alone may change: an upload with the same items and a larger `client_revision` carries it;
one with the same `client_revision` and the same items is the no-op it is today and changes no priority.

A site that does not know the field ignores it (django-ninja drops unknown fields), so a newer program works
with an older site.

## Answers: one more field a device

```json
{ "devices": [ { "device_id": "chrono-uuid", "items": ["15#19700 10:00:00.000#nextLap#"],
                 "client_revision": 42, "updated_at": "...", "priority": 50 },
               { "device_id": "online-judge", "items": ["15#19700 10:00:03.500#nextLap#"],
                 "client_revision": 7, "updated_at": "...", "priority": 90 } ],
  "items": ["15#19700 10:00:00.000#nextLap#", "15#19700 10:00:03.500#nextLap#"] }
```

`items` -- every device's lines joined in the order of the devices -- stays as it is: a program that knows no
priorities reads what it read before.

## The online judge as a device

- `device_id`: `online-judge`. The id is the site's: an upload that names it is refused with 400.
- `finish-times`: the crossings of the gates whose timing point is 0; `remote-points`, point n: those of the
  gates whose point is n; `group-times`: the groups' starts from start gates, `group#time#`.
- Lines: `bib#<days since 1970> H:M:S.mmm#nextLap#`, the time in the event's time zone, as a chronometer's and
  as the virtual race's (`trainer/race.py`). Every counted crossing is a line, in time order; those before a
  rider's start and after their finish too -- but where every day is a stage, those of the stage being raced alone,
  and none of a rider's way to its start (`specs/site/tracking.md`, Story 4.6). No `finish`, no `DSQ`, no penalty.
- `priority`: the event's setting, 90 unless changed; a change of it reaches the streams with a larger
  `client_revision` and the same lines.
- The device writes only while the event has its upload token, is approved and not deleted -- the virtual
  race's own rule, `writing` in `trainer/race.py` -- and has timing by tracks on; otherwise the streams stay as
  they were last written.
- No zone, no source and no sign of a break travels in a line: a crossing across a break is simply not there.
