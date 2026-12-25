"""A participant's change of the title, days, place or links of their published event waits for a moderator: until it is
approved everyone reads the event as it was (the maintainer, 2026-12-24; calendar_app/changes.py)."""

import datetime
import uuid
from http import HTTPStatus

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from calendar_app import changes, schedule
from calendar_app.models import Competition, CompetitionChange
from locations.models import Location, LocationProposal
from tests.language_urls import in_language
from trainer.models import GroupRide

DAY = datetime.date(2030, 5, 5)


def _user(name, role):
    return User.objects.create_user(username=name, email=f"{name}@test.local", password="password123", role=role)


@pytest.fixture
def author(db):
    return _user("author", User.Role.PARTICIPANT)


@pytest.fixture
def moderator(db):
    return _user("moderator", User.Role.ORGANIZER)


@pytest.fixture
def city(db):
    region = Location.add_root(name_ru="CountryZ", name_en="CountryZ").add_child(name_ru="RegionZ", name_en="RegionZ")
    return region.add_child(name_ru="CityZ", name_en="CityZ")


@pytest.fixture
def event(author, city):
    return Competition.objects.create(
        title_ru="Old race",
        date_start=DAY,
        description_ru="<p>Old words</p>",
        url_announcement="https://old.example/",
        location=city.add_child(name_ru="Old venue", name_en="Old venue"),
        submitted_by=author,
        status=Competition.Status.APPROVED,
    )


def _fields(event, **changed):
    return {
        "title_ru": event.title_ru,
        "description_ru": event.description_ru,
        "date_start": event.date_start.isoformat(),
        "location": event.location_id or "",
        "url_announcement": event.url_announcement,
        **changed,
    }


def _edit(client, user, event, **changed):
    client.force_login(user)
    answer = client.post(reverse("competition_edit", args=[event.pk]), _fields(event, **changed))
    assert answer.status_code == HTTPStatus.FOUND, answer.context["form"].errors
    event.refresh_from_db()


def _review(client, user, event, how="approve", read=None, **fields):
    """The moderator's press on the page as it stands, or on one whose change was ``read`` before."""
    client.force_login(user)
    if read is None:
        change = changes.waiting().filter(competition=event).first()
        read = change.submitted_at.isoformat() if change else ""
    address = in_language(reverse(f"competition_change_{how}", args=[event.pk]), "en")
    return client.post(address, {"read": read, **fields}, follow=True).content.decode()


def _page(client, event, user=None):
    client.logout()
    if user is not None:
        client.force_login(user)
    return client.get(in_language(reverse("competition_detail", args=[event.pk]), "en")).content.decode()


def test_what_the_event_was_approved_for_waits_and_the_rest_is_seen_at_once(client, author, moderator, city, event):
    venue = city.add_child(name_ru="New venue", name_en="New venue")
    _edit(
        client,
        author,
        event,
        title_ru="New race",
        date_start="2030-05-06",
        location=venue.pk,
        url_announcement="https://new.example/",
        description_ru="<p>New words</p>",
    )
    assert (event.title_ru, event.date_start, event.url_announcement) == ("Old race", DAY, "https://old.example/")
    assert event.location.name_ru == "Old venue"
    assert event.status == Competition.Status.APPROVED
    assert event.description_ru == "<p>New words</p>"

    others = _page(client, event)
    assert "Old race" in others and "New race" not in others and "https://new.example/" not in others
    for reader in (author, moderator):
        page = _page(client, event, reader)
        for words in ("A change awaits moderation.", "New race", "New venue", "https://new.example/"):
            assert words in page, (reader.username, words)
    # the moderator alone reviews it
    assert reverse("competition_change_approve", args=[event.pk]) in _page(client, event, moderator)
    assert reverse("competition_change_approve", args=[event.pk]) not in _page(client, event, author)


