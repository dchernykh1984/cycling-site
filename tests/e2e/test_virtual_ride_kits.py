"""The rider's kit (the maintainer, 2026-11-29): UBT's orange by default, a team's or any bot's, on a woman's or a man's
figure as the profile says -- both lists where it says neither, the figure then the member's choice."""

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
_KITS = 20  # the eight teams' and the twelve bots'
# the teams' kits first, in the maintainer's order (2026-11-30), each named by its team
_TEAMS = [
    ["ubtwhite", "UBT, white"],
    ["ubt", "UBT, orange"],
    ["alatau", "Alatau Racing Team"],
    ["ridebikes", "RideBikes"],
    ["sundaybike", "Sundaybike"],
    ["dakam", "Dakam"],
    ["broteam", "Almaty BroTeam"],  # after Dakam (the maintainer, 2026-12-03)
    ["almaty", "Almaty city team"],  # after Almaty BroTeam (the maintainer, 2026-12-31)
]


def _pressed(page: Page) -> list[str]:
    return page.locator("#kitPick .kit[aria-pressed='true']").evaluate_all(
        "bs => bs.map(b => b.dataset.kit + ':' + b.dataset.figure)"
    )


@pytest.mark.django_db(transaction=True)
def test_a_profile_naming_no_gender_picks_among_both_figures_and_the_figure_comes_with_the_kit(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    expect(page.locator("#kitNow")).to_have_text(page.evaluate("t('kit.now', { name: KITS.ubt.name })"))
    page.click("#kitBtn")
    expect(page.locator("#kitBtn")).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#kitPick .kitHead")).to_have_text(
        [page.evaluate("t('kit.women')"), page.evaluate("t('kit.men')")]
    )
    expect(page.locator("#kitPick .kit")).to_have_count(2 * _KITS)
    assert _pressed(page) == ["ubt:male"]
    # each kit a picture, a team's named by the team, a bot's by its pattern
    names = page.locator("#kitPick .kit[data-figure='female']").evaluate_all(
        "bs => bs.map(b => b.getAttribute('aria-label'))"
    )
    assert len(set(names)) == _KITS and names[1] == page.evaluate("KITS.ubt.name"), names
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
    assert '"kit":"madina"' in page.evaluate("localStorage.getItem('virtual-ride:settings')")
    # the preview's words name the kit too
    expect(page.locator("#charPrev")).to_have_attribute(
        "aria-label", page.evaluate("t('a11y.riderPreviewF', { kit: t('kit.hoops') })")
    )
    page.click("#kitBtn")
    expect(page.locator("#kitPick")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_the_teams_kits_come_first_in_the_maintainer_s_order_then_the_bots(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="en")
    page.click("#kitBtn")
    kits = page.locator("#kitPick .kit[data-figure='male']").evaluate_all(
        "bs => bs.map(b => [b.dataset.kit, b.getAttribute('aria-label')])"
    )
    assert kits[: len(_TEAMS)] == _TEAMS, kits
    assert [kit for kit, _ in kits[len(_TEAMS) :]] == page.evaluate("CHARS.map(c => c.id)")
    # the ids the site takes for the riders beside (`kit` in /presence)
    assert page.evaluate("RIDER_KITS.every(id => /^[a-z]{1,16}$/.test(id))")


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("kit", "skin_parts"),
    [
        ("aybar", 10),  # a bot's: the neck, the head, the elbows, the forearms, the knees and the shins
        ("sundaybike", 8),  # socks up the shins
        ("alatau", 4),  # socks, and long sleeves down to the gloves
        ("broteam", 8),  # socks, and the lace on the shorts
    ],
)
def test_a_team_s_kit_dresses_the_rider_from_the_sleeves_to_the_socks(page: Page, live_server, kit, skin_parts):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(f"pickKit('{kit}', 'male')")
    drawn = page.evaluate(
        """() => { const m = prev.model, skin = m.ch.skin, parts = [];
            m.g.traverse(o => {
                if (o.isMesh && !o.material.map && o.material.color.getHex() === skin) parts.push(o); });
            return [parts.length, !!m.legs[0].shin.material.map, !!m.legs[0].thigh.material.map]; }"""
    )
    socks = kit != "aybar"
    assert drawn == [skin_parts, socks, socks], drawn  # Sundaybike's word and Alatau's hem on the shorts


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
            const kits = [['timur', true], ['', false], ['sundaybike', false]];
            MP.riders = kits.map(([kit, female], i) => ({ user_id: 7 + i, name: 'R' + i,
                route: world.route.id, distance_m: me.s + 10, lane_m: 2, speed_ms: 8, power_w: 200, cadence_rpm: 90,
                age_s: 0, kit, female, team: 'Team ' + i }));
            mpSyncRemotes();
            return [7, 8, 9].map(uid => { const ch = riderModels.get(bots.find(x => x.remote && x.uid === uid)).ch;
                return [ch.a, ch.helmet, ch.female, ch.teamName]; });
        }"""
    )
    timur, ubt, team = page.evaluate(
        "[[charById('timur').a, charById('timur').helmet], [KITS.ubt.over.a, mpColor(8)],"
        " [KITS.sundaybike.over.a, KITS.sundaybike.over.helmet]]"
    )
    # a bot's kit wears its rider's team on the back, a team's kit its own name alone
    assert drawn == [[*timur, True, "Team 0"], [*ubt, False, ""], [*team, False, ""]], drawn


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


@pytest.mark.django_db(transaction=True)
def test_the_rider_s_dot_in_the_race_s_lists_shows_on_the_panel_in_every_kit(page: Page, live_server):
    """A white kit stands in the lists by its team's colour: a white dot vanished on the light panel."""
    _trainer_in_its_menu(page, live_server)
    pale = page.evaluate(
        """() => RIDER_KITS.filter(id => { pickKit(id, 'male');
            const lin = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; };
            const lum = c => .2126 * lin(c >> 16 & 255) + .7152 * lin(c >> 8 & 255) + .0722 * lin(c & 255);
            // no paler than the palest bot's, Saule's yellow, at 1.6 against the panel
            return (lum(0xfbfcfd) + .05) / (lum(ownColour()) + .05) < 1.5; })"""
    )
    assert pale == [], pale


