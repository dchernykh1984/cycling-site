"""A real map's sky (js/clouds.js; the maintainer, 2026-12-06): Almaty's routes and its region's carry cumulus,
altocumulus and cirrus at the heights they keep, one sky a day (2026-12-08), none on the road, and on the mountain road
some at its own height, ridden past; the other maps keep their own skies."""

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _surroundings

pytestmark = pytest.mark.scenes

# a browser without 3D builds the scene all the same
_SCENE = """() => {
  // a route's world under the sky of day d (days since 1970, UTC) as a ride that day draws it: every sky a rider sees
  // is a day's (review, 2026-12-08), none the route's own of no day
  window.onDay = (r, d = 20600) => {
    const was = fairySiteNow; fairySiteNow = () => d * 86400e3 + 3600e3;
    try { return buildWorld(r, rideSeed(r)); } finally { fairySiteNow = was; }
  };
  if (scene) return;
  scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
}"""
_ALMATY = "['almaty', 'almaty-region']"


def _page(page: Page, live_server) -> None:
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    page.evaluate(_SCENE)
    _surroundings(page)


@pytest.mark.django_db(transaction=True)
def test_almaty_s_routes_carry_cumulus_altocumulus_and_cirrus_at_the_heights_they_keep(page: Page, live_server):
    # the heights over the sea: a cumulus's flat base at the July air's condensation level over Almaty, 2.40-3.16 km;
    # altocumulus within WMO's middle level, 2-7 km; cirrus within its high one, 5-13 km
    _page(page, live_server)
    seen = page.evaluate(
        f"""() => ROUTES.filter(r => {_ALMATY}.includes(r.city)).map(r => {{
          const sky = onDay(r).sky, by = k => sky.filter(c => c.kind === k);
          const within = (k, lo, hi) => by(k).length > 0 && by(k).every(c => c.y >= lo && c.y <= hi);
          const cu = within('cumulus', 2400, 3160), ac = within('altocumulus', 2000, 7000);
          return [r.id, cu, ac, within('cirrus', 5000, 13000)];
        }})"""
    )
    assert len(seen) >= 8 and all(all(flags) for _, *flags in seen), seen  # a new route of the two maps among them


@pytest.mark.django_db(transaction=True)
def test_a_route_s_sky_is_one_a_day_another_the_next_and_no_other_map_has_one(page: Page, live_server):
    # (the maintainer, 2026-12-08) drawn anew each day as a kids' map's world: the same all day on every page -- a ride
    # together's riders see one sky -- and another the next; the kids' map has clouds of its own, the other cities none
    _page(page, live_server)
    seen = page.evaluate(
        f"""() => {{
          const r = ROUTES.find(r => r.id === 'center'), was = fairySiteNow;
          const on = d => {{ fairySiteNow = () => d * 86400e3 + 3600e3; return rideSeed(r); }};
          const day = on(20600), again = on(20600), next = on(20601); fairySiteNow = was;
          const sky = s => JSON.stringify(buildWorld(r, s).sky);
          const once = sky(day), twice = sky(again), tomorrow = sky(next), kept = world.seed === next;
          const kids = buildWorld(ROUTES.find(r => r.city === 'fairyland'), 1).sky;
          const others = CITIES.filter(c => !{_ALMATY}.includes(c.id)).map(c => c.sky);
          const none = kids === null && others.length > 0 && others.every(s => s === null);
          return [day === again && once === twice, once !== tomorrow, once.length > 100, kept, none];
        }}"""
    )
    assert seen == [True, True, True, True, True], seen


