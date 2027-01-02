# Feature Specification: Training -- workouts, ready workouts, progress and records

**Feature Branch**: `712-training`
**Created**: 2026-12-22
**Status**: Agreed with the maintainer in conversation on 2026-12-22 (61 questions answered, below as decisions);
built on their word "implement 712, do not merge". The spec and the plan go through up to ten review cycles before the
code, the code through up to ten after it.
**Issue**: [#712](https://github.com/dchernykh1984/cycling-site/issues/712) (filed as "a coach's section"; the
maintainer named it Training)
**Input**: A place on the site for a member's training: the workouts they and their coach compose, ready workouts
and FTP tests, the member's FTP and weight over time, an honest measure of progress, their rides' volume and
calories, their route records and power curves -- and the services they connected, to send workouts to and to read
rides from. Part of what grew inside the virtual ride moves here.

## Decisions

Taken with the maintainer on 2026-12-22. Numbers in brackets are the questions they answered.

1. **A tab of its own** [1.1, 1.2]: "Training" in the main menu next to "Virtual ride" -- Russian and Kazakh names in
   the catalogues. Shown to signed-in members only; a guest who opens its address is sent to sign in.
2. **Whose workouts a coach sees** [1.3, 10.38]: a member's mentor is the member who manages them with their consent
   (issue #315, `accounts.ManagedMember`). People without accounts have no training: they ride the virtual ride as
   guests do, with its reduced set. The maintainer's own children ride under accounts of their own, with him as
   their mentor.
3. **No separate consent** [1.4, 10.39]: the mentor's powers grow from registrations and photos to training too. Every
   member with a mentor is told once, on the Training page and in the profile beside the mentor, that the mentor now
   also handles their training, and that ending the mentorship ends it. No switch of its own. (Constitution XIII asks
   purpose-specific consent to stay explicit: this is the maintainer's decision, recorded as an exception.)
4. **What a coach may do** [1.5, 10.40]: compose and edit the member's workouts -- in the member's list directly, or
   in their own and then given to the member as a copy with a date. The member's progress, records and rides the
   coach only reads. Ended mentorship ends the access at once; workouts the coach made stay with the member [54].
   Where the member connected intervals.icu, the coach acts for them through the member's own connection -- sends a
   workout to the member's calendar, brings one from it, reads the member's rides when opening their Training [49] --
   and never sees the key.
5. **Workouts** [2.6]: a list, each workout with an optional date. A dated workout shows in the virtual ride on its
   day, as intervals.icu's do now. A calendar of weeks and months comes later.
6. **A step** [2.7]: watts or a share of FTP, a ramp from one to another, a cadence, "free", a gear (as the own plan by
   gears and cadence has it), a text cue, a block repeated (5 x (3 min + 2 min)). Heart rate targets come later: a
   trainer holds power, not a pulse.
7. **The own plan moves** [2.8, 55, 59]: the virtual ride's own plan by gears and cadence becomes an ordinary workout
   on the Training page; the ride keeps only picking. Plans the site keeps (a signed-in member's ride settings)
   become their workout "My plan" the first time the site meets them -- Training opened, or the ride's list read --
   unless the plan is still the built-in example.
   The bike's chainrings and cassette stay in the ride's settings: every mode shifts by them.
8. **Sport** [2.9]: a field on a workout, for runs and skis one day; today every workout is a ride.
9. **Two editors** [2.10]: the member and their coach both edit; the last save wins, and the workout says who changed
   it and when.
10. **FTP** [3.11, 9.34, 9.35, 51, 57]: worked out by the site from the member's rides -- after every hard ride and
    every FTP test, from power; never typed in -- but in one place (specs/723-group-workouts, the maintainer,
    2026-12-23): a rider with none, about to ride a workout together set in shares of FTP, types theirs in a window
    and it is kept as accepted, `source` "typed" -- one with an FTP kept, accepted or intervals.icu's, is refused
    (409): a typed one never replaces it. The site only proposes a new value, up or down; the member or the
    coach accepts it. A newcomer with no history: the site offers an FTP test first, and until a value exists takes
    intervals.icu's FTP as the starting one, if intervals.icu is connected. FTP from another service that stays within
    10% of the site's own estimate is shown on the FTP chart as a point marked with its source [9.36].
11. **Threshold heart rate** [9.34, 50]: where a hard ride has a pulse, the site also estimates the threshold heart rate
    and shows it as a line of its own, with the heart rate zones it sets. FTP in watts comes from power alone.
12. **Weight** [3.12, 9.37]: kept in both places -- the virtual ride's settings and Training -- as one value; every change
    is logged, and Training shows it as a chart from the day of the release. Weight from other services is not read.
13. **Ready workouts** [3.13-3.15, 44-46, 56, 60]: the site's own, read-only: FTP tests (the popular three, each with
    its rule: the ramp test, 20 minutes, 2 x 8 minutes; a test the owner adds later takes one of these rules, or none
    and then proposes nothing, saying so), base workouts (recovery, endurance, tempo, sweet spot, VO2max,
    sprints) and workouts by cadence and gears for riders without a smart trainer (named for what they are, never as
    a lesser kind). "Take it" copies one into the member's own list. The first set comes with the code (a data
    migration: popular workouts, not live content -- an exception to the rule of 2026-10-31); the site owner adds,
    edits and removes them afterwards. In the virtual ride they hide behind one item, "Ready workouts", grouped as
    "FTP tests", "Base" and "By cadence and gears", and can be ridden without being copied.
14. **Services** [4.16-4.19]: buttons show for the services the member connected; Plan's tab of intervals.icu alone is
    there before that too, and leads to where it is connected (issue #813). intervals.icu: "Send" puts a workout
    into its calendar on its date -- an undated one asks for the day first, which becomes its date --, "Fetch" brings a
    workout from there into the member's list, on the event's own day (its `start_date_local`), so it stays on that
    day in the ride's list. Files: a workout
    downloads as .zwo and as .fit. Strava takes no planned workouts: no button for it.
15. **Rides from services** [5.21, 8.30-8.33, 47-49, 61]: progress counts every ride -- the site's own virtual rides and
    the rides intervals.icu holds that came to it straight from a device (Garmin, Wahoo and the like). Rides that came
    to intervals.icu from Strava are not read: Strava lets a member's data be shown to that member alone, so a coach
    could not see them, and intervals.icu's API does not hand them out. Strava itself is not read. Only a ride's sums
    are kept -- date, time, distance, climb, work and calories, heart rate, its peak powers -- never its track. Opening
    Training reads the last week; a button reads the whole history. One ride reaching the site twice is kept once.
16. **Progress** [5.20, 5.22, 5.23, 11.43]: the estimated FTP is the one integral measure of progress, drawn twice -- in
    watts and in watts per kilogram -- with the weekly volume (hours, kilometres, kilocalories, climb). Calories come
    from the work on the pedals; without a power meter, from the device's own count or the heart rate, marked as an
    estimate.
17. **Records** [6.24-6.26]: the member's route records and power curves move to Training. A power curve per calendar
    year on an ordinary chart, and a "3D" button that shows the same as a surface: power by the effort's length and the
    year, turned about as one likes (issue #813). The virtual ride keeps its records window (the desktop app shows it
    offline) with a link to Training; the profile keeps a short summary with a link.
18. **The page** [11.42]: three parts -- Plan, Progress, Records -- tabs on top on a phone. On Plan the ways to add a
    workout are tabs over it, a new workout open at first (issue #813).
19. **Delivery** [7.27-7.29]: one pull request; its 100th commit starts the next on its branch. The desktop app shows the
    site's workouts in the same list as the web, and the last list it got when offline.
20. **Workouts as training_plan_generator writes them** [the maintainer's message of 2026-12-22, G1-G10 in the
    decisions file]: the maintainer's own tool (`training_plan_generator`, which sends plans to intervals.icu, Garmin
    and Zwift) is the model the step format is completed from. A step also says its part (warm-up, interval, rest,
    cool-down) and its name; power and cadence may be ranges, ridden at their middle; a step may ask for a heart rate
    (a range, shown and sent on, never driving the trainer -- decision 2.7's "heart rate later" brought forward); it
    may last a distance or until the rider goes on. A workout has a description, and shows its planned training stress.
    Its plan files -- one workout or many, with their days -- are taken in by Training. Sending to intervals.icu stays
    the .zwo the plan names (the maintainer's answer). Its .erg output is not taken up (.zwo serves the same apps).

## User Scenarios

### Story 1 -- A member composes and rides a workout (P1)

A member opens Training, adds a workout -- a warm-up ramp from 120 to 180 W, 5 x (3 min at 105% FTP + 2 min at 55%),
a cool-down -- gives it Friday's date and saves. On Friday the virtual ride lists it first on the plan screen; ridden,
it is marked done on Training. A workout given no date waits in the list and is picked in the ride from the same list.

**Acceptance**: a step in % FTP turns into watts with the member's FTP in the ride; a repeated block rides as its
repeats; the ride saved with the workout marks it done; a dated workout not ridden by the end of its day is marked
missed.

### Story 2 -- A coach plans a member's week (P1)

A coach opens Training, switches to a member they manage and adds three dated workouts -- one straight into the
member's list, two copied from their own. The member sees them in their list and in the ride on those days, and both
see who changed a workout last. The coach reads the member's progress and records but cannot change them.

**Acceptance**: a member the coach does not manage answers as missing; a member who ends the mentorship takes the
coach's access with it at once, and keeps the workouts.

### Story 3 -- Ready workouts and an FTP test (P1)

A member without an FTP is offered an FTP test. They pick "Ramp test" under Ready workouts -- in Training or straight
in the ride -- and ride it; when it is saved, Training proposes their FTP. They accept; their % FTP workouts now ride in
watts.

**Acceptance**: a ready workout cannot be edited by a member; "Take it" makes an editable copy; the site owner edits
the ready workouts and their words in three languages.

### Story 4 -- FTP, threshold heart rate and weight over time (P2)

After a hard ride the site proposes a new FTP; the member's FTP chart shows the estimates, the accepted values and
intervals.icu's FTP where it is within 10% of the site's estimate. A weight changed in the ride's settings or on
Training shows on both and on the weight chart.

### Story 5 -- Rides from intervals.icu (P2)

A member with intervals.icu connected opens Training: the last week's rides arrive; "Fetch the whole history" brings
the rest. The virtual ride they sent to intervals.icu earlier is not counted twice.

### Story 6 -- Progress and records (P2)

The member reads their estimated FTP in W and W/kg over the weeks, their volume and calories by weeks, their route
records and peak powers, all of a period they chose, and their power curve for each year, as lines or as a 3D surface.
One peak is far too high: they press it, see the ride it was set on, and leave that ride's power out; from the list of
such rides they give it back.

### Story 7 -- The virtual ride after the move (P1)

The ride's plan screen lists the member's dated workouts for today and the coming week, their undated ones, the
intervals.icu workouts as before, and "Ready workouts". A guest sees "Ready workouts" alone. The own plan's editor is
gone from the ride; the bike's gears stay in its settings.

### Edge cases

- A % FTP workout and no FTP yet: the ride says to take an FTP test first and does not hold watts it cannot work out.
- A gear step for a rider whose bike in the ride has fewer chainrings or sprockets: the gear is clamped to the bike, as
  the own plan's steps are now.
- Two people saving one workout at once: the later save wins; the earlier one's editor learns it on its next load.
- A workout longer than the ride can keep (6 hours) or with more than 500 steps after its repeats: refused on save,
  naming the limit.
- intervals.icu down, the key revoked or the rate limit reached: Training says so and shows what it has; a revoked key
  drops the connection, as the ride's upload does now.
- The same ride from intervals.icu and from the site: kept once (FR-712-062).
- A member deletes their account: their workouts, logs and imported rides go with it; workouts they made for others
  stay with those members.

## Functional Requirements

### Access

- **FR-712-001**: Training is shown in the main menu, and its pages answer, to signed-in members only; a guest is sent
  to sign in and comes back to the page they opened.
- **FR-712-002**: A member reads and changes their own training; a mentor (`accounts.managing.acts_for`) reads it,
  changes its workouts and accepts a proposed FTP; nobody else sees it, whatever their role -- admins and owners
  included --, and a member's training the reader may not see answers as missing (constitution X).
  A mentor chooses whose training the page shows in one list, "Whose training": choosing brings the same part -- Plan,
  Progress or Records -- of that person at once, with no button to press (the maintainer, 2026-12-28). With something
  filled in on the page and not saved -- a workout in the editor, a day, a weight -- the page asks first, and so it does
  when another part of Training is to open in its place: refused, all of it stays as it was, and the list names the one
  shown (the maintainer, 2026-12-28).
- **FR-712-003**: The site owner adds, edits and removes ready workouts on Training itself -- the workout editor with
  the group, the test rule and the name, the description and every cue's text in ru, kk and en -- and through the API;
  nobody else changes them. A removed one is hidden, not erased (constitution IX), and the owner, who still sees it
  greyed in the list, shows it again (review). A press that fails again and again says so in one line, not in many
  (the maintainer, 2026-12-29). Every button that asked the site waits, greyed, till what came of it is drawn: pressed
  again before that, "Save", "Take" and "Copy" made the same workout once more at every press (the maintainer,
  2026-12-29).
- **FR-712-004**: Every member with a mentor is told, on Training and beside the mentor in the profile, that the
  mentor now handles their training too -- composes their workouts, brings them from the member's connected
  intervals.icu, logs their weight, reads their progress, records and rides -- and that ending the mentorship ends it
  -- until the member closes the notice (one press, in either place, closes both; `POST /api/v1/training/notice/seen`
  too). A mentorship begun after the release says so in its own consent and needs no notice. The texts that describe
  the mentorship say "registrations, photos and training".
- **FR-712-005**: A member who added people without accounts or made a link and mentors nobody yet is told on their own
  Plan how the people they coach come there, with a link to theirs; nobody else is (the maintainer, 2026-12-26).
- **FR-712-006**: A workout in any list of Plan -- the member's own, a ready one, one planned in intervals.icu -- unfolds
  in its place as its name is pressed, any number of them at once, and stays so as its list is drawn anew (issue #800).
  It shows the picture of its steps, as the ride's plan screen draws it: a bar a step, as long as the step and as high
  as its power, or its cadence in a workout with no power, the range and the whole length told under it. Then its steps
  in words: the name or the part, the length, the power, the cadence, the heart rate; a block's steps once, under how
  many times it is repeated; each step's cues under it. A share of FTP is told in the watts the ride gives with the
  share after it, and as the share alone to a member without an FTP. A workout planned in intervals.icu is read there as
  it is unfolded, nothing saved; one that could not be read says why and is asked for again the next time.
- **FR-712-007**: The ways to add a workout are tabs over Plan, in this order: a new workout, the ready ones,
  intervals.icu, a plan file; a new workout is open on every visit (the maintainer, issue #813). The member's list
  stands beside them on a computer and under them on a phone, where a link under the tabs says how many workouts it
  holds and leads to it. What is typed under one tab stays while another is looked at. What a press has added is said
  where it was pressed, with a link to it in the list. "Clear" empties the new workout's form and asks first when
  something is filled in. "Edit" of a workout in the list, or of a ready one, opens the editor in the whole Plan's
  place; saved or cancelled, Plan is back as it stood, the reader at that workout. "Copy to a member" opens under its
  workout's buttons, one at a time. A member who has not connected intervals.icu has its tab too: it says what
  connecting brings and leads there; a mentor has it for a member who has connected it.

### Workouts

- **FR-712-010**: A workout has a name (the author's own words, one language), an optional description (how to ride it,
  up to 5000 characters), an optional date, an optional sport
  (`calendar_app.DisciplineCategory`), its steps and cues, who made it, who changed it last and when. The member or
  their mentor deletes a workout, and it is erased (the rule constitution IX asks the area to state); rides done with
  it keep their sums and lose only the link to it.
- **FR-712-011**: A step is one of: power (watts, or a share of FTP, either a value or a range), a ramp (from one
  power to another), free, gear (chainring and sprocket numbers with a cadence). It lasts minutes, metres, or is open --
  until the rider goes on to the next step (a ramp lasts minutes). Any step may ask for a cadence and a heart rate, each
  a value or a range, and say its part -- warm-up, interval, rest or cool-down -- and its name. A block repeats its
  steps 2 to 100 times, one level deep (a block holds no block). A cue says its text at a second of the step it belongs
  to -- kept with that step, repeated with its block, and counted after the repeats (FR-712-012).
  In the editor a step lasts a "Time", a "Distance" in metres or "Until the rider goes on"; its time, and a cue's from the
  step's start, is typed and shown as hours:minutes:seconds, 0:04:50 and not 4.83 minutes: digits alone, as a phone's
  number pad gives them, come in from the right, and 90:00 becomes 1:30:00 (the maintainer, 2026-12-28). The API keeps
  minutes (`min`) and seconds (`at_s`).
- **FR-712-012**: A workout is checked whole on save: at most 500 steps after its repeats, at most 6 hours of timed
  steps, powers 1 to 3000 W or 1 to 300% FTP, cadences 20 to 200 rpm, heart rates 20 to 250 bpm (a range's top no
  lower than its bottom), distances 10 m to 200 km, names of 80 characters, at most 200 cues of 200 characters; an error
  names the field and its limit. A member keeps at most 1000 workouts and the site at most 200 ready ones; past that, saving says so.
- **FR-712-013**: A workout's date is a calendar day of the member's own (no time zone kept): the day the page or the
  ride shows. A dated workout is done once a ride with it is saved -- on its day or later, then "done late" -- or once
  intervals.icu pairs one of the member's rides with it (the activity's `paired_event_id` is the workout's event);
  missed when the reader's own today (the browser's date, sent with the read; the site's date when none is sent) is
  past its day and it is not done; planned until then. An undated workout has no status, only how many times it was
  ridden. A ride with a dated workout before its day makes it "done early". Both the member and the coach see it.
- **FR-712-014**: A coach gives a member a copy of one of their own workouts with a date; the copy is the member's.
- **FR-712-015**: A workout downloads as .zwo and as .fit (a FIT workout file a bike computer loads). In .fit each
  step goes as it is: a share of FTP as a share, watts as watts (the FIT form's power targets take both), so the device
  rides the shares with its own FTP; a ramp, which a FIT step cannot hold, goes as one step a minute, each at the
  ramp's power in the middle of its minute (a last shorter step for what is left). A .zwo holds shares of FTP only,
  or one FTP of its own for the whole file
  (`ftpOverride`): a workout all in shares goes as shares; one with any step in watts goes all in watts -- its shares
  turned into watts with the member's FTP -- under an `ftpOverride` that makes every share exact; with steps in watts
  and in shares and no FTP to turn them, its .zwo is refused saying why (the .fit still works). Sending to
  intervals.icu takes the same .zwo. A gear step, which neither form knows, goes out as a free step with its cadence
  and a cue naming the gear. The .fit keeps a step's part as its intensity, its name, its ranges, its heart rate and
  a distance or open length, two targets a step (power before heart rate before cadence). The .zwo holds what it can as
  training_plan_generator writes one for Zwift: a range as its middle, a distance or open step as five minutes, a
  warm-up's or cool-down's power as Zwift's Warmup and Cooldown blocks, a step's name and heart rate said at its start.
- **FR-712-016**: A plan file as training_plan_generator writes it -- one workout, or a list of them, each with its
  name, steps and optional day and description -- is taken into the member's list, by the member or their mentor:
  checked whole first, and none kept if any is refused, the refusal naming the workout and its field. Its steps map
  one to one (a part, a name, a duration of seconds, metres or open, power, heart rate and cadence ranges in absolute
  units, blocks); a block repeated once is laid out. A workout of the same name on the same day as one already in the
  list replaces its steps and description, as the tool updates intervals.icu; an undated one is added. Only cycling
  workouts are taken; the file's FTP, training stress and indoor flag are not kept (the member's own FTP rides it).
- **FR-712-017**: A workout shows its planned training stress (TSS) when it can be measured: from its timed power and
  ramp steps against the member's FTP (shares need none), 100 an hour at FTP; free, gear, distance and open steps are
  the rider's own and count nothing.
- **FR-712-018**: Over the editor of a member's workout, a field takes the workout in words -- "10 min at 140 W, then
  5 x 4 min at 300 W..." -- and a language model turns them into the steps below it, or changes the steps there as the
  words say; the member edits them by hand and saves as always, and one press puts the former steps back (the
  maintainer, 2026-12-26). It is for every member with a confirmed address, for themself and those they mentor, where
  the site has the model's key; the owner's ready workouts have no such field. One workout at a time.
  - **Nothing is made up**, whatever the model answers (`training/figures.py`). A figure to ride by -- a power, a share
    of FTP, a cadence, a heart rate, a gear -- is kept when its number stands in the words or in the workout being
    changed, or follows from one that does by a number of the words used for nothing else ("10 W more", "5% less",
    "each 20 W above the last"); any other is left out. A number with its unit is of that unit alone ("90 rpm" is no 90%
    of FTP), one with none is one thing each time it is said: the 300 of "five minutes at 300" is the answer's watts and
    not the five minutes' seconds. Easy, tempo, at FTP, zone 2, watts a kilogram, "up to 150 W" are no
    figures: the model is told to leave them as the step's name. Beyond the units (`training/number_words.txt`) the site
    reads no language: a figure said of one step passes for another, a length said with its unit once and once without
    ("10 min at 60%, 3 x 10 at 90%") for an amount as well, and is the member's to look over.
  - **What is not the member's as it stands has a note at its step** until they set it -- over a second request too, for
    as long as the step comes back as it was. With nothing named to ride it by the step is free, with no length it lasts
    until the rider goes on; both are said even where the words ask for just that. A step is to be checked against the
    words where a figure of it was worked out, said in words ("three times"), not said at all -- a length, a number of
    repeats, two when none is given -- or left out, as a gear with no cadence is; one said by its teeth ("53x14") stays
    in the step's name. A step of the workout being changed that comes back as it was has no note but those it had.
  - **No word of the model's is shown**: a step's name and a cue are the member's own words, letter for letter, the
    workout's name is made of their words, or each is left out. What is no workout, or asks for one to be made up, is
    refused in the site's words: a new workout without a single number in it before the model is asked, any other by
    the model, or after it when a new workout's words name nothing to ride by, or the workout is past the site's limits.
  - **The day the words name is the workout's date** (issue #794): "tomorrow", "on Saturday", "30 December", "in 3
    days", counted from the member's own day; the model is told it with the two weeks to come. It goes into the date's
    field, over one typed before too, and the line under the words says which day it is while the field holds it. The
    press that puts the steps back takes back what the words that changed them did, and the name and the date they set
    too unless those have been changed since. The site takes the day when the words the model read it from are the member's and
    every number in them is that date's; those words are then no figure to ride by and no part of the workout's name.
    Words about a day alone leave the steps, and that press, as they are; a day only moved ("a day later") is left to
    the date's field.
- **FR-712-019**: What that may cost is bounded. The words are 1000 characters at most, the workout sent with them
  about a hundred steps, the model's answer 8000 tokens, its thinking among them, and 30 seconds. One request at a
  time on the whole site, the next one told to press again: the server has four threads and a request holds one. A
  participant asks the model 10 times in any 24 hours, a refusal counted (`WORKOUT_ASSISTANT_PARTICIPANT_DAILY`; an
  organizer and above have no such limit), all members together 300 (`WORKOUT_ASSISTANT_SITE_DAILY`): one balance at
  the provider pays for this, the event assistant and the import agents. A request the provider turned down, or was
  not reached by, is nobody's; one that timed out counts, for it may be paid. The words and the steps in the editor go
  to the provider, nothing about the member with them; the site keeps who made a request and when, until the first
  request a day later, and neither the words nor the answer.

### Ready workouts

- **FR-712-020**: A ready workout has a group (FTP test, base, by cadence and gears), a name and a description in
  ru / kk / en, its steps and cues (cue texts in three languages), an order, and for an FTP test the rule that turns
  the test into an FTP (FR-712-031).
- **FR-712-021**: The first set comes with the code; afterwards the owner's changes are the source.
- **FR-712-022**: "Take it" copies a ready workout into the member's list, editable; the copy's name and cue texts are
  in the language of the page it was taken on (the coach's page when the coach takes it for the member). A copy of an
  FTP test -- taken by
  the member or dated for them by their coach -- keeps its test rule, and a ride of it proposes an FTP as the ready
  test does, until its steps are changed: an edited test is no longer the protocol, and its rule goes.

### The virtual ride

- **FR-712-030**: The plan screen lists the member's dated workouts from today for eight days, their undated ones (the
  100 changed last), the
  intervals.icu workouts as now -- except those that are a site workout sent there or brought from there (the event's
  id is the workout's `intervals_event_id`), which show once, as the site's --, and "Ready workouts", which opens the
  ready workouts in their three groups. A guest sees "Ready workouts" alone. Every workout listed rides with one FTP,
  the one FR-712-034 names: intervals.icu's own workouts too, once the site has an accepted FTP. Training's Plan says
  under its lists that they wait there, the line a link to the ride (the maintainer, 2026-12-24); not to a mentor
  reading a member's.
- **FR-712-031**: A ride of an FTP test with measured power makes the site propose an FTP by the test's rule: the ramp
  test 75% of its best minute, the 20-minute test 95% of its 20 minutes, 2 x 8 minutes 90% of the better 8 minutes --
  a virtual ride saved with the test, or a ride intervals.icu paired with a test workout sent there (its
  `paired_event_id`; a head unit's ride of the .fit), read from that ride's peaks. A test ridden on estimated power or
  in demo mode proposes nothing, and its results say why.
- **FR-712-032**: A ride saved with a workout -- the member's own, or a ready one -- keeps which; the workout's status
  follows (FR-712-013). Its results name the workout and say where it is from: intervals.icu -- one brought to the site
  from there too --, the site's Training, the ready ones, or the group's one for all (the maintainer, 2026-12-24).
- **FR-712-033**: The own plan's editor leaves the ride. A signed-in member's kept plan becomes their workout "My plan"
  the first time the site meets it -- the member's Training opened, by them or their coach, or the ride's list read --,
  unless it is the built-in example; once per member: the site remembers it did, so a "My plan" deleted later does not
  come back. The chainrings and the cassette stay in the ride's settings. A desktop app released before Training still carries the old editor: a plan edited there after the
  conversion stays in that app's settings and does not reach "My plan" -- the app's next release, which the app offers
  itself, brings the new plan screen.
- **FR-712-034**: % FTP steps ride in watts from the member's accepted FTP, else intervals.icu's (FR-712-041). With
  neither, the ride does not start the workout and says to take an FTP test first. The ready FTP tests need no FTP:
  their steps are in watts or free (a ramp from 100 W up 20 W a minute, and a light one from 40 W up 10 W a minute for children and beginners,
  each at most 30 one-minute steps, ridden until the rider cannot hold the step and ended by the pause's Finish, which
  saves the ride with its test; a free 20 minutes; free 8 minutes twice), so
  anyone can ride them. A guest has no FTP and no test result kept: the ready workouts that need an FTP show to them
  greyed, saying that riding by FTP needs signing in; the tests and the ones by cadence and gears ride.
- **FR-712-036**: The ride rides a step as FR-712-011 has it: a power range at its middle with the range shown, a cadence
  and a heart rate range shown and their figures coloured as the target power's is, a distance step ending when its
  metres are ridden, an open step lasting until the rider presses on (its time counted up), and the step's part and
  name on its plate. A cue is said at its second of its step.
- **FR-712-035**: The desktop app lists the same workouts through its own token; offline it shows the last list it got
  and rides any workout in it, opened before or not: the ride's list read carries every listed workout's steps,
  expanded and in watts with the FTP it used (the dated ones from yesterday to today + 8 by the site's date and the 100 undated ones changed last),
  and the ready list carries the ready workouts' steps -- kept as the app keeps the member's settings and rides
  (`desktop/lib/copies.js`), under addresses that do not change by the day. A new app meeting a site without Training
  says so and hides the site's workouts (`APP_FEATURES`, FR-DSK-007 of `specs/618-desktop-client`).

### FTP and threshold heart rate

- **FR-712-040**: The site estimates FTP from the member's best efforts of 3 to 20 minutes over the last 90 days --
  the critical power of the two-parameter model -- once there are efforts of at least three lengths: after every saved
  ride with measured power (not estimated, not demo), at the end of a sync that brought rides with measured power
  (a head unit's hard ride counts the day it arrives), and when Training opens, as old efforts leave the 90 days. Only
  hard rides' efforts count [3.11]: a ride is hard when its best 20 minutes reach 85% of the member's FTP or its best
  5 minutes reach 100% of it -- so an estimate needs an FTP to measure against, and a newcomer starts from a test
  [57]. An estimate whose fit is implausible -- W' outside 80 to 800 J per kilogram of the logged weight (2 to 60 kJ
  with no weight logged: a light child's W' is a few kJ, an adult's tens), or the curve fitting its points with a
  coefficient of determination under 0.95 -- is not kept. At most one estimate a day, with its date -- a later one that day
  replacing it, as weight does, so an evening's hard ride counts the same day --; it can fall as
  well as rise.
- **FR-712-041**: A new estimate or test result more than 1% from the accepted FTP is proposed, up or down; the member
  or their coach accepts it. Until one is accepted, intervals.icu's FTP, if connected, is the starting value: the
  ride uses it, estimates are measured against it, and it is never written as accepted. With no FTP accepted, a test's
  result is proposed whatever it is; estimates are proposed only against the accepted FTP or the starting value. One
  proposal waits at a time: a newer estimate or test result replaces the one waiting, which is kept in the history but
  can no longer be accepted -- yet a recomputation with no ride since the last one (opening Training, a sync that
  brought nothing) proposes nothing, and a waiting test result gives way only to a later test or to an estimate a
  later ride changed: the ramp test's 75% stays proposed until the member decides.
- **FR-712-042**: FTP from another service within 10% of the site's latest estimate is shown on the FTP chart as a
  point marked with its source; further off, it is not shown. From intervals.icu it is the FTP of the member's ride
  settings there (the one the ride already reads, indoor first), taken on each sync and kept as a point when it
  changes; before the site has an estimate none is shown -- that value is the starting one (FR-712-041) instead.
- **FR-712-043**: A hard ride of the site's own with heart rate updates the threshold heart rate estimate -- 95% of the
  mean heart rate over its best 20 minutes of power when that effort is at least 90% of the reference FTP of FR-712-041
  (NEEDS VERIFICATION in
  the plan) -- shown as a line of its own, with the zones it sets: five heart rate zones as shares of the threshold
  heart rate (Coggan's, with no gaps between them: recovery below 68%, endurance 68% to below 84%, tempo 84% to below
  95%, threshold 95% to below 106%, 106% and above), each with
  its beats per minute. Rides from services do not count here: their sums carry no heart rate over a stretch of the
  ride, and their streams are not read.

### Weight

- **FR-712-050**: One weight for a member, to a tenth of a kilogram -- the ride's "mass" setting (`settings.mass`, whose
  field takes tenths from now on, as the log does; 10 to 160 kg as its field
  takes): changed in the ride's settings or on Training, it shows in both; every change the member makes is logged
  with its date and where it was made. The ride's own default (75 kg) is not a member's word and is never logged.
  Training's change writes the ride's copy with a newer `saved_at`, so an open ride page takes it rather than sending
  its older value back -- where the member has a kept copy. With none kept, Training writes the log alone: a copy
  holding only the mass would make the ride page, meeting the account first, replace every setting it keeps locally
  with it (`js/site.js` takes a kept copy over its own); the page's first push to that account then carries the
  browser's settings, which the server keeps with their mass set from the log's latest entry, not logged again, and
  answers as not accepted with that copy -- so the page, by the branch it already has, takes the copy and rides with
  the typed weight. A page with no settings of its own (a fresh browser, the desktop app's first run) pushes nothing:
  the settings read then carries the log's latest weight too (`weight_kg`, beside the empty settings), and that page
  puts it into its mass, pushing and logging nothing; its first push names the weight it took (`adopted_kg`), so a
  weight it changed is the member's own -- kept and logged on the rider's own day (`day`), never replaced by the
  log's -- while the same one gives way to a newer one typed on Training since, which the page, its weight unchanged,
  also takes the next time it reads the account (review). Only an accepted push logs a weight: a refused one's mass is not
  kept. One entry a day: a later change that day replaces it. The member deletes a mistaken entry (on Training and by
  the API); their mentor logs and deletes one of theirs by the API, with the member's id (the maintainer, 2026-12-24).
  Deleting the latest one writes the ride's copy -- where one is kept, as for any change -- from the latest one left,
  with a newer `saved_at`, and with none left the ride's value stays as it is.
- **FR-712-051**: Training draws the weight log as a chart, from the release on; nothing older is invented. A member
  with no entry is asked to confirm their weight -- one press logs the ride's kept value; with no kept value (the ride
  never saved one, so only its default would show) the member types it -- and W/kg starts from the first entry.
  Their mentor types and deletes entries there too (the maintainer, 2026-12-24); the press to confirm is the member's.

### Rides from services

- **FR-712-060**: With intervals.icu connected, opening Training -- the member's own, or their coach opening it --
  reads the rides of the last 7 days; "Fetch the whole history", a button with a line saying the curves of past years
  need it, reads the rest -- a year at a time, newest first, each year one request the page makes after
  the last, until intervals.icu has nothing older -- each year's answer says whether any
  activity lies before it (one call for activities older than the year with a limit of 1), so a year without rides
  does not end the run; before 1990 there is nothing but what a clock never set dated --. The button stands over Plan, Progress and Records, after whose training it is, until the
  whole history has been read: at the foot of Progress nobody found it (the maintainer, issue #834). Then it goes back
  there, for rides put into intervals.icu later. Its line says the years read so far, how many of their rides came and
  how many were already there, anew with every run (the maintainer, 2026-12-29), and moves nothing under it. A year read
  within the hour (FR-712-065) is told at once, so a run broken off goes on where it was: pressed again after a failure,
  by itself when another part of Training was opened, in the next one with the button -- for the same reader of the same
  rides alone. At its end the numbers on screen wait greyed for those with what came, the button in sight under them and
  the keyboard staying where they are, unless something is being filled in among them. The coach's reads go through the member's connection, whose key the
  coach never sees (decision 4); sending a workout to intervals.icu is the member's alone -- their calendar is theirs to
  fill, a coach plans on the site (the maintainer, 2026-12-22) -- and a coach's send is refused.
- **FR-712-061**: Of a ride only its sums are kept: start, time, distance, climb, work (kJ), calories, mean and maximum
  heart rate, the 14 peak powers the site's rides keep, the source and the source's id. No track.
- **FR-712-062**: A ride is one ride however many times it arrives: the site's own virtual ride sent to intervals.icu is
  known by the id the upload got; otherwise two rides are one when they start within 5 minutes of each other and last
  within 10% of each other (the maintainer, 8.32) -- the site's and a service's, and two devices' copies of one ride in
  intervals.icu too. Starts are compared in UTC: a site ride's is the `started_at` it is saved with (its finish less its
  track's whole span, pauses included; `finished_at - duration_s` for a ride saved before), a service ride's its
  `start_date`; lengths are a site ride's span and a service ride's `elapsed_time`. The one kept is the site's own
  virtual ride, else the one with measured power, else the longer.
- **FR-712-063**: Rides intervals.icu got from Strava are not read; Strava is not read.
- **FR-712-064**: Only rides are read -- the activity types the site already rides with intervals.icu
  (`trainer.intervals.CYCLING`: road, virtual, mountain, gravel, track, cyclocross and e-bike rides); runs, walks and
  the rest stay out of every sum until the site trains them (decision 8).
- **FR-712-065**: intervals.icu is asked as the ride's reads are now (`trainer.intervals._allowed`): the week's rides at
  most once in 10 minutes for a member, each year of the history at most once an hour from when it was read (so one run
  of the button reads every year, and a second run within the hour reads none twice: a year is told as it was left,
  nothing new in it, and a run that found them all so says it was read less than an hour ago: a ride put there since
  comes later) and by one request at a time -- another part opened as it is read asks again until it is there --;
  a refused read says the most the wait can be (the window's length) and Training shows what it already has.

### Progress

- **FR-712-070**: Progress shows the estimated FTP in watts and in watts per kilogram (by the weight logged at each
  date), the accepted FTP, the threshold heart rate, the weight, and the weekly volume: hours, kilometres,
  kilocalories, climb -- a race's cool-down, ridden on after its line, in them (the maintainer, 2026-12-31). Where the
  weeks ridden span more than a year it goes by months: a long history's table was hundreds of rows high (issue #813).
- **FR-712-071**: Calories, the first that applies: the work on the pedals (1 kJ as 1 kcal) where power was measured;
  a site ride's work on its estimated power, marked as an estimate (the number the site already sends to Strava and
  intervals.icu with the ride, `js/strava.js`); a service ride's own count; heart rate, age, sex and weight (Keytel),
  marked as an estimate; else none.
- **FR-712-072**: Every chart has the same numbers as a table under it, as the owner's dashboard does (constitution
  XII), folded or open as the reader left it (FR-712-074), the volume's open at first.
- **FR-712-073**: A part of Progress or Records with nothing in it yet says what fills it, in words that suit the member
  and their mentor alike (the maintainer, 2026-12-26): watts per kilogram an FTP estimated from rides or accepted, and a
  weight of its day or earlier; the threshold heart rate a hard virtual ride with measured power and a heart rate monitor
  (FR-712-043); the weight its field; the weekly volume, the peak powers and the curves a virtual ride not in demo mode or
  rides from intervals.icu; a route's record the route ridden whole from its start. Of days chosen (FR-712-074) with
  nothing in them it says first that it is they that are empty.
- **FR-712-074**: Progress and Records are of a period chosen over them, one for both (the maintainer, issue #813): the
  last 7, 30, 90 or 365 days with today in them, since the start of the year, all time, or from one date to another; the
  last 3 months at first. The records of the routes, the peak powers, the volume and the charts are of those days alone;
  the curves show every year whatever the period (the maintainer, 2026-12-31), and the FTP the ride uses, the one that
  waits and the threshold heart rate with its zones are as they are now. Another period reads the numbers alone anew:
  its control stays where it is, the old numbers wait greyed, and where the new ones cannot be read the old ones and
  their period stay. A screen reader is told the days, not every number again. While the week's rides are read
  (FR-712-060) the numbers of whatever days are chosen wait for them, to be drawn once; the whole history goes on being
  read whatever is chosen. How the reader likes it shown is kept with their account and comes back on every visit, on
  whatever they open it (`training/display.py`): the period with its two dates, the curves as lines or as a surface and
  the side that is seen from, the years left off the lines, what is folded and what is open, each fold by itself. It
  is the reader's own: a mentor's is the same over everyone they coach.
  - Every section of both folds by its header, drawn as the cabinet's sections are, its chart with it and not its table
    alone (the maintainer, 2026-12-31): the FTP, the watts per kilogram, the threshold heart rate, the weight, the
    volume; the routes' records, the peak powers, the curves, the rides left out. All but the last (FR-712-083) are open
    at first; a chart is drawn whole when its section is unfolded, however the page opened.

### Records

- **FR-712-080**: Records shows the member's best time on each route (as the profile does now) and their peak powers,
  of the days chosen (FR-712-074), each with the day and the time it was set, on the reader's clock (the maintainer,
  2026-12-28), in a small line under the route or the effort: the end of the ride it was set on, the first of rides
  equally good.
- **FR-712-081**: A power curve per calendar year from the peaks of every counted ride, as lines; "3D" shows them as a
  surface over three axes -- the effort's length, the year, the watts --; both keep the numbers in a table. The surface
  is turned about by the mouse, by a finger sideways -- up and down it scrolls the page --, by the arrow keys and by
  four buttons under it (issue #813); it shows every year, those left off the lines too.
- **FR-712-082**: The profile's virtual ride section becomes a short summary with a link to Training; the ride's
  records window keeps its numbers and links to Training.
- **FR-712-083**: A ride whose power is wrong -- a meter that lied -- can be left out of every power by the member or
  their mentor (the maintainer, issue #813). A power pressed in the list of peaks, in the curves' table, on the lines or
  on the surface shows the ride it was set on: when it ended, its route and kind, its time, distance, climb, average and
  peak powers, its pages at Strava and intervals.icu; and a button that counts its power no more. The next ride that
  counts is then shown there, of that length and period or year, its own button where the one pressed was: one after
  another they are left out with no page loaded anew (the maintainer, 2026-12-31). Records lists the rides left out so,
  whatever the period, folded until the list is opened, their count in its header (the maintainer, 2026-12-31), each with
  a button that counts its power again: then all is as it was.
  - Its power leaves the peaks and the curves, the best average power of its route, the records said after a ride, the
    estimates of the FTP and the threshold heart rate (`trainer.records.powered`, `training.ftp.standing`). Its time,
    kilometres, climb and calories stay in the volume, and its time on the route stays a record.
  - An estimate keeps which rides' efforts its curve goes through; a test's result and a threshold heart rate are their
    own ride's. One of a number's rides left out, the number is out of sight; all of them counted, it is back as it was.
    None of a day gone by is made anew: what was ridden, read from a service or weighed since would come into it.
    Today's is, of the rides that count, as Training is opened (FR-712-040). An estimate made before the release that
    keeps its rides is given them as a ride is first left out: those whose efforts come to that very number, else every
    hard ride of its 90 days.
  - A proposal out of sight, or one no longer worth proposing, waits no more; the one it had replaced is not offered
    again, a test's either: the next ride's estimate is, where it is worth proposing. An FTP already accepted stays: a
    person chose it.
  - The mark is the ride's: every copy of it, the site's own and a service's (FR-712-062), has it and loses it with the
    others, whichever came first, and it stays on a ride read again from its service. A copy that comes later feeds no
    estimate and proposes nothing, and as the site's own is saved, no record and no FTP test of its power is told.
  - A ride deleted while it is left out leaves its numbers out of sight for good. Its copy from a service, on its own
    from then on, stays left out: counted again, it brings back the numbers made of its own efforts, not those of the
    ride deleted, whose power may have been another. One deleted while it counted leaves its numbers in sight, and its
    copy stands for it in them: left out later, it hides them.
  - The site's admin shows the mark and does not change it: Training does, with the numbers made of the power.

### API

- **FR-712-090**: Everything a member or a coach reads or changes on Training is in `/api/v1/training/`: workouts (list,
  read, create, change, delete, copy to a member with a date, files, a plan file taken in, steps from words), ready workouts (list, read, take; the owner
  creates, changes, deletes, shows a deleted one again), FTP (history, proposals, accept), threshold heart rate, weight (log, add, delete), rides from services (sync the
  week, sync a year; the member's intervals.icu workouts to fetch, one of them with its steps, fetch one, send one),
  progress and records (read, over the days from `since` to `until`, either left open), a ride's power (counted or not),
  how the reader likes Training shown (read, keep), the mentor notice (closed) -- with the site's rules (constitution
  VII).
- **FR-712-091**: The virtual ride reads the workouts it lists, the ready workouts and the FTP to ride with under
  `/api/v1/virtual-ride/` (the desktop app's token reaches only there); it adds no writes of its own there: its
  settings save carries the weight (FR-712-050) and its ride save the workout it rode (FR-712-032), and the own plan's
  conversion is the site's (FR-712-033).

### Words

- **FR-712-095**: Every word the pages, the ride and the e-mails show exists in ru, kk and en; ready workouts' names,
  descriptions and cue texts too.

## Key Entities

- **Workout**: the member's (owner), made by a member (author), changed last by one (and when); name, date, sport,
  steps, cues; where it came from (composed, a ready workout, intervals.icu, the own plan) and intervals.icu's id where
  it went or came from.
- **Ready workout**: group, names and descriptions per language, steps, cues per language, order, test rule.
- **FTP value**: member, date, watts, kind (estimate, test, another service, accepted), the ride it came from.
- **Threshold heart rate value**: member, date, beats per minute, the ride it came from.
- **Weight entry**: member, date, kilograms, where it was made.
- **Ride from a service**: member, source and its id, the sums of FR-712-061.
- **Virtual ride** (existing): gains the workout or ready workout it rode, the mean heart rate over its best 20
  minutes of power, its start in UTC and its rider's local date.

## Success Criteria

- A member composes a 5-block interval workout on a 360 px phone in under two minutes and rides it that day.
- A coach plans a week for a member without the member doing anything.
- The FTP proposed after a ramp test is 75% of its best minute, and no proposal ever changes FTP without a press.
- No ride is counted twice in the weekly volume; no ride from Strava is read.
- Every page fits 360 px without sideways scrolling in all three languages; every chart has its table.
- Everything above works through `/api/v1/training/` with the same rules.

## Assumptions

- intervals.icu's API gives a list of a member's activities with their sums, and the power curve of an activity or of
  a period (to be verified in the plan's research before building on it).
- A member's age and sex for the heart-rate calories come from the profile (birth date, gender); a member without them
  gets no heart-rate estimate.
- The "My plan" conversion runs when the site meets the member's settings, so members who never come back keep their
  old settings untouched.

## Out of scope

- Heart rate targets in steps; a calendar of weeks and months; e-mail about workouts; runs and skis (the field only);
  Strava rides; Garmin, TrainingPeaks and other services' own APIs; tracks of imported rides.

## Local assumptions

None added: sports are data (`DisciplineCategory`), services are listed from what the member connected, units are
watts, kilograms and kilocalories as the ride already shows them.