@pytest.mark.django_db(transaction=True)
def test_a_woman_s_figure_wears_a_team_s_jersey_colour_where_its_bust_is(page: Page, live_server):
    """Dakam's orange chest bore two purple spots: the bust took the jersey's main colour, not the colour under it."""
    _trainer_in_its_menu(page, live_server)
    off = page.evaluate(
        """() => Object.keys(KITS).filter(id => { pickKit(id, 'female');
            const m = prev.model, jersey = m.g.children.find(o => o.material && o.material.map
                && o.material.map.image.width === 512).material.map.image;
            const under = jersey.getContext('2d').getImageData(282, 51, 1, 1).data;  // by the zip, high on the chest
            const busts = m.g.children.filter(o => o.geometry && o.geometry.parameters.radius === .05
                && o.geometry.type === 'SphereGeometry');
            const c = busts[0].material.color.getHex(), rgb = [c >> 16 & 255, c >> 8 & 255, c & 255];
            return busts.length !== 2 || rgb.some((v, i) => Math.abs(v - under[i]) > 64); })"""
    )
    assert off == [], off


@pytest.mark.django_db(transaction=True)
def test_ubt_s_white_kit_carries_kazakhstan_s_flag_on_the_back_where_its_orange_one_does(page: Page, live_server):
    """(the maintainer, 2026-12-04) the white kit as the orange: the country's flag on the back, where a race's number
    hangs -- the same pixels on both, its sky-blue field either side of the spine and its sun on the spine."""
    _trainer_in_its_menu(page, live_server)
    flags = page.evaluate(
        """() => ['ubt', 'ubtwhite'].map(id => {
            const g = jerseyTex(kitted(PLAYER_CH, id)).image.getContext('2d');
            const at = (x, y) => [...g.getImageData(x, y, 1, 1).data.slice(0, 3)];
            return [at(14, 120), at(497, 120), at(1, 128), at(510, 128)]; })"""
    )
    sky, sun = [0, 175, 202], [255, 210, 31]
    assert flags[0] == flags[1] == [sky, sky, sun, sun], flags


