# Data model

All in the new app `tracking` unless said. Times are UTC. "Editor" is one who may edit the event and holds its
upload token (`calendar_app.visibility.can_manage_or_own`).

## EventTracking -- timing by tracks of one event

One row an event that ever had it on.

| Field | Type | Rule |
| --- | --- | --- |
| competition | one-to-one Competition | |
| enabled | bool | off by default (FR-001) |
| priority | small int 1-99 | 90 by default (FR-029) |
| audience | choice: everyone / editors / riders / link | editors by default (FR-033) |
| key | random text, unique | the secret link's key |
| key_version | int | raised when the key is replaced (FR-034) |
| mark_fields | list of choices: name, bib, group, team, city | bib by default (FR-035) |
| delay_s | int 0-86400 | readers' delay, 0 by default (FR-043) |
| delay_moving_only | bool | FR-044; only with `delay_s` of 300 or more, a stay's least length (R10) |
| silent_after_s | int 60-86400 | when a rider is marked silent (FR-037); 1800 by default |
| margin_h | int 0-72 | hours before the first day and after the last in which pieces are taken (FR-003); 24 by default |
| stages_by_day | bool | every day of the event a stage: its own groups' starts, readers' window, finish and streams, on the event's own days; off by default, the event one race through midnight too (issue #680) |
| recount_asked_at | datetime, null | the recount's queue (R14): cleared by the thread only if unchanged since it began |
| recount_started_at | datetime, null | set by the thread as a recount begins, cleared as it ends: "waiting" is asked and not begun, "running" begun |
| shown_asked_at | datetime, null | what readers are shown, to be built again however long the event is over (R10): a setting, a rider hidden or shown, an entry or an account gone, a name, a group or a team put right, the thread's work on a track, a call made, answered or called off; a build spends only the ask it read |

## StreamChange -- a timing point whose lines are to be written

| Field | Type | Rule |
| --- | --- | --- |
| tracking | FK EventTracking | |
| point | int | the timing point; -1 for the groups' starts; unique with tracking |
| asked_at | datetime | set anew by every request that changes a crossing of the point, and by every change R6 and R14 name: a gate's point numbers (the points before and after), the event's place and so its zone, the tracks' priority (every point, written with a raised revision), the event's bibs, an entry or an account deleted, a rider moved to another category (the points of the gates serving either, and -1), a category renamed (-1), a start gate's `burst_s`, `burst_percent`, `starts_groups`, `is_start` or categories changed or a gate giving starts deleted (-1) |

A request inserts the row or moves its `asked_at` on; the thread writes the point's lines and removes the row
only if `asked_at` is what it read. No mark is lost to two requests at once, or to one arriving while the
thread writes (R6).

## Gate

| Field | Type | Rule |
| --- | --- | --- |
| tracking | FK EventTracking | |
| kind | choice: line_either / line_one_way / circle | FR-017 |
| a_lat, a_lon, b_lat, b_lon | decimals | a line's ends; a one-way line is passed from the left of a->b to its right |
| lat, lon, radius_m | decimals, int | a circle |
| name_ru, name_kk, name_en | text | FR-018; localized (principle IV) |
| point | int >= 0, null | the timing point: 0 the finish line, n a control point; null for a gate that only starts groups |
| point_back | int >= 0, null | a line passed either way as two points: the number of the b->a direction (FR-019) |
| categories | many-to-many RegistrationCategory, none for all | the groups it serves (FR-018, R7) |
| pause_s | int 10-3600 | the least pause between two crossings by one rider, in either direction (R5); 60 by default |
| is_start | bool | where its groups start: it opens the reader's window (R10) |
| starts_groups | bool | it gives its groups' starts to the timing streams (FR-020); only for a start gate |
| burst_s, burst_percent | int 1-3600, int 1-100 | W and P of FR-021 |
| order | int | the order on the settings page |

Checks: a line has both ends, a circle a radius of 5 to 5000 m; `point_back` only for `line_either`; two gates of
one event do not share a timing point for the same group; two gates that give starts do not serve one category.

## Track -- one rider's track in one event

