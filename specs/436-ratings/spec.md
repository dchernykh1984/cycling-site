# Feature Specification: Ratings -- the organizers' and the participants'

**Issue**: #436
**Status**: Built (organizers' ratings); the participants' rating built 2026-12-12
**Decided with the maintainer**: 2026-11-06 (organizers), 2026-12-12 (participants), in conversation; recorded here

## Scope

The issue asks for the participants' ratings and the organizers'. The organizers' came first: the
ability to rate an event, the request to rate it, the organizer's public rating and a digest of the
reviews for the event's editors (decisions 1-11). The participants' rating -- a model over results, split by
sport -- followed (decisions 12-31); `plan.md` says how it is built.

## Decisions

1. **Who is rated.** The member who posted the event (`Competition.submitted_by`). When an admin
   posts an event for another club, an owner re-assigns its author in the Django admin, which also
   gives that member the author's rights over the event.
2. **The agents' account.** An owner marks it in their profile (or through the API); until one is
   marked, every page asks the owners to. Its events carry no organizer's rating and ask nobody.
3. **Who may rate.** A member whose own entry was given a bib by the start list (Start Protocol
   Maker's `r<id>` field, `IssuedBib`, active) and whose bib the event's protocol data lists with a
   result or with any mark but `dns` -- a DNF or a DSQ rates too. An event with HTML protocols only
   asks nobody. An organizer who entered their own event and started rates it as anyone else does
   (the maintainer, 2026-11-06). People without an account do not rate; handed over to
   an account of their own, they can. Until then the member who added and entered them -- their
   coach, in effect -- is asked instead, once for the event however many of them started: such a
   person is a small child, whose view of the organization is not one to weigh, or one who did not
   bother to sign up, whose view counts for no more than one participant's. A member who manages
   other members' accounts is not asked for them: they have accounts to answer with.
4. **When.** From the day after the event's last day, by the calendar of the event's own place --
   not on the day, in the heat of it -- and then on every page, with no end, until the member rates
   or refuses. The early events, held long ago, are wanted too. The banner asks about two events at a
   time, the latest first, the one remembered best; the others come up as these are answered.
5. **What a review is.** An overall score from 1 to 5, required, and a comment, optional. The form
   is one versioned list of questions (`ratings/form.py`); a review keeps its answers by key with the
   version, so a score for another parameter can be added later without touching earlier reviews.
6. **Anonymity.** The account keeps one mark per event -- that it answered, with a review or with a
   refusal, which cannot be told apart -- and no time. A review keeps a random id, its event, the form
   version and the answers: no author, no time; neither is audited. A review cannot be changed or
   deleted. The maintainer accepted that someone with the database could still try to pair a mark
   with a review by the transactions that wrote them; what they would learn is not sensitive.
7. **Nobody reads a review as written** on the site, the owners included: no page and no admin screen
   shows one. The language model reads them for the digest.
8. **The organizer's rating** is the average overall score over all their events' reviews, public
   from three scores: on the Ratings tab (between Calendar and Map) and beside each of their events.
9. **The digest** -- what the participants think of one event -- is for the people who edit the event:
   its author, the admins and the owners. It shows from two reviews: the count, the average, the
   spread of scores, and a text the language model writes from the scores and the comments, by a
   button, kept, and written again only once more reviews came.
10. **No split by sport** for the organizers: the questions are about the organization, and smaller
    cells would make an author easier to guess. Each review keeps its event, so a split by direction
    can be added later as a filter.
11. **Finding the digests** (the maintainer, 2026-11-06): under the organizers' ratings, whoever posted
    events with reviews enough for a digest (two) sees those events, each linking to what its
    participants think. Only one's own events, admins and owners included: they may edit every event,
    and all of them would bury their own.

## Decisions: the participants' rating (2026-12-12)

12. **What it is for.** Who is stronger -- who is the likelier to finish ahead of whom in a race of both -- not who
    races more: "not marketing where more entries bought rank higher". A strong rider who comes and wins a big
    race is near the top at once; one lucky win after many losses does not reach the top; racing more lifts
    nobody, and whoever always finishes at the back stays at the back.
13. **The model.** Elo-MMR's two phases: a score per race, against the field -- its level and spread read from the
    finishers who raced elsewhere too, the place's normal score read against where they stood (the IOF World
    Ranking's formula, the place for the time) -- and a rating that is the average of ALL of a person's race
    scores, the recent weighing more, the ones far from the person's level less, with a prior worth a quarter of a
    race. Not a sum and not the best few: both reward racing more and lucky days. Not the chess-like libraries
    off the shelf: in a race of a hundred, OpenSkill's Plackett-Luce barely moves the winner and its "full"
    models become absurdly sure. A simulation and a check on the site's data (2026-12-12) chose it.
14. **Ties and margins.** Tied places share their score. Time gaps are not used: in the simulation they added
    almost nothing to the place.
15. **Provisional.** A rating from fewer than two races is marked "?" and shown in its place.
16. **Pools.** People who never raced together, directly or through others, are not compared: each pool has its
    own scale (1000 average, 200 spread), and a list shows one pool with links to the others.
17. **What counts.** Only protocols the site draws itself (structured documents, never HTML), final, not a cup's
    standings, of approved events neither deleted nor hidden; invite-only events count and are shown -- "raced,
    got into the rating". Only rows tied to an entry through the bib a start list gave it; no linking by names or
    by Strava links on the site. The entry is its account holder's unless its first name cannot be theirs in any
    script or field order, or its sex or year of birth (more than a year apart) is not theirs -- a child entered
    under a parent's account (on the site's data: 2 entries of 128 people, both somebody else). Events judged through Strava without the start list's bibs stay out
    (StravaProtocolGenerator is out of the rating's scope); third-party protocols are imported for showing only.
18. **Rows without an entry** hold their place in the field (beating them counts) and get no rating.
19. **DNF, DNS, DSQ** count for nothing. Team results (relays) are not rated.
20. **Rating groups are data**: a set of disciplines, or kinds of event, that rate together; 20 by default
    (`rating-defaults.json`): by direction, with MTB, running and orienteering split by what they measure, and
    virtual races a group of their own by their kind of event. Rides, brevets, hikes, judged and team disciplines
    are in none.
21. **A result's group**: its kind of event's when one rates on its own; else that of the discipline the organizer
    chose for the protocol's section (none when that discipline rates nowhere: a family ride beside the race);
    else its event's disciplines' when those that rate are all in one group; else none.
22. **One course** is the same number of laps of the entries' categories; where a table's categories ride
    different numbers, the entries of a category that tells none are one more course together.
23. **Age groups are data**: to 8, 9-10, 11-12, 13-14, 15-16, juniors 17-18 (children by two years of birth, as the
    BMX championship of 2026-11-08 split them), 19-29, 30-39, 40-49, 50-59, 60+; the age is the year less the year
    of birth; children's results weigh half after 6 months, adults' after 12. U23 and the like are added as rows.
24. **Lists**: one rating group, one sex -- "Male", "Female" -- every age ("Overall") or one age group, anywhere or
    where the person raced -- the calendar's own place filter, country to location (the maintainer, 2026-12-12) --,
    the strongest first, shown as each choice is made, with no button; on a phone the places fold behind the
    calendar's Filters button. A rating is said in points, with no question mark. There is no list of men and women
    together. Organizers' categories play no part.
25. **Defaults**: a bare visit opens the group of the reader's calendar preferences (disciplines, directions), their
    own sex, and their places as the calendar does -- a member's saved ones, a guest's region by the same rule;
    a link opens what it names.
26. **Nothing is hidden**: not by the person, not by a coach for a child. Deleting the account takes a person out;
    the protocols keep the results, as the privacy policy already said.
27. **The tab**: the Ratings tab opens on the organizers' part; the participants' part is the second, under the
    text of what the rating is for and where to tell the owners of a mistake.
28. **The card**: each group with the rating and the places overall and in the age group, and every race with the
    score it gave, so that the number explains itself.
29. **The cabinet**: "My ratings", after "My registrations": the member's and the people's they answer for, the
    rating in points with no question mark (the maintainer, 2026-12-12).
30. **The data is edited** in the admin (snippets) and replaced through the API by the admins; the defaults are
    sent through the API after the deploy, as content is.
31. **Closing the issue**: the pull request closes #436.

## Not built

- Team (relay) ratings; an age-graded view; places by a map.
- Strava-judged events and third-party protocols in the participants' rating (decision 17).
- A complaint button of its own: a participant removed from a protocol writes to the owners through
  the existing contact form.
