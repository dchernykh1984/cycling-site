"""E2E for managing another member's registrations and photos (issue #315): the link's way from one
profile to the other, registering several people at once, and the size of what is tapped on a phone."""

import datetime
import re

import pytest
from playwright.sync_api import Page, expect

from accounts import managing, virtual_members
from accounts.models import User, VirtualMember
from calendar_app.models import Competition
from registrations.models import CompetitionRegistration, RegistrationCategory
from tests.e2e.conftest import UPCOMING, inject_session
from tests.e2e.contrast import drawn, ratio


def _member(username, first_name, last_name, gender, born):
    return User.objects.create_user(
        username=username,
        email=f"{username}@test.local",
        password="testpass123!",
        role=User.Role.PARTICIPANT,
        first_name=first_name,
        last_name=last_name,
        gender=gender,
        birth_date=born,
        team="Snow Leopards",
        city="Taraz",
    )


@pytest.fixture
def coach(db):
    return _member("coach", "Ivan", "Petrov", "M", datetime.date(1985, 5, 5))


@pytest.fixture
def anna(db):
    return _member("anna", "Anna", "Ivanova", "F", datetime.date(2010, 4, 17))


def _manage(manager, member):
    managing.ask(member, managing.issue_invite(manager).key)
    managing.accept(manager, member.pk)


def _event(organizer, **kwargs):
    return Competition.objects.create(
        title_ru="Managing Race",
        date_start=UPCOMING,
        submitted_by=organizer,
        status=Competition.Status.APPROVED,
        registration_enabled=True,
        birth_date_mode=Competition.BirthDateMode.YEAR,
        **kwargs,
    )


def _sign_in(page, live_server, user):
    page.context.clear_cookies()
    inject_session(page, live_server, user)