@pytest.mark.django_db(transaction=True)
def test_ubt_s_white_kit_says_ubt_on_the_back_where_the_camera_behind_sees_it(page: Page, live_server):
    """(the maintainer, 2026-11-30) The name on the chest alone was never seen from the saddle's camera; in the
    middle of the back a race's number would hide it.

    The words the kit paints are read as it paints them, not off its pixels: how a face is rasterised is the browser's,
    and Linux WebKit's pixels came back without the word in four pipelines of five, waiting for the kits' face or not
    (2026-11-30: #529, #531, #532 and #535 failed, #533 passed)."""
    _trainer_in_its_menu(page, live_server)
    painted = page.evaluate(
        """() => { const calls = [], paint = paintWord;
            paintWord = (g, word, x, y, px, ...more) => {
                calls.push([word, x, y, px, g.fillStyle]); paint(g, word, x, y, px, ...more); };
            try { jerseyTex(kitted(PLAYER_CH, 'ubtwhite')); } finally { paintWord = paint; }
            return calls; }"""
    )
    orange = page.evaluate("hexs(KITS.ubtwhite.over.b)")
    # on the back: either edge of the canvas is the spine; the number hangs from 85 px down (setBib)
    back = [call for call in painted if call[0] == "UBT" and call[1] in (0, 512)]
    assert len(back) == 2, painted
    assert all(fill.lower() == orange and y + px / 2 < 85 for _word, _x, y, px, fill in back), painted


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("figure", ["female", "male"])
def test_almaty_broteam_s_kit_says_almaty_over_broteam_front_and_back_and_its_lace_dresses_the_rider(
    page: Page, live_server, figure
):
    """(the maintainer, 2026-12-03) Almaty BroTeam's kit, after Dakam's, for women and men alike: red under a darker
    red lace, the sleeves and the shorts too, down the front a dark panel saying "Almaty" over "BroTeam", and the name
    high on the back too, where the other riders see it."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(f"pickKit('broteam', '{figure}')")
    drawn = page.evaluate(
        """() => { const words = [], paint = paintWord;
            paintWord = (g, word, x, y, ...rest) => { words.push([word, x, y]); paint(g, word, x, y, ...rest); };
            try { jerseyTex(kitted(PLAYER_CH, 'broteam')); } finally { paintWord = paint; }
            const m = prev.model;
            return [words, !!m.legs[0].thigh.material.map, m.ch.female === true]; }"""
    )
    words, shorts, female = drawn
    front = [(w, y) for w, x, y in words if x == 256]  # the chest's middle
    back = [(w, x, y) for w, x, y in words if x in (0, 512)]  # the spine, at either edge of the canvas
    assert [w for w, _ in front] == ["Almaty", "BroTeam"] and front[0][1] < front[1][1], words
    # the name again on the back, where the riders behind see it, above the number a race hangs there (85 px down)
    assert sorted(w for w, _, _ in back) == ["Almaty", "Almaty", "BroTeam", "BroTeam"], words
    assert all(y < 85 - 12 for _, _, y in back), words
    assert shorts and female == (figure == "female"), drawn


# the boxes [left, top, right, bottom] of a colour in parts of the pictures of Almaty's team's kit, null where it is not
_ALMATY_DRAWN = """() => {
    const ch = kitted(PLAYER_CH, 'almaty'), jersey = jerseyTex(ch), sleeves = [false, true].map(r => sleeveTex(ch, r));
    const legs = [false, true].map(r => legTex(ch, r)), RED = 0xe8663c, SKY = 0x00afca;
    const box = (map, colour, x0, x1, y0 = 0, y1 = map.image.height) => {
        const { width } = map.image, d = map.image.getContext('2d').getImageData(0, 0, width, y1).data;
        const out = [width, y1, -1, -1];
        for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) {
            const near = [16, 8, 0].every((s, k) => Math.abs(d[(y * width + x) * 4 + k] - (colour >> s & 255)) < 30);
            if (near) { out[0] = Math.min(out[0], x); out[1] = Math.min(out[1], y);
                out[2] = Math.max(out[2], x); out[3] = Math.max(out[3], y); }
        }
        return out[2] < 0 ? null : out; };
    return {
        chest: box(jersey, ch.ink, 156, 356, 70),
        arms: box(jersey, RED, 256, 456), otherArms: box(jersey, RED, 56, 256),
        back: [box(jersey, ch.ink, 0, 100), box(jersey, ch.ink, 412, 512)],
        above: [box(jersey, ch.b, 0, 100, 0, 45), box(jersey, ch.b, 412, 512, 0, 45)],
        below: [box(jersey, ch.b, 0, 100, 76), box(jersey, ch.b, 412, 512, 76)],
        flags: sleeves.map(map => box(map, SKY, 0, 128)), cuffs: sleeves.map(map => box(map, ch.cuff, 0, 128, 0, 40)),
        // its own colour over the cuff, the jersey's from the arm-pit to the shoulder
        faded: sleeves.map(map => [[36, ch.sleeve], [100, ch.a], [127, ch.a]].every(([y, colour]) => {
            const { data } = map.image.getContext('2d').getImageData(4, y, 1, 1);
            return [16, 8, 0].every((s, k) => Math.abs(data[k] - (colour >> s & 255)) < 3); })),
        words: legs.map(map => box(map, ch.ink, 0, 128)), hems: legs.map(map => box(map, ch.legBand, 0, 128)) }; }"""


@pytest.mark.django_db(transaction=True)
def test_almaty_s_team_s_kit_is_drawn_as_its_photos_show_it(page: Page, live_server):
    """(#811) Graphite; "Almaty" in the jersey's own letters across the chest, high on the back and down the right leg
    alone; the city's arms on the left of the chest; a yellow ornament down the spine; the country's flag on the outside
    of either sleeve; yellow cuffs and hems."""
    _trainer_in_its_menu(page, live_server)
    drawn = page.evaluate(_ALMATY_DRAWN)
    left, _, right, _ = drawn["chest"]
    assert right - left > 110 and abs(left + right - 512) < 6, drawn  # across the chest, its middle on the zip
    arms = drawn["arms"]  # the rider's left is right of the middle; above the word
    assert drawn["otherArms"] is None and arms[0] > 300 and arms[3] < drawn["chest"][1], drawn
    # on the back both edges of the picture are the spine: the word whole across them, above a race's number, 85 px down
    (from_spine, top, end, low), (start, *_rest) = drawn["back"]
    assert from_spine < 6 and 40 < end < 60 and 512 - 60 < start < 512 - 40 and 30 < top and low < 85, drawn
    # the ornament as wide on both sides of the spine, from the collar to the word and from the word to the pockets
    for part, reach in (("above", 45), ("below", 185)):
        right_half, left_half = drawn[part]
        # 16 px either side, or 15: WebKit on Linux rounds a curve's edge a pixel in
        assert right_half[0] == 0 and 14 < right_half[2] < 20 and right_half[3] >= reach - 1, (part, drawn)
        assert abs((511 - left_half[0]) - right_half[2]) <= 1, (part, drawn)
    # a flag on the outside of each arm alone: a quarter round on the left one, three quarters on the right
    for (flag_left, _t, flag_right, _b), outside in zip(drawn["flags"], (32, 96), strict=True):
        assert abs((flag_left + flag_right) / 2 - outside) < 4 and flag_right - flag_left < 48, drawn
    assert all(drawn["faded"]), drawn  # a sharp change there runs in saw teeth over the shoulder in the desktop app
    assert drawn["words"][0] is None and 80 < drawn["words"][1][0] < drawn["words"][1][2] < 112, drawn
    assert all(drawn["cuffs"]) and all(drawn["hems"]), drawn


@pytest.mark.django_db(transaction=True)
def test_the_ends_of_a_figure_s_tubes_show_no_piece_of_a_kit_s_picture(page: Page, live_server):
    """three.js lays a tube's whole picture on its ends too: at the shoulder a sleeve showed its cuff, small and askew,
    and round a neck ran the jersey's words (#811)."""
    _trainer_in_its_menu(page, live_server)
    shown = page.evaluate(
        """() => Object.keys(KITS).flatMap(id => makeRider(kitted(PLAYER_CH, id)).g.children
            .filter(o => o.material && o.material.map && o.geometry.type === 'CylinderGeometry').map(o => {
                // the colours of the picture on each end, at the end's points
                const { normal, uv } = o.geometry.attributes, map = o.material.map, { width, height } = map.image;
                const g = map.image.getContext('2d'), seen = { 1: new Set(), '-1': new Set() };
                for (let i = 0; i < uv.count; i++) if (Math.abs(normal.getY(i)) === 1) {
                    const at = [((uv.getX(i) + map.offset.x) % 1) * (width - 1), (1 - uv.getY(i)) * (height - 1)];
                    seen[normal.getY(i)].add([...g.getImageData(...at.map(Math.round), 1, 1).data].join()); }
                return [id, ...Object.values(seen).map(s => s.size)]; }))"""
    )
    assert len(shown) > _KITS, shown  # every kit's torso, and the limbs that have a picture
    assert [end for end in shown if end[1:] != [1, 1]] == []


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("figure", ["female", "male"])
def test_almaty_s_word_is_on_the_rider_s_right_leg_alone(page: Page, live_server, figure):
    """(#811) As on the photos of the kit, whichever way the rider is looked at."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(f"pickKit('almaty', '{figure}')")
    legs = page.evaluate(
        """() => { const m = prev.model, word = legTex(m.ch, true).image.toDataURL(); poseRider(m, 0);
            // the rider faces +z in their own frame: their right is at x < 0
            return m.legs.map(l => [l.thigh.position.x < 0, l.thigh.material.map.image.toDataURL() === word]); }"""
    )
    assert sorted(legs) == [[False, False], [True, True]], legs


@pytest.mark.django_db(transaction=True)
def test_no_team_s_word_on_the_back_hangs_where_a_race_s_number_covers_it(page: Page, live_server):
    """A race's number hangs on the middle third of the back, 0.24 m wide (setBib): the teams' names stay above it."""
    _trainer_in_its_menu(page, live_server)
    hidden = page.evaluate(
        """() => { const hits = [], paint = paintWord, letters = paintLettered;
            // a name in letters of its own, an outline 400 by 139
            paintLettered = (g, word, x, y, wide, ...more) => {
                const spine = x < 256 ? 0 : 512, tall = wide * .175;
                if (Math.abs(x - spine) - wide / 2 < 60 && y + tall > 85 && y - tall < 171) hits.push(word);
                letters(g, word, x, y, wide, ...more); };
            // the number on the jersey's canvas: 60 px either side of the spine (its edges), 85 to 171 px down
            paintWord = (g, word, x, y, px, turn = 0, ...more) => {
                g.save(); g.font = '800 ' + px + 'px ' + KIT_FONT; const half = g.measureText(word || '').width / 2;
                g.restore();
                // the stretch of the word's line over the number's width, and how low and high its letters reach there
                const spine = x < 256 ? 0 : 512, tall = px * .4;
                const across = Math.abs(Math.cos(turn)) * half + Math.abs(Math.sin(turn)) * tall;
                const from = Math.max(x - across, spine - 60), to = Math.min(x + across, spine + 60);
                const dips = [from, to].map(at => Math.tan(turn) * (at - x));
                if (from < to && y + Math.max(...dips) + tall > 85 && y + Math.min(...dips) - tall < 171)
                    hits.push(word);
                paint(g, word, x, y, px, turn, ...more); };
            const team = id => Object.assign(kitted(PLAYER_CH, id), { teamName: 'Alatau Racing Team Almaty' });
            try { [...Object.keys(KITS).map(id => kitted(PLAYER_CH, id)), team('aybar'), team('saule')]
                .forEach(ch => jerseyTex(ch)); } finally { paintWord = paint; paintLettered = letters; }
            return hits; }"""
    )
    assert hidden == [], hidden


# Kits whose name on the back a race's number covers, from before the rule (the maintainer, 2026-12-03): the list only
# shrinks. UBT's orange left it the same day: "UBT" went up where its flag was, the flag to where the number hangs.
_NAME_UNDER_THE_NUMBER: set[str] = set()


@pytest.mark.django_db(transaction=True)
def test_every_team_s_kit_names_its_team_on_the_back_above_a_race_s_number(page: Page, live_server):
    """(the maintainer, 2026-12-03) Almaty BroTeam's name was on its chest alone, which the other riders, behind,
    never see: every team's kit names the team on its back too, high, above the number a race hangs on the middle
    third of the back (setBib: 60 px either side of the spine, 85 to 171 px down the jersey's canvas). Every word is
    caught as the canvas draws it, painted through paintWord or not; a name in letters of its own as it is painted."""
    _trainer_in_its_menu(page, live_server)
    found = page.evaluate(
        """() => { const fill = CanvasRenderingContext2D.prototype.fillText, out = {};
            const letters = paintLettered; let kit = null;
            paintLettered = (g, word, x, y, wide, ...more) => { // an outline 400 by 139
                if (g.canvas.width === 512) out[kit].push({ text: word, x, y, half: wide / 2, tall: wide * .175 });
                letters(g, word, x, y, wide, ...more); };
            CanvasRenderingContext2D.prototype.fillText = function (text, x, y, ...rest) {
                if (kit && this.canvas.width === 512 && this.canvas.height === 256 && text) {
                    const p = this.getTransform().transformPoint({ x, y });
                    const px = parseFloat(/(\\d+)px/.exec(this.font)[1]), half = this.measureText(text).width / 2;
                    (out[kit] = out[kit] || []).push({ text, x: p.x, y: p.y, half, tall: px * .45 });
                }
                return fill.call(this, text, x, y, ...rest);
            };
            try { Object.keys(KITS).forEach(id => { kit = id; out[id] = []; jerseyTex(kitted(PLAYER_CH, id)); }); }
            finally { CanvasRenderingContext2D.prototype.fillText = fill; paintLettered = letters; kit = null; }
            return out; }"""
    )
    faults = []
    for kit, words in found.items():
        spine = [min(w["x"], 512 - w["x"]) for w in words]  # how far from the spine, round the torso
        back = [w for w, d in zip(words, spine, strict=True) if d <= 90]
        above = [w for w in back if w["y"] + w["tall"] < 85]
        covered = [
            w["text"]
            for w, d in zip(words, spine, strict=True)
            if d - w["half"] < 60 and w["y"] + w["tall"] > 85 and w["y"] - w["tall"] < 171
        ]
        if kit not in _NAME_UNDER_THE_NUMBER and (not above or covered):
            faults.append((kit, [w["text"] for w in above], covered))
    assert not faults, faults
    assert set(found) >= _NAME_UNDER_THE_NUMBER


# the page signed in as a member whose profile names `team` ('' for none)
_WITH_TEAM = """async team => {
    const me = { authenticated: true, user_id: 1, team, profile_edit_url: '/ru/accounts/profile/edit/',
        page_url: '/ru/virtual-ride/', event_draft_url: '/ru/calendar/submit/draft/' };
    Site.get = async path => path === '/me' ? me : path === '/records' ? {} : path.startsWith('/rides') ? [] : {};
    Records.pull = async () => {};
    await Records.connect();
}"""
# the words drawn on the preview's jersey as it is built again
_PAINTED = """() => { const words = [], paint = paintWord;
    paintWord = (g, word, ...rest) => { words.push(word); paint(g, word, ...rest); };
    try { setPreview(settings.char); } finally { paintWord = paint; }
    return words; }"""


@pytest.mark.django_db(transaction=True)
def test_a_bot_s_kit_carries_the_member_s_team_from_the_profile_on_its_back(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_WITH_TEAM, "ART")
    page.evaluate("pickKit('aybar', 'male')")
    assert "ART" in page.evaluate(_PAINTED)
    expect(page.locator("#kitTeamHint")).to_be_hidden()
    # a team's kit has its own name, and none of the member's
    page.evaluate("pickKit('sundaybike', 'male')")
    assert "ART" not in page.evaluate(_PAINTED)


@pytest.mark.django_db(transaction=True)
def test_a_profile_naming_no_team_is_told_to_fill_it_in_on_a_bot_s_kit_alone(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")  # the profile in the page's language
    page.evaluate("pickKit('aybar', 'male')")
    expect(page.locator("#kitTeamHint")).to_be_hidden()  # a guest: nothing to fill in yet
    page.evaluate(_WITH_TEAM, "")
    hint = page.locator("#kitTeamLink")
    expect(hint).to_be_visible()
    expect(hint).to_have_text(page.evaluate("t('kit.teamHint')"))
    expect(hint).to_have_attribute("href", "/ru/accounts/profile/edit/")
    expect(hint).to_have_attribute("target", "_blank")  # the page and its trainer stay as they are
    box = hint.bounding_box()
    assert box and box["height"] >= 44, box  # a link standing alone takes a finger
    page.evaluate("pickKit('alatau', 'male')")
    expect(page.locator("#kitTeamHint")).to_be_hidden()


@pytest.mark.parametrize("results_first", [False, True])
@pytest.mark.django_db(transaction=True)
def test_the_team_written_in_the_profile_goes_on_the_back_as_the_member_comes_back(
    page: Page, live_server, results_first: bool
):
    _trainer_in_its_menu(page, live_server, lang="ru")
    page.evaluate(_WITH_TEAM, "")
    page.evaluate("pickKit('aybar', 'male')")
    expect(page.locator("#kitTeamHint")).to_be_visible()
    # the profile filled in in the other tab, and this one shown again: on a ride's results, whose offer of the services
    # reads the member anew, and then in the menu, or in the menu at once
    page.evaluate(
        """async resultsFirst => { const get = Site.get;
            Site.get = async path => path === '/me' ? Object.assign({}, Records.me, { team: 'Sundaybike' }) : get(path);
            if (resultsFirst) await Records.refreshMe();
            document.dispatchEvent(new Event('visibilitychange')); }""",
        results_first,
    )
    expect(page.locator("#kitTeamHint")).to_be_hidden()
    assert "Sundaybike" in page.evaluate(_PAINTED)


@pytest.mark.django_db(transaction=True)
def test_a_team_goes_on_as_large_as_it_fits_down_to_a_size_still_read_then_loses_its_last_words(
    page: Page, live_server
):
    """(the maintainer, 2026-11-30) More letters where they stay readable, no ellipsis on the kit."""
    _trainer_in_its_menu(page, live_server)
    fitted = page.evaluate(
        """() => { const g = document.createElement('canvas').getContext('2d');
            return ['UBT', 'Sundaybike', 'Alatau Racing Team', 'Velosportclubalmatyregion'].map(name => {
                const [word, px] = fitTeam(g, name); g.font = TEAM_WEIGHT + ' ' + px + 'px ' + TEAM_FACE;
                return [word, px, g.measureText(word).width <= TEAM_WIDTH]; }); }"""
    )
    short, ten, words, one = fitted
    assert short == ["UBT", 40, True], fitted
    assert ten[0] == "Sundaybike" and 24 < ten[1] < 40 and ten[2], fitted
    # whole words where it is cut, a single word by its letters, never below the smallest size, no mark on the kit
    assert words == ["Alatau Racing", 24, True], fitted
    assert one[0].startswith("Velosport") and one[0] != "Velosportclubalmatyregion" and one[1:] == [24, True], fitted
    assert not any("\u2026" in word for word, _, _ in fitted), fitted


@pytest.mark.django_db(transaction=True)
def test_a_team_too_long_to_go_on_whole_is_told_to_write_a_shorter_one(page: Page, live_server):
    _trainer_in_its_menu(page, live_server, lang="ru")
    page.evaluate(_WITH_TEAM, "Alatau Racing Team")
    page.evaluate("pickKit('aybar', 'male')")
    assert "Alatau Racing" in page.evaluate(_PAINTED)
    hint = page.locator("#kitTeamLink")
    expect(hint).to_have_text(page.evaluate("t('kit.teamCut')"))
    expect(hint).to_have_attribute("href", "/ru/accounts/profile/edit/")
    # the short name written in the profile goes on whole, and the hint goes
    page.evaluate(
        """() => { const get = Site.get;
            Site.get = async path => path === '/me' ? Object.assign({}, Records.me, { team: 'ART' }) : get(path);
            document.dispatchEvent(new Event('visibilitychange')); }"""
    )
    expect(page.locator("#kitTeamHint")).to_be_hidden()
    assert "ART" in page.evaluate(_PAINTED)