| Field | Type | Rule |
| --- | --- | --- |
| tracking | FK EventTracking | |
| registration | FK CompetitionRegistration, set null | unique with tracking; a track whose entry is deleted is kept (below) |
| user | FK User, cascade | the rider; the track and its file go with the account (FR-012), though the registration stays |
| ahead | JSON list, 200 at most | the newest positions told that no piece covers yet (place, moment, accuracy, battery, mocked); the last is the newest |
| newest_at | datetime | for the silent mark and the watch list |
| bytes | int | the file's size, for the disk's rule |
| shown_from, shown_to | datetime, null | the reader's window (R10) |
| hidden_at | datetime, null | an editor stopped showing this rider to readers (R10) |
| stays | JSON list of [from, to, lat, lon] | stretches without movement (R10) |
| analysed_to | datetime, null | up to where the stays and the window are worked out (R10); set back by R14, advanced by the thread with a compare-and-set on `analysis_version` |
| analysis_version | int | raised by every set-back of the analysis (R14) |
| recount_asked_at | datetime, null | a recount of this track alone (a rider moved to another category, R14): cleared by the thread only if unchanged since it began |
| finish_asked_at | datetime, null | the finish and the window's end to be worked out again from rows alone -- a start list, a group's start, a category's laps (R14): cleared by the thread only if unchanged since it began |
| finished_at | datetime, null | the rider's finish (R10) |
| line_dirty | bool | the thinned line to be built again by the thread: a piece came behind it, or a better phone's over a worse's |
| stay_candidate | JSON, null | the stretch looked at for a stay: its first position and the last within 100 m of it (R10) |

The file: `<TRACKS_DIR>/<event id>/<track id>.log`, framed records (R3), removed from the disk with the row -- the
account's deletion or the event's -- once the deletion holds. The row is the
lock (`FOR NO KEY UPDATE`) of everything that changes the track.

An entry can be deleted by its manager at any time, and the site deletes it outright. Its keys go with it, so
the phone is told 401, the key not known. Its track is kept -- a track is kept without a limit of time and goes
only with its rider's account (FR-012) --: listed in the watch with its rider and "entry deleted", read only,
written to no timing stream, shown to no reader, and out of the operations that address a registration. A rider
who enters again gets a new key and a new track; the old one stays with the account.

## LinePoint -- the track thinned for the maps, appended as the positions come

| Field | Type | Rule |
| --- | --- | --- |
| track | FK Track, cascade | |
| moment | datetime (ms) | indexed with the track |
| lat, lon | decimals | |
| after_gap | bool | the first point after a break or a hole of missing pieces: no line is drawn across it |