def test_the_queue_and_the_banner_count_it_and_its_approval_makes_the_event_so(client, author, moderator, event):
    _edit(client, author, event, title_ru="New race", date_start="2030-05-06", date_end="2030-05-07")
    client.force_login(moderator)
    queue = client.get(reverse("calendar_moderate"))
    assert [change.competition for change in queue.context["changes"]] == [event]
    assert queue.context["moderation_tasks"][0]["count"] == queue.context["waiting"] == 1
    _review(client, moderator, event)
    event.refresh_from_db()
    assert (event.title_ru, event.date_start, event.date_end) == (
        "New race",
        datetime.date(2030, 5, 6),
        datetime.date(2030, 5, 7),
    )
    assert not CompetitionChange.objects.exists()
    assert not client.get(reverse("calendar_moderate")).context["changes"]


def test_a_rejected_change_leaves_the_event_and_tells_its_author_why(client, author, moderator, event):
    _edit(client, author, event, title_ru="New race")
    _review(client, moderator, event, "reject")  # a reason is asked for
    assert changes.waiting().exists()
    _review(client, moderator, event, "reject", rejection_reason="Not this race")
    assert not changes.waiting().exists()
    event.refresh_from_db()
    assert event.title_ru == "Old race"
    assert "Not this race" in _page(client, event, author)
    assert "Not this race" not in _page(client, event, moderator)
    client.force_login(author)
    assert "Not this race" in client.get(reverse("account_profile")).content.decode()
    # refused, it is not what the author's form goes on from; their next change waits anew
    assert client.get(reverse("competition_edit", args=[event.pk])).context["form"].initial["title_ru"] == "Old race"
    _edit(client, author, event, title_ru="Another race")
    assert changes.waiting().get().values == {"title_ru": "Another race"}


def test_the_author_goes_on_from_their_waiting_change_and_may_take_it_back(client, author, event):
    _edit(client, author, event, title_ru="New race")
    page = client.get(in_language(reverse("competition_edit", args=[event.pk]), "en"))
    assert page.context["form"].initial["title_ru"] == "New race"
    assert 'id="changes-reviewed"' in page.content.decode()
    _edit(client, author, event, title_ru="New race", url_announcement="https://new.example/")
    assert changes.waiting().get().values == {"title_ru": "New race", "url_announcement": "https://new.example/"}
    _edit(client, author, event)  # all as published again
    assert not CompetitionChange.objects.exists()


def test_who_publishes_events_and_an_event_not_published_yet_wait_for_nobody(client, author, moderator, event):
    event.submitted_by = moderator
    event.save()
    _edit(client, moderator, event, title_ru="By its organizer")
    assert event.title_ru == "By its organizer"
    event.submitted_by, event.status = author, Competition.Status.PENDING_APPROVAL
    event.save()
    _edit(client, author, event, title_ru="Still in the queue")
    assert event.title_ru == "Still in the queue"
    assert not CompetitionChange.objects.exists()


def test_an_admin_s_edit_leaves_the_waiting_change_unless_it_makes_the_event_so(client, author, event):
    admin = _user("admin", User.Role.ADMIN)
    _edit(client, author, event, title_ru="New race")
    _edit(client, admin, event, url_announcement="https://admin.example/")
    assert event.url_announcement == "https://admin.example/"
    assert changes.waiting().get().values == {"title_ru": "New race"}
    client.force_login(admin)
    assert client.get(reverse("competition_edit", args=[event.pk])).context["form"].initial["title_ru"] == "Old race"
    _edit(client, admin, event, title_ru="New race")
    assert not CompetitionChange.objects.exists()


def test_an_author_who_may_publish_by_now_edits_the_event_as_it_is(client, author, event):
    """(review) The form went on opening with the change that waited, and a word saved in it published that change over
    a later edit."""
    _edit(client, author, event, title_ru="Asked race")
    User.objects.filter(pk=author.pk).update(role=User.Role.ORGANIZER)
    _edit(client, author, event, title_ru="Third race")
    form = client.get(reverse("competition_edit", args=[event.pk])).context["form"]
    assert (event.title_ru, form.initial["title_ru"]) == ("Third race", "Third race")
    assert changes.waiting().get().values == {"title_ru": "Asked race"}


def test_only_a_moderator_reviews_it(client, author, event):
    _edit(client, author, event, title_ru="New race")
    _review(client, author, event)
    _review(client, _user("other", User.Role.PARTICIPANT), event)
    event.refresh_from_db()
    assert event.title_ru == "Old race" and changes.waiting().exists()


