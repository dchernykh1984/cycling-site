"""The participants' rating's arithmetic (issue #436, ratings.strength): the maintainer's three wishes of
2026-12-12 -- a strong newcomer climbs at once, one lucky win after many losses does not reach the top, racing more
lifts nobody -- and what the arithmetic itself promises: ties, pools, the unnamed, the half-life."""

import datetime
import random
import statistics

import pytest

from ratings.strength import AVERAGE, SPREAD, Finisher, Race, normal_scores, rate

TODAY = datetime.date(2026, 12, 12)


def _race(key, day, people):
    """A race finished in the order given, one place each."""
    return Race(key, day, tuple(Finisher(person, place) for place, person in enumerate(people, start=1)))


def _season(seed=1, riders=40, races=12, field=20):
    """Riders of a known strength racing a season; a day's form moves each a little."""
    rng = random.Random(seed)  # noqa: S311 -- a made-up season, the same each run, no secret
    skill = {f"r{i}": rng.gauss(0, 1) for i in range(riders)}
    days = [TODAY - datetime.timedelta(days=30 * (races - i)) for i in range(races)]
    season = []
    for i, day in enumerate(days):
        start = rng.sample(sorted(skill), field)
        start.sort(key=lambda r: -(skill[r] + rng.gauss(0, 0.3)))
        season.append(_race(f"s{i}", day, start))
    return skill, season


def _rank(ratings, person):
    ordered = sorted(ratings, key=lambda p: -ratings[p].rating)
    return ordered.index(person) + 1


def test_the_winner_of_twenty_is_about_two_deviations_up_and_the_middle_none():
    z = normal_scores(list(range(1, 21)))
    assert z[0] == pytest.approx(1.96, abs=0.01)
    assert z[-1] == pytest.approx(-1.96, abs=0.01)
    assert normal_scores([1, 2, 3])[1] == pytest.approx(0)


def test_finishers_sharing_a_place_share_its_score():
    z = normal_scores([1, 2, 2, 4])
    assert z[1] == z[2]
    assert z[0] > z[1] > z[3]


def test_a_strong_newcomer_who_wins_against_known_riders_is_near_the_top_at_once():
    skill, season = _season()
    field = sorted(skill, key=lambda r: -skill[r])[:15]
    season.append(_race("big", TODAY - datetime.timedelta(days=3), ["newcomer", *field]))
    ratings = rate(season, TODAY)
    assert _rank(ratings, "newcomer") <= 3
    assert ratings["newcomer"].provisional


def test_one_lucky_win_after_many_losses_does_not_reach_the_top():
    skill, season = _season()
    weak = sorted(skill, key=lambda r: skill[r])[3]  # among the weakest
    for i, race in enumerate(season):
        if weak not in [f.person for f in race.finishers]:
            others = [f.person for f in race.finishers][:-1]
            season[i] = _race(race.key, race.day, [*others, weak])
    before = rate(season, TODAY)[weak].rating
    field = sorted(skill, key=lambda r: skill[r])[5:20]
    season.append(_race("lucky", TODAY - datetime.timedelta(days=2), [weak, *field]))
    ratings = rate(season, TODAY)
    assert ratings[weak].rating > before
    assert _rank(ratings, weak) > len(ratings) / 2


def test_racing_more_lifts_nobody_of_the_same_strength():
    """Two riders always in the middle of the field: one raced twice, one ten times."""
    rng = random.Random(7)  # noqa: S311 -- made-up orders, the same each run, no secret
    pack = [f"p{i}" for i in range(15)]
    races = []
    for i in range(10):
        order = rng.sample(pack, len(pack))
        order.insert(7, "often")
        if i < 2:
            order.insert(7, "seldom")
        races.append(_race(f"m{i}", TODAY - datetime.timedelta(days=20 * (10 - i)), order))
    ratings = rate(races, TODAY)
    assert abs(ratings["often"].rating - ratings["seldom"].rating) < SPREAD / 4