@pytest.mark.django_db(transaction=True)
def test_the_banner_leads_to_the_requests_and_goes_once_each_is_answered(page: Page, live_server, coach, anna):
    """Every page says a request waits for the reader; its button opens the list; an answer clears it."""
    managing.ask(anna, managing.issue_invite(coach).key)
    page.set_viewport_size({"width": 360, "height": 800})
    _sign_in(page, live_server, coach)
    page.goto(f"{live_server.url}/en/calendar/")
    banner = page.get_by_role("region", name="Waiting for your answer")
    expect(banner).to_contain_text("Requests to manage their registrations, photos and training: 1")
    banner.get_by_role("link", name="Answer").click()
    expect(page).to_have_url(re.compile(r"/en/accounts/profile/#managing-waiting$"))
    expect(page.locator("#managing-waiting")).to_be_in_viewport()
    # From the keyboard, with no place to miss: a tap landed beside the button while the page still scrolled to
    # the requests' anchor (webkit, iPhone, CI), until the tests' pages jumped there (conftest.py).
    page.locator("#managed-members").get_by_role("button", name=re.compile(r"^Accept")).press("Enter")
    expect(page.locator(f"#member-{anna.pk}")).to_contain_text("Taraz")  # accepted: a member's whole line
    expect(page.get_by_role("region", name="Waiting for your answer")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_the_link_goes_from_one_profile_to_the_other(page: Page, live_server, coach, anna):
    _sign_in(page, live_server, coach)
    page.goto(f"{live_server.url}/en/accounts/profile/")
    page.get_by_role("button", name="Create link").click()
    link = page.locator("#managing-link code").inner_text()
    assert re.search(r"/en/accounts/managing/join/[0-9a-f-]{36}/$", link), link
    expect(page.locator("#managing-link .share-btn")).to_have_attribute("data-share-url", link)

    _sign_in(page, live_server, anna)
    page.goto(link)
    asked = "Let Ivan Petrov manage your registrations, photos and training?"  # a mentor brings workouts too (#712)
    expect(page.get_by_role("heading", level=1)).to_have_text(asked)
    page.get_by_role("button", name="Allow").click()
    expect(page).to_have_url(re.compile(r"/en/accounts/profile/#my-managers$"))
    expect(page.locator("#my-managers")).to_contain_text("Waiting for confirmation")

    _sign_in(page, live_server, coach)
    page.goto(f"{live_server.url}/en/accounts/profile/")
    waiting = page.locator(f"#member-{anna.pk}")  # a request, first in the one list, marked as waiting
    expect(waiting).to_contain_text("Ivanova")
    expect(waiting).to_contain_text("2010")
    expect(waiting).to_contain_text("Waiting for confirmation")
    page.get_by_role("button", name="Accept: Ivanova Anna").click()
    expect(page.locator(f"#member-{anna.pk}")).to_contain_text("Taraz")
    assert managing.acts_for(coach, anna.pk)


@pytest.mark.django_db(transaction=True)
def test_a_tick_chooses_a_person_and_their_details_open_by_a_button_of_their_own(
    page: Page, live_server, organizer, coach, anna
):
    """Issue #439: ticking leaves the details folded, the button opens and folds them whatever the tick
    says, and a person ticked and never opened is entered with their profile's data."""
    _manage(coach, anna)
    comp = _event(organizer, registration_mode=Competition.RegistrationMode.SELF_ONLY)
    RegistrationCategory.objects.create(competition=comp, name="Open", male=True, female=True)
    _sign_in(page, live_server, coach)
    page.goto(f"{live_server.url}/en/competitions/{comp.pk}/register/")
    hers = page.locator(f"#person-{anna.pk}")
    details, button = hers.locator(".register-person-form"), hers.get_by_role("button", name="Show details")
    hers.locator(".register-person-pick").click()
    expect(details).to_be_hidden()
    expect(hers.locator(".register-person-category")).to_have_text("Open")
    expect(button).to_have_attribute("aria-expanded", "false")
    button.click()
    expect(details).to_be_visible()
    expect(hers.get_by_role("button", name="Hide details")).to_have_attribute("aria-expanded", "true")
    expect(hers.locator(f'input[name="p{anna.pk}-last_name"]')).to_have_value("Ivanova")
    hers.get_by_role("button", name="Hide details").click()
    expect(details).to_be_hidden()
    expect(hers.locator(".register-person-check")).to_be_checked()
    page.locator("#registration-form > button[type='submit']").click()
    expect(page).to_have_url(re.compile(rf"/competitions/{comp.pk}/participants/"))
    registration = CompetitionRegistration.objects.get(competition=comp)
    assert (registration.user, registration.registered_by) == (anna, coach)


@pytest.mark.django_db(transaction=True)
def test_each_persons_categories_follow_their_own_gender_and_year(page: Page, live_server, organizer, coach, anna):
    _manage(coach, anna)
    comp = _event(organizer, registration_mode=Competition.RegistrationMode.FREE)
    RegistrationCategory.objects.create(competition=comp, name="Men", male=True, female=False)
    RegistrationCategory.objects.create(
        competition=comp,
        name="Girls",
        male=False,
        female=True,
        birth_from=datetime.date(2008, 1, 1),
        birth_to=datetime.date(2012, 12, 31),
    )
    _sign_in(page, live_server, coach)
    page.goto(f"{live_server.url}/en/competitions/{comp.pk}/register/")
    for person in (coach, anna):
        page.locator(f"#person-{person.pk} .register-person-check").check()
    expect(page.locator(f"#person-{coach.pk} select option", has_text="Men")).to_have_count(1)
    expect(page.locator(f"#person-{coach.pk} select option", has_text="Girls")).to_have_count(0)
    expect(page.locator(f"#person-{anna.pk} select option", has_text="Girls")).to_have_count(1)
    expect(page.locator(f"#person-{anna.pk} select option", has_text="Men")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_on_a_phone_every_button_takes_a_tap_and_nothing_scrolls_sideways(
    page: Page, live_server, organizer, coach, anna, lang
):
    _manage(coach, anna)
    key = managing.issue_invite(coach).key
    managing.ask(_member("boris", "Boris", "Sokolov", "M", datetime.date(2011, 1, 2)), key)
    managing.ask(_member("dana", "Dana", "Bekova", "F", datetime.date(2012, 3, 4)), key)
    comp = _event(organizer, registration_mode=Competition.RegistrationMode.FREE)
    page.set_viewport_size({"width": 360, "height": 800})
    _sign_in(page, live_server, coach)
    small = []
    for path, controls in (
        ("/accounts/profile/", ".managing .btn"),
        (
            f"/competitions/{comp.pk}/register/",
            ".register-many > .btn, .register-many .register-person-pick, .register-many .register-person-toggle",
        ),
    ):
        page.goto(f"{live_server.url}/{lang}{path}")
        if page.locator("#people-filters:not([open]) > summary").count():
            page.locator("#people-filters > summary").click()  # the filters' buttons too, measured open
        assert page.evaluate("document.scrollingElement.scrollWidth <= document.scrollingElement.clientWidth")
        for control in page.locator(controls).all():
            box = control.bounding_box()
            # to a tenth of a pixel: Firefox lays a 44 px line out as 43.99997
            if box and round(box["height"], 1) < 44:
                small.append((path, control.inner_text(), box["height"]))
    assert not small, small


@pytest.mark.django_db(transaction=True)
def test_after_someone_is_registered_the_others_forms_still_follow_their_gender(
    page: Page, live_server, organizer, coach, anna
):
    """The page comes back with a card that has no fields left: the script carries on past it. The card
    a send could not register comes back with its details open and the reason in them (issue #439)."""
    _manage(coach, anna)
    comp = _event(organizer, registration_mode=Competition.RegistrationMode.FREE)
    RegistrationCategory.objects.create(competition=comp, name="Boys", male=True, female=False)
    RegistrationCategory.objects.create(competition=comp, name="Girls", male=False, female=True)
    _sign_in(page, live_server, coach)
    page.goto(f"{live_server.url}/en/competitions/{comp.pk}/register/")
    for person in (coach, anna):
        page.locator(f"#person-{person.pk} .register-person-check").check()
    page.locator(f"#person-{coach.pk} .register-person-toggle").click()
    page.locator(f"#person-{coach.pk} select").select_option(label="Boys")
    page.locator(f"#person-{anna.pk} .register-person-toggle").click()
    page.locator(f'input[name="p{anna.pk}-last_name"]').fill("")
    page.locator("#registration-form > button[type='submit']").click()
    expect(page.locator(f"#person-{coach.pk}")).to_contain_text("Registration submitted")
    hers = page.locator(f"#person-{anna.pk}")
    expect(hers.locator(".register-person-form")).to_be_visible()
    expect(hers.get_by_role("button", name="Hide details")).to_have_attribute("aria-expanded", "true")
    hers.locator(f"#p{anna.pk}-gender_m").check()
    expect(hers.locator("select option", has_text="Boys")).to_have_count(1)
    expect(hers.locator("select option", has_text="Girls")).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_the_box_stands_level_with_the_name_and_can_be_seen(page: Page, live_server, organizer, coach, anna):
    """An empty box is all that says there is someone to tick: it sits by the name and has a frame."""
    _manage(coach, anna)
    comp = _event(organizer, registration_mode=Competition.RegistrationMode.FREE)
    comp.registration_categories.create(name="All")
    page.set_viewport_size({"width": 360, "height": 800})
    _sign_in(page, live_server, coach)
    page.goto(f"{live_server.url}/ru/competitions/{comp.pk}/register/")
    box = page.locator(f"#person-{anna.pk} .register-person-check")
    name = page.locator(f"#person-{anna.pk} .register-person-name")
    box_at, name_at = box.bounding_box(), name.bounding_box()
    assert box_at and name_at
    box_mid, name_mid = box_at["y"] + box_at["height"] / 2, name_at["y"] + name_at["height"] / 2
    assert abs(box_mid - name_mid) <= 2, (box_mid, name_mid)
    frame = drawn(box, "colour:" + box.evaluate("el => getComputedStyle(el).borderTopColor"))
    assert ratio(frame, drawn(box, "fill-beneath")) >= 3


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 1280])
def test_the_buttons_of_a_member_and_a_request_stay_in_sight(page: Page, live_server, coach, anna, width):
    """The profile's column is narrow even on a desktop: no row may push its buttons out of it."""
    _manage(coach, anna)
    managing.ask(_member("boris", "Boris", "Sokolov", "M", datetime.date(2011, 1, 2)), managing.issue_invite(coach).key)
    page.set_viewport_size({"width": width, "height": 900})
    _sign_in(page, live_server, coach)
    page.goto(f"{live_server.url}/kk/accounts/profile/")
    section = page.locator("#managed-members").bounding_box()
    assert section
    for button in page.locator("#managed-members .virtual-people .btn").all():
        box = button.bounding_box()
        assert box and box["x"] + box["width"] <= section["x"] + section["width"] + 1, (button.inner_text(), box)


