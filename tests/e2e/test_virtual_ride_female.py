"""A woman rides as one: her profile's word for her rider in Russian, and a woman's figure on the bike; every
figure sits on its saddle."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

_SIGNED_IN = """async female => {
    const me = { authenticated: true, user_id: 1, female, page_url: '/ru/virtual-ride/',
        event_draft_url: '/ru/calendar/submit/draft/' };
    Site.get = async path => path === '/me' ? me : path === '/records' ? {} : path.startsWith('/rides') ? [] : {};
    Records.pull = async () => {};
    await Records.connect();
}"""
# how many parts a rider's model has: a woman's carries a bust and a ponytail the man's has not
_PARTS = "m => { let n = 0; m.g.traverse(o => { if (o.isMesh) n++; }); return n; }"


@pytest.mark.django_db(transaction=True)
def test_a_woman_s_profile_makes_her_rider_a_woman_in_the_menu_and_on_the_road(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    title = page.locator("#hRider [data-t^='sec.rider']")
    expect(title).to_have_text(page.evaluate("t('sec.rider')"))
    his = page.evaluate(f"({_PARTS})(prev.model)")
    assert page.evaluate("prev.model.ch.female") is False
    page.evaluate(_SIGNED_IN, True)
    expect(title).to_have_text(page.evaluate("t('sec.riderF')"))
    assert page.evaluate("t('sec.riderF')") != page.evaluate("t('sec.rider')")
    expect(page.locator("#charPrev")).to_have_attribute(
        "aria-label", page.evaluate("t('a11y.riderPreviewF', { kit: KITS.ubt.name })")
    )
    # the preview in the menu and the rider on the road are hers
    assert page.evaluate("[prev.model.ch.female, playerAvatar.ch.female]") == [True, True]
    assert page.evaluate(f"({_PARTS})(prev.model)") > his
    # a man's stays a man's
    page.evaluate(_SIGNED_IN, False)
    expect(title).to_have_text(page.evaluate("t('sec.rider')"))
    assert page.evaluate("[prev.model.ch.female, playerAvatar.ch.female]") == [False, False]


@pytest.mark.django_db(transaction=True)
def test_the_women_among_the_bots_and_the_members_ride_as_women(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    women = page.evaluate("CHARS.filter(c => c.female).map(c => c.id)")
    assert set(women) == {"dana", "madina", "aliya", "saule", "zhanna", "kamila"}, women
    assert page.evaluate("makeRider(charById('dana')).ch.female") is True
    # a member whose profile says a woman, on the same route: drawn as one, named so without a name
    page.evaluate("() => { settings.mode = 'free'; settings.bots = 0; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    named = page.evaluate(
        """() => {
            MP.riders = [{ user_id: 7, name: '', route: world.route.id, distance_m: me.s + 10, lane_m: 2, speed_ms: 8,
                power_w: 200, cadence_rpm: 90, age_s: 0, female: true }];
            mpSyncRemotes();
            const b = bots.find(x => x.remote && x.uid === 7);
            return [b.name, riderModels.get(b).ch.female];
        }"""
    )
    assert named == [page.evaluate("t('mp.riderF')"), True], named


@pytest.mark.django_db(transaction=True)
def test_a_member_beside_is_drawn_at_their_own_height_not_at_the_viewer_s(page: Page, live_server):
    # (the maintainer, 2026-11-29) a child of 130 cm was drawn at their father's height on his page
    _trainer_in_its_menu(page, live_server)
    page.evaluate(
        "() => { settings.height = 190; setPlayerChar(settings.char);"
        " settings.mode = 'free'; settings.bots = 0; startRace(); }"
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    sizes = page.evaluate(
        """() => {
            MP.riders = [130, undefined].map((height_cm, i) => ({ user_id: 7 + i, name: 'R' + i, route: world.route.id,
                distance_m: me.s + 10, lane_m: 2, speed_ms: 8, power_w: 200, cadence_rpm: 90, age_s: 0, height_cm }));
            mpSyncRemotes();
            return [7, 8].map(uid => riderModels.get(bots.find(x => x.remote && x.uid === uid)).g.scale.x)
                .concat(playerAvatar.g.scale.x);
        }"""
    )
    assert sizes == pytest.approx([130 / 178, 1, 190 / 178]), sizes


@pytest.mark.django_db(transaction=True)
def test_every_rider_sits_on_the_saddle_seen_under_them_its_tail_not_out_behind(page: Page, live_server):
    # set at the hips' height, the saddle's tail stuck out of the rider's bottom; lowered, its tail showed behind the
    # shorts, a black stripe; hidden in the seat whole, the rider sat on no saddle at all, the post running into the
    # seat (the maintainer, 2026-12-06): the seat rests on the saddle, seen under it, its tail not out behind the seat
    # at the saddle's top -- a man's figure and a woman's alike
    _trainer_in_its_menu(page, live_server, lang="ru")
    seen = page.evaluate(
        """() => CHARS.map(c => {
            const m = makeRider(c), seat = m.g.getObjectByName('seat'), saddle = m.g.getObjectByName('saddle');
            const r = seat.geometry.parameters.radius, p = seat.position, q = saddle.position;
            const a = { x: r * seat.scale.x, y: r * seat.scale.y, z: r * seat.scale.z };
            const box = saddle.geometry.parameters, top = q.y + box.height / 2, low = p.y - a.y;
            const share = y => Math.sqrt(Math.max(0, 1 - ((y - p.y) / a.y) ** 2)); // the seat's outline at a height
            // its tail out behind the seat's back at its top; how far its underside is over the seat's lowest point;
            // how deep the seat rests in its top
            const out = p.z - a.z * share(top) - (q.z - box.depth / 2);
            return [c.id, +out.toFixed(3), +(q.y - box.height / 2 - low).toFixed(3), +(top - low).toFixed(3)];
          })"""
    )
    assert len(seen) > 10, seen
    assert all(out <= 0 and up <= 0.01 and 0 <= sink <= 0.045 for _, out, up, sink in seen), seen
