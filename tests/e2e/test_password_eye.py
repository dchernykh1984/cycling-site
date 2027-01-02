"""The eye at the end of a password field (issue #838): a press shows what is typed there, the next one hides it."""

import pytest
from allauth.account.forms import default_token_generator
from allauth.account.models import EmailAddress
from allauth.account.utils import user_pk_to_url_str
from django.urls import reverse
from django.utils.translation import override
from playwright.sync_api import Locator, Page, expect

from accounts.models import User
from tests.e2e.conftest import inject_session
from tests.e2e.contrast import legibility

PASSWORD = "testpass123!"
#: the pages with a password, each with who opens it: a guest, a member, a member who has only signed in elsewhere
PAGES = {
    "account_login": ("guest", 1),
    "account_signup": ("guest", 2),
    "account_change_password": ("member", 3),
    "account_set_password": ("without", 2),
    "account_reset_password_from_key": ("guest", 2),
    "account_reauthenticate": ("member", 1),
    "account_delete": ("member", 1),
}
#: how far to either side of the eye's middle, and up and down, a press still falls on it: a finger's 44 px
REACH = """el => {
  const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  const own = ([dx, dy]) => el.contains(document.elementFromPoint(x + dx, y + dy));
  return [[-21, 0], [21, 0], [0, -21], [0, 21]].every(own);
}"""


def _open(page: Page, live_server, name: str, lang: str = "en") -> Locator:
    """A page with a password, opened by whoever may: its password fields."""
    who, count = PAGES[name]
    member = User.objects.create_user(
        username="eye", email="eye@test.local", password=PASSWORD, role=User.Role.PARTICIPANT
    )
    EmailAddress.objects.create(user=member, email=member.email, verified=True, primary=True)
    if who == "without":
        member.set_unusable_password()
        member.save()
    if who != "guest":
        inject_session(page, live_server, member)
    key = {"uidb36": user_pk_to_url_str(member), "key": default_token_generator.make_token(member)}
    with override(lang):
        page.goto(live_server.url + reverse(name, kwargs=key if name.endswith("_from_key") else None))
    fields = page.locator("main .password-field input")
    expect(fields).to_have_count(count)
    return fields


def _eye(field: Locator) -> Locator:
    return field.locator("xpath=following-sibling::button")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("name", PAGES)
def test_the_eye_shows_its_own_field_s_password_and_hides_it(page: Page, live_server, name):
    fields = _open(page, live_server, name).all()
    for i, field in enumerate(fields):
        field.fill(f"a secret {i}")
    for field in fields:
        label = field.evaluate("el => el.labels[0].textContent").strip().rstrip(":")
        expect(_eye(field)).to_have_accessible_name(f"Show password: {label}")
        _eye(field).click()
        assert [each.get_attribute("type") for each in fields] == [
            "text" if each is field else "password" for each in fields
        ]
        expect(_eye(field)).to_have_attribute("aria-pressed", "true")
        _eye(field).click()
        expect(field).to_have_attribute("type", "password")
        expect(_eye(field)).to_have_attribute("aria-pressed", "false")
    assert [field.input_value() for field in fields] == [f"a secret {i}" for i in range(len(fields))]


@pytest.mark.django_db(transaction=True)
def test_a_shown_password_is_hidden_as_the_form_or_the_page_goes(page: Page, live_server):
    """Sent as shown, it would be kept by a browser among the words typed in a field of text."""
    field = _open(page, live_server, "account_login").first
    page.locator("input[name='login']").fill("eye@test.local")
    field.fill(PASSWORD)
    # the sending itself is stopped: what the field is by then
    page.evaluate(
        "() => window.addEventListener('submit', (e) => { e.preventDefault(); window.sent = e.target.password.type; })"
    )
    _eye(field).click()
    expect(field).to_have_attribute("type", "text")
    field.press("Enter")
    assert page.evaluate("window.sent") == "password"

    _eye(field).click()
    page.evaluate("() => window.dispatchEvent(new PageTransitionEvent('pagehide'))")
    expect(field).to_have_attribute("type", "password")
    expect(_eye(field)).to_have_attribute("aria-pressed", "false")


@pytest.mark.django_db(transaction=True)
def test_a_press_on_the_eye_leaves_the_caret_where_it_was(page: Page, live_server):
    """What is typed after it goes on from there, and a phone's keyboard stays."""
    field = _open(page, live_server, "account_login").first
    field.click()
    page.keyboard.type("before")
    _eye(field).click()
    expect(field).to_be_focused()
    page.keyboard.type(" and")
    _eye(field).click()
    page.keyboard.type(" after")
    expect(field).to_have_value("before and after")
    field.select_text()  # as Tab comes into a filled field: what is typed takes its place, not one before it (review)
    _eye(field).click()
    page.keyboard.type("anew")
    expect(field).to_have_value("anew")


@pytest.mark.django_db(transaction=True)
def test_a_password_shown_is_no_text_to_a_keyboard_or_a_spelling_check(page: Page, live_server):
    """(review) A phone put a capital first, and a browser's spelling check read it."""
    for field in _open(page, live_server, "account_signup").all():
        for name, value in (("spellcheck", "false"), ("autocapitalize", "none"), ("autocorrect", "off")):
            expect(field).to_have_attribute(name, value)


@pytest.mark.django_db(transaction=True)
def test_a_password_being_typed_as_the_page_still_loads_keeps_its_caret(page: Page, live_server):
    """(review) The eye comes with the page's last script: the field it was put beside dropped the focus."""
    page.add_init_script(
        """new MutationObserver((_, seen) => {
            const field = document.querySelector('input[type="password"]');
            if (field) { field.focus(); seen.disconnect(); }
        }).observe(document, { childList: true, subtree: true });"""
    )
    field = _open(page, live_server, "account_login").first
    expect(_eye(field)).to_be_visible()
    expect(field).to_be_focused()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
@pytest.mark.parametrize("name", ["account_login", "account_change_password", "account_delete"])
def test_the_eye_is_seen_and_reached_by_a_finger(page: Page, live_server, name, lang):
    """At the end of the field, clear of what is typed; on the narrowest phone too nothing is pushed aside."""
    fields = _open(page, live_server, name, lang).all()
    for width in (1280, 320):
        page.set_viewport_size({"width": width, "height": 700})
        for field in fields:
            eye = _eye(field)
            eye.evaluate("el => el.scrollIntoView({ block: 'center' })")
            assert eye.evaluate(REACH)
            assert legibility(eye) >= 3
            # the designers' skins make the field narrower than its place: the eye stood across its frame (review)
            past, clear = field.evaluate(
                """el => {
                    const box = el.getBoundingClientRect(), eye = el.nextElementSibling.getBoundingClientRect();
                    const room = parseFloat(getComputedStyle(el).paddingRight);
                    return [eye.right - box.right, eye.left - box.right + room];
                }"""
            )
            assert abs(past) < 1 and clear >= 0, (width, past, clear)
        assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0