def test_a_place_proposed_with_the_change_is_approved_with_it_and_one_gone_meanwhile_is_told(
    client, author, moderator, city, event
):
    venue = Location.propose_venue(city, "Proposed venue", submitted_by=author)
    _edit(client, author, event, location=venue.pk)
    assert event.status == Competition.Status.APPROVED and event.location.name_ru == "Old venue"
    Location.objects.filter(pk=venue.pk).update(is_deleted=True)
    assert "This location is not available." in _review(client, moderator, event)
    assert changes.waiting().exists()
    Location.objects.filter(pk=venue.pk).update(is_deleted=False)
    _review(client, moderator, event)
    event.refresh_from_db()
    assert event.location == venue
    assert LocationProposal.objects.get(location=venue).status == LocationProposal.Status.APPROVED


def test_a_change_that_would_make_an_event_gone_by_one_ahead_is_an_administrator_s_to_approve(
    client, author, moderator, event
):
    today = timezone.localdate()
    event.date_start = today + datetime.timedelta(days=1)
    event.save()
    _edit(client, author, event, date_start=(today + datetime.timedelta(days=30)).isoformat())
    Competition.objects.filter(pk=event.pk).update(date_start=today - datetime.timedelta(days=9))
    _review(client, moderator, event)
    event.refresh_from_db()
    assert event.date_start == today - datetime.timedelta(days=9)
    _review(client, _user("admin", User.Role.ADMIN), event)
    event.refresh_from_db()
    assert event.date_start == today + datetime.timedelta(days=30)


def test_a_change_sent_anew_while_a_moderator_read_the_last_is_not_reviewed_unread(client, author, moderator, event):
    changes.keep(event, author, {"title_ru": "Read"})
    read = changes.waiting().get()
    # the page the moderator has open names the change it shows
    for page in (_page(client, event, moderator), client.get(reverse("calendar_moderate")).content.decode()):
        assert page.count(f'name="read" value="{read.submitted_at.isoformat()}"') == 2  # to approve and to reject
    changes.keep(event, author, {"title_ru": "Unread"})
    for how in ("approve", "reject"):
        told = _review(client, moderator, event, how, read=read.submitted_at.isoformat(), rejection_reason="No")
        assert "The author has changed it again" in told
    changes.approve(read, moderator)  # sent anew in the very moment of the press
    event.refresh_from_db()
    assert event.title_ru == "Old race"
    assert changes.waiting().get().values == {"title_ru": "Unread"}


@pytest.mark.parametrize("how", ["approve", "reject"])
@pytest.mark.parametrize("own", [True, False])
def test_a_change_answered_already_says_so_in_the_queue(client, author, moderator, event, how, own):
    """(review) The second moderator's press opened "404, page not found"; one's own second, as a double click sends it,
    was told that another moderator had answered."""
    _edit(client, author, event, title_ru="New race")
    read = changes.waiting().get().submitted_at.isoformat()
    _review(client, moderator, event)
    second = moderator if own else _user("second", User.Role.ORGANIZER)
    page = _review(client, second, event, how, read=read, rejection_reason="Why")
    assert "no longer waits for a review: it has been answered already" in page and "Moderation" in page
    event.refresh_from_db()
    assert event.title_ru == "New race" and not CompetitionChange.objects.exists()


def test_an_edit_of_the_words_alone_leaves_the_change_the_one_the_moderator_read(client, author, moderator, event):
    """(review) "The author has changed it again", which they had not, and the change went to the queue's end."""
    _edit(client, author, event, title_ru="New race", date_start="2030-05-06")
    change = changes.waiting().get()
    _edit(client, author, event, title_ru="New race", date_start="2030-05-06", description_ru="<p>Mended</p>")
    assert changes.waiting().get().submitted_at == change.submitted_at
    _review(client, moderator, event, read=change.submitted_at.isoformat())
    event.refresh_from_db()
    assert event.title_ru == "New race"


