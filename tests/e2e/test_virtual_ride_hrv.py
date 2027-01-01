"""Record HRV on the virtual ride: the box, the RR intervals read from a strap, and the ride saved with them."""

import json

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _PHONE_FRAME, _SIDEWAYS, _trainer_in_its_menu, came_to_its_menu


@pytest.mark.django_db(transaction=True)
def test_the_hrv_box_is_kept_and_the_strap_s_rr_intervals_go_with_the_ride(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("label:has(#hrvOn)")).to_have_text(page.evaluate("t('bt.hrv')"))
    expect(page.locator("#hrvHint")).to_have_text(page.evaluate("t('bt.hrvHint')"))
    page.check("#hrvOn")
    assert json.loads(page.evaluate("localStorage.getItem('virtual-ride:settings')"))["hrv"] is True
    # a heart rate measurement's RR intervals, in 1/1024 s: after a one-byte pulse; after a two-byte pulse and the
    # energy spent; and none when its flags say there are none
    parsed = page.evaluate(
        """() => [
            [0x10, 72, 0x00, 0x04, 0x33, 0x03],
            [0x19, 72, 0, 5, 0, 0x00, 0x04],
            [0x00, 72],
        ].map(bytes => { const strap = new BLEDev({ name: 'strap' });
            strap.onHR(new DataView(new Uint8Array(bytes).buffer)); return strap.rrQ; })"""
    )
    assert parsed == [[1000, 800], [1000], []], parsed
    # the ride keeps those a heart beats in, only with the box on
    kept = page.evaluate(
        """() => {
            const real = Sensors.takeRR; Sensors.takeRR = () => [800, 100, 900, 3000];
            const on = { rr: [] }; keepRR(on, readInput().rr);
            settings.hrv = false; const off = { rr: [] }; keepRR(off, readInput().rr); settings.hrv = true;
            Sensors.takeRR = real;
            return [on.rr, off.rr];
        }"""
    )
    assert kept == [[800, 900], []], kept
    # what the strap sent in the menu, the countdown or a pause is let go each frame, not kept for the ride's first
    # second
    left = page.evaluate(
        """() => {
            // shaped as a device: online, its pulse just sent (Sensors.sending)
            const strap = { hrV: 70, rrQ: [700, 710], roles: new Set(['hr']), status: 'online' };
            strap.at = { h: performance.now() };
            const live = Sensors.live; Sensors.live = role => role === 'hr' ? [strap] : [];
            frame(performance.now() + 16);
            Sensors.live = live;
            return strap.rrQ;
        }"""
    )
    assert left == [], left
    # and the saved ride carries them with its track
    body = page.evaluate(
        """async () => {
            let sent; Records.synced = true; Site.post = async (path, b) => { sent = b; return new Promise(() => {}); };
            me = { track: [[0, 43.24, 76.93, 832, 0, 8, 200, 88, 140], [1, 43.24, 76.93, 832, 8, 8, 200, 88, 141]],
                rr: [812, 805], stats: { maxHR: 141 } };
            Records.push({ route: 'center', time: 2, dist: 0.016 }, []);
            return sent;
        }"""
    )
    assert body["rr"] == [812, 805] and len(body["track"]) == 2, body