@pytest.mark.django_db(transaction=True)
def test_the_buttons_of_the_card_of_who_manages_the_member_take_a_finger(page: Page, live_server, coach, anna):
    """A card of its own since 2026-12-06: its Remove and Withdraw lost the 44 px of the managing card's buttons
    (review, 2026-12-06) -- in the orange skin, the site's own, where a small button is 32 px tall; light and dark
    draw it 44 px whatever the card."""
    User.objects.filter(pk=anna.pk).update(theme="orange")
    managing.ask(anna, managing.issue_invite(coach).key)
    managing.accept(coach, anna.pk)
    boris = _member("boris", "Boris", "Sokolov", "M", datetime.date(1980, 1, 2))
    managing.ask(anna, managing.issue_invite(boris).key)  # waits: Withdraw
    page.set_viewport_size({"width": 360, "height": 800})
    _sign_in(page, live_server, anna)
    page.goto(f"{live_server.url}/ru/accounts/profile/")
    buttons = page.locator("#my-managers .btn")
    expect(buttons).to_have_count(2)
    for button in buttons.all():
        box = button.bounding_box()
        assert box and round(box["height"], 1) >= 44, (button.inner_text(), box)


@pytest.mark.django_db(transaction=True)
def test_the_list_s_kind_filter_shows_one_kind_or_both(page: Page, live_server, coach, anna):
    """One list of both kinds (the maintainer, 2026-12-06): the filter by kind keeps the members with an account or
    the people without one, and the team filter reaches both."""
    managing.ask(anna, managing.issue_invite(coach).key)
    managing.accept(coach, anna.pk)
    virtual_members.consent(coach)
    VirtualMember.objects.create(
        owner=coach, last_name="Abenov", first_name="Boris", gender="M", birth_date=datetime.date(2013, 2, 3)
    )
    VirtualMember.objects.create(
        owner=coach,
        last_name="Kim",
        first_name="Dana",
        gender="F",
        birth_date=datetime.date(2012, 8, 9),
        team="Snow Leopards",
    )
    _sign_in(page, live_server, coach)
    page.goto(f"{live_server.url}/en/accounts/profile/")
    card = page.locator("#managing")
    shown = card.locator(".virtual-people > li:visible")
    expect(shown).to_have_count(3)
    card.locator("#people-filters > summary").click()  # the filters are folded until opened
    card.locator("#vm-kind").select_option("virtual")
    expect(shown).to_have_count(2)
    expect(shown).not_to_contain_text(["Ivanova Anna"])
    card.locator("#vm-kind").select_option("account")
    expect(shown).to_have_count(1)
    expect(shown).to_contain_text("Ivanova Anna")
    card.locator("#vm-kind").select_option("")
    card.locator("#vm-team").select_option("Snow Leopards")  # Anna's and Dana's: one of each kind
    expect(shown).to_have_count(2)
    expect(card.locator(".vm-shown")).to_have_text("2")