def _rows(*rows):
    """The schedule of an edit form drawn without rows of the event's own: each its day, its time and its words."""
    sent = {"schedule-TOTAL_FORMS": len(rows), "schedule-INITIAL_FORMS": 0, "schedule-start": "schedule-0"}
    for number, (day, time, words) in enumerate(rows):
        sent |= {
            f"schedule-{number}-{name}": value for name, value in (("day", day), ("time", time), ("text_ru", words))
        }
    return sent


def _own_rows(event):
    return [(row.day, f"{row.time:%H:%M}", row.text_ru, row.is_start) for row in event.schedule.order_by("day", "time")]


OLD_ROWS = [(1, "10:00", "Numbers", False), (2, "09:00", "Start", True), (3, "18:00", "Finish", False)]


@pytest.fixture
def scheduled(event):
    """An event of 5-7 May with a row on each of its days."""
    Competition.objects.filter(pk=event.pk).update(date_end=DAY + datetime.timedelta(days=2))
    for day, time, words, is_start in OLD_ROWS:
        event.schedule.create(day=day, time=time, text_ru=words, is_start=is_start)
    event.refresh_from_db()
    return event


@pytest.mark.parametrize("approved", [True, False])
def test_a_schedule_edited_with_the_days_waits_with_them(client, author, moderator, scheduled, approved):
    """(review) Its rows, their days counted from a first day nobody had approved, were shown a day early to all."""
    moved = {"date_start": "2030-05-06", "date_end": "2030-05-07"}
    _edit(client, author, scheduled, **moved, **_rows((1, "09:00", "Start"), (2, "18:00", "Finish")))
    assert _own_rows(scheduled) == OLD_ROWS
    page = _page(client, scheduled, moderator)
    assert "5 May 10:00 Numbers; 6 May 09:00 Start; 7 May 18:00 Finish" in page
    assert "6 May 09:00 Start; 7 May 18:00 Finish</span>" in page
    # the author's next edit goes on from the rows that wait, and one that does not send them leaves them waiting
    client.force_login(author)
    form = client.get(reverse("competition_edit", args=[scheduled.pk])).context["schedule_formset"]
    assert [(row.initial["day"], row.initial["text_ru"]) for row in form.forms] == [(1, "Start"), (2, "Finish")]
    _edit(client, author, scheduled, **moved, title_ru="New race")
    assert len(changes.waiting().get().values["schedule"]) == 2
    _review(client, moderator, scheduled, "approve" if approved else "reject", rejection_reason="No")
    new = [(1, "09:00", "Start", True), (2, "18:00", "Finish", False)]
    assert _own_rows(scheduled) == (new if approved else OLD_ROWS)


@pytest.mark.parametrize("opened_by", ["author", "admin"])
def test_a_form_left_open_over_a_review_saves_the_rows_it_shows(client, author, moderator, scheduled, opened_by):
    """(review) The rows approved meanwhile stood in the event twice, for everybody; a form that names the event's old
    rows was refused without a word."""
    ids = {f"schedule-{number}-id": row.pk for number, row in enumerate(scheduled.schedule.order_by("day"))}
    moved = {"date_start": "2030-05-06", "date_end": "2030-05-07"}
    rows = _rows((1, "09:00", "Start"), (2, "18:00", "Finish"))
    _edit(client, author, scheduled, **moved, **rows)
    _review(client, moderator, scheduled)
    if opened_by == "author":
        _edit(client, author, scheduled, **moved, **rows, description_ru="<p>Mended</p>")
        assert _own_rows(scheduled) == [(1, "09:00", "Start", True), (2, "18:00", "Finish", False)]
    else:
        old = (
            _rows(*[row[:3] for row in OLD_ROWS]) | ids | {"schedule-INITIAL_FORMS": 3, "schedule-start": "schedule-1"}
        )
        days = {"date_start": "2030-05-05", "date_end": "2030-05-07"}
        _edit(client, _user("admin", User.Role.ADMIN), scheduled, **days, **old)
        assert _own_rows(scheduled) == OLD_ROWS