A point every 250 m or five minutes and at each break or hole, never looking ahead (R10). Rows are only appended
(a recount or a filled hole rewrites the track's own), so no row of a long line is written again for each piece.
Editors get every point; a reader the points of their window up to their shown moment.

## TrackSource -- where a track's pieces come from

| Field | Type | Rule |
| --- | --- | --- |
| track | FK Track | |
| source | text | the phone's installation id shortened, or a file's id; unique with track |
| kind | choice: phone / file | |
| key | FK TrackerKey, null, set null | the phone's key; the index stays when the key goes |
| rank | int | fixed by R5 and stored once -- a phone's when it is first seen, by when its first key was made (a key replacing it later changes nothing); a file's when it is read and the organizer has said whether it replaces --: the first phone the highest; a filling file below every phone; a replacing file above every phone, a later above an earlier |
| replaces | bool | a file the organizer confirmed to replace the track for the time it covers (FR-016) |
| covers_from, covers_to | datetime, null | the time a file covers |
| finished_pieces | int, null | the phone's word that its recording is over and how many pieces it has |

A file source also keeps the upload itself, at `<TRACKS_DIR>/<event id>/files/<source id>.<kind>`, removed from
the disk with the row: its name (`file_name`), its kind (`file_kind`), its state (`file_state`) -- reading, added,
differs, refused --, the reason of a refusal (`file_reason`), and, for one that differs, the overlap (`overlap_s`)
and the median distance (`median_m`).

## Piece -- the index of the file

| Field | Type | Rule |
| --- | --- | --- |
| track | FK Track, cascade | for the index by moment |
| source | FK TrackSource | |
| seq | int >= 1 | unique with source |
| state | choice: held / refused / waiting | a refused piece has no record in the file (R3); a waiting one is a piece answered `later` with `outside_days`, its moments kept, counted settled for `whole`, and taken when it is sent again inside the days |
| code | text | why a piece was refused (malformed, conflict) or waits (outside_days) |
| offset, length, checksum | ints | where the record lies in the file; the checksum and length are of the piece as sent, so a repeat after a lost answer is the same piece |
| count | int | positions in it |
| t_first, t_last | datetime (ms) | indexed with the track, for "where at a moment" |
| mocked | int | how many of its positions the phone called mocked |
| first, last | JSON | the first and last positions |
| received_at | datetime | when the site got it: the watch's last piece |
| after_break | bool | its first position comes after a break |

## Crossing

| Field | Type | Rule |
| --- | --- | --- |
| track | FK Track | |
| source | FK TrackSource | the source whose two positions it was found between (R5) |
| gate | FK Gate | |
| forward | bool | true: from the left of a->b to its right; a circle's is always true |
| at | datetime (ms) | unique with source, gate, forward |
| counted | bool | the one crossing of its passing that counts (R5) |
| mocked | bool | either position it was found between was called mocked by the phone |

## GroupStart

| Field | Type | Rule |
| --- | --- | --- |
| gate | FK Gate | |
| category | FK RegistrationCategory, null for an event without categories | unique with gate; for an event without categories a partial unique constraint on the gate alone, Postgres counting nulls as distinct |
| at | datetime | the burst's first crossing (R7) |

## ShownMarks -- what a level of reader is given, built by the thread

| Field | Type | Rule |
| --- | --- | --- |
| tracking | FK EventTracking | |
| level | choice: editor / reader | unique with tracking |
| built_at | datetime | |
| riders | JSON | every rider that level is given, as `GET /positions` gives them (R10) |
| shown_at | JSON | each rider's shown moment for that level, never served: `GET /tracks` cuts the line at it |
| opened_at | JSON | each rider's window opening as built, never served: `GET /tracks` cuts the line from it -- a track's own is cleared while its analysis is set back (R10) |

## HelpCall

| Field | Type | Rule |
| --- | --- | --- |
| track | FK Track | |
| key | FK TrackerKey, null, set null | the key it came by |
| source | FK TrackSource | the phone it came from: `/tracker/state` answers the source's calls, whichever of its keys |
| call_id | text | the phone's own id of the call; unique with track (FR-041) |
| at | datetime | when the rider pressed |
| lat, lon | decimals, null | the newest place the call's requests told (R12) |
| place_at | datetime, null | that place's own time: a request with a newer place replaces it |
| received_at | datetime | |
| called_off_at | datetime, null | the rider called it off |
| answered_at, answered_by | datetime, FK User, null | |
| mailed_at | datetime, null | the e-mail went (FR-046) |
| mailed_place_at | datetime, null | the time of the place that e-mail told; none when it told none |
| remailed_at | datetime, null | the one more e-mail a newer place sends, when the first told none or one older than a minute at the press, went |
| off_mailed_at | datetime, null | the e-mail that its rider called it off went -- or none was due: a call called off before its first e-mail raises no alarm |

## TrackerKey -- a phone's key

| Field | Type | Rule |
| --- | --- | --- |
| user | FK User, cascade | |
| registration | FK CompetitionRegistration, cascade | the entry it sends for; its event is the key's event; a deleted entry takes its keys (401) |
| digest | text, unique | the secret's hash; the secret is shown to the phone once |
| installation | text | the phone's own id |
| created_at, used_at, revoked_at | datetimes | |

A key sends only for its registration, and is good until a week after its event's last day and margin, worked
out from the event's dates when it is used (no end is stored: a postponed event keeps its keys). Codes for keys: `TrackerCode` -- user, registration, digest, challenge
(empty for the page's button), made at, used at; five minutes.

## TrackingInvite -- a reader let in by the secret link

| Field | Type | Rule |
| --- | --- | --- |
| tracking | FK EventTracking | |
| user | FK User | unique with tracking |
| key_version | int | counts only while equal to the event's |

## Changes to existing models

- `protocols.GroupTimesUpload`, `FinishTimesUpload`, `RemotePointUpload`: `priority` small int, 50 by default.
- `calendar_app.Discipline`: `suggests_tracking` bool, off by default -- the kinds of event the assistant
  offers timing by tracks for (R18).
- `Competition` is not touched: the switch is `EventTracking.enabled`, set from the event's page, its form and
  the API.

## Derived, not kept as facts

- The lines in the timing streams of the device `online-judge` -- written from Crossing and GroupStart rows.
- What a reader is shown -- computed from the track, the window, the stays and the event's delay.
