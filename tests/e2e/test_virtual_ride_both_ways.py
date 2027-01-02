"""A ring ridden either way round (the maintainer, 2026-12-27; js/reverse.js): the way chosen beside the start and the
finish, the way back along the same road past the same things, with records of its own."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _PHONE_FRAME, _SIDEWAYS, _surroundings, _trainer_in_its_menu

# Every ring's other way round laid over its own way, every 7 m: how far the two roads part, and what they say of one
# place -- its street, marks, shoulders, rails, what grows, a bridge, its width -- with left and right changed over. A
# stretch's end lies up to a sample of the road off, so nothing is asked within SEAM_M of one
_COMPARED = """() => ROUTES.filter(r => r.of).map(back => {
    const own = ROUTES.find(r => r.id === back.of), A = buildTrack(own), B = buildTrack(back), SEAM_M = 12, wrong = [];
    const at = (T, i) => {
        const k = Math.min(Math.floor(i), T.ptS.length - 1), a = T.ptS[k];
        return a + ((k + 1 < T.ptS.length ? T.ptS[k + 1] : T.L) - a) * (i - k);
    };
    const turned = s => ((40 - s) % A.L + A.L) % A.L;
    const near = (T, i, s) => { const d = Math.abs(at(T, i) - s); return Math.min(d, T.L - d) < SEAM_M; };
    const on = (T, a, b, s) => s >= at(T, a) && s <= at(T, b);
    // the row that holds at s, of rows that each hold to the next; null near where one gives way to another
    const row = (T, rows, s) => rows.some(r => near(T, r[0], s)) ? null : rows.filter(r => at(T, r[0]) <= s).pop();
    // the things along the road at s by their looks, right of it (1) or left (-1) as the first way is ridden
    const look = (e, way) => JSON.stringify([e.k || e.grow, (e.side || 0) * way, e.off, e.c]);
    const along = (T, things, s, way) => things.some(e => near(T, e.from, s) || near(T, e.to, s)) ? null
        : things.filter(e => on(T, e.from, e.to, s)).map(e => look(e, way));
    const said = {
        streets: (T, r, s) => row(T, r.streets, s)?.[1],
        marks: (T, r, s) => { const m = row(T, r.marks, s); return m && Object.assign({}, m[1], { edge: null }); },
        sides: (T, r, s, way) => { const m = row(T, r.sides, s); return m && (way > 0 ? [m[1], m[2]] : [m[2], m[1]]); },
        edges: (T, r, s, way) => along(T, r.edges.filter(e => !e.pts), s, way)?.sort(),
        plants: (T, r, s, way) => along(T, r.plants, s, way)?.sort(),
        bridges: (T, r, s) => r.bridges.flat().some(i => near(T, i, s)) ? null : r.bridges.some(b => on(T, ...b, s)),
    };
    let apart = 0, higher = 0, wider = 0;
    for (let s = 3; s < A.L; s += 7) {
        const b = turned(s), o = sampleAt(A, s, {}), q = sampleAt(B, b, {});
        apart = Math.max(apart, Math.hypot(o.x - q.x, o.z - q.z)); higher = Math.max(higher, Math.abs(o.y - q.y));
        if (s % 35 < 7) wider = Math.max(wider, Math.abs(halfAt(A, s) - halfAt(B, b)));
        for (const [kind, say] of Object.entries(said)) {
            if (!own[kind]) continue;
            const x = say(A, own, s, 1), y = say(B, back, b, -1);
            if (x != null && y != null && JSON.stringify(x) !== JSON.stringify(y)) wrong.push([kind, s, x, y]);
        }
    }
    const o = sampleAt(A, COURSE_S0, {}), q = sampleAt(B, COURSE_S0, {});
    return { id: back.id, longer: Math.abs(A.L - B.L), climb: Math.abs(A.gain - B.gain), apart, higher, wider,
             line: Math.hypot(o.x - q.x, o.z - q.z), wrong: wrong.slice(0, 5) };
})"""

# A kids' map's lands ridden the other way: the ground each lies over, its ponds, bridges, towers and river where they
# were, and its sign's place
_LANDS = """() => ROUTES.filter(r => r.of && r.biomes).map(back => {
    const own = ROUTES.find(r => r.id === back.of), A = buildTrack(own), B = buildTrack(back), wrong = [];
    const place = (T, s, off = 0) => {
        const o = sampleAt(T, ((s % T.L) + T.L) % T.L, {}); return [o.x + o.rx * off, o.z + o.rz * off]; };
    const land = (r, s) => r.biomes.filter(b => b.m <= s).pop().name.en, turned = s => ((40 - s) % A.L + A.L) % A.L;
    for (let s = 45; s < A.L; s += 10) {
        if (own.biomes.some(b => Math.abs(b.m - s) < 6)) continue;
        if (land(own, s) !== land(back, turned(s))) wrong.push([s, land(own, s), land(back, turned(s))]);
    }
    const same = (what, p, q) => { if (Math.hypot(p[0] - q[0], p[1] - q[1]) > 3) wrong.push([what, p, q]); };
    back.biomes.forEach(b => {
        const was = own.biomes.find(x => x.name.en === b.name.en);
        for (const key of ['ponds', 'bridges']) (was[key] || []).forEach((p, i) => {
            same(key + ' ' + b.name.en, place(A, was.m + p.m, p.off), place(B, b.m + b[key][i].m, b[key][i].off)); });
        const river = was.river; if (!river) return;
        if (river.cross != null) same('river', place(A, was.m + river.cross), place(B, b.m + b.river.cross));
        else if (river.off !== -b.river.off) wrong.push(['river', b.name.en]);
    });
    // a bridge's towers, told from its near end on, whichever that is: its cables are hung from the one to the next
    const towers = r => (r.through || []).flatMap(e => (e.towers || []).map(m => e.from + m));
    const were = towers(own).reverse();
    towers(back).forEach((m, i) => same('tower', place(A, were[i]), place(B, m)));
    const signs = nearLandmarks(B).filter(l => l.type === 'signpost').sort((a, b) => a.s - b.s);
    // a land's sign stands 10 m into it; past a bridge 40, clear of its turrets, which hid the beach's
    const into = b => (back.through || []).some(e => e.k === 'bridge' && Math.abs(e.to - b.m) < 1) ? 40 : 10;
    return { id: back.id, wrong, lands: back.biomes.map(b => [b.name.en, b.m + into(b)]),
             signs: signs.map(l => [l.names.en, l.s, l.side]), points: routePoints(back).map(p => [p.names.en, p.m]) };
})"""

_CHOICES = """[...document.querySelectorAll('#routeWay, #startFrom')].map(e => {
    const b = e.getBoundingClientRect(); return [b.right, b.height]; })"""


@pytest.mark.django_db(transaction=True)
def test_the_way_back_is_the_same_road_with_the_same_things_on_its_other_side(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _surroundings(page)
    rings = page.evaluate(_COMPARED)
    assert {ring["id"] for ring in rings} >= {"polis-reverse", "sokol-reverse", "candy-kingdom-reverse"}, rings
    for ring in rings:
        assert ring["line"] < 0.5 and ring["longer"] < 1 and ring["climb"] < 1, ring  # one start line, one lap
        assert ring["apart"] < 0.5 and ring["higher"] < 0.1 and ring["wider"] < 0.4 and not ring["wrong"], ring


@pytest.mark.django_db(transaction=True)
def test_a_kids_map_s_lands_lie_where_they_lay_with_their_signs_at_their_new_beginnings(page: Page, live_server):
    """Each land over the same ground, its ponds, bridges and river where they were; its sign where the rider comes into
    it, on their right. The towers of the bridge over the sea were told from its far end on, and its cables hung between
    them went 30 m under the water (#814)."""
    _trainer_in_its_menu(page, live_server)
    maps = page.evaluate(_LANDS)
    assert len(maps) == 6, maps
    for ring in maps:
        assert not ring["wrong"], ring
        lands, signs, points = ring["lands"], ring["signs"], ring["points"]
        assert [name for name, _ in lands] == [name for name, *_ in signs] == [name for name, _ in points], ring
        for (_, land), (_, sign, side), (_, point) in zip(lands, signs, points, strict=True):
            # the page finds a sight's place on the road 8 m at a time; a ride starts at it, metres past the start line
            assert sign == pytest.approx(max(land, 30), abs=9) and side == "right", ring
            assert point == pytest.approx(sign - 20, abs=9), ring


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("width", [360, 1280])
def test_the_way_round_is_chosen_beside_the_start_and_kept_for_its_ring(page: Page, live_server, width):
    page.set_viewport_size({"width": width, "height": 800})
    _trainer_in_its_menu(page, live_server)
    way, hint = page.locator("#routeWay"), page.locator("#routeWayHint")
    page.evaluate("pickRoute('center')")  # one-way streets: no choice
    expect(way).to_be_hidden()
    expect(hint).to_be_hidden()
    page.evaluate("pickRoute('polis')")
    expect(way).to_have_value("forward")
    expect(hint).to_have_text("Clockwise.")
    cards = page.locator("#routes .route")
    before = cards.count()
    way.select_option("reverse")
    expect(hint).to_have_text("Anticlockwise.")
    expect(cards).to_have_count(before)  # one card a ring, its way's own name and words on it
    chosen = page.locator("#routes .route[aria-pressed=true]")
    expect(chosen).to_have_count(1)
    expect(chosen.locator("b")).to_have_text("Polis loop (reverse)")
    expect(chosen.locator(".desc")).to_contain_text("Up through Pelathousa and Lysos")
    # its points as it meets them: the pier by Polis first, Agia Marina's church by Argaka last
    keys = page.evaluate("routePoints(ROUTES.find(r => r.id === 'polis-reverse')).map(p => p.key)")
    assert keys[0] == "limni-pier" and keys[-1] == "agia-marina-church", keys
    # another route, back by its map, then the page anew: the way chosen stays with its ring, not with the others
    page.evaluate("pickRoute('sokol')")
    expect(way).to_have_value("forward")
    page.locator("#cities button", has_text="Cyprus").click()
    expect(way).to_have_value("reverse")
    _trainer_in_its_menu(page, live_server)
    assert page.evaluate("[routeSel, settings.reverse]") == ["polis-reverse", {"polis": True, "sokol": False}]
    expect(way).to_have_value("reverse")
    way.select_option("forward")
    expect(chosen.locator("b")).to_have_text("Polis loop")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_the_way_s_choice_fits_a_320_px_phone(page: Page, live_server, lang):
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang=lang)
    page.evaluate("pickRoute('polis')")
    page.locator("#routeWay").select_option("reverse")
    wide, room, sticking_out = page.evaluate(_SIDEWAYS)
    assert wide <= room and not sticking_out, (wide, room, sticking_out)
    way, start = page.evaluate(_CHOICES)
    assert way == pytest.approx(start, abs=1), (way, start)  # it ends where the start's own choice under it does