# A strap connected and sending its pulse, 140 bpm, a measurement a second: with RR intervals in each, or with none
# (flags 0, as the maintainer's HRM-Pro Plus sent them over Bluetooth, 2026-11-29)
_STRAP = """withRR => {
    const strap = new BLEDev({ name: 'strap' }); strap.roles.add('hr'); strap.status = 'online';
    Sensors.devs.push(strap);
    const bytes = withRR ? [0x10, 140, 0x6E, 0x01] : [0x00, 140];
    window.beat = () => strap.onHR(new DataView(new Uint8Array(bytes).buffer));
}"""
# the strap sends `seconds` of pulse, a frame drawn a second
_BEATS = "seconds => { for (let i = 0; i < seconds; i++) { beat(); drawFrame(1000); } }"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["en", "kk"])
def test_a_strap_sending_no_rr_intervals_is_said_under_the_hrv_box(page: Page, live_server, lang):
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang=lang)  # Kazakh: the longest words
    page.check("#hrvOn")
    page.evaluate(_STRAP, False)
    warn = page.locator("#hrvWarn")
    page.evaluate(_BEATS, 10)
    expect(warn).to_be_hidden()  # a few seconds of pulse say nothing yet
    page.evaluate(_BEATS, 11)
    expect(warn).to_be_visible()
    expect(warn).to_have_text(page.evaluate("t('bt.noRR')"))
    wide, room, sticking_out = page.evaluate(_SIDEWAYS)
    assert wide <= room and not sticking_out, (wide, room, sticking_out)
    # "Record HRV" off: nothing to warn of
    page.uncheck("#hrvOn")
    page.evaluate("drawFrame(16)")
    expect(warn).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_strap_sending_rr_intervals_gets_no_warning(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.check("#hrvOn")
    page.evaluate(_STRAP, True)
    page.evaluate(_BEATS, 30)
    expect(page.locator("#hrvWarn")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_ride_with_hrv_on_and_a_strap_sending_no_rr_intervals_says_so_once(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    page.check("#hrvOn")
    page.evaluate(_STRAP, False)
    page.evaluate("() => { settings.mode = 'race'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    # every toast the ride says, sights and all: the warning among them once
    page.evaluate(
        "() => { window.said = []; const real = toast; toast = (text, d) => { said.push(text); real(text, d); }; }"
    )
    page.evaluate(_BEATS, 40)
    told = page.evaluate("said.filter(text => text === t('bt.noRRRide')).length")
    assert told == 1, page.evaluate("said")


@pytest.mark.django_db(transaction=True)
def test_a_strap_back_from_silence_is_given_its_20_s_again(page: Page, live_server):
    """Silent half a minute -- off the chest, asleep -- the strap's first measurements back carry no RR yet: that is
    no strap sending none."""
    _trainer_in_its_menu(page, live_server)
    page.check("#hrvOn")
    page.evaluate(_STRAP, True)
    page.evaluate(_BEATS, 25)
    page.evaluate("() => { for (let i = 0; i < 30; i++) drawFrame(1000); }")  # silent
    page.evaluate(
        "() => { const strap = Sensors.devs.at(-1), dv = new DataView(new Uint8Array([0x00, 140]).buffer);"
        " window.beat = () => strap.onHR(dv); }"
    )
    warn = page.locator("#hrvWarn")
    page.evaluate(_BEATS, 5)
    expect(warn).to_be_hidden()
    page.evaluate(_BEATS, 17)
    expect(warn).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_a_bluetooth_strap_s_pulse_no_heart_beats_at_is_not_taken_nor_its_rr_intervals(page: Page, live_server):
    """(the maintainer's ride of 2026-12-12: 1-2 bpm for a second every two minutes) The pulse before stands, and what
    such a measurement says of the beats is as little to trust; a trainer's own pulse field the same."""
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_STRAP, True)
    read = page.evaluate(
        """() => { const strap = Sensors.devs[0];
            const said = bytes => strap.onHR(new DataView(new Uint8Array(bytes).buffer));
            beat(); const first = [strap.hrV, strap.rrQ.length];
            said([0x10, 2, 0x6E, 0x01]); const glitch = [strap.hrV, strap.rrQ.length];
            said([0x10, 0, 0x6E, 0x01]); const off = strap.hrV; // off the chest: its 0 is taken
            return [first, glitch, off, aPulse(24), aPulse(25)]; }"""
    )
    assert read == [[140, 1], [140, 1], 0, False, True], read


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["en", "kk"])
def test_one_who_never_gave_their_maximum_heart_rate_is_asked_for_it_while_a_strap_is_on(page: Page, live_server, lang):
    """(the maintainer, 2026-12-26) the zones were worked out from 185, and nobody was told."""
    page.set_viewport_size(_PHONE_FRAME)
    _trainer_in_its_menu(page, live_server, lang=lang)
    field, ask = page.locator("#hrmax"), page.locator("#hrmaxAsk")
    assumed = page.evaluate("String(HRMAX_ASSUMED)")
    expect(field).to_have_value("")
    expect(field).to_have_attribute("placeholder", assumed)
    expect(page.locator("#hrmaxHint")).to_contain_text(assumed)
    expect(ask).to_be_hidden()  # no strap: the field's own words are enough
    page.evaluate(_STRAP, True)
    page.evaluate(_BEATS, 1)
    expect(ask).to_be_visible()
    expect(ask).to_contain_text(assumed)
    wide, room, sticking_out = page.evaluate(_SIDEWAYS)
    assert wide <= room and not sticking_out, (wide, room, sticking_out)
    # its words lead to the field, which stands among the rider's own (#786), their section folded or not
    page.click("#hRider button")
    expect(field).to_be_hidden()
    ask.locator("a").click()
    expect(field).to_be_focused()
    expect(field).to_be_in_viewport(ratio=1)
    # one whose maximum is the very number assumed gives it as anyone does, and is asked no more, the next visit too
    field.fill(assumed)
    field.dispatch_event("change")
    page.evaluate(_BEATS, 1)
    expect(ask).to_be_hidden()
    page.reload()
    came_to_its_menu(page)
    expect(field).to_have_value(assumed)
    page.evaluate(_STRAP, True)
    page.evaluate(_BEATS, 1)
    expect(ask).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_maximum_heart_rate_given_before_the_page_asked_is_kept_as_given(page: Page, live_server):
    page.add_init_script("localStorage.setItem('virtual-ride:settings', JSON.stringify({ hrmax: 172 }))")
    _trainer_in_its_menu(page, live_server)
    expect(page.locator("#hrmax")).to_have_value("172")
    page.evaluate(_STRAP, True)
    page.evaluate(_BEATS, 1)
    expect(page.locator("#hrmaxAsk")).to_be_hidden()
    assert page.evaluate("hrZone(172 * .85)") == 4


@pytest.mark.django_db(transaction=True)
def test_a_maximum_heart_rate_past_its_bounds_shows_the_one_the_zones_go_by(page: Page, live_server):
    """(#766 review) The field kept 300 while the zones were worked out from 230."""
    _trainer_in_its_menu(page, live_server)
    field = page.locator("#hrmax")
    for typed, held in (("300", "230"), ("50", "120"), ("0", "120"), ("172", "172"), ("", "")):
        field.fill(typed)
        field.dispatch_event("change")
        expect(field).to_have_value(held)
        assert page.evaluate("String(settings.hrmax)") == (held or page.evaluate("String(HRMAX_ASSUMED)"))
