"""A street two routes of a map ride is one street, drawn the same on both (scripts/virtual_ride/same_places.py; the
maintainer, 2026-12-26): its houses and its ground; and the road that goes on from it where one of them turns off."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride_dual_road import _built

pytestmark = pytest.mark.scenes


def _houses(page: Page, live_server, route: str) -> dict:
    """The corners of a route's houses, by their place, and each one's colour; a corner of two houses is left out"""
    _built(page, live_server, route)
    return page.evaluate("""() => {
      const at = new Map(), c = new THREE.Color();
      scenery.children.filter(m => m.material === osmMat).forEach(({ geometry: { attributes: g } }) => {
        for (let i = 0; i < g.position.count; i++) {
          const place = [g.position.getX(i), g.position.getZ(i)].map(v => v.toFixed(1)).join(' ');
          at.set(place, (at.get(place) || new Set()).add(c.fromBufferAttribute(g.color, i).getHexString()));
        }
      });
      return Object.fromEntries([...at].filter(([, of]) => of.size === 1).map(([place, of]) => [place, [...of][0]]));
    }""")


@pytest.mark.django_db(transaction=True)
def test_a_house_has_one_colour_on_every_route_that_passes_it(page: Page, live_server):
    # by its number in a route's list it was cream on the Central loop and grey on Granfondo
    center, granfondo = (_houses(page, live_server, route) for route in ("center", "granfondo"))
    both = center.keys() & granfondo.keys()
    assert len(both) > 300, (len(center), len(granfondo), len(both))
    assert [place for place in both if center[place] != granfondo[place]] == []
    assert len({center[place] for place in both}) > 3  # not all alike


@pytest.mark.django_db(transaction=True)
def test_a_wide_shed_s_roof_is_the_flatter(page: Page, live_server):
    # as steep as a house's, one 40 m across stood by the Eastern Bypass as a grey pyramid over its 3 m walls
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof pitchedRoof === 'function'")
    shed, house = page.evaluate("""() => [[60, 40], [14, 9]].map(([x, z]) => {
      const up = []; pitchedRoof([[0, 0], [x, 0], [x, z], [0, z]], x * z, 3, p => up.push(p[1]));
      return Math.max(...up) - 3;
    })""")
    assert 3 < shed <= 3.5 and house == pytest.approx(2.16, abs=0.05), (shed, house)


@pytest.mark.django_db(transaction=True)
def test_a_route_has_a_shared_street_s_ground_along_it_and_its_map_s_elsewhere(page: Page, live_server):
    # Medeu goes out and back along Dostyk, which Shirokaya Shchel rides down; a route whose ground is told of on a
    # shared street alone has its map's elsewhere
    look = """places => {
      const own = landColour(T, T.route.land);
      return places.map(s => [own.on(s), own.side(s, '#ff0000').getHexString()]);
    }"""
    _built(page, live_server, "medeu")
    out, back = page.evaluate(look, [1000, 24000])
    _built(page, live_server, "shirokaya-shchel")
    assert page.evaluate(look, [32300, 31820]) == [out, back] and out[0] == back[0] == 1, (out, back)
    _built(page, live_server, "center")
    page.evaluate(
        "() => { T.route.land = { by: [[0, null], [3430, '#66713f', '#8a8672', '#938f86'], [4965, null]] }; }"
    )
    shared, elsewhere = page.evaluate(look, [4200, 1000])
    assert shared[0] == 1 and elsewhere == [0, "ff0000"], (shared, elsewhere)


@pytest.mark.django_db(transaction=True)
def test_a_road_going_on_crosses_a_cutting_on_a_deck_between_two_parapets(page: Page, live_server):
    # Dostyk, on past where Shirokaya Shchel turns onto Al-Farabi's slip road: its pavement hung over the cutting
    _built(page, live_server, "shirokaya-shchel")
    decks = page.evaluate("""() => {
      const ray = new THREE.Raycaster(), solid = scenery.children.filter(m => m.name === 'structures'), out = [];
      T.onwardLines.forEach(l => (l.deck || []).forEach((on, i) => {
        if (!on || !l.deck[i - 1] || !l.deck[i + 1]) return;
        const [a, p, b] = [i - 1, i, i + 1].map(j => l.q[j]), L = Math.hypot(b.x - a.x, b.z - a.z);
        const from = new THREE.Vector3(p.x, l.ys[i] + .6, p.z);
        out.push([1, -1].map(k => {
          ray.set(from, new THREE.Vector3(-(b.z - a.z) / L * k, 0, (b.x - a.x) / L * k));
          const hit = ray.intersectObjects(solid, false)[0]; return hit ? hit.distance - l.r.w / 2 : null;
        }));
      }));
      return out;
    }""")
    assert len(decks) > 2, decks
    assert all(off is not None and -0.2 < off < 0.6 for deck in decks for off in deck), decks