@pytest.mark.django_db(transaction=True)
def test_no_cloud_lies_on_the_road_and_the_mountain_road_rides_past_some_at_its_own_height(page: Page, live_server):
    # ridden past, not through: no part of a cloud within 700 m of the road, a rider 3 m over it -- 90-400 m off, they
    # were grey faceted boulders from the saddle (review, 2026-12-06); the Cosmostation road climbs to 3.3 km, among
    # the cumulus's bases, and passes some within 3.5 km
    _page(page, live_server)
    seen = page.evaluate(
        f"""() => ROUTES.filter(r => {_ALMATY}.includes(r.city)).flatMap(r => (r.id === 'kosmostantsiya'
          ? [20600, 20601, 20602] : [20600]).map(day => {{
          const w = onDay(r, day), T = w.T, v = new THREE.Vector3(), o = {{}}, cells = new Map(), K = 1000;
          // every stretch of the road, 20 m apart, in squares of a kilometre: a serpentine's stretch above or below
          // counts as well as the nearest one along it (review, 2026-12-06)
          for (let s = 0; s < T.L; s += 20) {{
            sampleAt(T, s, o);
            const k = Math.floor(o.x / K) + ',' + Math.floor(o.z / K);
            if (!cells.has(k)) cells.set(k, []);
            cells.get(k).push([o.x, o.y, o.z]);
          }}
          let nearest = Infinity;
          scenery.traverse(m => {{
            if (m.name !== 'sky') return;
            const pos = m.geometry.attributes.position;
            for (let i = 0; i < pos.count; i++) {{
              v.fromBufferAttribute(pos, i);
              if (v.y > T.maxY + 700) continue; // over the road's highest point by more than the margin
              const cx = Math.floor(v.x / K), cz = Math.floor(v.z / K);
              for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) {{
                (cells.get((cx + a) + ',' + (cz + b)) || []).forEach(([x, y, z]) => {{
                  nearest = Math.min(nearest, Math.hypot(x - v.x, z - v.z, Math.max(0, y - v.y, v.y - y - 3)));
                }});
              }}
            }}
          }});
          let past = 0;
          w.sky.filter(c => c.kind === 'cumulus').forEach(c => {{
            for (let s = 0; s < T.L; s += 100) {{
              sampleAt(T, s, o);
              if (o.y >= c.y && o.y <= c.y + c.h && Math.hypot(o.x - c.x, o.z - c.z) < 3500) {{ past++; break; }}
            }}
          }});
          return [r.id, Math.round(nearest), past];
        }}))"""
    )
    assert all(nearest >= 700 for _, nearest, _ in seen), seen
    cosmos = [past for r, _, past in seen if r == "kosmostantsiya"]
    assert len(cosmos) == 3 and min(cosmos) >= 3, seen  # every day's sky, not one of none


@pytest.mark.django_db(transaction=True)
def test_a_towering_cumulus_is_domes_stacked_its_crown_bulges_not_a_smooth_core(page: Page, live_server):
    # one core 5.5 times taller than wide, a tower stood as a cigar with balls stuck on it (review, 2026-12-06): no part
    # of any cumulus is more than 1.6 times taller than it is wide, and each one's top is a bulge, no smooth core's end
    _page(page, live_server)
    seen = page.evaluate(
        f"""() => ROUTES.filter(r => {_ALMATY}.includes(r.city)).map(r => {{
          const cu = onDay(r).sky.filter(c => c.kind === 'cumulus');
          const tall = Math.max(...cu.flatMap(c => c.puffs.map(([, , , rx, ry, rz]) => ry / Math.max(rx, rz))));
          const top = (c, role) => Math.max(...c.puffs.filter(p => p[6] === role).map(p => p[1] + p[4]));
          const smooth = cu.filter(c => top(c, 'core') >= top(c, 'bulge')).length;
          return [r.id, +tall.toFixed(2), cu.filter(c => c.tower).length, smooth];
        }})"""
    )
    assert all(tall <= 1.6 and smooth == 0 for _, tall, _, smooth in seen), seen
    assert sum(towers for _, _, towers, _ in seen) >= 4, seen


@pytest.mark.django_db(transaction=True)
def test_no_cumulus_stands_mostly_inside_a_mountain(page: Page, live_server):
    # checked by its middle alone, a tower stood up to 1.7 km into the range (review, 2026-12-06): no cumulus has more
    # than half its puffs' middles under the land
    _page(page, live_server)
    seen = page.evaluate(
        f"""() => ROUTES.filter(r => {_ALMATY}.includes(r.city)).map(r => {{
          const w = onDay(r), T = w.T, land = (x, z) => reliefAt(T, x, z) ?? terrainH(T, x, z);
          const under = c => c.puffs.filter(p => land(p[0], p[2]) > p[1]).length / c.puffs.length;
          const buried = w.sky.filter(c => c.kind === 'cumulus').map(under);
          return [r.id, +Math.max(...buried).toFixed(2)];
        }})"""
    )
    assert all(worst <= 0.5 for _, worst in seen), seen


