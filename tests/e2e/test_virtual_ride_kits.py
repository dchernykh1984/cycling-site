"""The rider's kit (the maintainer, 2026-11-29): UBT by default, or any bot's, on a woman's or a man's figure as the
profile says -- both lists where it says neither, the figure then the member's choice."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _PHONE_FRAME, _SIDEWAYS, _trainer_in_its_menu

# the page signed in as a member whose profile says `gender` ('F', 'M' or neither), the site's answers stubbed
_SIGNED_IN = """async gender => {
    const me = { authenticated: true, user_id: 1, female: gender === 'F', male: gender === 'M',
        page_url: '/ru/virtual-ride/', event_draft_url: '/ru/calendar/submit/draft/' };
    Site.get = async path => path === '/me' ? me : path === '/records' ? {} : path.startsWith('/rides') ? [] : {};
    Records.pull = async () => {};
    await Records.connect();
}"""
_KITS = 13  # UBT and the twelve bots'


def _pressed(page: Page) -> list[str]:
    return page.locator("#kitPick .kit[aria-pressed='true']").evaluate_all(
        "bs => bs.map(b => b.dataset.kit + ':' + b.dataset.figure)"
    )


@pytest.mark.django_db(transaction=True)
def test_a_profile_naming_no_gender_picks_among_both_figures_and_the_figure_comes_with_the_kit(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    expect(page.locator("#kitNow")).to_have_text(page.evaluate("t('kit.now', { name: 'UBT' })"))
    page.click("#kitBtn")
    expect(page.locator("#kitBtn")).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#kitPick .kitHead")).to_have_text(
        [page.evaluate("t('kit.women')"), page.evaluate("t('kit.men')")]
    )
    expect(page.locator("#kitPick .kit")).to_have_count(2 * _KITS)
    assert _pressed(page) == ["ubt:male"]
    # each kit a picture, named by its pattern
    names = page.locator("#kitPick .kit[data-figure='female']").evaluate_all(
        "bs => bs.map(b => b.getAttribute('aria-label'))"
    )
    assert len(set(names)) == _KITS and names[0] == "UBT", names
    assert page.locator("#kitPick .kit img").evaluate_all("is => is.every(i => i.src.startsWith('data:image/png'))")
    assert page.evaluate("kitThumbGL") is None, "the context that drew the pictures is let go"
    page.click("#kitPick .kit[data-kit='madina'][data-figure='female']")
    assert _pressed(page) == ["madina:female"]
    worn = page.evaluate(
        "[settings.kit, settings.figure, prev.model.ch.female, playerAvatar.ch.female,"
        " prev.model.ch.a === charById('madina').a]"
    )
    assert worn == ["madina", "female", True, True, True], worn
    expect(page.locator("#hRider [data-t^='sec.rider']")).to_have_text(page.evaluate("t('sec.riderF')"))
    expect(page.locator("#kitNow")).to_have_text(page.evaluate("t('kit.now', { name: t('kit.hoops') })"))
    assert '"kit":"madina"' in page.evaluate("localStorage.getItem('alatau:settings')")
    # the preview's words name the kit too
    expect(page.locator("#charPrev")).to_have_attribute(
        "aria-label", page.evaluate("t('a11y.riderPreviewF', { kit: t('kit.hoops') })")
    )
    page.click("#kitBtn")
    expect(page.locator("#kitPick")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(("gender", "figure"), [("F", "female"), ("M", "male")])
def test_a_profile_s_gender_offers_the_kits_on_its_own_figure_alone(page: Page, live_server, gender, figure):
    _trainer_in_its_menu(page, live_server)
    other = "male" if figure == "female" else "female"
    page.evaluate(f"() => {{ settings.figure = '{other}'; }}")  # a choice made before the profile said
    page.evaluate(_SIGNED_IN, gender)
    page.click("#charPrev")  # a tap on the preview opens the list too
    expect(page.locator("#kitPick .kitHead")).to_have_count(0)
    expect(page.locator(f"#kitPick .kit[data-figure='{figure}']")).to_have_count(_KITS)
    expect(page.locator("#kitPick .kit")).to_have_count(_KITS)
    page.click("#kitPick .kit[data-kit='timur']")
    assert page.evaluate("[settings.kit, prev.model.ch.female]") == ["timur", figure == "female"]


@pytest.mark.django_db(transaction=True)
def test_the_bot_whose_kit_the_rider_wears_stays_off_the_start(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickKit('aybar', 'male'); settings.mode = 'race'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    ids = page.evaluate("bots.map(b => b.ch.id)")
    # the first of the bots, else the first to start
    assert ids and "aybar" not in ids, ids
    assert page.evaluate("playerAvatar.ch.a === charById('aybar').a")


@pytest.mark.django_db(transaction=True)
def test_a_member_beside_wears_their_kit_and_one_in_ubt_their_colour_on_the_helmet(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickKit('erlan', 'male'); settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    drawn = page.evaluate(
        """() => {
            MP.riders = [['timur', true], ['', false]].map(([kit, female], i) => ({ user_id: 7 + i, name: 'R' + i,
                route: world.route.id, distance_m: me.s + 10, lane_m: 2, speed_ms: 8, power_w: 200, cadence_rpm: 90,
                age_s: 0, kit, female }));
            mpSyncRemotes();
            return [7, 8].map(uid => { const ch = riderModels.get(bots.find(x => x.remote && x.uid === uid)).ch;
                return [ch.a, ch.helmet, ch.female]; });
        }"""
    )
    timur, ubt = page.evaluate("[[charById('timur').a, charById('timur').helmet], [KITS.ubt.over.a, mpColor(8)]]")
    assert drawn == [[*timur, True], [*ubt, False]], drawn


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_kits_fit_a_320_px_phone_and_each_takes_a_finger(page: Page, live_server, lang):
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang)
    page.click("#kitBtn")
    wide, room, sticking_out = page.evaluate(_SIDEWAYS)
    assert wide <= room and not sticking_out, (wide, room, sticking_out)
    sizes = page.locator("#kitPick .kit, #kitBtn").evaluate_all(
        "bs => bs.map(b => { const r = b.getBoundingClientRect(); return Math.min(r.width, r.height); })"
    )
    assert min(sizes) >= 44, min(sizes)
