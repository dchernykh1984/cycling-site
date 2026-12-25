"""E2E for the event assistant (issue #353): the event form's hooks, and the chat on the add and edit pages."""

import datetime
import re
import time

import pytest
from django.utils import translation
from django.utils.translation import gettext
from playwright.sync_api import Page, expect

from assistant import llm
from assistant.models import Conversation, Message
from calendar_app.models import Competition, Discipline, DisciplineCategory, EventType
from locations.models import Location
from news.models import NewsArticle
from tests.e2e.conftest import inject_session
from tests.e2e.test_upload_on_pick import HELD


def _tree():
    country = Location.add_root(name_ru="Testland", name_kk="Testland", name_en="Testland")
    region = country.add_child(name_ru="Test Region", name_kk="Test Region", name_en="Test Region")
    city = region.add_child(name_ru="Testville", name_kk="Testville", name_en="Testville", lat=43.24, lng=76.89)
    city.add_child(name_ru="Other location", name_en="Other location", is_hidden=True)
    shop = city.add_child(name_ru="Giant shop", name_kk="Giant shop", name_en="Giant shop", lat=43.2389, lng=76.9453)
    return city, shop


@pytest.mark.django_db(transaction=True)
def test_the_place_cascade_takes_a_venue_or_a_new_one_from_a_script(page: Page, live_server, admin_user):
    city, shop = _tree()
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.evaluate(f"window.eventLocation.select({shop.pk})")
    expect(page.locator("#loc-city")).to_have_attribute("data-value", str(city.pk))
    expect(page.locator("#id_location")).to_have_value(str(shop.pk))
    page.evaluate(f"window.eventLocation.propose({city.pk}, {{ru: 'Most', kk: '', en: 'Bridge'}}, 43.25, 76.95)")
    expect(page.locator("#new-venue-box")).to_be_visible()
    expect(page.locator("#new-venue-name")).to_have_value("Most")
    expect(page.locator("#new-venue-name-en")).to_have_value("Bridge")
    expect(page.locator("#new-venue-lat")).to_have_value("43.250000")
    expect(page.locator("#id_location")).to_have_value("")
    expect(page.locator("#id_new_venue_city")).to_have_value(str(city.pk))


@pytest.mark.django_db(transaction=True)
def test_the_discipline_picker_takes_its_choice_from_a_script(page: Page, live_server, admin_user):
    road = DisciplineCategory.objects.create(name_ru="Shosse", name_en="Road Test")
    gravel = Discipline.objects.create(name_ru="Grevel", name_en="Gravel Test", category=road)
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.evaluate(f"window.eventDisciplines.set([{gravel.pk}])")
    chosen = page.locator("#disciplines-hidden input[name='disciplines']")
    expect(chosen).to_have_count(1)
    expect(chosen).to_have_value(str(gravel.pk))
    expect(page.locator("#disc-dd-btn-2 .mf-text")).to_have_text("Gravel Test")
    page.evaluate("window.eventDisciplines.set([])")
    expect(chosen).to_have_count(0)


GPX = '<?xml version="1.0"?><gpx><trk><trkseg><trkpt lat="43.25" lon="76.95"/></trkseg></trk></gpx>'


