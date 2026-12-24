"""A participant's change of the title, days, place or links of their published event waits for a moderator: until it is
approved everyone reads the event as it was (the maintainer, 2026-12-24; calendar_app/changes.py)."""

import datetime
import uuid
from http import HTTPStatus

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from calendar_app import changes
from calendar_app.models import Competition, CompetitionChange
from locations.models import Location, LocationProposal
from tests.language_urls import in_language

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
