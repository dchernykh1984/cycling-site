"""A date of birth typed as DD.MM.YYYY with the calendar on a button beside it (cycling_site/typed_date.py): the
dots come as the digits are typed, the calendar opens on the date typed and writes the date picked back, a date
the page cannot read is named before the form goes, and the field and its button fit a phone."""

import datetime

import pytest
from django.utils import translation
from playwright.sync_api import Page, expect

from accounts import virtual_members
from accounts.models import User, VirtualMember
from calendar_app.models import Competition
from cycling_site.typed_date import FORMAT_ERROR
from registrations.models import CompetitionRegistration, RegistrationCategory
from tests.e2e.conftest import inject_session

#: Records the date each calendar was opened on, in place of the browser's own calendar a test cannot see.
PICKER_SPY = """HTMLInputElement.prototype.showPicker = function () {
  window.openedOn = (window.openedOn || []).concat(this.value);
};"""


@pytest.fixture
def member(db):
    return User.objects.create_user(
        username="typist", email="typist@test.local", password="testpass123!", role=User.Role.PARTICIPANT
    )


def _box(page: Page, selector: str) -> dict:
    box = page.locator(selector).bounding_box()
    assert box is not None, selector
    return dict(box)


def _edit(page: Page, live_server, member, lang: str = "en"):
    page.add_init_script(PICKER_SPY)
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/{lang}/accounts/profile/edit/")


@pytest.mark.django_db(transaction=True)
def test_digits_typed_get_their_dots_and_the_date_is_saved(page: Page, live_server, member):
    _edit(page, live_server, member)
    field = page.locator("#id_birth_date")
    field.press_sequentially("05032012")
    expect(field).to_have_value("05.03.2012")
    # a day or a month typed with one digit and its own dot keeps it, and is written out in full when left
    field.fill("")
    field.press_sequentially("5.3.2012")
    field.press("Tab")
    expect(field).to_have_value("05.03.2012")
    page.locator("main form").get_by_role("button", name="Save").click()
    expect(page).to_have_url(f"{live_server.url}/en/accounts/profile/")
    member.refresh_from_db()
    assert member.birth_date == datetime.date(2012, 3, 5)


@pytest.mark.django_db(transaction=True)
def test_the_calendar_opens_on_the_date_typed_and_writes_the_date_picked_back(page: Page, live_server, member):
    _edit(page, live_server, member)
    field = page.locator("#id_birth_date")
    field.fill("21.06.1990")
    # a tap or a click lands on the date input over the button; the keyboard reaches the button itself
    page.locator(".typed-date-pick").click()
    page.get_by_role("button", name="Calendar").press("Enter")
    assert page.evaluate("window.openedOn") == ["1990-06-21", "1990-06-21"]
    page.locator(".typed-date-pick input[type=date]").evaluate(
        "el => { el.value = '1985-03-10'; el.dispatchEvent(new Event('change', {bubbles: true})); }"
    )
    expect(field).to_have_value("10.03.1985")
    # an empty field opens the calendar on today, as the browser does
    field.fill("")
    page.locator(".typed-date-pick").click()
    assert page.evaluate("window.openedOn.at(-1)") == ""


@pytest.mark.django_db(transaction=True)
def test_a_date_that_cannot_be_read_is_named_and_the_form_waits_for_it(page: Page, live_server, member):
    _edit(page, live_server, member)
    field, error = page.locator("#id_birth_date"), page.locator(".typed-date-error")
    field.fill("31.02.2012")
    field.press("Tab")
    with translation.override("en"):
        expect(error).to_have_text(str(FORMAT_ERROR))
    expect(field).to_have_attribute("aria-invalid", "true")
    expect(field).to_have_attribute("aria-describedby", "id_birth_date_typed_error")
    page.locator("main form").get_by_role("button", name="Save").click()
    expect(field).to_be_focused()
    expect(page).to_have_url(f"{live_server.url}/en/accounts/profile/edit/")
    # put right, the reason goes as soon as the date can be read
    field.fill("28.02.2012")
    expect(error).to_be_hidden()
    expect(field).not_to_have_attribute("aria-invalid", "true")
    # a date of birth after today is named too, before the server is asked
    field.fill("01.01.2999")
    field.press("Tab")
    expect(error).to_have_text("Enter a date of birth between 1900 and today.")


@pytest.mark.django_db(transaction=True)
def test_on_a_phone_the_field_and_its_button_fit_and_are_big_enough_to_tap(page: Page, live_server, member):
    page.set_viewport_size({"width": 360, "height": 740})
    _edit(page, live_server, member, "kk")  # the longest of the three words for the button
    box, field, button, calendar = (
        _box(page, selector)
        for selector in (".typed-date", "#id_birth_date", ".typed-date-pick .btn", ".typed-date-pick input[type=date]")
    )
    assert field["height"] >= 44 and button["height"] >= 44 and button["width"] >= 44, (field, button)
    assert button["x"] + button["width"] <= box["x"] + box["width"] + 0.5, (button, box)
    assert field["width"] >= 110, field  # room for 00.00.0000
    # the date input lies over the whole button, so a tap anywhere on it opens the calendar
    assert all(abs(calendar[k] - button[k]) < 1 for k in ("x", "y", "width", "height")), (calendar, button)
    assert page.evaluate("document.documentElement.scrollWidth") <= 360


