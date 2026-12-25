"""The sights by a route's road (objects/)."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _STILL, _trainer_in_its_menu


@pytest.mark.django_db(transaction=True)
def test_a_quiet_sight_is_drawn_and_told_nobody_of(page: Page, live_server):
    """A billboard, a bridge by a greater sight ("quiet"): it stands by the road, and neither the route's card, nor the
    map in the corner, nor the ride says a word of it -- on every route of its map, or on those it names alone."""
    _trainer_in_its_menu(page, live_server, lang="en")
    page.evaluate("() => { pickRoute('center'); settings.mode = 'free'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    seen = page.evaluate(
        f"""() => {{
            phase = 'race'; paused = true;
            const {{ T, lms }} = world, shown = lms.filter(l => l.dist <= 700 && !l.of), lm = shown[0];
            const own = LANDMARKS.find(l => l.lat === lm.lat && l.lon === lm.lon && l.name === lm.name);
            const g = $('#mini').getContext('2d'), fill = g.fillRect, sight = rideHooks.sight;
            const look = quiet => {{
                own.quiet = quiet; lms.forEach(l => {{ if (l.lat === lm.lat && l.lon === lm.lon) l.quiet = quiet; }});
                const told = new Set(); let marks = 0;
                g.fillRect = (...a) => {{ marks++; fill.apply(g, a); }}; drawMini(); g.fillRect = fill;
                rideHooks.sight = l => told.add(l.name); lms.forEach(l => {{ l.done = false; }});
                for (let s = 0; s < T.L; s += 20) {{ me.s = s; stepRide(1 / 60, {_STILL}, 0); }}
                rideHooks.sight = sight; renderMenu();
                const card = document.querySelector('#routes .route[aria-pressed=true]');
                return [card.textContent.includes(lm.name), told.has(lm.name), marks];
            }};
            const drawn = scenery.children.some(o => o.isGroup && o.position.x === lm.x && o.position.z === lm.z);
            const plain = look(undefined), quiet = look(true), here = look(['center']), there = look(['medeu']);
            return {{ drawn, plain, quiet, here, there }};
        }}"""
    )
    in_card, in_ride, marks = seen["plain"]
    assert in_card and in_ride and seen["drawn"], seen
    assert seen["quiet"] == seen["here"] == [False, False, marks - 1], seen
    assert seen["there"] == seen["plain"], seen
