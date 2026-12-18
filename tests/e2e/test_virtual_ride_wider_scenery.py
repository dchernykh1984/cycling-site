"""The desktop app's wider scenery (FR-DSK-074): what it adds past the web's band never moves the web's world.

The app sets `appHooks.wide` from its quality preset; the web's page is built here with it set by hand, as the app's
high preset would, and compared with the web's own world of the same day.
"""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride_fairyland import _page

# a world built with the scenery `wide` times as far: its plants and trunks where they stand, its animals, its stars
_BUILT = """([id, seed, wide]) => {
    appHooks.wide = wide;
    const w = buildWorld(ROUTES.find(x => x.id === id), seed), M = new THREE.Matrix4(), at = [], near = [];
    scenery.traverse(o => {
      if (!o.isInstancedMesh || !['plants', 'trunks'].includes(o.name)) return;
      for (let i = 0; i < o.count; i++) {
        o.getMatrixAt(i, M);
        const x = M.elements[12], z = M.elements[14];
        const spot = o.name + ':' + Math.round(x * 100) + ',' + Math.round(z * 100);
        at.push(spot);
        if (o.name === 'trunks' && routeGap(w.T, x, z) < 150) near.push(spot);
      }
    });
    appHooks.wide = 1;
    const fair = w.fair;
    return {
      at: [...new Set(at)], near: [...new Set(near)].sort(),
      animals: fair ? fair.animals.map(a => a.kind + Math.round(a.s)).join() : '',
      eggs: fair && fair.eggs ? fair.eggs.places.map(p => Math.round(p.s)).join() : '',
    };
}"""


@pytest.mark.django_db(transaction=True)
def test_the_app_s_wider_scenery_leaves_the_day_s_world_as_every_rider_has_it(page: Page, live_server):
    # (review, 2026-12-19) the plants added past a band drew their numbers from the day's own stream: the bands after
    # them, the animals and the stars on the app's high were another world than a web rider's of the same day; and a
    # real map's wood by the road had up to twice the web's trees
    _page(page, live_server)
    for route, seed in (("around-the-world", 5), ("dragon-volcano", 2), ("kosmostantsiya", 1), ("medeu", 1)):
        web, app = (page.evaluate(_BUILT, [route, seed, wide]) for wide in (1, 4))
        assert app["animals"] == web["animals"] and app["eggs"] == web["eggs"], route
        assert set(web["at"]) <= set(app["at"]), (route, len(set(web["at"]) - set(app["at"])))
        assert len(app["at"]) > len(web["at"]), route  # and more past the band
        if route in ("kosmostantsiya", "medeu"):  # a real map's wood by the road: the web's trees, no more
            assert app["near"] == web["near"], route