@pytest.mark.django_db(transaction=True)
def test_a_link_into_the_folded_card_opens_it_and_keeps_the_fold_the_member_chose(page: Page, live_server, coach, anna):
    """The banner's "Answer" leads into the card: folded, it opened nothing a reader could see; opened by the link,
    it also forgot the fold the member had chosen (review, 2026-12-06)."""
    managing.ask(anna, managing.issue_invite(coach).key)
    _sign_in(page, live_server, coach)
    page.goto(f"{live_server.url}/en/accounts/profile/")
    with page.expect_response(lambda response: "/api/v1/cabinet/sections/managing" in response.url):
        page.locator("#managing > summary").click()  # the account keeps the fold
    expect(page.locator("#managing")).not_to_have_attribute("open", "")
    page.goto(f"{live_server.url}/en/calendar/")
    page.get_by_role("region", name="Waiting for your answer").get_by_role("link", name="Answer").click()
    expect(page.locator("#managing")).to_have_attribute("open", "")
    expect(page.locator("#managing-waiting")).to_be_visible()
    page.goto(f"{live_server.url}/en/accounts/profile/")
    expect(page.locator("#managing")).not_to_have_attribute("open", "")  # the member's fold, kept


@pytest.mark.django_db(transaction=True)
def test_answer_on_the_profile_itself_keeps_the_fold_the_member_chose(page: Page, live_server, coach, anna):
    """The banner is on the profile too: there the browser opens the folded card itself for the link on the same
    page, and its opening was remembered as the member's (review, 2026-12-06)."""
    managing.ask(anna, managing.issue_invite(coach).key)
    _sign_in(page, live_server, coach)
    page.goto(f"{live_server.url}/en/accounts/profile/")
    with page.expect_response(lambda response: "/api/v1/cabinet/sections/managing" in response.url):
        page.locator("#managing > summary").click()  # the account keeps the fold
    page.reload()
    expect(page.locator("#managing")).not_to_have_attribute("open", "")
    page.get_by_role("region", name="Waiting for your answer").get_by_role("link", name="Answer").click()
    expect(page.locator("#managing")).to_have_attribute("open", "")
    page.goto(f"{live_server.url}/en/accounts/profile/")
    expect(page.locator("#managing")).not_to_have_attribute("open", "")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_mentor_s_registration_buttons_stand_apart_from_the_block_s_edge_on_a_phone(
    page: Page, live_server, organizer, coach, anna, lang
):
    """Entered, with people to enter, the block holds three controls: its rows touched, the lower one 8 px off the
    block's left edge (audit, 2026-12-24)."""
    _manage(coach, anna)
    event = _event(organizer)
    event.registration_categories.create(name="All")
    CompetitionRegistration.objects.create(
        competition=event, user=coach, first_name="Coach", last_name="One", birth_date=datetime.date(1980, 1, 1)
    )
    page.set_viewport_size({"width": 360, "height": 800})
    _sign_in(page, live_server, coach)
    page.goto(f"{live_server.url}/{lang}/calendar/{event.pk}/")
    others = page.locator(f"main a.btn[href$='/competitions/{event.pk}/register/']")
    riders = page.locator(f"main a.btn[href$='/competitions/{event.pk}/participants/']")
    upper, lower = others.bounding_box(), riders.bounding_box()
    edge = riders.evaluate("link => link.closest('.border-top').querySelector('h2').getBoundingClientRect().x")
    assert upper and lower and lower["y"] - (upper["y"] + upper["height"]) >= 8, (upper, lower)
    assert lower["x"] == edge, (lower, edge)
