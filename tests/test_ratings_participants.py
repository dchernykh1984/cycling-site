"""The participants' rating (issue #436): which results it reads, whom a row names, and how a list is made."""

import datetime
from pathlib import Path
from unittest import mock

from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone, translation

from accounts.models import User, VirtualMember
from calendar_app.models import Competition, Discipline, DisciplineCategory, EventType
from event_photos.models import IssuedBib
from locations.models import Location
from protocols import sections
from protocols.models import Protocol
from ratings import participants, results
from ratings.models import AgeGroup, RatingGroup
from registrations.models import RegistrationCategory
from registrations.tests import make_competition, make_registration, make_user
from trainer.models import GroupRide, GroupRideMember, VirtualRide

TODAY = timezone.localdate()
BORN = datetime.date(1990, 1, 1)
DEFAULTS = Path(__file__).resolve().parent.parent / "specs" / "436-ratings" / "rating-defaults.json"


def _url(name, *args, **query):
    with translation.override("en"):
        url = reverse(name, args=args)
    return url + ("?" + "&".join(f"{k}={v}" for k, v in query.items()) if query else "")


class _World(TestCase):
    """Two sports in their rating groups, a virtual one by its kind of event, two age groups, two cities."""

    def setUp(self):
        cycling = DisciplineCategory.objects.create(name="Cycling")
        self.road = Discipline.objects.create(name="Road", category=cycling)
        self.mtb = Discipline.objects.create(name="MTB", category=cycling)
        self.hike = Discipline.objects.create(name="Hike", category=cycling)
        self.race = EventType.objects.create(name="Race")
        self.virtual = EventType.objects.create(name="Virtual")
        self.road_group = RatingGroup.objects.create(name_ru="Road", name_kk="Road", name_en="Road", order=0)
        self.road_group.disciplines.set([self.road])
        self.mtb_group = RatingGroup.objects.create(name_ru="MTB", name_kk="MTB", name_en="MTB", order=1)
        self.mtb_group.disciplines.set([self.mtb])
        self.virtual_group = RatingGroup.objects.create(name_ru="V", name_kk="V", name_en="Virtual", order=2)
        self.virtual_group.event_types.set([self.virtual])
        self.kids = AgeGroup.objects.create(name_en="Kids", age_from=None, age_to=18, half_life_months=6, order=0)
        self.adults = AgeGroup.objects.create(name_en="Adults", age_from=19, age_to=None, order=1)
        country = Location.add_root(name_ru="KZ", name_en="KZ")
        self.north = country.add_child(name_ru="North", name_en="North").add_child(name_ru="N", name_en="N")
        self.south = country.add_child(name_ru="South", name_en="South").add_child(name_ru="S", name_en="S")
        self.north_venue = self.north.add_child(name_ru="NV", name_en="NV")
        self.south_venue = self.south.add_child(name_ru="SV", name_en="SV")
        self.riders = {}

    def _rider(self, name, sex="M", year=1990):
        first, last = name.split()
        user = make_user(
            name.replace(" ", "").lower(),
            first_name=first,
            last_name=last,
            gender=sex,
            birth_date=datetime.date(year, 1, 1),
        )
        self.riders[name] = user
        return user

    def _event(self, *disciplines, days_ago=10, venue=None, types=(), **kwargs):
        event = make_competition(
            title="Race",
            date_start=TODAY - datetime.timedelta(days=days_ago),
            location=venue or self.north_venue,
            **kwargs,
        )
        event.disciplines.set(disciplines or [self.road])
        event.event_types.set(types or [self.race])
        return event

    def _enter(self, event, user, bib, **kwargs):
        fields = {
            "first_name": user.first_name,
            "last_name": user.last_name,
            "gender": user.gender,
            "birth_date": user.birth_date,
        }
        fields.update(kwargs)
        entry = make_registration(event, user=user, **fields)
        IssuedBib.objects.create(competition=event, registration=entry, bib=bib)
        return entry

    def _protocol(self, event, rows, section=1, **kwargs):
        """The final document of the event's absolute protocol; ``rows``: (bib, place, status)."""
        columns = [{"id": "place", "role": "place"}, {"id": "bib", "role": "bib"}, {"id": "name", "role": "name"}]
        table = {
            "type": "table",
            "columns": columns,
            "rows": [
                {
                    "cells": {"place": str(place or ""), "bib": bib, "name": "x"},
                    **({"status": status} if status else {}),
                }
                for bib, place, status in rows
            ],
        }
        document = {"schema": 1, "sections": [table], **kwargs.pop("document_extra", {})}
        defaults = {"protocol_type": "absolute", "is_live": False, "document": document, "section": section}
        defaults.update(kwargs)
        return Protocol.objects.create(competition=event, **defaults)

    def _race(self, names, **event_kwargs):
        """An event whose riders finished in the order of ``names``."""
        event = self._event(**event_kwargs)
        rows = []
        for place, name in enumerate(names, start=1):
            user = self.riders.get(name) or self._rider(name)
            self._enter(event, user, str(place))
            rows.append((str(place), place, None))
        self._protocol(event, rows)
        return event

    def _family(self):
        """A member who raced, with a child without an account they entered and an entry they made in another name:
        the member, the child and the event."""
        event = self._event()
        parent = self._rider("Ann Bell")
        child = VirtualMember.objects.create(
            owner=parent, last_name="Bell", first_name="Kid", gender="F", birth_date=datetime.date(2015, 1, 1)
        )
        entry = make_registration(
            event, virtual_member=child, first_name="Kid", last_name="Bell", gender="F", birth_date=child.birth_date
        )
        IssuedBib.objects.create(competition=event, registration=entry, bib="1")
        self._enter(event, parent, "2", first_name="Dan", last_name="Bell")
        self._enter(event, parent, "3")
        self._protocol(event, [("1", 1, None), ("2", 2, None), ("3", 3, None)])
        return parent, child, event

    def _snap(self):
        return participants.compute(TODAY)