def test_a_place_among_the_strong_gives_more_than_the_same_place_among_many_weaker():
    """The maintainer's wish of 2026-12-12: a mass start of joggers with a few strong among them against a
    championship where everybody is strong -- a win there gives more, and so does every place."""
    rng = random.Random(7)  # noqa: S311 -- made-up fields, the same each run, no secret
    skill = {f"j{i}": rng.gauss(0, 1) for i in range(400)}
    skill.update({f"s{i}": rng.gauss(2.5, 0.3) for i in range(5)})
    skill.update({f"t{i}": rng.gauss(3, 0.4) for i in range(30)})
    joggers, strong, tops = ([p for p in skill if p[0] == kind] for kind in "jst")

    def run(key, days_ago, people):
        people.sort(key=lambda p: -(skill[p] + rng.gauss(0, 0.3)))
        return _race(key, TODAY - datetime.timedelta(days=days_ago), people)

    # the season before, some of everybody met: that is how the site knows who is strong
    season = [
        run(f"city{i}", 300 - 40 * i, rng.sample(joggers, 80) + rng.sample(strong, 2) + rng.sample(tops, 5))
        for i in range(5)
    ]
    mass, championship = run("mass", 20, joggers + strong), run("championship", 10, list(tops))
    ratings = rate([*season, mass, championship], TODAY)

    def score(race, place):
        person = race.finishers[place - 1].person
        return next(s.score for s in ratings[person].scores if s.race == race.key)

    assert score(championship, 1) > score(mass, 1)
    assert score(championship, 10) > score(mass, 10)
    # the last of the championship is far above the middle of the mass start
    assert score(championship, len(tops)) > score(mass, len(mass.finishers) // 2) + SPREAD / 2


def test_people_who_never_raced_together_are_kept_in_pools_of_their_own():
    races = [
        _race("a", TODAY, ["a1", "a2", "a3"]),
        _race("b", TODAY, ["b1", "b2", "b3"]),
    ]
    ratings = rate(races, TODAY)
    assert ratings["a1"].pool == ratings["a3"].pool
    assert ratings["a1"].pool != ratings["b1"].pool
    joined = rate([*races, _race("c", TODAY, ["a2", "b2"])], TODAY)
    assert joined["a1"].pool == joined["b3"].pool


def test_each_pool_has_its_own_scale():
    ratings = rate([_race("a", TODAY, ["a1", "a2", "a3"]), _race("b", TODAY, ["b1", "b2"])], TODAY)
    for pool in ("a", "b"):
        values = [r.rating for p, r in ratings.items() if p.startswith(pool)]
        assert statistics.fmean(values) == pytest.approx(AVERAGE)
        assert statistics.pstdev(values) == pytest.approx(SPREAD)


def test_somebody_the_site_cannot_name_holds_a_place_but_is_not_rated():
    with_them = rate([Race("r", TODAY, (Finisher(None, 1), Finisher("x", 2), Finisher("y", 3)))], TODAY)
    assert set(with_them) == {"x", "y"}
    assert with_them["x"].scores[0].place == 2
    assert with_them["x"].scores[0].field == 3


def test_a_person_named_twice_in_one_race_counts_once():
    ratings = rate([_race("r", TODAY, ["x", "y", "x"])], TODAY)
    assert ratings["x"].starts == 1
    assert len(ratings["x"].scores) == 1


def test_a_shorter_half_life_follows_a_rider_who_got_stronger_sooner():
    old = [_race(f"o{i}", TODAY - datetime.timedelta(days=330 - 10 * i), ["a", "b", "c", "grows"]) for i in range(6)]
    new = [_race(f"n{i}", TODAY - datetime.timedelta(days=20 - 5 * i), ["grows", "a", "b", "c"]) for i in range(3)]
    adult = rate(old + new, TODAY)["grows"].rating
    child = rate(old + new, TODAY, {"grows": 6})["grows"].rating
    assert child > adult


def test_every_race_a_person_finished_is_listed_with_its_score():
    ratings = rate([_race("one", TODAY, ["x", "y"]), _race("two", TODAY, ["y", "x"])], TODAY)
    assert sorted(score.race for score in ratings["x"].scores) == ["one", "two"]
    assert ratings["x"].starts == 2
    assert not ratings["x"].provisional