def test_a_form_opened_without_a_schedule_leaves_the_one_written_since(client, author, event):
    """(review) Its ready row, left empty, took away the start an administrator had given the event meanwhile."""
    event.schedule.create(day=1, time="08:00", text_ru="Start", is_start=True)
    _edit(client, author, event, description_ru="<p>Mended</p>", **_rows((1, "", "")))
    assert _own_rows(event) == [(1, "08:00", "Start", True)]


def test_rows_taken_out_of_a_form_opened_without_a_schedule_go(client, author, event):
    """(review) The browser's Back opened the page its rows had been typed on; all taken out of it, the form left them
    in the event without a word. A row taken out of the page sends nothing, the count of rows alone names it."""
    typed = _rows((1, "08:00", "Start"))
    _edit(client, author, event, **typed)
    _edit(client, author, event, **{name: value for name, value in typed.items() if not name.startswith("schedule-0")})
    assert _own_rows(event) == []


def test_days_moved_alone_leave_the_schedule_to_whoever_mends_it_meanwhile(client, author, moderator, scheduled):
    """(review) Rows sent as they were -- a language of theirs empty, a point's zeros dropped -- waited too, and the
    approval wrote them over the start an administrator had corrected."""
    scheduled.schedule.filter(day=1).update(lat="43.25", lng="76.9")
    drawn = _rows(*[row[:3] for row in OLD_ROWS]) | {"schedule-start": "schedule-1"}
    drawn |= {"schedule-0-lat": "43.25", "schedule-0-lng": "76.9"}
    _edit(client, author, scheduled, date_start="2030-05-12", date_end="2030-05-14", **drawn)
    assert set(changes.waiting().get().values) == {"date_start", "date_end"}
    scheduled.schedule.filter(is_start=True).update(time="08:00")
    _review(client, moderator, scheduled)
    assert _own_rows(scheduled)[1] == (2, "08:00", "Start", True)


def test_a_change_says_which_row_is_the_start_and_where_each_is(client, author, moderator, city, scheduled):
    """(review) The start moved to another row and place was approved unseen."""
    park = city.add_child(name_ru="Park", name_en="Park")
    rows = _rows((1, "09:00", "Meeting"), (2, "18:00", "Finish"))
    rows |= {"schedule-0-location": park.pk, "schedule-1-lat": "43.25", "schedule-1-lng": "76.9"}
    _edit(client, author, scheduled, date_start="2030-05-06", date_end="2030-05-07", **rows)
    page = _page(client, scheduled, moderator)
    assert "5 May 10:00 Numbers; 6 May 09:00 Start; 7 May 18:00 Finish</s>" in page
    assert "6 May 09:00 Meeting (Start, Park); 7 May 18:00 Finish (43.25, 76.9)</span>" in page


def test_a_longer_event_s_new_row_waits_and_nobody_else_s_edit_trips_over_it(client, author, moderator, event):
    _edit(client, author, event, date_end="2030-05-06", **_rows((1, "09:00", "Start"), (2, "18:00", "Finish")))
    assert _own_rows(event) == []
    _edit(client, _user("admin", User.Role.ADMIN), event, description_ru="<p>Mended</p>", **_rows())
    _review(client, moderator, event)
    event.refresh_from_db()
    assert event.date_end == datetime.date(2030, 5, 6)
    assert [row[0] for row in _own_rows(event)] == [1, 2]


def test_a_schedule_edited_while_the_days_stay_is_seen_at_once_and_so_it_is_once_they_are_taken_back(
    client, author, scheduled
):
    rows = _rows((1, "11:00", "Later"))
    _edit(client, author, scheduled, date_start="2030-05-06", date_end="2030-05-07", **rows)
    assert _own_rows(scheduled) == OLD_ROWS
    _edit(client, author, scheduled, date_end="2030-05-07", **rows)
    assert _own_rows(scheduled) == [(1, "11:00", "Later", True)]
    assert not CompetitionChange.objects.exists()