class WhatCountsTest(_World):
    def _counted(self):
        rated, _people = results.collect(TODAY)
        return {item.meta.competition_id for item in rated}

    def test_only_the_final_document_of_an_approved_event_neither_hidden_nor_deleted_counts(self):
        rider = self._rider("Ann Bell")
        counted = self._event()
        live, hidden, deleted = self._event(), self._event(is_hidden=True), self._event(is_deleted=True)
        pending = self._event(status=Competition.Status.PENDING_APPROVAL)
        invited, html_only = self._event(invite_only=True), self._event()
        for event in (counted, live, hidden, deleted, pending, invited, html_only):
            self._enter(event, rider, "1")
        for event in (counted, hidden, deleted, pending, invited):
            self._protocol(event, [("1", 1, None)])
        self._protocol(live, [("1", 1, None)], is_live=True)
        Protocol.objects.create(competition=html_only, protocol_type="absolute", is_live=False, document=None)
        self.assertEqual(self._counted(), {counted.pk, invited.pk})

    def test_a_cups_standings_add_up_races_already_counted_and_do_not_count(self):
        event = self._event()
        self._enter(event, self._rider("Ann Bell"), "1")
        self._protocol(event, [("1", 1, None)], document_extra={"generator": {"name": results.CUP_GENERATOR}})
        self.assertEqual(self._counted(), set())

    def test_a_row_is_a_persons_only_through_the_bib_its_entry_was_given(self):
        event = self._event()
        ann, bob, cid = self._rider("Ann Bell"), self._rider("Bob Card"), self._rider("Cid Dale")
        self._enter(event, ann, "1")
        self._enter(event, bob, "2", is_rejected=True)
        gone = self._enter(event, cid, "3")
        gone.user = None
        gone.save()
        self._protocol(event, [("1", 1, None), ("2", 2, None), ("3", 3, None), ("9", 4, None), ("1", None, "dnf")])
        rated, _people = results.collect(TODAY)
        finishers = rated[0].race.finishers
        self.assertEqual([f.person for f in finishers], [f"u{ann.pk}", None, None, None])
        self.assertEqual([f.place for f in finishers], [1, 2, 3, 4])

    def _virtual_race_with_a_demo_rider(self):
        """Ann, Bob and Cid finished first to third; Ann rode the race in demo mode, Bob with a power meter."""
        event = self._event(self.road, types=[self.virtual])
        ann, bob, cid = self._rider("Ann Bell"), self._rider("Bob Card"), self._rider("Cid Dale")
        entries = [self._enter(event, rider, str(bib)) for bib, rider in enumerate((ann, bob, cid), start=1)]
        self._protocol(event, [("1", 1, None), ("2", 2, None), ("3", 3, None)])
        race = GroupRide.objects.create(route="center", host=cid, competition=event, start_at=timezone.now())
        rides = {}
        for rider, entry, source in (
            (ann, entries[0], VirtualRide.PowerSource.DEMO),
            (bob, entries[1], VirtualRide.PowerSource.MEASURED),
        ):
            GroupRideMember.objects.create(group=race, user=rider, registration=entry)
            rides[rider] = VirtualRide.objects.create(
                user=rider, group=race, route="center", duration_s=1500, distance_m=10000, power_source=source
            )
        return (ann, bob, cid), rides

    def test_a_virtual_races_row_ridden_in_demo_mode_counts_for_nothing_the_others_moving_up(self):
        # its power set by hand (the maintainer, 2026-12-18): no "3rd of 2" on Cid's card (review)
        (_ann, bob, cid), _rides = self._virtual_race_with_a_demo_rider()
        finishers = results.collect(TODAY)[0][0].race.finishers
        self.assertEqual([(f.person, f.place) for f in finishers], [(f"u{bob.pk}", 1), (f"u{cid.pk}", 2)])

    def test_a_row_without_a_place_keeps_its_own_after_a_demo_row_goes(self):
        # 1 Ann (demo), 2 Bob, a row with no place, 4 Dan: the row and Dan were tied once Ann went (review)
        self._virtual_race_with_a_demo_rider()
        dan = self._rider("Dan Eve")
        protocol = results.Protocol.objects.get()
        protocol.delete()
        event = GroupRide.objects.get().competition
        self._enter(event, dan, "4")
        self._protocol(event, [("1", 1, None), ("2", 2, None), ("3", None, None), ("4", 4, None)])
        finishers = results.collect(TODAY)[0][0].race.finishers
        self.assertEqual([f.place for f in finishers], [1, 2, 3])

    def test_a_demo_ride_deleted_still_leaves_its_row_out(self):
        (ann, bob, cid), rides = self._virtual_race_with_a_demo_rider()
        GroupRideMember.objects.filter(user=ann).update(rode_demo=True)  # as saving it marks the membership
        rides[ann].delete()
        finishers = results.collect(TODAY)[0][0].race.finishers
        self.assertEqual([f.person for f in finishers], [f"u{bob.pk}", f"u{cid.pk}"])

    def test_a_demo_riders_account_deleted_still_leaves_their_row_out(self):
        """The protocol stays, and so does the entry. One who rode with a power meter keeps their place in the field."""
        (ann, bob, cid), _rides = self._virtual_race_with_a_demo_rider()
        ann.delete()
        bob.delete()
        finishers = results.collect(TODAY)[0][0].race.finishers
        self.assertEqual([(f.person, f.place) for f in finishers], [(None, 1), (f"u{cid.pk}", 2)])

    def test_a_race_deleted_for_good_still_leaves_its_demo_row_out(self):
        (ann, bob, cid), rides = self._virtual_race_with_a_demo_rider()
        GroupRideMember.objects.filter(user=ann).update(rode_demo=True)
        rides[ann].delete()
        GroupRide.objects.get().delete()
        finishers = results.collect(TODAY)[0][0].race.finishers
        self.assertEqual([(f.person, f.place) for f in finishers], [(f"u{bob.pk}", 1), (f"u{cid.pk}", 2)])

    def test_a_race_deleted_for_good_and_held_again_counts_as_it_was_ridden_anew(self):
        """No page takes the entry's own mark off: it kept a race ridden with a power meter out for good (review)."""
        (ann, bob, cid), _rides = self._virtual_race_with_a_demo_rider()
        entry = GroupRideMember.objects.get(user=ann).registration
        GroupRide.objects.get().delete()
        again = GroupRide.objects.create(
            route="center", host=cid, competition=entry.competition, start_at=timezone.now()
        )
        GroupRideMember.objects.create(group=again, user=ann, registration=entry)
        places = [(f.person, f.place) for f in results.collect(TODAY)[0][0].race.finishers]
        self.assertEqual(places, [(f"u{ann.pk}", 1), (f"u{bob.pk}", 2), (f"u{cid.pk}", 3)])

    def test_a_person_without_an_account_and_an_entry_made_in_another_name(self):
        event = self._event()
        parent = self._rider("Ann Bell")
        child = VirtualMember.objects.create(
            owner=parent, last_name="Bell", first_name="Kid", gender="F", birth_date=datetime.date(2015, 1, 1)
        )
        entry = make_registration(
            event, virtual_member=child, first_name="Kid", last_name="Bell", gender="F", birth_date=child.birth_date
        )
        IssuedBib.objects.create(competition=event, registration=entry, bib="1")
        self._enter(event, parent, "2", first_name="Dan", last_name="Bell")
        self._enter(event, self._rider("Bob Card"), "3", first_name="BOB", last_name="card")
        self._protocol(event, [("1", 1, None), ("2", 2, None), ("3", 3, None)])
        rated, people = results.collect(TODAY)
        keys = [f.person for f in rated[0].race.finishers]
        self.assertEqual(keys[0], f"v{child.pk}")
        self.assertTrue(keys[1].startswith(f"u{parent.pk}-"))
        self.assertTrue(people[keys[1]].flagged)
        self.assertEqual(people[keys[1]].name, "Bell Dan")
        self.assertEqual(keys[2], f"u{self.riders['Bob Card'].pk}")

    def test_the_kind_of_event_rates_first_then_the_sections_choice_then_the_disciplines_together(self):
        rider = self._rider("Ann Bell")
        virtual = self._event(self.road, types=[self.virtual])
        mixed = self._event(self.road, self.mtb)
        alike = self._event(self.road, self.hike)
        for event in (virtual, mixed, alike):
            self._enter(event, rider, "1")
            self._protocol(event, [("1", 1, None)])
        groups = {item.meta.competition_id: item.group_id for item in results.collect(TODAY)[0]}
        self.assertEqual(groups, {virtual.pk: self.virtual_group.pk, alike.pk: self.road_group.pk})
        sections.set_discipline(mixed, sections.FIRST, self.mtb.pk)
        groups = {item.meta.competition_id: item.group_id for item in results.collect(TODAY)[0]}
        self.assertEqual(groups[mixed.pk], self.mtb_group.pk)
        # the event has dropped the section's discipline since: the section's choice decides nothing
        mixed.disciplines.set([self.hike])
        groups = {item.meta.competition_id: item.group_id for item in results.collect(TODAY)[0]}
        self.assertNotIn(mixed.pk, groups)
        # a section given a discipline that rates nowhere -- a family ride beside the race -- stays out, though the
        # event's other discipline rates
        sections.set_discipline(alike, sections.FIRST, self.hike.pk)
        groups = {item.meta.competition_id: item.group_id for item in results.collect(TODAY)[0]}
        self.assertNotIn(alike.pk, groups)

    def test_what_a_race_lacks_is_told_as_the_rating_reads_it(self):
        """(the maintainer, 2026-12-26) an organizer was told nowhere why a race is not in the rating."""

        def told(event):
            return results.needs(Competition.objects.get(pk=event.pk))

        def raced(event):
            return event.pk in {item.meta.competition_id for item in results.collect(TODAY)[0]}

        event = self._event(self.road, self.mtb)
        self.assertEqual(told(event), {"start_list": False, "protocol": False, "disciplines": False})
        # chosen ahead of the race, for every section there is (#766 review: "missing" until a protocol came)
        sections.set_discipline(event, sections.FIRST, self.mtb.pk)
        self.assertEqual(told(event), {"start_list": False, "protocol": False, "disciplines": True})
        second = sections.add(event, {"ru": "Kids", "kk": "Kids", "en": "Kids"})
        self.assertEqual(told(event), {"start_list": False, "protocol": False, "disciplines": False})
        sections.delete(event, second.number)
        sections.set_discipline(event, sections.FIRST, None)
        self._enter(event, self._rider("Ann Bell"), "1")
        protocol = self._protocol(event, [("1", 1, None)], is_live=True)
        self.assertEqual(told(event), {"start_list": True, "protocol": False, "disciplines": False})
        Protocol.objects.filter(pk=protocol.pk).update(is_live=False)
        self.assertEqual(told(event), {"start_list": True, "protocol": True, "disciplines": False})
        self.assertFalse(raced(event))
        sections.set_discipline(event, sections.FIRST, self.mtb.pk)
        self.assertEqual(told(event), {"start_list": True, "protocol": True, "disciplines": True})
        self.assertTrue(raced(event))
        # another section with a protocol and no discipline: its results are out
        self._protocol(event, [("1", 1, None)], section=2)
        self.assertEqual(told(event), {"start_list": True, "protocol": True, "disciplines": False})

        # one rating, or a kind of event that rates on its own: no discipline to choose
        for discipline, kind in ((self.road, self.race), (self.mtb, self.virtual)):
            event = self._event(discipline, self.hike, types=[kind])
            self._enter(event, self.riders["Ann Bell"], "1")
            html = self._protocol(event, [], document=None)
            self.assertEqual(told(event), {"start_list": True, "protocol": False, "disciplines": None})
            html.delete()
            cup = self._protocol(event, [("1", 1, None)], document_extra={"generator": {"name": results.CUP_GENERATOR}})
            self.assertEqual(told(event), {"start_list": True, "protocol": False, "disciplines": None})
            cup.delete()
            heats = [{"type": "ladder", "title": "Men", "sections": []}]
            for document in ({"sections": heats}, None):  # heats alone, then a table with nobody in it (review)
                empty = self._protocol(event, [], document_extra=document or {})
                self.assertEqual(told(event), {"start_list": True, "protocol": False, "disciplines": None})
                self.assertFalse(raced(event))
                empty.delete()
            self._protocol(event, [("1", 1, None)])
            self.assertEqual(told(event), {"start_list": True, "protocol": True, "disciplines": None})
            self.assertTrue(raced(event))

        # the protocol of a section that rates nowhere, in first, hid what the other one still lacks (review)
        event = self._event(self.road, self.hike)
        second = sections.add(event, {"ru": "Hike", "kk": "Hike", "en": "Hike"})
        sections.set_discipline(event, second.number, self.hike.pk)
        self._enter(event, self.riders["Ann Bell"], "1")
        self._protocol(event, [("1", 1, None)], section=second.number)
        self.assertEqual(told(event), {"start_list": True, "protocol": False, "disciplines": None})
        self.assertFalse(raced(event))
        self._protocol(event, [("1", 1, None)])
        self.assertEqual(told(event), {"start_list": True, "protocol": True, "disciplines": None})
        self.assertTrue(raced(event))

        # counts for nothing whatever it has: no rating takes it, its section is out by its organizer's word, hidden
        event = self._event(self.road, self.hike)
        self._enter(event, self.riders["Ann Bell"], "1")
        self._protocol(event, [("1", 1, None)])
        sections.set_discipline(event, sections.FIRST, self.hike.pk)
        for out in (
            self._event(self.hike),
            event,
            self._event(is_hidden=True),
            self._event(status=Competition.Status.PENDING_APPROVAL),
        ):
            self.assertIsNone(told(out))
            self.assertFalse(raced(out))

    def test_categories_riding_different_laps_are_different_races(self):
        event = self._event()
        short = RegistrationCategory.objects.create(competition=event, name="Short", male=True, female=True, laps=2)
        long = RegistrationCategory.objects.create(competition=event, name="Long", male=True, female=True, laps=4)
        # a category that tells no laps: its entries are one more race together, not dropped
        unsaid = RegistrationCategory.objects.create(competition=event, name="Open", male=True, female=True)
        starts = [("Ann Bell", long), ("Bob Card", short), ("Cid Dale", long), ("Dan Eve", unsaid), ("Fay Gil", unsaid)]
        for bib, (name, category) in enumerate(starts, 1):
            self._enter(event, self._rider(name), str(bib), category=category)
        # bib 9 has no entry: nothing tells its distance, so it holds no place in any of the races
        self._protocol(event, [(bib, place, None) for place, bib in enumerate(["1", "2", "9", "3", "4", "5"], 1)])
        races = [[f.person for f in item.race.finishers] for item in results.collect(TODAY)[0]]
        keys = {name: f"u{user.pk}" for name, user in self.riders.items()}
        self.assertCountEqual(
            races,
            [
                [keys["Ann Bell"], keys["Cid Dale"]],
                [keys["Bob Card"]],
                [keys["Dan Eve"], keys["Fay Gil"]],
            ],
        )