def _model(monkeypatch, *answers):
    """Stands in for the model, answering in turn; returns the prompts it was given."""
    asked: list = []

    def complete(messages, timeout=None):
        asked.append(messages)
        answer = answers[min(len(asked), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr("assistant.llm.complete", complete)
    return asked


def _box(locator):
    box = locator.bounding_box()
    assert box is not None
    return box


@pytest.fixture
def chat_on(settings, tmp_path):
    settings.ASSISTANT_LLM_API_KEY = "sk-test"
    settings.MEDIA_ROOT = str(tmp_path)  # a file attached goes at once (calendar_app/_upload_on_pick.html)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("person", ["admin_user", "organizer"])
def test_the_chat_fills_the_form_and_saving_links_it(page: Page, live_server, person, chat_on, monkeypatch, request):
    _city, shop = _tree()
    ride = EventType.objects.create(name_ru="Zaezd", name_en="Ride test")
    gravel = Discipline.objects.create(
        name_ru="Grevel",
        name_en="Gravel test",
        category=DisciplineCategory.objects.create(name_ru="Shosse", name_en="Road test"),
    )
    answer = {
        "reply": "Filled it in.",
        "set": {
            "title": {"ru": "Kofe-raid", "kk": "Kofe-raid", "en": "Coffee ride"},
            "description": {"ru": "<p>Start 08:00</p>", "kk": "<p>Start 08:00</p>", "en": "<p>Start at 08:00</p>"},
            "date_start": "2026-10-31",
            "event_type_ids": [ride.pk],
            "discipline_ids": [gravel.pk],
            "url_route": "https://strava.com/routes/1",
            "place": {"city": "Testville", "venue": {"en": "Giant shop"}},
        },
    }
    _model(monkeypatch, answer)
    author = request.getfixturevalue(person)
    inject_session(page, live_server, author)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.click("#assistant-toggle")
    log = page.locator("#assistant-log")
    expect(log).to_contain_text("What event would you like to add?")
    page.fill("#assistant-text", "Coffee ride on Saturday, track https://strava.com/routes/1")
    page.click("#assistant-send")
    expect(log).to_contain_text("Filled it in.")
    expect(page.locator("#id_title_en")).to_have_value("Coffee ride")
    expect(page.locator("#id_date_start")).to_have_value("2026-10-31")
    expect(page.locator("#id_url_route")).to_have_value("https://strava.com/routes/1")
    expect(page.locator("#id_location")).to_have_value(str(shop.pk))
    expect(page.locator("#disciplines-hidden input[name='disciplines']")).to_have_value(str(gravel.pk))
    expect(page.locator("#quill-desc-en .ql-editor")).to_contain_text("Start at 08:00")
    assert page.eval_on_selector("#id_event_types", "s => Array.from(s.selectedOptions).map(o => o.value)") == [
        str(ride.pk)
    ]
    expect(page.locator("#assistant-text")).to_have_value("")
    # On a phone the open chat covers the form's button: it is hidden first, as a person would.
    page.click("#assistant-hide")
    page.locator("form button[type='submit']", has_text="Save").click()
    # off the form, to the new event's own page (issue #611)
    page.wait_for_url(re.compile(r"/calendar/\d+/$"))
    event = Competition.objects.get(title_en="Coffee ride")
    assert page.url.endswith(f"/calendar/{event.pk}/")
    assert event.submitted_by == author
    assert event.description_en == "<p>Start at 08:00</p>"
    assert [m.text for m in event.assistant_conversation.messages.all()] == [
        "Coffee ride on Saturday, track https://strava.com/routes/1",
        "Filled it in.",
    ]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("venue", ["Giant shop", "Bridge"], ids=["known", "new"])
def test_a_place_the_form_cannot_take_is_said_so_in_the_chat(
    page: Page, live_server, admin_user, chat_on, monkeypatch, venue
):
    """(review, 2026-12-25) With the site's list of places not loaded the chat said it had filled the place in, and the
    event was published with none."""
    _tree()
    place = {"city": "Testville", "venue": {"en": venue}, "lat": 43.25, "lng": 76.95}
    _model(monkeypatch, {"reply": "Filled it in.", "set": {"place": place}})
    page.route("**/places.js*", lambda route: route.abort())
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.click("#assistant-toggle")
    page.fill("#assistant-text", "By the shop")
    page.click("#assistant-send")
    expect(page.locator("#assistant-log .assistant-error")).to_contain_text("The place did not get into the form")
    expect(page.locator("#id_location")).to_have_value("")
    expect(page.locator("#new-venue-box")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_on_a_phone_the_chat_takes_the_lower_screen_and_hides(page: Page, live_server, admin_user, chat_on):
    inject_session(page, live_server, admin_user)
    page.set_viewport_size({"width": 360, "height": 740})
    page.goto(f"{live_server.url}/kk/calendar/submit/")
    toggle = page.locator("#assistant-toggle")
    box = _box(toggle)
    assert box["height"] >= 44 and box["x"] + box["width"] <= 360
    corner = _box(page.locator(".w-userbar-trigger"))
    assert box["x"] + box["width"] <= corner["x"], "the chat's button keeps clear of Wagtail's"
    toggle.click()
    panel = _box(page.locator("#assistant-panel"))
    assert (panel["x"], panel["width"]) == (0, 360)
    assert abs(panel["y"] + panel["height"] - 740) < 1 and panel["height"] < 740 * 0.65
    for control in ("#assistant-hide", "#assistant-attach", "#assistant-send"):
        assert _box(page.locator(control))["height"] >= 44, control
    expect(page.locator(".w-userbar-trigger")).to_be_hidden()
    page.click("#assistant-hide")
    expect(page.locator("#assistant-panel")).to_be_hidden()
    expect(toggle).to_be_visible()
    expect(page.locator(".w-userbar-trigger")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_the_edit_page_shows_the_conversation_and_goes_on_with_it(
    page: Page, live_server, admin_user, chat_on, monkeypatch
):
    _city, shop = _tree()
    event = Competition.objects.create(
        title_ru="Ride",
        date_start=datetime.date(2026, 10, 31),
        location=shop,
        submitted_by=admin_user,
        status=Competition.Status.APPROVED,
    )
    conversation = Conversation.objects.create(competition=event)
    Message.objects.create(conversation=conversation, role=Message.Role.USER, text="A ride on Saturday")
    Message.objects.create(conversation=conversation, role=Message.Role.ASSISTANT, text="Filled it in.")
    asked = _model(monkeypatch, {"reply": "Moved to Sunday.", "set": {"date_start": "2026-11-01"}})
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/{event.pk}/edit/")
    page.click("#assistant-toggle")
    log = page.locator("#assistant-log")
    said = log.locator(".assistant-msg")
    expect(said.first).to_have_text("A ride on Saturday")
    expect(said.last).to_have_text("What would you like to change in this event?")
    page.fill("#assistant-text", "Move it to Sunday")
    page.click("#assistant-send")
    expect(log).to_contain_text("Moved to Sunday.")
    expect(page.locator("#id_date_start")).to_have_value("2026-11-01")
    assert "editing an event already on the site" in asked[0][-1]["content"]
    assert asked[0][1]["content"] == "A ride on Saturday"


@pytest.mark.django_db(transaction=True)
def test_an_attached_track_goes_into_the_form_and_places_a_new_venue(
    page: Page, live_server, admin_user, chat_on, monkeypatch, tmp_path
):
    _tree()
    track = tmp_path / "ride.gpx"
    track.write_text(GPX)
    place = {"city": "Testville", "venue": {"ru": "Most", "en": "Bridge"}}
    _model(
        monkeypatch,
        {"reply": "Got the track. Where do you meet?", "set": {}},
        {"reply": "Noted.", "set": {"place": place}},
    )
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.click("#assistant-toggle")
    page.set_input_files("#assistant-file", str(track))
    log = page.locator("#assistant-log")
    expect(log).to_contain_text("Attached to the form as the route: ride.gpx")
    expect(log).to_contain_text("Got the track.")
    assert page.eval_on_selector("#id_file_route", HELD) == "ride.gpx"
    page.fill("#assistant-text", "We meet at the bridge")
    page.click("#assistant-send")
    expect(page.locator("#new-venue-name")).to_have_value("Most")
    expect(page.locator("#new-venue-lat")).to_have_value("43.250000")
    expect(page.locator("#new-venue-lng")).to_have_value("76.950000")


@pytest.mark.django_db(transaction=True)
def test_an_attached_file_with_no_track_in_it_is_said_so_to_the_person_and_the_assistant(
    page: Page, live_server, admin_user, chat_on, monkeypatch, tmp_path
):
    track = tmp_path / "broken.gpx"
    track.write_text("<gpx></gpx>")
    asked = _model(monkeypatch, {"reply": "Where do you start?", "set": {}})
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.click("#assistant-toggle")
    page.set_input_files("#assistant-file", str(track))
    said = "Attached to the form as the route: broken.gpx\nNo track was found in this file: the map will draw none."
    expect(page.locator("#assistant-log .assistant-from-user")).to_have_text(said)
    expect(page.locator("#assistant-log")).to_contain_text("Where do you start?")
    assert said in asked[0][-1]["content"]


@pytest.mark.django_db(transaction=True)
def test_a_word_document_goes_into_the_form_as_the_regulations_as_the_form_itself_takes_it(
    page: Page, live_server, admin_user, chat_on, monkeypatch, tmp_path
):
    """The chat's file button takes what the event form's own file fields take, a Word document too."""
    rules = tmp_path / "rules.docx"
    rules.write_bytes(b"PK\x03\x04 a Word document")
    asked = _model(monkeypatch, {"reply": "Got the regulations.", "set": {}}, {"reply": "Noted.", "set": {}})
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.click("#assistant-toggle")
    assert ".docx" in (page.get_attribute("#assistant-file", "accept") or "").split(",")
    page.set_input_files("#assistant-file", str(rules))
    log = page.locator("#assistant-log")
    expect(log).to_contain_text("Attached to the form as the regulations: rules.docx")
    expect(log).to_contain_text("Got the regulations.")
    assert page.eval_on_selector("#id_file_regulations", HELD) == "rules.docx"
    # it went at once, as one picked by the field's button, and the form the model is shown still holds it
    expect(page.locator("input[name='file_regulations__upload'] + .upload-line")).to_contain_text(
        "Uploaded: rules.docx"
    )
    page.fill("#assistant-text", "Thanks")
    page.click("#assistant-send")
    expect(log).to_contain_text("Noted.")
    assert "rules.docx" in str(asked[-1][-1])


@pytest.mark.django_db(transaction=True)
def test_the_regulations_fill_the_form_when_the_message_asks_for_it(
    page: Page, live_server, admin_user, chat_on, monkeypatch, tmp_path
):
    """The file goes to the site as it is attached; the assistant reads it there, once, when asked."""
    rules = tmp_path / "rules.txt"
    rules.write_text("Cross-country run, 18 January 2027. Start 11:00.", encoding="utf-8")
    asked = _model(
        monkeypatch,
        {"reply": "I can fill the form in from it, if you ask.", "set": {}},
        {"read": ["regulations"]},
        {"reply": "Took the date: check it.", "set": {"date_start": "2027-01-18"}},
    )
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.click("#assistant-toggle")
    page.set_input_files("#assistant-file", str(rules))
    log = page.locator("#assistant-log")
    expect(log).to_contain_text("I can fill the form in from it")
    expect(page.locator("input[name='file_regulations__upload'] + .upload-line")).to_contain_text("Uploaded")
    assert "18 January 2027" not in str(asked)
    page.fill("#assistant-text", "Fill it in from the regulations")
    page.click("#assistant-send")
    expect(log).to_contain_text("Took the date: check it.")
    expect(page.locator("#id_date_start")).to_have_value("2027-01-18")
    assert "Cross-country run, 18 January 2027. Start 11:00." in asked[2][-1]["content"]


@pytest.mark.django_db(transaction=True)
def test_a_file_past_the_forms_size_is_refused_in_the_chat_not_on_saving(
    page: Page, live_server, admin_user, chat_on, monkeypatch, tmp_path, settings
):
    """The chat takes what the form takes (EVENT_FILE_MAX_MB): it says so at once instead of letting saving fail."""
    settings.EVENT_FILE_MAX_MB = 1
    big = tmp_path / "rules.pdf"
    big.write_bytes(b"%PDF-1.4" + b"0" * (1024 * 1024))
    asked = _model(monkeypatch, {"reply": "Got it.", "set": {}})
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.click("#assistant-toggle")
    page.set_input_files("#assistant-file", str(big))
    expect(page.locator("#assistant-log")).to_contain_text("File size must not exceed 1 MB.")
    assert page.eval_on_selector("#id_file_regulations", "i => i.files.length") == 0
    assert not asked


@pytest.mark.django_db(transaction=True)
def test_when_the_model_cannot_answer_the_message_waits_to_be_sent_again(
    page: Page, live_server, admin_user, chat_on, monkeypatch
):
    _model(monkeypatch, llm.UnavailableError(llm.UnavailableError.BUSY))
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.click("#assistant-toggle")
    page.fill("#assistant-text", "A ride on Saturday")
    page.click("#assistant-send")
    log = page.locator("#assistant-log")
    expect(log.locator(".assistant-error")).to_contain_text("The model did not answer.")
    expect(log.locator(".assistant-from-user")).to_have_count(0)
    expect(page.locator("#assistant-text")).to_have_value("A ride on Saturday")
    assert not Message.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_while_the_assistant_writes_neither_a_message_nor_a_file_can_be_sent(
    page: Page, live_server, admin_user, chat_on, monkeypatch
):
    def slow(messages):
        time.sleep(1.5)
        return {"reply": "When is it?", "set": {}}

    monkeypatch.setattr("assistant.llm.complete", slow)
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.click("#assistant-toggle")
    page.fill("#assistant-text", "A ride")
    page.click("#assistant-send")
    expect(page.locator("#assistant-send")).to_be_disabled()
    expect(page.locator("#assistant-attach")).to_be_disabled()
    expect(page.locator("#assistant-log")).to_contain_text("When is it?")
    expect(page.locator("#assistant-send")).to_be_enabled()
    expect(page.locator("#assistant-attach")).to_be_enabled()


@pytest.mark.django_db(transaction=True)
def test_what_is_typed_while_the_assistant_writes_stays_for_the_next_message(
    page: Page, live_server, admin_user, chat_on, monkeypatch
):
    def slow(messages):
        time.sleep(1.5)
        return {"reply": "When is it?", "set": {}}

    monkeypatch.setattr("assistant.llm.complete", slow)
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.click("#assistant-toggle")
    page.fill("#assistant-text", "A ride")
    page.click("#assistant-send")
    expect(page.locator("#assistant-send")).to_be_disabled()
    page.locator("#assistant-text").press_sequentially("On Saturday at nine")  # the message sent has left the box
    expect(page.locator("#assistant-log")).to_contain_text("When is it?")
    expect(page.locator("#assistant-send")).to_be_enabled()
    expect(page.locator("#assistant-text")).to_have_value("On Saturday at nine")


@pytest.mark.django_db(transaction=True)
def test_a_file_whose_turn_failed_goes_with_the_message_sent_again(
    page: Page, live_server, admin_user, chat_on, monkeypatch, tmp_path
):
    track = tmp_path / "ride.gpx"
    track.write_text(GPX)
    busy = llm.UnavailableError(llm.UnavailableError.BUSY)
    asked = _model(
        monkeypatch, busy, {"reply": "Got the track.", "set": {}}, busy, {"reply": "Got it again.", "set": {}}
    )
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.click("#assistant-toggle")
    page.set_input_files("#assistant-file", str(track))
    log = page.locator("#assistant-log")
    expect(log.locator(".assistant-error")).to_contain_text("The model did not answer.")
    expect(page.locator("#assistant-text")).to_have_value("Attached to the form as the route: ride.gpx")
    page.click("#assistant-send")
    expect(log).to_contain_text("Got the track.")
    expect(page.locator("#assistant-text")).to_have_value("")
    assert "The track starts at 43.250000, 76.950000." in str(asked[-1])
    # attached once more instead of sent again: the line put back for it does not stay behind
    page.set_input_files("#assistant-file", str(track))
    expect(log.locator(".assistant-error")).to_have_count(2)
    page.set_input_files("#assistant-file", str(track))
    expect(log).to_contain_text("Got it again.")
    expect(page.locator("#assistant-text")).to_have_value("")


@pytest.mark.django_db(transaction=True)
def test_without_a_network_or_a_sign_in_the_chat_says_so_in_the_page_s_words(
    page: Page, live_server, admin_user, chat_on, monkeypatch
):
    _model(monkeypatch, {"reply": "When is it?", "set": {}})
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/ru/calendar/submit/")
    page.click("#assistant-toggle")
    page.fill("#assistant-text", "A ride")
    said = page.locator("#assistant-log .assistant-error")
    page.route("**/api/v1/assistant/**", lambda route: route.abort())
    page.click("#assistant-send")
    with translation.override("ru"):
        expect(said).to_have_text([gettext("The message did not go through. Send it again.")])
    page.unroute("**/api/v1/assistant/**")
    page.context.clear_cookies(name="sessionid")
    page.click("#assistant-send")
    with translation.override("ru"):
        out = gettext("You are signed out: sign in again in another tab, then send the message once more.")
    expect(said.last).to_have_text(out)
    expect(page.locator("#assistant-text")).to_have_value("A ride")
    # signed in again in another tab, the message goes, and so does the form's own save
    inject_session(page, live_server, admin_user)
    page.context.add_cookies([{"name": "csrftoken", "value": "n" * 32, "url": live_server.url}])
    page.click("#assistant-send")
    expect(page.locator("#assistant-log")).to_contain_text("When is it?")
    assert page.locator("#id_title_ru").evaluate("i => i.form.csrfmiddlewaretoken.value") == "n" * 32
    # an answer cut off half way left the chat shut for good, the message gone from its box (review)
    page.route("**/api/v1/assistant/**", lambda route: route.fulfill(content_type="application/json", body='{"reply'))
    page.fill("#assistant-text", "On Saturday")
    page.click("#assistant-send")
    with translation.override("ru"):
        expect(said.last).to_have_text(gettext("The message did not go through. Send it again."))
    expect(page.locator("#assistant-text")).to_have_value("On Saturday")
    expect(page.locator("#assistant-send")).to_be_enabled()


@pytest.mark.django_db(transaction=True)
def test_a_refused_form_comes_back_with_its_conversation(page: Page, live_server, admin_user, chat_on, monkeypatch):
    _model(monkeypatch, {"reply": "Which day is it?", "set": {"title": {"ru": "Kofe", "kk": "Kofe", "en": "Coffee"}}})
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/calendar/submit/")
    page.click("#assistant-toggle")
    page.fill("#assistant-text", "A coffee ride")
    page.click("#assistant-send")
    expect(page.locator("#assistant-log")).to_contain_text("Which day is it?")
    # No date: the server refuses the form, which the browser would otherwise stop before sending.
    page.evaluate("document.getElementById('id_date_start').form.noValidate = true")
    page.click("#assistant-hide")
    page.locator("form button[type='submit']", has_text="Save").click()
    expect(page.locator("#id_title_en")).to_have_value("Coffee")
    page.click("#assistant-toggle")
    said = page.locator("#assistant-log .assistant-msg")
    expect(said).to_have_count(2)
    expect(said.first).to_have_text("A coffee ride")
    expect(said.last).to_have_text("Which day is it?")


@pytest.mark.django_db(transaction=True)
def test_the_news_chat_translates_and_saving_links_it(page: Page, live_server, admin_user, chat_on, monkeypatch):
    answer = {
        "reply": "Translated.",
        "set": {
            "title": {"kk": "Zhanalyq", "en": "News"},
            "intro": {"en": "Short"},
            "body": {"kk": "<p>Matin</p>", "en": "<p>Text</p>"},
        },
    }
    _model(monkeypatch, answer)
    inject_session(page, live_server, admin_user)
    page.goto(f"{live_server.url}/en/news/articles/create/")
    page.fill("#id_title_ru", "Novost")
    page.click("#assistant-toggle")
    expect(page.locator("#assistant-attach")).to_be_hidden()
    log = page.locator("#assistant-log")
    expect(log).to_contain_text("What news would you like to write?")
    page.fill("#assistant-text", "Translate it into Kazakh and English")
    page.click("#assistant-send")
    expect(log).to_contain_text("Translated.")
    expect(page.locator("#id_title_kk")).to_have_value("Zhanalyq")
    expect(page.locator("#id_intro_en")).to_have_value("Short")
    expect(page.locator("#quill-en .ql-editor")).to_contain_text("Text")
    page.click("#assistant-hide")
    page.locator("#article-form button[type='submit']").click()
    page.wait_for_url(re.compile(r"/news/articles/\d+/$"))
    item = NewsArticle.objects.get(title_ru="Novost")
    assert (item.title_kk, item.body_en) == ("Zhanalyq", "<p>Text</p>")
    assert [m.text for m in item.assistant_conversation.messages.all()] == [
        "Translate it into Kazakh and English",
        "Translated.",
    ]