@pytest.mark.django_db(transaction=True)
def test_a_sky_of_some_kinds_alone_builds_with_those(page: Page, live_server):
    # a sky without cumulus stopped the world's build, no ride starting (review, 2026-12-06)
    _page(page, live_server)
    seen = page.evaluate(
        """() => {
          const r = ROUTES.find(r => r.id === 'center'), city = mapOf(r), sky = city.sky;
          city.sky = { cirrus: sky.cirrus };
          try { return [...new Set(onDay(r).sky.map(c => c.kind))]; } finally { city.sky = sky; }
        }"""
    )
    assert seen == ["cirrus"], seen


@pytest.mark.django_db(transaction=True)
def test_the_clouds_are_in_the_haze_the_range_behind_them_has(page: Page, live_server):
    # in the whole of the scene's haze, at 30 km a cloud showed 80 % of its colour and the range under it 31 % (review,
    # 2026-12-06): the clouds' materials take the far range's haze
    _page(page, live_server)
    keys = page.evaluate(
        """() => {
          onDay(ROUTES.find(r => r.id === 'center'));
          const keys = new Set();
          scenery.traverse(o => {
            if (o.name === 'sky' || o.name === 'cirrus') keys.add(o.material.customProgramCacheKey());
          });
          return [...keys];
        }"""
    )
    assert keys == ["far-range"], keys


@pytest.mark.django_db(transaction=True)
def test_cirrus_is_drawn_in_its_turn_by_distance_with_the_other_see_through_things(page: Page, live_server):
    # drawn last whatever its distance, a cirrus lay over a ghost rider and the racetrack's catch fence (review,
    # 2026-12-06)
    _page(page, live_server)
    orders = page.evaluate(
        """() => {
          onDay(ROUTES.find(r => r.id === 'sokol'));
          const orders = [];
          scenery.traverse(o => { if (o.name === 'cirrus') orders.push(o.renderOrder); });
          return orders;
        }"""
    )
    assert orders and set(orders) == {0}, orders


@pytest.mark.django_db(transaction=True)
def test_the_sky_is_drawn_in_pieces_and_only_those_in_view(page: Page, live_server):
    # one mesh, all of the sky was drawn every frame, 8-46 % of it in view (review, 2026-12-06): from the route's start
    # looking along it, only the pieces in the camera's view are drawn
    _page(page, live_server)
    seen = page.evaluate(
        """() => {
          const w = onDay(ROUTES.find(r => r.id === 'center')), o = sampleAt(w.T, 0, {});
          const cam = new THREE.PerspectiveCamera(98, 16 / 9, 1, 120000);
          cam.position.set(o.x, o.y + 1.5, o.z); cam.lookAt(o.x + o.tx, o.y + 1.5, o.z + o.tz); cam.updateMatrixWorld();
          const m4 = new THREE.Matrix4().multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse);
          const view = new THREE.Frustum().setFromProjectionMatrix(m4);
          let all = 0, drawn = 0, culled = true;
          scenery.traverse(m => {
            if (m.name !== 'sky') return;
            const n = m.geometry.index.count / 3; all += n; culled = culled && m.frustumCulled;
            if (view.intersectsObject(m)) drawn += n;
          });
          return [culled, all, drawn];
        }"""
    )
    culled, every, drawn = seen
    assert culled and 0 < drawn < every * 0.75, seen