@pytest.mark.django_db(transaction=True)
def test_the_card_s_span_of_dates_of_birth_is_typed_as_well(page: Page, live_server, member):
    virtual_members.consent(member)
    for last, born in (
        ("Sokolova", datetime.date(2012, 3, 4)),
        ("Kim", datetime.date(2013, 1, 9)),
        ("Pak", datetime.date(2012, 7, 7)),
    ):
        VirtualMember.objects.create(owner=member, last_name=last, first_name="A", gender="F", birth_date=born)
    inject_session(page, live_server, member)
    page.goto(f"{live_server.url}/en/accounts/profile/")
    card = page.locator("#managing")
    shown = card.locator(".virtual-people > li:visible")
    expect(shown).to_have_count(3)
    card.locator("#people-filters > summary").click()  # the filters are folded until opened
    card.locator("#vm-born-from").press_sequentially("01012012")
    card.locator("#vm-born-to").press_sequentially("31122012")
    expect(card.locator("#vm-born-to")).to_have_value("31.12.2012")
    expect(shown).to_have_count(2)
    expect(card.locator(".vm-shown")).to_have_text("2")


@pytest.mark.django_db(transaction=True)
def test_the_registration_page_takes_the_date_typed_and_its_categories_follow_it(page: Page, live_server, organizer):
    """An event that enters anyone and asks the full date of birth: the date typed on the registration page gets its
    dots, the categories follow it as it is typed, the calendar opens on it, and the entry keeps it."""
    comp = Competition.objects.create(
        title_ru="Typed Date Race",
        date_start=datetime.date.today() + datetime.timedelta(days=30),
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=Competition.RegistrationMode.FREE,
        birth_date_mode=Competition.BirthDateMode.DATE,
    )
    young = dict(birth_from=datetime.date(2010, 1, 1), birth_to=datetime.date(2015, 12, 31))
    RegistrationCategory.objects.create(competition=comp, name="Kids 2010-2015", male=True, female=True, **young)
    RegistrationCategory.objects.create(
        competition=comp, name="Adults", male=True, female=True, birth_to=datetime.date(2009, 12, 31)
    )
    page.add_init_script(PICKER_SPY)
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/en/competitions/{comp.pk}/register/")
    page.fill("#last_name", "Ivanova")
    page.fill("#first_name", "Anna")
    page.check("#gender_f")
    field = page.locator("#birth_date")
    field.press_sequentially("05032012")
    expect(field).to_have_value("05.03.2012")
    # a child born in 2012 is offered the children's category alone
    expect(page.locator("#category-select option", has_text="Kids 2010-2015")).to_have_count(1)
    expect(page.locator("#category-select option", has_text="Adults")).to_have_count(0)
    # a tap or a click lands on the date input over the button, which opens the calendar on the date typed
    page.locator(".typed-date-pick").first.click()
    assert page.evaluate("window.openedOn") == ["2012-03-05"]
    page.select_option("#category-select", label="Kids 2010-2015")
    page.get_by_role("button", name="Register").click()
    # off the registration page: its own address matched "/competitions/<pk>/" too, so the wait ended before the form
    # was sent and a slow browser met no entry yet
    page.wait_for_url(lambda url: f"/competitions/{comp.pk}/" in url and "/register/" not in url)
    assert CompetitionRegistration.objects.get().birth_date == datetime.date(2012, 3, 5)


@pytest.mark.django_db(transaction=True)
def test_on_a_phone_the_registration_page_s_date_fits_in_kazakh(page: Page, live_server, organizer):
    comp = Competition.objects.create(
        title_ru="Typed Date Race",
        date_start=datetime.date.today() + datetime.timedelta(days=30),
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        registration_mode=Competition.RegistrationMode.FREE,
        birth_date_mode=Competition.BirthDateMode.DATE,
    )
    RegistrationCategory.objects.create(competition=comp, name="Open", male=True, female=True)
    page.set_viewport_size({"width": 360, "height": 800})
    inject_session(page, live_server, organizer)
    page.goto(f"{live_server.url}/kk/competitions/{comp.pk}/register/")
    field, button = _box(page, "#birth_date"), _box(page, ".typed-date-pick .btn")
    # the field and its calendar side by side within the page, the button big enough for a finger
    assert button["x"] >= field["x"] + field["width"] and button["x"] + button["width"] <= 360, (field, button)
    assert button["height"] >= 44 and field["height"] >= 44, (field, button)
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    # the narrowest phones: nothing cut off or spilling over
    page.set_viewport_size({"width": 320, "height": 800})
    button = _box(page, ".typed-date-pick .btn")
    assert button["x"] + button["width"] <= 320 and page.evaluate("document.documentElement.scrollWidth") <= 320


@pytest.mark.django_db(transaction=True)
def test_a_date_out_of_sight_does_not_hold_the_form_back(page: Page, live_server, member):
    # a person's fields folded away on the page for several: their half-typed date is the server's to answer, it
    # does not stop the form going with nothing to see
    _edit(page, live_server, member)
    field = page.locator("#id_birth_date")
    field.fill("31.02")
    field.evaluate("el => el.closest('[data-typed-date]').style.setProperty('display', 'none', 'important')")
    page.locator("main form").get_by_role("button", name="Save").click()
    expect(page.locator("[data-error-for=birth_date]")).to_have_count(1)  # the server's answer: the page was sent