@pytest.mark.parametrize("values", [{"date_end": "2030-05-06"}, {"date_start": "2030-05-07"}])
def test_a_change_whose_days_no_longer_fit_the_event_s_is_not_approved(client, author, moderator, scheduled, values):
    """(review) Approved, it gave an event that ended before it began."""
    changes.keep(scheduled, author, values)
    days = (
        {"date_start": "2030-05-08", "date_end": "2030-05-09"} if "date_end" in values else {"date_end": "2030-05-06"}
    )
    Competition.objects.filter(pk=scheduled.pk).update(**days)
    scheduled.schedule.filter(day__gt=1).delete()
    assert "does not fit them any more" in _review(client, moderator, scheduled)
    scheduled.refresh_from_db()
    assert scheduled.date_end >= scheduled.date_start
    assert changes.waiting().exists()


def _gather(event, host, day=DAY):
    """A race on ``day``, gathered by whoever may tie one to the event, which follows it as the site makes it."""
    start = datetime.datetime.combine(day, datetime.time(6), tzinfo=datetime.UTC)
    race = GroupRide.objects.create(
        host=host, route="medeu", start_at=start, competition=event, kind=GroupRide.Kind.RACE
    )
    schedule.follow_ride(race)
    event.refresh_from_db()


def _days(event):
    return (event.date_start.day, event.date_end and event.date_end.day)


@pytest.mark.parametrize("own", [False, True])
@pytest.mark.parametrize("asked_rows", [False, True])
@pytest.mark.parametrize(("asked", "raced"), [(12, 5), (12, 12), (12, 20), (2, 5), (2, 2)])
def test_new_days_that_wait_are_settled_as_the_event_is_gathered_a_race(
    patch, client, author, moderator, event, asked, raced, asked_rows, own
):
    """(review) They went on waiting beside the race's: approved, the event stood for the days between them; its own
    author's next word was refused by the rows that waited; a title asked for with them could not be approved."""
    if own:
        event.schedule.create(day=1, time="08:00", text_ru="Numbers")
    rows = _rows((1, "09:00", "Briefing"), (2, "01:00", "Finish")) if asked_rows else {}
    last = {"date_end": f"2030-05-{asked + 1:02}"} if asked_rows else {}
    _edit(client, author, event, date_start=f"2030-05-{asked:02}", title_ru="New race", **last, **rows)
    read = changes.waiting().get().submitted_at.isoformat()
    _gather(event, author, DAY.replace(day=raced))
    days = (raced, raced + 1 if asked_rows else None)  # the race's, and the finish past its midnight
    texts = ["Briefing", "Finish"] if asked_rows else ["Numbers"] * own
    assert (_days(event), [row[2] for row in _own_rows(event)]) == (days, texts)
    change = changes.waiting().get()
    assert (list(change.values), changes.differences(change)[0]["becomes"]) == (["title_ru"], "New race")
    client.force_login(author)
    form = client.get(reverse("competition_edit", args=[event.pk])).context["form"]
    assert (form.initial["date_start"].day, form.initial["title_ru"]) == (raced, "New race")
    if own:  # the moderator's page may have been opened before the race, or after the author's next edit
        patch(author, {"url_results": "https://results.example/"})
        read = None
    _review(client, moderator, event, read=read)
    event.refresh_from_db()
    assert (event.title_ru, _days(event), [row[2] for row in _own_rows(event)]) == ("New race", days, texts)


def test_a_race_on_one_of_the_event_s_days_leaves_its_schedule_where_it_is(client, author, moderator, scheduled):
    """(review) The change of the last day alone, its rows further than the day after the race, was not approved."""
    _edit(client, author, scheduled, date_end="2030-05-08", title_ru="New race")
    _gather(scheduled, author, DAY.replace(day=6))
    assert (_days(scheduled), _own_rows(scheduled)) == ((5, 7), OLD_ROWS)
    _review(client, moderator, scheduled)
    scheduled.refresh_from_db()
    assert (scheduled.title_ru, _days(scheduled), changes.waiting().count()) == ("New race", (5, 7), 0)


def test_a_change_of_days_alone_is_over_as_the_event_is_gathered_a_race(client, author, moderator, event):
    _edit(client, author, event, date_start="2030-05-12")
    read = changes.waiting().get().submitted_at.isoformat()
    _gather(event, author)
    assert not CompetitionChange.objects.exists()
    _review(client, moderator, event, read=read)  # the moderator's page, opened before
    event.refresh_from_db()
    assert _days(event) == (5, None)


