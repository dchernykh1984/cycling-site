"""The sights of the routes round Almaty (#741, objects/): the devil by the checkpoint that ends Ushkonyr's road and the
gate beside him, the filling station the city's cyclists meet at, its footbridges by their kinds, and a sight that is
drawn and told nobody of."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _STILL, _trainer_in_its_menu

# lowOver(T, o): what of o hangs over the route's road under the 4.5 m a lorry takes, or stands within half a metre of
# its edge
OPENED = """() => {
  if (!scene) { // a browser without 3D still builds the scene
    scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
  }
  window.lowOver = (T, o) => {
    const v = new THREE.Vector3(), a = new THREE.Vector3(), b = new THREE.Vector3(); let low = null;
    o.updateMatrixWorld(true);
    o.traverse(m => {
      const g = m.geometry, p = g && g.attributes.position, count = p ? (g.index || p).count : 0;
      const corner = (i, to) => to.fromBufferAttribute(p, g.index ? g.index.getX(i) : i).applyMatrix4(m.matrixWorld);
      // along each side of its triangles, a metre at a step: a deck that is one long bar has no corner over the road
      for (let i = 0; !low && i < count; i++) {
        corner(i, a); corner(i % 3 === 2 ? i - 2 : i + 1, b);
        for (let j = 0, steps = Math.ceil(a.distanceTo(b)); !low && j < steps; j++) {
          v.lerpVectors(a, b, j / steps);
          const n = routeNearest(T, v.x, v.z), up = v.y - n.y;
          if (n.d < halfAt(T, n.s) + .5 && up < 4.5) low = up.toFixed(1) + ' m up, ' + n.d.toFixed(1) + ' m aside';
        }
      }
    });
    return low;
  };
}"""

# Every route that passes a sight of the type, built with what stands round it, and what a check finds wrong with that
# sight: `check` is the body of a function of (T, lm, G, out) -- lm the sight's data, G its group as drawn, out the
# faults, a list to push to; it returns false of a sight that is not what it checks.
SIGHTS = """async ([type, check]) => {
  const f = new Function('T', 'lm', 'G', 'out', check), out = [], passed = [];
  for (const r of ROUTES) {
    if (!nearLandmarks(buildTrack(r)).some(l => l.type === type)) continue;
    await surroundingsOf(r);
    const { T, lms } = buildWorld(r);
    scenery.updateMatrixWorld(true);
    lms.filter(l => l.type === type && !l.of).forEach(lm => {
      const G = scenery.children.find(o => o.isGroup && o.position.x === lm.x && o.position.z === lm.z), faults = [];
      if (!G) faults.push('not drawn'); else if (f(T, lm, G, faults) !== false) passed.push(r.id);
      faults.forEach(x => out.push(r.id + ', ' + lm.name + ': ' + x));
    });
  }
  return [passed, out];
}"""


def _opened(page: Page, live_server) -> None:
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    page.evaluate(OPENED)


def _check(page: Page, live_server, type_: str, check: str) -> None:
    _opened(page, live_server)
    passed, faults = page.evaluate(SIGHTS, [type_, check])
    assert not faults, faults
    assert passed, "no route has what this checks"


@pytest.mark.django_db(transaction=True)
def test_a_footbridge_of_every_kind_goes_over_the_road_and_leaves_it_free(page: Page, live_server):
    """A bridge of the route's own (route.over) and one that is a sight are drawn by one figure: at the places of
    Granfondo's four footbridges, each kind both ways."""
    _opened(page, live_server)
    drawn, faults = page.evaluate(
        """() => {
        const r = ROUTES.find(r => r.id === 'granfondo'), plain = r.over, W = r.width, track = buildTrack(r);
        const out = [], drawn = {};
        const check = (T, o, what) => {
          const low = lowOver(T, o), mid = new THREE.Box3().setFromObject(o).getCenter(new THREE.Vector3());
          drawn[what] = (drawn[what] || 0) + 1;
          if (low) out.push(what + ': ' + low);
          if (routeNearest(T, mid.x, mid.z).d > W) out.push(what + ': not over the road');
        };
        // a mast stands beside the road: how far along its bridge the last place before the road is
        const beside = b => {
          const q = along(b.pts.map(p => xzOf(track, p)), 1);
          return Math.max(0, q.findIndex(p => routeNearest(track, p.x, p.z).d < W / 2 + 2) - 1) / (q.length - 1);
        };
        for (const kind of Object.keys(FOOTBRIDGES)) {
          r.over = plain.map(b => ({ ...b, kind, mast: beside(b) }));
          const { T } = buildWorld(r);
          const own = []; scenery.traverse(o => { if (o.name === 'footbridge') own.push(o); });
          own.forEach(o => check(T, o, kind + ", the route's"));
          r.over.forEach(b => {
            const { x, z } = xzOf(T, b.pts[0]), sight = { ...b, type: 'footbridge', x, z };
            check(T, addLandmark(new THREE.Group(), sight, T, null, null), kind + ', a sight');
          });
        }
        r.over = plain;
        return [drawn, out];
    }"""
    )
    assert not faults, faults
    kinds = [f"{kind}, {what}" for kind in ("arch", "bow", "cable", "truss") for what in ("a sight", "the route's")]
    assert drawn == dict.fromkeys(kinds, 4), drawn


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
