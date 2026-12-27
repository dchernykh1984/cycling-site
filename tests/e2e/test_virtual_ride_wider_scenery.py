"""The desktop app's wider scenery (FR-DSK-074): what it adds past the web's band never moves the web's world.

The app sets `appHooks.wide` from its quality preset; the web's page is built here with it set by hand, as the app's
high preset would, and compared with the web's own world of the same day.
"""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride_fairyland import _page

pytestmark = pytest.mark.scenes

# a world built with the scenery `wide` times as far: its plants and trunks where they stand, its animals, its stars
_BUILT = """async ([id, seed, wide]) => {
    const r = ROUTES.find(x => x.id === id); await surroundingsOf(r); appHooks.wide = wide;
    const w = buildWorld(r, seed), M = new THREE.Matrix4(), at = [], near = [];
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
      // where each animal is and how it walks: one kept off a far house walked a shorter circle
      animals: fair ? fair.animals.map(a => [
        a.kind, a.move, Math.round(a.s), Math.round(a.x * 100), Math.round(a.z * 100),
        Math.round((a.r || 0) * 100), Math.round((a.len || 0) * 100),
      ].join(':')).join() : '',
      eggs: fair && fair.eggs ? fair.eggs.places.map(p => Math.round(p.x * 100) + ':' + Math.round(p.z * 100)).join()
        : '',
      stars: fair && fair.stars ? fair.stars.list.map(p => Math.round(p.s * 100)).join() : '',
    };
}"""


@pytest.mark.django_db(transaction=True)
def test_the_app_s_wider_scenery_leaves_the_day_s_world_as_every_rider_has_it(page: Page, live_server):
    # (review, 2026-12-19) the plants added past a band drew their numbers from the day's own stream: the bands after
    # them, the animals and the stars on the app's high were another world than a web rider's of the same day; and a
    # real map's wood by the road had up to twice the web's trees
    _page(page, live_server)
    kids = page.evaluate("ROUTES.filter(r => r.biomes).map(r => r.id)")
    # every kids' route on five days -- dragon-volcano's fourth moved 15 of its 81 dragons once (review, 2026-12-19)
    for route, seed in [(r, s) for r in kids for s in range(1, 6)] + [("kosmostantsiya", 1), ("medeu", 1)]:
        web, app = (page.evaluate(_BUILT, [route, seed, wide]) for wide in (1, 4))
        assert [app["animals"], app["eggs"], app["stars"]] == [web["animals"], web["eggs"], web["stars"]], (route, seed)
        assert set(web["at"]) <= set(app["at"]), (route, seed, len(set(web["at"]) - set(app["at"])))
        assert len(app["at"]) > len(web["at"]), (route, seed)  # and more past the band
        if route in ("kosmostantsiya", "medeu"):  # a real map's wood by the road: the web's trees, no more
            assert app["near"] == web["near"], route