class ListsTest(_World):
    def test_many_people_are_placed_with_as_few_queries_as_one(self):
        # A coach's cabinet shows the places of everyone they answer for, and they may be hundreds
        self._race(["Ann Bell", "Bob Card", "Cid Dale"])
        snap = self._snap()
        keys = [f"u{self.riders[name].pk}" for name in ("Ann Bell", "Bob Card", "Cid Dale")]
        with CaptureQueriesContext(connection) as one:
            participants.standings_of(snap, keys[:1])
        with CaptureQueriesContext(connection) as three:
            found = participants.standings_of(snap, keys)
        self.assertEqual(len(three), len(one))
        self.assertEqual([found[key][0].overall for key in keys], [(1, 3), (2, 3), (3, 3)])

    def test_a_list_is_one_sex_the_strongest_first(self):
        self._rider("Eve Fox", sex="F")
        self._race(["Ann Bell", "Eve Fox", "Bob Card", "Cid Dale"])
        self._race(["Ann Bell", "Bob Card", "Eve Fox", "Cid Dale"])
        men = participants.listing(self._snap(), self.road_group, User.Gender.MALE)
        self.assertEqual([row.person.name for row in men.rows], ["Bell Ann", "Card Bob", "Dale Cid"])
        women = participants.listing(self._snap(), self.road_group, User.Gender.FEMALE)
        self.assertEqual([row.person.name for row in women.rows], ["Fox Eve"])

    def test_an_age_group_and_a_place_narrow_the_list(self):
        self._rider("Kid Lee", year=TODAY.year - 12)
        self._race(["Kid Lee", "Ann Bell"])
        self._race(["Bob Card", "Ann Bell"], venue=self.south_venue)
        snap = self._snap()
        kids = participants.listing(snap, self.road_group, User.Gender.MALE, self.kids)
        self.assertEqual([row.person.name for row in kids.rows], ["Lee Kid"])
        south = participants.listing(snap, self.road_group, User.Gender.MALE, None, self.south)
        self.assertEqual({row.person.name for row in south.rows}, {"Card Bob", "Bell Ann"})

    def test_people_who_never_raced_together_are_listed_apart(self):
        self._race(["Ann Bell", "Bob Card", "Cid Dale"])
        self._race(["Dan Earl", "Eli Ford"], venue=self.south_venue)
        snap = self._snap()
        found = participants.listing(snap, self.road_group, User.Gender.MALE)
        self.assertEqual(len(found.rows), 3)
        self.assertEqual([people for _pool, people in found.other_pools], [2])
        other = participants.listing(snap, self.road_group, User.Gender.MALE, pool=found.other_pools[0][0])
        self.assertEqual([row.person.name for row in other.rows], ["Earl Dan", "Ford Eli"])

    def test_somebody_whose_last_race_is_long_ago_leaves_the_lists_and_keeps_a_card(self):
        self._race(["Ann Bell", "Bob Card"], days_ago=participants.SHOWN_FOR_DAYS + 5)
        snap = self._snap()
        self.assertEqual(participants.listing(snap, self.road_group, User.Gender.MALE).rows, [])
        self.assertEqual(len(participants.standings(snap, f"u{self.riders['Ann Bell'].pk}")), 1)