def test_a_row_taken_out_after_the_browser_s_back_takes_its_day_from_an_event_held_in_a_ride(client, author, event):
    """(review) The row past midnight went, and the event stayed two days long."""
    _gather(event, author)
    _edit(client, author, event, **_rows((2, "01:00", "Finish")))
    assert (event.date_end, len(_own_rows(event))) == (DAY + datetime.timedelta(days=1), 1)
    _edit(client, author, event, **{"schedule-TOTAL_FORMS": 1, "schedule-INITIAL_FORMS": 0})
    assert (event.date_end, _own_rows(event)) == (None, [])


def test_a_place_refused_meanwhile_leaves_the_author_s_form_at_the_event_s_own(client, author, city, event):
    """(review) The form knew the refused place by no name, and any save of it asked for no place at all."""
    venue = Location.propose_venue(city, "Proposed venue", submitted_by=author)
    _edit(client, author, event, location=venue.pk, title_ru="New race")
    venue.reject_and_reset_competitions()
    client.force_login(author)
    form = client.get(reverse("competition_edit", args=[event.pk])).context["form"]
    assert (form.initial["location"], form.initial["title_ru"]) == (event.location_id, "New race")


def test_a_change_of_a_hidden_event_is_for_administrators(client, author, moderator, event):
    _edit(client, author, event, title_ru="New race")
    Competition.objects.filter(pk=event.pk).update(is_hidden=True)
    admin = _user("admin", User.Role.ADMIN)
    assert (changes.awaiting_review(moderator), len(changes.awaiting_review(admin))) == ([], 1)
    _review(client, moderator, event)
    event.refresh_from_db()
    assert event.title_ru == "Old race"
    _review(client, admin, event)
    event.refresh_from_db()
    assert event.title_ru == "New race"


def test_a_refused_save_still_says_that_a_moderator_checks_the_change(client, author, event):
    client.force_login(author)
    page = client.post(reverse("competition_edit", args=[event.pk]), _fields(event, date_end="2030-05-01"))
    assert page.status_code == HTTPStatus.OK
    assert 'id="changes-reviewed"' in page.content.decode()


@pytest.fixture
def patch(client, event):
    def send(user, body):
        if user.api_token is None:
            user.api_token = uuid.uuid4()
            user.save(update_fields=["api_token"])
        answer = client.patch(
            f"/api/v1/competitions/{event.pk}",
            body,
            content_type="application/json",
            headers={"Authorization": f"Bearer {user.api_token}"},
        )
        assert answer.status_code == HTTPStatus.OK, answer.content
        event.refresh_from_db()
        return answer.json()

    return send


def test_a_patch_s_schedule_waits_with_its_days(patch, client, author, moderator, scheduled):
    rows = [
        {"day": 1, "time": "09:00", "text": {"ru": "Start"}, "start": True},
        {"day": 2, "time": "18:00", "text": {"ru": "Finish"}, "point": {"lat": 43.25, "lng": 76.95}},
    ]
    body = patch(author, {"date_start": "2030-05-06", "schedule": rows})
    assert [row["day"] for row in body["schedule"]] == [1, 2, 3] and _own_rows(scheduled) == OLD_ROWS
    assert body["change"]["fields"] == ["date_start", "schedule"]
    assert [(row["day"], row["time"], row["text"]["ru"], row["start"]) for row in body["change"]["schedule"]] == [
        (1, "09:00", "Start", True),
        (2, "18:00", "Finish", False),
    ]
    assert body["change"]["schedule"][1]["point"] == {"lat": 43.25, "lng": 76.95}
    # sent back as they were read they are the same, and a patch of anything else leaves them waiting
    patch(author, {"schedule": body["change"]["schedule"], "title": {"ru": "New race"}})
    patch(author, {"url_results": "https://results.example/"})
    assert changes.waiting().get().values["schedule"] == [
        {**row, "lat": lat, "lng": lng}
        for row, lat, lng in zip(
            changes.waiting().get().values["schedule"], [None, "43.250000"], [None, "76.950000"], strict=True
        )
    ]
    _review(client, moderator, scheduled)
    assert _own_rows(scheduled) == [(1, "09:00", "Start", True), (2, "18:00", "Finish", False)]