@pytest.mark.django_db(transaction=True)
def test_the_way_back_is_ridden_from_the_same_line_with_a_record_of_its_own(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    line = "(() => { const o = sampleAt(world.T, world.S0, {}); return [o.x, o.z, o.tx, o.tz]; })()"
    ridden = {}
    for route in ("thumbelina", "thumbelina-reverse"):
        page.evaluate(f"() => {{ pickRoute('{route}'); settings.mode = 'race'; settings.bots = 0; startRace(); }}")
        page.wait_for_function(f"phase === 'countdown' && world.route.id === '{route}'", polling=100)
        ridden[route] = page.evaluate(line)
        page.evaluate("startMenu()")
    out, back = ridden.values()
    assert back[:2] == pytest.approx(out[:2], abs=0.5), ridden
    assert out[2] * back[2] + out[3] * back[3] < -0.99, ridden  # they set off away from each other
    kept = page.evaluate(
        """() => {
            const time = { time: 1500, routeTime: 1500, dist: 10.5, avgSpeed: 25, maxSpeed: 40, startM: 0 };
            Records.data.routes = {}; Records.add({ route: 'thumbelina-reverse', ...time }, []); renderRecords();
            const rows = [...document.querySelectorAll('#recRoutes .rrow b')].map(b => b.textContent);
            return { own: Records.best('thumbelina'), back: Records.best('thumbelina-reverse'),
                     rows: rows.filter(name => name.includes('reverse')), named: routeName('thumbelina-reverse') };
        }"""
    )
    # the list of records: of the ways back the one ridden alone
    assert kept["own"] is None and kept["back"] == 1500 and kept["rows"] == [kept["named"]], kept


@pytest.mark.django_db(transaction=True)
def test_a_ring_s_card_is_the_way_round_last_ridden_together(page: Page, live_server):
    """A ride together is on its host's way round, whatever the member chose for themselves: back in the menu the ring's
    card is that way's, chosen, as the direction beside the start says and Start rides."""
    _trainer_in_its_menu(page, live_server)
    names = page.evaluate("""() => {
        pickRoute('sokol'); routeSel = 'sokol-reverse'; renderMenu();
        return ['sokol', 'sokol-reverse'].map(id => ROUTES.find(r => r.id === id).name); }""")
    card = page.locator('#routes .route[aria-pressed="true"] b')
    expect(card).to_have_text(names[1])
    expect(page.locator("#routeWay")).to_have_value("reverse")
    page.evaluate("() => { pickRoute('sokol-reverse'); routeSel = 'sokol'; renderMenu(); }")
    expect(card).to_have_text(names[0])


@pytest.mark.django_db(transaction=True)
def test_the_way_back_keeps_its_points_when_its_ring_s_surroundings_come(page: Page, live_server):
    """What stands round a long ring comes in a file of its own once its ride begins: the way back is worked out anew
    then, its points with it."""
    _trainer_in_its_menu(page, live_server)
    before, after = page.evaluate("""() => {
        const back = ROUTES.find(r => r.id === 'polis-reverse');
        const told = () => routePoints(back).map(p => p.key + ' ' + p.m), before = told();
        addSurroundings('polis', {});
        return [before, told()]; }""")
    assert before and after == before


@pytest.mark.django_db(transaction=True)
def test_a_ride_together_s_way_round_is_its_host_s_whatever_the_member_chose(page: Page, live_server):
    """The direction beside the start is locked in a ride together, as the start and the finish are: it says the way
    Start rides, and is not there where the ride's route has but one."""
    _trainer_in_its_menu(page, live_server)
    way, hint = page.locator("#routeWay"), page.locator("#routeWayHint")
    gathered = """([own, route]) => {
        pickRoute(own);
        mpStartTarget = () => ({ id: 1, route, kind: 'race', start_m: 0, finish_m: null, controls: [] });
        renderStartAt(); }"""
    for own in ("polis", "sokol", "center"):
        page.evaluate(gathered, [own, "polis-reverse"])
        expect(way).to_have_value("reverse")
        expect(way).to_be_disabled()
        expect(hint).to_have_text("Anticlockwise.")
    page.evaluate(gathered, ["polis-reverse", "polis"])
    expect(way).to_have_value("forward")
    expect(hint).to_have_text("Clockwise.")
    page.evaluate(gathered, ["polis-reverse", "center"])
    expect(way).to_be_hidden()
    expect(hint).to_be_hidden()