class TheAccountsHolderTest(_World):
    """An account often has no name, half of one, its name and surname swapped or another spelling of it: an entry
    is still its holder's unless its first name, its sex or its generation cannot be theirs (the site's data,
    2026-12-12)."""

    def _keys(self, *entries):
        event = self._event()
        for bib, (user, first, last) in enumerate(entries, start=1):
            self._enter(event, user, str(bib), first_name=first, last_name=last, gender="M", birth_date=BORN)
        self._protocol(event, [(str(bib), bib, None) for bib in range(1, len(entries) + 1)])
        return [f.person for f in results.collect(TODAY)[0][0].race.finishers]

    def test_an_account_without_a_name_or_with_another_spelling_or_swapped_fields_is_its_entries_holder(self):
        nameless = make_user("nameless")
        swapped = make_user("swapped", first_name="Bell", last_name="Ann")
        # Dmitrii in Cyrillic, as the entry spells it
        cyrillic = "".join(map(chr, (0x414, 0x43C, 0x438, 0x442, 0x440, 0x438, 0x439)))
        latin = make_user("latin", first_name="Dmitrii", last_name="")
        keys = self._keys((nameless, "Kid", "Lee"), (swapped, "Ann", "Bell"), (latin, cyrillic, "Komissarov"))
        self.assertEqual(keys, [f"u{nameless.pk}", f"u{swapped.pk}", f"u{latin.pk}"])

    def test_an_account_without_a_name_whose_entries_name_two_people_is_neither(self):
        nameless = make_user("nameless")
        event = self._event()
        self._enter(event, nameless, "1", first_name="Kid", last_name="Lee", gender="M", birth_date=BORN)
        self._enter(event, nameless, "2", first_name="Ann", last_name="Lee", gender="F", birth_date=BORN)
        self._protocol(event, [("1", 1, None), ("2", 2, None)])
        keys = [f.person for f in results.collect(TODAY)[0][0].race.finishers]
        self.assertTrue(all(key.startswith(f"u{nameless.pk}-") for key in keys))
        self.assertNotEqual(keys[0], keys[1])

    def test_a_child_entered_under_a_parents_account_is_somebody_else_whatever_their_names_share(self):
        # Petr begins as his mother's surname does; a son may bear his father's very name
        mother = make_user("mother", first_name="Anna", last_name="Petrova", gender="F", birth_date=BORN)
        father = make_user("father", first_name="Ivan", last_name="Ivanov", gender="M", birth_date=BORN)
        child = datetime.date(BORN.year + 25, 1, 1)
        event = self._event()
        self._enter(event, mother, "1", first_name="Petr", last_name="Petrov", gender="M", birth_date=child)
        self._enter(event, father, "2", first_name="Ivan", last_name="Ivanov", gender="M", birth_date=child)
        # the father himself, his year of birth mistyped by one
        self._enter(event, father, "3", birth_date=datetime.date(BORN.year + 1, 1, 1))
        self._protocol(event, [("1", 1, None), ("2", 2, None), ("3", 3, None)])
        keys = [f.person for f in results.collect(TODAY)[0][0].race.finishers]
        self.assertTrue(keys[0].startswith(f"u{mother.pk}-"))
        self.assertTrue(keys[1].startswith(f"u{father.pk}-"))
        self.assertEqual(keys[2], f"u{father.pk}")


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class KeptTest(_World):
    """The rating is kept between pages and worked out again when what it is made of changes."""

    def setUp(self):
        super().setUp()
        cache.clear()

    def test_an_event_hidden_leaves_the_rating_at_once(self):
        event = self._race(["Ann Bell", "Bob Card"])
        self.assertEqual(len(participants.snapshot().boards[self.road_group.pk]), 2)
        # Hiding an event saves no time of change of its own: the rating must see it all the same
        self.client.force_login(make_user("admin", role=User.Role.ADMIN))
        self.client.post(_url("competition_hide", event.pk))
        self.assertTrue(Competition.objects.get(pk=event.pk).is_hidden)
        self.assertEqual(participants.snapshot().boards, {})

    def test_a_live_protocol_and_a_race_to_come_leave_the_rating_as_it_is_kept(self):
        self._race(["Ann Bell", "Bob Card"])
        running = self._event(days_ago=0)
        coming = self._event(days_ago=-5)
        with mock.patch.object(participants, "compute", wraps=participants.compute) as worked_out:
            participants.snapshot()
            # a race sends its live protocol every few seconds, and a start list gives bibs before the day
            live = self._protocol(running, [("1", 1, None)], is_live=True)
            live.save()
            self._enter(coming, self.riders["Ann Bell"], "7")
            participants.snapshot()
            self.assertEqual(worked_out.call_count, 1)
            # the race over, its protocol is final: the rating is worked out again
            self._enter(running, self.riders["Ann Bell"], "1")
            live.is_live = False
            live.save()
            board = participants.snapshot().boards[self.road_group.pk]
            self.assertEqual(len(board[f"u{self.riders['Ann Bell'].pk}"].races), 2)
            self.assertEqual(worked_out.call_count, 2)