def test_a_patch_that_takes_the_days_back_writes_the_schedule_that_waited_with_them(patch, author, scheduled):
    """(review) As the form does: it was lost without a word."""
    later = [{"day": 1, "time": "11:00", "text": {"ru": "Later"}, "start": True}]
    patch(author, {"date_start": "2030-05-06", "schedule": later})
    assert _own_rows(scheduled) == OLD_ROWS
    assert patch(author, {"date_start": "2030-05-05"})["change"] is None
    assert _own_rows(scheduled) == [(1, "11:00", "Later", True)]


def test_a_patch_going_on_from_rows_past_the_days_given_meanwhile_is_refused_as_the_form_is(patch, author, scheduled):
    """(review) An administrator gave the event the start asked for and fewer days: a patch of a word then wrote the row
    of its fifth day into an event of two."""
    rows = [
        {"day": 1, "time": "09:00", "text": {"ru": "Start"}, "start": True},
        {"day": 5, "time": "18:00", "text": {"ru": "Finish"}},
    ]
    patch(author, {"date_start": "2030-05-03", "schedule": rows})
    days = {"date_start": "2030-05-03", "date_end": "2030-05-04"}
    patch(_user("admin", User.Role.ADMIN), days | {"schedule": rows[:1]})
    with pytest.raises(AssertionError, match="past its new last day"):
        patch(author, {"url_results": "https://results.example/"})
    assert _own_rows(scheduled) == [(1, "09:00", "Start", True)]


def test_a_patch_takes_back_the_place_its_change_asked_for(patch, author, city, event):
    """(review) Naming the event's own place was taken for no change, and the other one went on waiting."""
    venue = city.add_child(name_ru="New venue", name_en="New venue")
    assert patch(author, {"location_id": venue.pk})["change"]["location_id"] == venue.pk
    assert patch(author, {"location_id": event.location_id})["change"] is None


def test_a_patch_that_names_a_place_in_a_city_under_review_leaves_the_event_published(patch, author, city, event):
    """(review) The event went back to the queue at its old place, and its change stood in no queue."""
    new_city = city.get_parent().add_child(name_ru="New city", name_en="New city")
    LocationProposal.objects.create(location=new_city, submitted_by=author)
    venue = Location.propose_venue(new_city, "Its venue", submitted_by=author)
    patch(author, {"location_id": venue.pk})
    assert event.status == Competition.Status.APPROVED
    assert changes.waiting().get().values == {"location_id": venue.pk}


def test_a_patch_waits_as_the_form_s_edit_does_and_goes_on_from_the_change_that_waits(client, author, moderator, event):
    def patch(user, body):
        return client.patch(
            f"/api/v1/competitions/{event.pk}",
            body,
            content_type="application/json",
            headers={"Authorization": f"Bearer {user.api_token}"},
        )

    for user in (author, moderator):
        user.api_token = uuid.uuid4()
        user.save(update_fields=["api_token"])
    answer = patch(author, {"title": {"ru": "New race", "kk": "", "en": ""}, "description": {"ru": "<p>Now</p>"}})
    assert answer.status_code == HTTPStatus.OK, answer.content
    body = answer.json()
    assert (body["title"]["ru"], body["title"]["en"]) == ("Old race", "Old race")
    assert body["description"]["ru"] == "<p>Now</p>"
    assert body["change"]["fields"] == ["title"] and body["change"]["title"]["ru"] == "New race"
    body = patch(author, {"date_start": "2030-05-06"}).json()
    assert (body["date_start"], body["change"]["date_start"]) == ("2030-05-05", "2030-05-06")
    assert body["change"]["fields"] == ["date_start", "title"]

    def read(user):
        return client.get(
            f"/api/v1/competitions/{event.pk}", headers={"Authorization": f"Bearer {user.api_token}"} if user else {}
        ).json()["change"]

    assert read(None) is None
    assert read(moderator)["title"]["ru"] == "New race"
    event.refresh_from_db()
    assert (event.title_ru, event.date_start) == ("Old race", DAY)