@pytest.mark.django_db(transaction=True)
def test_on_any_day_no_cloud_covers_the_road_a_sight_or_the_rider_s_view_ahead(page: Page, live_server):
    # (the maintainer, 2026-12-08) one sky a day, and on each the road with its rider, every sight and the rider's view
    # down the road ahead clear of clouds: no cloud's box within 800 m of the road, a rider 3 m over it, or of a sight's
    # box, nor within 100 m of the line from 3 m over the road to the road up to 2 km on -- checked here on their own
    _page(page, live_server)
    seen = page.evaluate(
        f"""() => {{
          const bad = [], a = {{}}, b = {{}}, was = fairySiteNow;
          const apart = (c, q, m) => c.x1 + m < q.min.x || c.x0 - m > q.max.x || c.y1 + m < q.min.y
            || c.y0 - m > q.max.y || c.z1 + m < q.min.z || c.z0 - m > q.max.z;
          const through = (p, q, c, m) => {{
            const lo = [c.x0 - m, c.y0 - m, c.z0 - m], hi = [c.x1 + m, c.y1 + m, c.z1 + m];
            let t0 = 0, t1 = 1;
            for (let k = 0; k < 3; k++) {{
              const d = q[k] - p[k];
              if (Math.abs(d) < 1e-9) {{ if (p[k] < lo[k] || p[k] > hi[k]) return false; continue; }}
              let u = (lo[k] - p[k]) / d, v = (hi[k] - p[k]) / d;
              if (u > v) [u, v] = [v, u];
              t0 = Math.max(t0, u); t1 = Math.min(t1, v);
              if (t0 > t1) return false;
            }}
            return true;
          }};
          let runs = 0, skies = 0, sighted = 0;
          ROUTES.filter(r => {_ALMATY}.includes(r.city)).forEach(r => [20600, 20601, 20602].forEach(day => {{
            fairySiteNow = () => day * 86400e3 + 3600e3;
            const w = buildWorld(r, rideSeed(r)), T = w.T, boxes = w.sky.map(c => c.box);
            runs++; skies += boxes.length > 50 ? 1 : 0; sighted += w.sights.length ? 1 : 0;
            w.sights.forEach(q => boxes.forEach(c => {{ if (!apart(c, q, 800)) bad.push([r.id, day, 'sight']); }}));
            for (let s = 0; s < T.L; s += 50) {{
              sampleAt(T, s, a);
              const eye = [a.x, a.y + 3, a.z];
              const at = {{ min: {{ x: a.x, y: a.y, z: a.z }}, max: {{ x: a.x, y: a.y + 3, z: a.z }} }};
              boxes.forEach(c => {{ if (!apart(c, at, 800)) bad.push([r.id, day, 'road', s]); }});
              for (let d = 100; d <= 2000; d += 100) {{
                sampleAt(T, (s + d) % T.L, b);
                const ahead = [b.x, b.y, b.z];
                boxes.forEach(c => {{ if (through(eye, ahead, c, 100)) bad.push([r.id, day, 'view', s, d]); }});
              }}
            }}
          }}));
          fairySiteNow = was;
          return [runs, skies, sighted, bad.slice(0, 8)];
        }}"""
    )
    runs, skies, sighted, bad = seen
    # every route of the two maps a sky each day, most with sights to keep clear of; and nothing covered
    assert runs >= 24 and skies == runs and sighted * 2 >= runs and bad == [], seen


@pytest.mark.django_db(transaction=True)
def test_a_new_day_draws_the_sky_alone_again_the_land_and_all_on_it_kept(page: Page, live_server):
    # (review, 2026-12-08) the whole world built again for a new day cost a page left open the land, the buildings and
    # the trees of a route anew -- seconds on a phone, out of a ride together's countdown
    _page(page, live_server)
    seen = page.evaluate(
        """() => {
          const r = ROUTES.find(r => r.id === 'center'), w = buildWorld(r, 1), first = JSON.stringify(w.sky);
          const land = () => scenery.children.find(o => o.isMesh && o.geometry.type === 'PlaneGeometry');
          const rest = () => scenery.children.filter(o => o.name !== 'sky' && o.name !== 'cirrus').length;
          const kept = land(), others = rest();
          newSky(w, 2);
          const same = land() === kept && rest() === others;
          const day2 = JSON.stringify(w.sky), fresh = JSON.stringify(buildWorld(r, 2).sky);
          return [same, day2 !== first, day2 === fresh, w.seed === 2];
        }"""
    )
    assert seen == [True, True, True, True], seen
