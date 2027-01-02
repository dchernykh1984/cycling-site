"""The kids' map (maps/fairyland, js/fairy.js; the maintainer, 2026-12-06): its routes' biomes grow plants and keep
animals, drawn anew each day from its seed -- one world that day for every rider, its animals and its eggs going by the
day's real time (the maintainer, 2026-12-07) -- on a road, heights and biomes that never change; a route of any other
map is built as it was whatever the seed; and its routes carry stars over the road, taken as the rider rides through
them."""

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.test_virtual_ride_maps import _generator

# a browser without 3D builds the scene all the same
_SCENE = """() => {
  if (scene) return;
  scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
}"""


def _page(page: Page, live_server) -> None:
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    page.evaluate(_SCENE)
    # the sea's land and floor come in a file apart: built without it, its world was one no rider sees (#814)
    page.evaluate("() => Promise.all(ROUTES.filter(r => r.biomes && r.apart).map(r => surroundingsOf(r)))")


def _riding(page: Page, route: str) -> None:
    """A free ride under way on the route, its world from a seed of the test's own and its time from the start of the
    day, going on with the test's frames: what moves on a kids' map goes by the site's time (fairyClock), which the
    frames' clock does not move -- and from the time of day the test ran at, a hedgehog's four seconds took in its
    turn now and then, and it stood (CI, 2026-12-07)."""
    page.evaluate(
        f"""() => {{
          window.rideSeed = r => r.biomes ? 11 : null;
          const day = fairyDay(), p0 = performance.now(); fairySiteNow = () => day + (performance.now() - p0);
          pickRoute('{route}'); settings.mode = 'free'; $('#bots').value = '0'; startRace();
        }}"""
    )
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate("() => { phase = 'race'; cdT = -1; drawFrame(16); }")


@pytest.mark.django_db(transaction=True)
def test_a_kids_route_grows_and_lives_anew_each_day_on_a_road_that_never_changes(page: Page, live_server):
    # "today a hedgehog is here, yesterday there was none": the same seed, the same world; another, another world
    _page(page, live_server)
    seen = page.evaluate(
        """() => {
          const plants = () => {
            const m = new THREE.Matrix4(), p = new THREE.Vector3(), out = [];
            scenery.traverse(o => {
              if (!o.isInstancedMesh || o.name !== 'plants') return;
              for (let i = 0; i < o.count; i += 5) {
                o.getMatrixAt(i, m); p.setFromMatrixPosition(m); out.push(p.x.toFixed(2), p.z.toFixed(2));
              }
            });
            return out.join();
          };
          const animals = () => world.fair.animals.map(a => a.kind + a.move + a.x.toFixed(1)).join();
          const road = w => Array.from(w.T.X).concat(Array.from(w.T.Y)).join();
          return ROUTES.filter(r => r.biomes && !r.of).map(r => {
            const one = buildWorld(r, 1), way = road(one), p1 = plants(), a1 = animals();
            buildWorld(r, 1);
            const same = plants() === p1 && animals() === a1;
            const two = buildWorld(r, 2), other = plants() !== p1 && animals() !== a1;
            return [r.id, p1.length > 0, same, other, road(two) === way];
          });
        }"""
    )
    assert len(seen) == 6 and all(row[1:] == [True, True, True, True] for row in seen), seen


@pytest.mark.django_db(transaction=True)
def test_a_kids_route_is_one_world_a_day_for_every_rider_drawn_anew_at_midnight_utc(page: Page, live_server):
    # (the maintainer, 2026-12-07) a world of a ride's own put two riders side by side in two worlds: one a day, for
    # every rider anywhere, anew at midnight UTC on the site's time; a ride together keeps the day of its start,
    # whoever joins it after midnight
    _page(page, live_server)
    seeds = page.evaluate(
        """() => {
          // a route of a map with neither biomes nor a sky of its own (js/clouds.js) is drawn the same every day
          const kids = ROUTES.filter(r => r.biomes && !r.of);
          const other = { id: 'plain', city: CITIES.find(c => !c.sky).id };
          const was = [groupRide, MP.offset];
          const day = 86400e3, now = Date.now() + MP.offset, toMidnight = day - now % day;
          groupRide = null; const a = rideSeed(kids[0]), b = rideSeed(kids[0]), c = rideSeed(kids[1]);
          MP.offset = was[1] + toMidnight - 1000; const tonight = rideSeed(kids[0]); // a second before midnight UTC
          MP.offset = was[1] + toMidnight + 1000; const tomorrow = rideSeed(kids[0]); // and one past it
          // started on the server two seconds before midnight, joined three past it, the member's own start, staggered,
          // past it too
          MP.offset = was[1] + toMidnight + 3000;
          const local = Date.now();
          groupRide = { gid: 17, startUtc: local + MP.offset - 5000, raceAt: local, startAt: local + 9000 };
          const together = rideSeed(kids[0]);
          [groupRide, MP.offset] = was;
          return { today: a === b && a === tonight, routes: a !== c, tomorrow: tomorrow !== a, together: together === a,
            none: rideSeed(other) };
        }"""
    )
    assert seeds == {"today": True, "routes": True, "tomorrow": True, "together": True, "none": None}, seeds


@pytest.mark.django_db(transaction=True)
def test_a_kids_route_s_animals_go_by_the_site_s_time_of_its_day(page: Page, live_server):
    # (the maintainer, 2026-12-07) each page counted from its own opening, two riders side by side saw one dragon in
    # two places: what moves goes by the site's time of the ride's day, read each frame -- set once at the start, it ran
    # ahead by the time a slow page took to build the world (review, 2026-12-07)
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickRoute('dragon-volcano'); settings.mode = 'free'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    seen = page.evaluate(
        """() => {
          const r = world.route, day = 86400e3, got = [], tick = fairyTick, was = [MP.offset, groupRide];
          const now = () => (Date.now() + MP.offset - world.fair.day) / 1000; // the site's time of the ride's day
          fairyTick = (w, t) => { got.push(t); return tick(w, t); };
          // what a frame hands on lies between the site's time just before it and just after it -- read after it
          // alone, it was a frame's drawing behind, 0.84 s in WebKit (CI, 2026-12-07) -- and goes with the site's
          // clock, an hour on with it
          const within = (t, from, to) => t >= from - .01 && t <= to + .01;
          const b0 = now(); drawFrame(16); const a0 = now();
          MP.offset += 3600e3; const b1 = now(); drawFrame(16); const a1 = now(); MP.offset = was[0];
          // a ride together started 2 s before midnight UTC, joined 3 s after it: its day's, 86403 s into it
          const site = Date.now() + MP.offset, midnight = Math.ceil(site / day) * day;
          MP.offset += midnight + 3000 - site;
          groupRide = { gid: 9, startUtc: midnight - 2000, raceAt: midnight - 2000 - MP.offset, startAt: Date.now() };
          rideSeed(r); fairyStart(world); const late = fairyClock(world);
          [MP.offset, groupRide] = was; rideSeed(r); fairyStart(world); fairyTick = tick;
          return [within(got[0], b0, a0), within(got[1], b1, a1) && b1 - b0 > 3599, late];
        }"""
    )
    first, hour_on, late = seen
    assert first and hour_on and abs(late - 86403) < 0.5, seen


@pytest.mark.django_db(transaction=True)
def test_a_route_of_any_other_map_is_built_alike_whatever_the_seed(page: Page, live_server):
    # (the maintainer) the maps there were keep their trees where they stood: nothing of the kids' map runs on them --
    # only their sky is the day's (js/clouds.js; 2026-12-08)
    _page(page, live_server)
    alike = page.evaluate(
        """() => ['sokol', 'kyrbaltabay-tuganbay', 'institute'].map(id => {
          const r = ROUTES.find(x => x.id === id), m = new THREE.Matrix4();
          // a steppe's trees are all elms, grown without the forest's trunks
          const trunks = () => {
            const out = [];
            scenery.traverse(t => {
              if (!['trunks', 'grown'].includes(t.name)) return;
              for (let i = 0; i < t.count; i++) {
                t.getMatrixAt(i, m); out.push(m.elements.map(v => v.toFixed(3)).join());
              }
            });
            if (!out.length) throw new Error(id + ' has no trees');
            return out.join(';');
          };
          const grounded = () => scenery.children.filter(o => o.name !== 'sky' && o.name !== 'cirrus').length;
          const w1 = buildWorld(r, 1), a = trunks(), n1 = grounded();
          const w2 = buildWorld(r, 2), b = trunks(), n2 = grounded();
          const kinds = ['plants', 'animal', 'stars', 'rainbow', 'plate', 'river'];
          let kids = 0; scenery.traverse(o => { if (kinds.includes(o.name)) kids++; });
          return [id, a === b, n1 === n2, w1.seed === 1 && w2.seed === 2 && !w2.fair, kids, rideSeed(r) !== null];
        })"""
    )
    assert all(row[1:] == [True, True, True, 0, True] for row in alike), alike


@pytest.mark.django_db(transaction=True)
def test_a_plant_grows_in_every_biome_that_has_it_in_no_other_and_off_the_road(page: Page, live_server):
    """By the sea of Cyprus nothing grows lower than the shore: on the Sea of Monsters that took every coral, weed and
    shell off its floor (#814)."""
    _page(page, live_server)
    faults = page.evaluate(
        """() => ROUTES.filter(r => r.biomes && !r.of).flatMap(r => {
          const T = buildWorld(r, 5).T, m = new THREE.Matrix4(), p = new THREE.Vector3(), q = new THREE.Quaternion();
          const k = new THREE.Vector3(), out = [], set = new Set((r.things || []).map(thing => thing[0]));
          const grew = new Set();
          scenery.traverse(o => {
            if (!o.isInstancedMesh || o.name !== 'plants' || set.has(o.userData.kind)) return; // its own things: below
            const kind = o.userData.kind, room = FAIRY_PLANTS[kind].room || 0;
            for (let i = 0; i < o.count; i++) {
              o.getMatrixAt(i, m); m.decompose(p, q, k);
              const n = routeNearest(T, p.x, p.z), b = r.biomes[fairyBiome(r, T.L, n.s)], reach = n.d - room * k.x;
              if (!b.plants.some(e => e[0] === kind)) out.push(r.id + ': ' + kind + ' in ' + b.name.en);
              grew.add(kind + ' in ' + b.name.en);
              // its spread on the ground off the road and its shoulder (review, 2026-12-06: a dune over its edge)
              if (reach < r.width / 2 + 2.5) out.push(r.id + ': ' + kind + ' ' + reach.toFixed(1) + ' m off the route');
            }
          });
          const asked = r.biomes.flatMap(b => b.plants.filter(e => !set.has(e[0])).map(e => e[0] + ' in ' + b.name.en));
          out.unshift(...asked.filter(what => !grew.has(what)).map(what => r.id + ': no ' + what));
          return out.slice(0, 5);
        })"""
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_what_grows_by_the_sea_stands_on_level_ground_not_out_of_the_cliff(page: Page, live_server):
    """A cushion of thrift stuck out of the rock like a shelf, its shadow on the cliff under it (#814)."""
    _page(page, live_server)
    stood = page.evaluate(
        """() => {
          const { fair } = buildWorld(ROUTES.find(r => r.id === 'sea-of-monsters'), 5);
          const m = new THREE.Matrix4(), out = [];
          fair.chunks.filter(c => c.kind === 'thrift').forEach(c => {
            for (let i = 0; i < c.meshes[0].count; i++) {
              c.meshes[0].getMatrixAt(i, m); const [x, , z] = m.elements.slice(12, 15);
              const y = [0, 1, 2, 3, 4, 5, 6, 7].map(k => k * Math.PI / 4)
                .map(a => fair.stand(x + Math.sin(a) / 2, z + Math.cos(a) / 2));
              out.push(Math.max(...y) - Math.min(...y)); // over a metre of ground
            }
          });
          return [out.length, Math.max(...out)];
        }"""
    )
    assert stood[0] > 100 and stood[1] < 0.71, stood


@pytest.mark.django_db(transaction=True)
def test_nothing_that_grows_or_stands_on_a_kids_route_is_drawn_over_its_road(page: Page, live_server):
    """Each plant and each thing of its own by its shape as drawn: the rocks of a waterfall set beside one leg of a
    serpentine covered half of the road over it (#814)."""
    _page(page, live_server)
    faults = page.evaluate(
        """() => ROUTES.filter(r => r.biomes && !r.of).flatMap(r => {
          const { T, fair } = buildWorld(r, 5), v = new THREE.Vector3(), m = new THREE.Matrix4();
          const out = new Set(), half = r.width / 2;
          const look = (kind, mesh, at) => {
            const g = mesh.geometry, pos = g.attributes.position;
            if (!g.boundingSphere) g.computeBoundingSphere();
            const R = g.boundingSphere.radius * at.getMaxScaleOnAxis(), road = [];
            v.copy(g.boundingSphere.center).applyMatrix4(at);
            const n = routeNearest(T, v.x, v.z);
            if (n.d > R + half) return;
            for (let d = -R - 3; d <= R + 3; d += .5) road.push(sampleAt(T, n.s + d, {}));
            for (let i = 0; i < pos.count; i++) {
              v.fromBufferAttribute(pos, i).applyMatrix4(at);
              const near = road.filter(p => Math.hypot(v.x - p.x, v.z - p.z) < half);
              if (!near.some(p => v.y > p.y + .25 && v.y < p.y + 3.5)) continue;
              out.add(r.id + ': ' + kind + ' at ' + Math.round(n.s) + ' m'); return;
            }
          };
          scenery.updateMatrixWorld(true);
          fair.chunks.forEach(c => c.meshes.forEach(o => {
            if (!o.isInstancedMesh) { look(c.kind, o, o.matrixWorld); return; }
            for (let i = 0; i < o.count; i++) {
              o.getMatrixAt(i, m); look(c.kind, o, m.clone().premultiply(o.matrixWorld));
            }
          }));
          fair.animals.filter(a => a.move === 'rest').forEach(a => {
            a.g.position.set(a.x, a.y, a.z); a.g.rotation.y = a.dir; a.g.updateMatrixWorld(true);
            a.g.traverse(o => { if (o.isMesh) look(a.kind, o, o.matrixWorld); });
          });
          return [...out];
        })"""
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_the_sea_s_giant_goes_by_the_tunnel_over_its_rift_not_through_the_glass_nor_the_floor(page: Page, live_server):
    """Its way by the glass was measured at the bridge's middle alone: in every other round its belly went 30 m into the
    floor past the rift's end, in one of twenty its side through the glass (#814)."""
    _page(page, live_server)
    seen = page.evaluate(
        """() => ROUTES.filter(r => (r.monsters || []).some(m => m.k === 'sea')).map(r => {
          const { T, fair } = buildWorld(r, 5), sea = fair.monsters.find(M => M.kind === 'sea'), tunnel = [], at = [];
          const glass = r.through.find(p => p.k === 'glass'), { every } = MN_ROUNDS.sea;
          for (let s = glass.from; s < glass.to; s += 16) tunnel.push(sampleAt(T, s, {}));
          let over = Infinity, off = Infinity;
          for (let t = 500 * every; t < 540 * every; t += 1) {
            const [x, y, z] = mnAt(sea, t, at); // its belly, its back 30 m over it
            over = Math.min(over, y - fair.stand(x, z));
            for (const p of tunnel) if (y < p.y + 6 && y + 30 > p.y) off = Math.min(off, Math.hypot(p.x - x, p.z - z));
          }
          return [r.id, Math.round(over), Math.round(off)];
        })"""
    )
    assert len(seen) == 2 and all(over > 0 and off > 40 for _, over, off in seen), seen


@pytest.mark.django_db(transaction=True)
def test_the_plate_that_tells_of_the_bridge_ahead_stands_before_it_either_way_round(page: Page, live_server):
    """Ridden the other way round, the Sea of Monsters had it by the finish, the bridge two kilometres behind (#814)."""
    _page(page, live_server)
    ahead = page.evaluate(
        """() => ROUTES.filter(r => r.biomes && r.sea).map(r => {
          const { plates } = buildWorld(r, 5).fair, bridge = r.through.find(e => e.k === 'bridge');
          return plates.filter(p => p.name.startsWith('The bridge is ahead')).map(p => bridge.from - p.s);
        })"""
    )
    assert len(ahead) == 2 and all(len(told) == 1 and 200 < told[0] < 500 for told in ahead), ahead


@pytest.mark.django_db(transaction=True)
def test_a_plant_of_many_colours_has_its_part_that_takes_them(page: Page, live_server):
    # a lollipop with its sweet commented out took none of its colours: a white stick (review, 2026-12-06)
    _page(page, live_server)
    bare = page.evaluate(
        """() => Object.entries(FAIRY_PLANTS).filter(([kind, def]) => def.tint && !fairyModel(def.build)[0].tint)
          .map(([kind]) => kind)"""
    )
    assert bare == [], bare


@pytest.mark.django_db(transaction=True)
def test_the_kids_scene_stands_as_it_should(page: Page, live_server):
    # (review, 2026-12-06) leaning plants lean every way, houses face the road, the volcano's dragons circle over its
    # crater, the sleeper lies under its Zs, and an animal on the road stands on its surface, not on the land under it
    _page(page, live_server)
    seen = page.evaluate(
        """() => {
          const m = new THREE.Matrix4(), p = new THREE.Vector3(), q = new THREE.Quaternion(), k = new THREE.Vector3();
          const up = new THREE.Vector3(), ahead = new THREE.Vector3();
          const out = { ways: 0, leant: 0, houses: 0, facing: 0 };
          for (const r of ROUTES.filter(r => r.biomes && !r.of)) {
            const w = buildWorld(r, 4), T = w.T;
            scenery.traverse(o => {
              if (!o.isInstancedMesh || o.name !== 'plants') return;
              const def = FAIRY_PLANTS[o.userData.kind];
              for (let i = 0; i < o.count; i++) {
                o.getMatrixAt(i, m); m.decompose(p, q, k);
                if (def.lean) {
                  up.set(0, 1, 0).applyQuaternion(q);
                  if (Math.hypot(up.x, up.z) > .03) out.leant++;
                  if (Math.hypot(up.x, up.z) > .03 && Math.abs(up.x) > .02 && Math.abs(up.z) > .02) out.ways++;
                }
                if (def.face && !(r.things || []).some(thing => thing[0] === o.userData.kind)) { // nor one told how
                  // to the road's point nearest it, of all the route's: 16 m off, the coarse one was up to 58 degrees
                  // away (review, 2026-12-06)
                  const c = routeNearest(T, p.x, p.z).s, n = {};
                  let best = Infinity, bs = c;
                  for (let d = -40; d <= 40; d += .5) {
                    sampleAt(T, c + d, n);
                    const g = (n.x - p.x) ** 2 + (n.z - p.z) ** 2;
                    if (g < best) { best = g; bs = c + d; }
                  }
                  sampleAt(T, bs, n);
                  const dx = n.x - p.x, dz = n.z - p.z, l = Math.hypot(dx, dz);
                  ahead.set(0, 0, 1).applyQuaternion(q); out.houses++;
                  // turned to the road where it was set beside it: by a bend its nearest point lies further round
                  if ((ahead.x * dx + ahead.z * dz) / l > .9) out.facing++;
                }
              }
            });
            if (r.id === 'dragon-volcano') {
              const v = w.lms.find(l => l.type === 'volcano');
              const fliers = w.fair.animals.filter(a => a.far && a.move === 'fly');
              const over = fliers.filter(a => Math.hypot(a.x - v.x, a.z - v.z) < 1 && a.h > v.h);
              out.crater = over.length;
              // and never down to its rim: a wing dipped 22 m into it (review, 2026-12-06)
              const lowest = a => {
                let low = Infinity;
                for (let t = 0; t < 60; t += .5) low = Math.min(low, FAIRY_MOVES.fly(a, t).up);
                return low;
              };
              out.rim = Math.min(...over.map(lowest)) - v.h;
              const sleeper = w.fair.animals.find(a => a.move === 'sleep');
              out.sleeps = !!sleeper && FAIRY_MOVES.sleep(sleeper, 0).up < 0 && sleeper.zzz.length === 3;
              const o = sampleAt(T, 500, {});
              out.onRoad = +(fairyStandOn(w.fair, o.x, o.z) - (o.y + ROAD_LIFT_M)).toFixed(2);
            }
          }
          return out;
        }"""
    )
    assert seen["leant"] > 50 and seen["ways"] > seen["leant"] / 2, seen
    assert seen["houses"] > 10 and seen["facing"] == seen["houses"], seen
    assert seen["crater"] >= 1 and seen["rim"] > 5 and seen["sleeps"] and abs(seen["onRoad"]) < 0.05, seen


@pytest.mark.django_db(transaction=True)
def test_an_animal_is_there_one_ride_and_not_another_and_moves_its_way(page: Page, live_server):
    _page(page, live_server)
    seen = page.evaluate(
        """() => {
          const r = ROUTES.find(x => x.id === 'thumbelina');
          const there = seed => {
            buildWorld(r, seed); return world.fair.animals.map(a => a.kind + Math.round(a.s)).join();
          };
          const rides = [1, 2, 3, 4].map(there);
          // each moving one where its way has it now and a few seconds on; a flier high over the land
          const faults = [], still = ['stand', 'sleep', 'rest', 'sway', 'bob'];
          ROUTES.filter(x => x.biomes && !x.of).forEach(x => buildWorld(x, 3).fair.animals.forEach(a => {
            const p0 = FAIRY_MOVES[a.move](a, 0), what = x.id + ': ' + a.kind + ' ';
            // away from where it was at some time in three seconds: a bunny on a line of 8.7 m hopped to its end and
            // back to 5 cm of its start by the third
            const away = t => { const p = FAIRY_MOVES[a.move](a, t); return Math.hypot(p.x - p0.x, p.z - p0.z); };
            // a butterfly sits on a flower up to five
            const moved = [.5, 1, 1.5, 2, 2.5, 3, ...(a.move === 'flutter' ? [5.5] : [])].some(t => away(t) > .05);
            if (!still.includes(a.move) && !moved) faults.push(what + a.move + ' stood');
            if (a.move === 'fly' && !(p0.up >= 5)) faults.push(what + 'flew ' + p0.up.toFixed(1) + ' m up'); // NaN too
            if (a.move === 'swim' && a.y == null) faults.push(what + 'swam off its pond');
            // and none in a house -- an elf stood inside its mushroom house (2026-12-06)
            const own = b => b.x === a.x && b.z === a.z; // a thing's own room
            const inside = (p, b) => !own(b) && Math.hypot(p.x - b.x, p.z - b.z) < b.r;
            const over = a.def.fly || a.def.lives === 'deep'; // it passes over them
            if (!over && world.fair.bigs.some(b => [0, 1, 2, 3].some(t => inside(FAIRY_MOVES[a.move](a, t), b))))
              faults.push(what + 'in a house');
          }));
          return { differ: new Set(rides).size === rides.length, faults: faults.slice(0, 5) };
        }"""
    )
    assert seen == {"differ": True, "faults": []}, seen


@pytest.mark.django_db(transaction=True)
def test_by_the_sea_no_bank_of_the_road_runs_down_a_cliff(page: Page, live_server):
    """One row of the road's bank out of a notch in the land ran as a strip 20 m down the serpentine's cliff, where its
    neighbours ended by the verge; what hangs under the verge there is closed down to the land (#814)."""
    _page(page, live_server)
    seen = page.evaluate(
        """() => ROUTES.filter(r => r.sea).map(r => {
          const { T } = buildWorld(r, 5), P = scenery.getObjectByName('fills').geometry.attributes.position;
          const lands = [], ray = new THREE.Raycaster(); scenery.updateMatrixWorld(true);
          scenery.traverse(o => { if (o.isMesh && ['land', 'land near'].includes(o.name)) lands.push(o); });
          const at = i => new THREE.Vector3().fromBufferAttribute(P, i), down = new THREE.Vector3(0, -1, 0);
          const far = [], open = [];
          for (let i = 0; i < P.count; i += 3) { // each row: the road's edge, the verge's, the bank's foot
            const verge = at(i + 1), foot = at(i + 2), s = Math.round(routeNearest(T, verge.x, verge.z).s);
            if (Math.hypot(verge.x - foot.x, verge.z - foot.z) > 1) far.push(s);
            if (verge.y - foot.y < 2) continue;
            ray.set(foot.clone().setY(foot.y + 100), down);
            if (!ray.intersectObjects(lands).some(h => Math.abs(h.point.y - foot.y) < .1)) open.push(s);
          }
          return [r.id, far.slice(0, 5), open.slice(0, 5)];
        })"""
    )
    assert seen == [["sea-of-monsters", [], []], ["sea-of-monsters-reverse", [], []]], seen


@pytest.mark.django_db(transaction=True)
def test_the_rock_over_a_tunnel_stands_in_the_land(page: Page, live_server):
    """Its wall went 11 m down from the road and no further: by the serpentine's cliff it hung up to 7 m over the land,
    a dark slab over the riders a leg below (#814)."""
    _page(page, live_server)
    seen = page.evaluate(
        """() => ROUTES.filter(r => r.sea).map(r => {
          const { T, fair } = buildWorld(r, 5), v = new THREE.Vector3(), hung = new Set();
          const inRock = s => r.through.some(p => p.k === 'rock' && s >= p.from && s <= p.to);
          let feet = 0;
          scenery.traverse(o => {
            const P = o.isMesh && o.name === 'rockTunnel' && o.geometry.attributes.position;
            for (let i = 0; P && i < P.count; i++) {
              v.fromBufferAttribute(P, i);
              const n = routeNearest(T, v.x, v.z);
              if (v.y > n.y - 10.9 || !inRock(n.s)) continue;
              feet++;
              if (v.y > fair.stand(v.x, v.z)) hung.add(Math.round(n.s));
            }
          });
          return [r.id, feet > 200, [...hung].slice(0, 5)];
        })"""
    )
    assert seen == [["sea-of-monsters", True, []], ["sea-of-monsters-reverse", True, []]], seen


@pytest.mark.django_db(transaction=True)
def test_the_stones_painted_in_the_rock_s_tunnels_are_no_lights(page: Page, live_server):
    """Its windows' frames and its stalactites were laid among its lights, the lamps' light being painted on them: by
    night the app drew them white, brighter than the lamps (#814)."""
    _page(page, live_server)
    lights, stone = page.evaluate("""() => {
      const { mats } = buildWorld(ROUTES.find(x => x.id === 'sea-of-monsters'), 5).fair, seen = [new Set(), new Set()];
      scenery.traverse(o => {
        if (o.name !== 'rockInside' || ![mats.light, mats.glow].includes(o.material)) return;
        const C = o.geometry.attributes.color;
        for (let i = 0; i < C.count; i++) {
          seen[o.material === mats.light ? 0 : 1].add(new THREE.Color().fromBufferAttribute(C, i).getHex());
        }
      });
      return seen.map(c => [c.size, c.has(0x978a75)]);
    }""")
    assert 3 < lights[0] < 12 and not lights[1] and stone[1], [lights, stone]  # lamps, crystals and glow-worms


@pytest.mark.django_db(transaction=True)
def test_a_land_s_sign_stands_by_the_road_clear_of_the_bridge_either_way(page: Page, live_server):
    """The bridge's stood 11 m under it, the beach's on the way back hidden by the bridge's turret (#814)."""
    _page(page, live_server)
    far = page.evaluate("""() => ROUTES.filter(r => r.sea).flatMap(r => {
      const { T, fair, lms } = buildWorld(r, 5), b = r.through.find(p => p.k === 'bridge');
      const signs = lms.filter(l => l.type === 'signpost').map(l => [l, routeNearest(T, l.x, l.z)]);
      const wrong = ([l, n]) => Math.abs(fair.stand(l.x, l.z) - n.y) > 1.5 || (n.s > b.from - 15 && n.s < b.to + 30);
      return [signs.length, ...signs.filter(wrong).map(([l, n]) => [r.id, l.id, Math.round(n.s)])];
    })""")
    assert far == [5, 5], far


@pytest.mark.django_db(transaction=True)
def test_the_beach_goes_on_from_the_glass_s_end_to_the_start(page: Page, live_server):
    """All that grew in its land lived under water: its last 80 m, the way back's first, were bare sand (#814)."""
    _page(page, live_server)
    found = page.evaluate("""() => {
      const r = ROUTES.find(x => x.id === 'sea-of-monsters'), { T, fair } = buildWorld(r, 5);
      const end = r.through.find(p => p.k === 'glass').to - 20, M = new THREE.Matrix4(), on = new Set(); let n = 0;
      fair.chunks.forEach(c => c.meshes.forEach((m, j) => {
        for (let i = 0; m.isInstancedMesh && !j && i < m.count; i++) {
          m.getMatrixAt(i, M); const q = routeNearest(T, M.elements[12], M.elements[14]);
          if (q.s > end && q.d < 30) { n++; if (q.d < r.width / 2 + 2.5) on.add(c.kind); }
        }
      }));
      return [n, [...on]];
    }""")
    assert found[0] > 30 and not found[1], found


@pytest.mark.django_db(transaction=True)
def test_one_on_its_feet_stands_on_the_land_and_off_the_road(page: Page, live_server):
    """By the Sea of Monsters goats stood on the next leg of the serpentine's road, and gulls and ravens up to two
    metres over the sand, the walking ones at their flight's 6.5 m/s (#814)."""
    _page(page, live_server)
    faults = page.evaluate(
        """() => ROUTES.filter(r => r.biomes).flatMap(r => (r.sea ? [5, 11, 777] : [5]).flatMap(seed => {
          const { T, fair } = buildWorld(r, seed), feet = ['stand', 'walk', 'hop', 'roll', 'circle'], out = new Set();
          fair.animals.filter(a => feet.includes(a.move) && !a.def.lives).forEach(a => {
            const at = t => FAIRY_MOVES[a.move](a, t), what = [r.id, seed, a.kind, a.move, Math.round(a.s)].join(' ');
            for (let t = 0; t < 30; t += 3) {
              const p = at(t), off = routeGap(T, p.x, p.z) - r.width / 2;
              if (off < 1.5) out.add(what + ': ' + off.toFixed(1) + ' m off the road');
              const up = a.y == null ? 0 : a.y - fairyStandOn(fair, p.x, p.z);
              if (up) out.add(what + ': ' + up.toFixed(1) + ' m up');
            }
            const p = at(1), q = at(2);
            if (a.def.fly && Math.hypot(p.x - q.x, p.z - q.z) > 1.5) out.add(what + ': runs');
          });
          return [...out].slice(0, 5);
        }))"""
    )
    assert not faults, faults


@pytest.mark.django_db(transaction=True)
def test_an_animal_of_the_sea_s_route_that_stands_on_its_feet_is_of_one_piece(page: Page, live_server):
    """A puffin's feet lay on the ground and its body hung a hand over them, a crab's legs lay beside it (review,
    2027-01-03)."""
    _page(page, live_server)
    found = page.evaluate(
        """() => {
          const route = ROUTES.find(r => r.id === 'sea-of-monsters'), many = ['kite', 'dustdevil'];
          const kinds = [...new Set(route.biomes.flatMap(b => b.animals || []).map(a => a.k))];
          return kinds.filter(kind => !FAIRY_ANIMALS[kind].lives && !many.includes(kind)).map(kind => {
            const k = fairyKit(0x888888);
            FAIRY_ANIMALS[kind].build(k);
            const boxes = Object.values(k.parts).flatMap(p => [...p.lit, ...p.tint, ...p.glow].map(g => {
              g.computeBoundingBox();
              return g.boundingBox.clone().translate(new THREE.Vector3(...p.at)).expandByScalar(.006);
            }));
            // what the first piece reaches from piece to piece
            const held = new Set([0]);
            held.forEach(i => boxes.forEach((b, n) => { if (boxes[i].intersectsBox(b)) held.add(n); }));
            return [kind, boxes.length - held.size];
          });
        }"""
    )
    assert len(found) >= 10, found
    assert not [(kind, apart) for kind, apart in found if apart], found


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("way", ["sea-of-monsters", "sea-of-monsters-reverse"])
def test_on_no_day_does_a_creature_of_the_sea_s_route_go_through_a_thing(page: Page, live_server, way: str):
    """Its animals stand where the day puts them: the giant swam through a rock with seals on it on each of eight days
    looked at, a ship through a stack, puffins stood in the rock over a tunnel and on a cliff's face, a tumbleweed
    rolled through a house, a butterfly flew under the slope between its flowers (review, 2027-01-03); gulls flew
    through the bridge's towers and the lighthouse, ravens through the broken ones."""
    _page(page, live_server)
    found = page.evaluate(
        """id => {
          // the day's creatures on the land the route's world was built with
          const plants = fairyPlants, animals = fairyAnimals, kept = {};
          fairyPlants = (...a) => { kept.plants = a; return plants(...a); };
          fairyAnimals = (...a) => { kept.lms = a[3]; return animals(...a); };
          const { fair, T, route } = buildWorld(ROUTES.find(r => r.id === id), 1), W = route.width;
          [fairyPlants, fairyAnimals] = [plants, animals];
          const out = [], seen = {}, [, , , tooClose, stand] = kept.plants;
          const far = (a, b) => Math.hypot(a.x - b.x, a.z - b.z);
          const things = route.things.map(t => {
            const def = FAIRY_PLANTS[t[0]] || FAIRY_ANIMALS[t[0]], p = fairyThing(fair, def, t);
            const top = p.y + fairyBounds(fairyModel(def.build)[0]).hi * p.sc;
            return { k: t[0], x: p.x, z: p.z, r: (def.room || 0) * p.sc, top, bed: def.lives === 'bed' };
          }).filter(b => !b.bed && b.r > 1);
          // what stands high: the lighthouse, the town's towers, and the legs of the bridge's
          const high = things.filter(b => b.top - stand(b.x, b.z) > 8 && !FAIRY_PLANTS[b.k]?.lives), o = {};
          route.through.filter(p => p.k === 'bridge').forEach(p => p.towers.forEach(m => [-1, 1].forEach(side => {
            sampleAt(T, p.from + m, o);
            high.push({ x: o.x + o.rx * side * 7.6, z: o.z + o.rz * side * 7.6, r: 5, top: SEA_TOWER_M });
          })));
          const inRock = p => {
            const n = routeNearest(T, p.x, p.z);
            return n.d < 11 && route.through.some(q => q.k === 'rock' && n.s > q.from && n.s < q.to);
          };
          const steep = p => {
            const at = [[.5, 0], [-.5, 0], [0, .5], [0, -.5]].map(([x, z]) => stand(p.x + x, p.z + z));
            return Math.max(...at) - Math.min(...at);
          };
          for (let day = 1; day <= 12; day++) {
            const world = { ...fair, seed: day, rnd: rng(day), chunks: [], animals: [], ticks: [], bigs: [] };
            T.fair = world;
            plants(world, new THREE.Group(), W, tooClose, stand, []);
            animals(world, new THREE.Group(), W, kept.lms);
            const amiss = (what, a) => out.push([day, a.kind, what, Math.round(a.s)]);
            const firm = world.animals.filter(a => ['sealrock', 'buoy'].includes(a.kind));
            world.animals.forEach(a => { seen[a.kind] = (seen[a.kind] || 0) + 1; });
            // the giant's back near the surface, forty rounds of it
            const own = fair.monsters.find(m => m.kind === 'sea'), place = { ...own.place, seed: day, rider: null };
            for (let n = 0; n < 40; n++) {
              const M = { ...own, place, rounds: new Map(), leaps: new Map(), a: [], b: [], now: n * 120 };
              const { at } = mnRound(M, n);
              for (let i = 0; i < at.length; i += 15) {
                const p = { x: at[i], z: at[i + 2] };
                if (at[i + 3] < -24 || at[i + 3] > 4) continue;
                firm.filter(a => far(a, p) < 8).forEach(a => amiss('in the giant', a));
              }
            }
            world.animals.forEach(a => {
              // a flier's kind may name no speed: 8 m a second then (fairyMove)
              const round = a.def.loop ? 2 * Math.PI * a.r / (a.speed || a.def.speed || 8) : 180, way = [];
              for (let k = 0; k < 90; k++) way.push(fairyMove(a, k * round / 90));
              if (way.some(p => !(p.x + p.z + p.up < Infinity))) amiss('nowhere', a);
              const through = way.find(p => things.some(b => far(b, p) < b.r * .8));
              if (a.def.lives === 'sea' && (a.def.clear || !a.def.loop)) {
                if (through) amiss('through a thing', a);
                const into = firm.some(b => b !== a && way.some(p => far(b, p) < 2 * b.sc));
                if (into) amiss('through a rock or a buoy', a);
              } else if (a.def.lives === 'deep') {
                const glass = p => {
                  const n = routeNearest(T, p.x, p.z), y = a.y + p.up - n.y;
                  return n.d < 4.4 && y > -1 && y < 6.2;
                };
                if (way.some(glass)) amiss('in the glass', a);
              } else if (a.move === 'flutter') {
                if (a.round.some(p => p.y < stand(p.x, p.z) - .1)) amiss('under the ground', a);
              } else if (a.move === 'fly') {
                const into = p => high.some(b => a.y + p.up < b.top && far(b, p) < b.r * .6);
                if (way.some(into)) amiss('through a tower', a);
              } else if (!a.def.lives && !a.def.room) {
                if (way.some(inRock)) amiss('in the rock', a);
                if (steep(a) > FAIRY_LEVEL + .05) amiss('on a cliff', a);
                if (a.move === 'roll' && through) amiss('through a thing', a);
              }
            });
          }
          return [out, seen];
        }""",
        way,
    )
    amiss, seen = found
    assert not amiss, (len(amiss), amiss[:12])
    fewest = {"sealrock": 48, "buoy": 60, "sailship": 24, "whale": 12, "puffin": 150, "goat": 40, "tumbleweed": 80}
    assert all(seen.get(kind, 0) >= n for kind, n in fewest.items()), seen


@pytest.mark.django_db(transaction=True)
def test_butterflies_and_bees_go_from_flower_to_flower_over_the_grass(page: Page, live_server):
    """Issue 845: about one spot a metre up, Thumbelina's flew two thirds of the time lower than its grass, 4 to 7 m
    tall. Now each keeps over the tops of what grows under it, yet near enough to them to be seen, sits down on what
    blooms where anything does, stays off the road and goes without a jump; over the desktop app's taller models of
    plants too, and its wider lands leave its way as it is."""
    _page(page, live_server)
    seen = page.evaluate(
        """() => {
          const faults = [], M = new THREE.Matrix4();
          const insects = w => w.fair.animals.filter(a => a.move === 'flutter');
          const place = p => p.x.toFixed(2) + ' ' + p.z.toFixed(2);
          const ways = w => insects(w).map(a => a.round.map(place).join()).join('|');
          const high = list => list.reduce((h, t) => Math.max(h, t.top), -Infinity);
          let count = 0;
          const models = [{}, { jungleleaf: 2, berries: 1.5 }]; // the web's figures, then the app's models (TALLER)
          for (const r of ROUTES.filter(r => r.biomes && !r.of)) for (const taller of models) {
            appHooks.taller = taller;
            const w = buildWorld(r, 3), plants = [];
            w.fair.chunks.forEach(c => {
              const def = FAIRY_PLANTS[c.kind], im = c.meshes[0];
              // a tree: it flies among them; nor what stands in the sea, nor a bridge
              if (!def || def.trunk || def.lives) return;
              const b = fairyBounds(fairyModel(def.build)[0]);
              for (let i = 0; i < im.count; i++) {
                im.getMatrixAt(i, M);
                const [x, y, z] = [12, 13, 14].map(k => M.elements[k]), sc = Math.hypot(...M.elements.slice(0, 3));
                const top = y + b.hi * (taller[c.kind] || 1) * sc;
                plants.push({ x, z, top, wide: .4 * b.reach * sc, bloom: def.bloom });
              }
            });
            insects(w).forEach(a => {
              const near = plants.filter(t => Math.hypot(t.x - a.x, t.z - a.z) < 80), most = {}, sat = new Set();
              let passed = -Infinity, flew = -Infinity;
              const at = k => FAIRY_MOVES.flutter(a, k * FAIRY_ROUND_S - a.ph);
              const worst = (what, by) => { most[what] = Math.max(most[what] || 0, by); };
              count++;
              for (let k = 0; k < a.round.length; k++) {
                const p = at(k), q = at(k + 1), y = a.y + p.up, off = t => Math.hypot(t.x - p.x, t.z - p.z);
                worst('in the grass', high(near.filter(t => off(t) < t.wide)) - y);
                passed = Math.max(passed, high(near.filter(t => off(t) < 4))); flew = Math.max(flew, y);
                worst('over the road', r.width / 2 - routeGap(w.T, p.x, p.z));
                worst('with a jump', Math.hypot(q.x - p.x, q.up - p.up, q.z - p.z) - 3);
                if (off(q) === 0) sat.add(near.find(t => off(t) < .01));
              }
              worst('too high', flew - passed - .6 - .15 * a.sc);
              const blooms = r.biomes[fairyBiome(r, w.T.L, a.s)].plants.some(t => FAIRY_PLANTS[t[0]].bloom);
              if (sat.size < 2 || sat.has(undefined)) most['from nowhere to nowhere'] = 1;
              if (blooms && [...sat].some(t => t && !t.bloom)) most['past the flowers'] = 1;
              for (const what in most) {
                const of = [r.id, Math.round(a.s), a.kind, what, most[what].toFixed(1)];
                if (most[what] > .01) faults.push(of.join(' '));
              }
            });
            const web = ways(w);
            appHooks.wide = 3;
            if (ways(buildWorld(r, 3)) !== web) faults.push(r.id + ": other ways in the app's wider lands");
            appHooks.wide = 1;
          }
          appHooks.taller = {};
          return { some: count > 200, faults: faults.slice(0, 12) };
        }"""
    )
    assert seen == {"some": True, "faults": []}, seen


@pytest.mark.django_db(transaction=True)
def test_an_animal_of_the_site_s_own_routes_heeds_the_rider_as_they_pass(page: Page, live_server):
    # (an idea of our own, its two routes) it turns to watch them, waves, runs off, flies up and down again or crosses
    # the road ahead, and goes on from where it ended up -- never jumping, and lap after lap never onto the road: moved
    # whole after each rider, a gummy bear's circle came onto it within a lap (review, 2026-12-06)
    _page(page, live_server)
    seen = page.evaluate(
        """() => {
          const out = {};
          for (const id of ['around-the-world', 'candy-kingdom']) for (let seed = 1; seed <= 3; seed++) {
            const w = buildWorld(ROUTES.find(r => r.id === id), seed), T = w.T, o = {}, edge = w.route.width / 2 + 2.5;
            w.fair.animals.filter(a => a.react).forEach(a => {
              const none = { reacted: 0, jump: 0, up: 0, held: 0, waved: 0, crossed: 0, fled: 0, onRoad: 0, gaze: 0 };
              const rec = out[a.react] = out[a.react] || none;
              let t = 100, last = null, jump = 0, up = 0, waved = false, held = true, start = null, reacted = false;
              let ran = 0, near = Infinity, lane = a.lane, flips = 0, gaze = 0;
              const at = (p, framed, rider) => { // framed: a step of a frame's 0.05 s, where a jump would show
                if (last && framed) jump = Math.max(jump, Math.hypot(p.x - last.x, p.z - last.z));
                if (a.state && !start) { start = { x: p.x, z: p.z }; reacted = true; }
                if (!a.state) start = null;
                if (start) {
                  if (Math.hypot(p.x - start.x, p.z - start.z) > .01) held = false;
                  ran = Math.max(ran, Math.hypot(p.x - start.x, p.z - start.z));
                }
                // a crosser crosses it
                if (!(a.react === 'cross' && a.state)) near = Math.min(near, routeGap(T, p.x, p.z));
                if (Math.sign(a.lane) !== Math.sign(lane)) { flips++; lane = a.lane; }
                up = Math.max(up, p.up || 0); waved = waved || p.waving != null; last = p;
                // a watcher's head on the rider, from where it is drawn: 64 degrees off before (review, 2026-12-06)
                if (rider && a.state && (a.react === 'look' || a.react === 'wave')) {
                  const off = p.head - Math.atan2(rider.x - p.x, rider.z - p.z);
                  gaze = Math.max(gaze, Math.abs(Math.atan2(Math.sin(off), Math.cos(off))) * 180 / Math.PI);
                }
              };
              for (let lap = 0; lap < 3; lap++) {
                // a rider at 3 m/s, 20 frames a second, past it; then a minute of it on its own before the next lap
                for (let s = a.s - 80; s < a.s + 160; s += .15, t += .05) {
                  sampleAt(T, s, o);
                  const rider = { x: o.x + o.rx * 1.5, z: o.z + o.rz * 1.5, s };
                  at(fairyReact(a, fairyMove(a, t), t, rider), true, rider);
                }
                const away = { x: 1e6, z: 1e6, s: a.s + T.L / 2 };
                for (let k = 0; k < 120; k++, t += .5) at(fairyReact(a, fairyMove(a, t), t, away), false);
                last = null;
              }
              if (!reacted) return; // it was never near enough to the rider
              rec.reacted++; rec.jump = Math.max(rec.jump, +jump.toFixed(2)); rec.up = Math.max(rec.up, +up.toFixed(1));
              rec.gaze = Math.max(rec.gaze, +gaze.toFixed(1));
              if (held) rec.held++;
              if (waved) rec.waved++;
              if (flips) rec.crossed++;
              if (ran > 2) rec.fled++;
              if (near < edge) rec.onRoad++;
            });
          }
          return out;
        }"""
    )
    assert set(seen) == {"look", "wave", "flee", "takeoff", "cross"}, seen
    assert all(rec["reacted"] > 0 and rec["jump"] < 1 and rec["onRoad"] == 0 for rec in seen.values()), seen
    look, wave, flee, takeoff, cross = (seen[kind] for kind in ("look", "wave", "flee", "takeoff", "cross"))
    assert look["held"] == look["reacted"] and wave["held"] == wave["waved"] == wave["reacted"], seen
    assert look["gaze"] < 1 and wave["gaze"] < 1, seen
    assert flee["fled"] == flee["reacted"] and takeoff["up"] > 5 and cross["crossed"] == cross["reacted"], seen


@pytest.mark.django_db(transaction=True)
def test_the_water_s_fog_and_light_end_with_the_sea(page: Page, live_server):
    """Under the Sea of Monsters the page's one fog and its lights are the water's: over it, and on the route ridden
    next by one who stopped down there, they are the day's again (#814). Its clouds are in no fog: in the water's they
    were teal in the blue sky over the tunnel's top, where that comes out, and hidden under it they came in all at once
    (review, 2027-01-02)."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "sea-of-monsters")
    seen = page.evaluate(
        """() => {
          const light = () => [scene.fog, sun, hemi].flatMap(o => [o.color.getHexString(), o.density || o.intensity]);
          // the camera comes too, in a few seconds
          const at = m => { me.s = m; for (let i = 0; i < 40; i++) drawFrame(100); return light(); };
          const ashore = at(1000), under = at(11300);
          const clouds = scenery.getObjectByName('clouds').children.map(c => [c.material.fog, c.visible]); // down there
          const back = at(1000);
          at(11300); buildWorld(ROUTES.find(r => r.id === 'dragon-volcano'), 11);
          return { ashore, under, back, next: light(), clouds };
        }"""
    )
    assert seen["under"][0] != seen["ashore"][0] and seen["under"][1] > 10 * seen["ashore"][1], seen
    assert seen["back"] == seen["next"] == seen["ashore"], seen
    assert seen["clouds"] and all(cloud == [False, True] for cloud in seen["clouds"]), seen["clouds"]


@pytest.mark.django_db(transaction=True)
def test_no_water_stands_in_the_glass_tunnel_where_it_comes_out_of_the_sea(page: Page, live_server):
    """Where the Sea of Monsters' tunnel goes through the water's surface its water is laid round it, both ways of the
    route: hidden there by lids no one sees, it stood across the whole view as the rider's eyes came to its level. No
    seam opens in the sheet round the hole (review, 2027-01-02)."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "sea-of-monsters")
    for reverse in ("", "-reverse"):
        found = page.evaluate(
            """id => {
              const { T, route } = buildWorld(ROUTES.find(r => r.id === id), 11), at = seaAt(T), holes = seaHollows(T);
              const named = name => scenery.children.filter(m => m.name === name);
              const near = named('water').find(m => m.userData.sea === 'near').geometry;
              const out = { roof: named('seaRoof')[0].geometry === near, rows: 0, within: 0, beside: 0 };
              const p = route.through.find(q => q.k === 'glass');
              const by = m => ([x, z]) => holes.some(h => Math.hypot(h[0][0] - x, h[0][1] - z) < m);
              // a sheet's triangles by the two holes, [x, z] a corner
              const sheet = g => {
                const q = g.attributes.position, ix = g.index, all = [];
                for (let i = 0; i < ix.count; i += 3) {
                  const t = [0, 1, 2].map(k => ix.getX(i + k)).map(k => [q.getX(k), q.getZ(k)]);
                  if (t.every(by(400))) all.push(t);
                }
                return all;
              };
              const water = sheet(near), surf = sheet(named('surf')[0].geometry);
              const over = (all, [x, , z]) => all.filter(t => insideRing(t, x, z)).length;
              for (let s = p.from + 9; s < p.to; s += 9) {
                const y = at(s, 0, 0)[1], w = y < .8 ? glassHalf(-y) : 0; if (w < .5) continue;
                out.rows++;
                [-.9, 0, .9].forEach(f => { out.within += over(water.concat(surf), at(s, w * f, 0)); });
                [-w - 1, w + 1].forEach(u => { out.beside += over(water, at(s, u, 0)) === 1; });
              }
              // an edge that one triangle alone has lies on a hole's outline or is a cell's side by the shore, 40 m: a
              // longer one is a seam, with its other side's corners between its ends
              const edges = new Map(), key = q => q.map(n => n.toFixed(2)).join(), rim = new Set(holes.flat().map(key));
              water.forEach(t => t.forEach((a, k) => {
                const e = [a, t[(k + 1) % 3]], name = e.map(key).sort().join('|');
                edges.set(name, edges.has(name) ? null : e);
              }));
              const long = ([a, b]) => Math.hypot(a[0] - b[0], a[1] - b[1]) > 42, whole = e => e.every(by(300));
              const alone = [...edges.values()].filter(e => e && whole(e) && long(e));
              out.torn = alone.filter(e => !e.every(q => rim.has(key(q)))).length;
              return out;
            }""",
            f"sea-of-monsters{reverse}",
        )
        assert found["roof"] and found["rows"] > 30 and found["within"] == 0, found
        assert found["beside"] == 2 * found["rows"] and found["torn"] == 0, found


@pytest.mark.django_db(transaction=True)
def test_the_shore_ahead_shows_through_the_glass_before_the_rider_is_out_of_the_sea(page: Page, live_server):
    """With the rider's eyes still under the sea and the tunnel's top out of it, the beach ahead has its palms, and no
    wall of the far water stands over the horizon; deep down the palms, as near there, are not drawn (review,
    2027-01-02)."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "sea-of-monsters")
    seen = page.evaluate(
        """() => {
          const wall = scenery.getObjectByName('seaFar'), palms = world.fair.chunks.filter(c => c.kind === 'palm');
          setView('fpv', true);
          const at = m => {
            advanceRide = () => { me.s = m; me.v = 6; };
            for (let i = 0; i < 40; i++) drawFrame(100);
            const top = new THREE.Box3().setFromObject(wall).max.y;
            const drawn = palms.some(c => c.meshes.some(m => m.visible));
            return [camera.position.y < 0, wall.visible, Math.abs(top) < .01, drawn];
          };
          return [at(13195), at(12500)];
        }"""
    )
    assert seen == [[True, True, True, True], [True, True, True, False]], seen


@pytest.mark.django_db(transaction=True)
def test_the_animals_stand_on_the_land_and_the_volcano_smokes_as_the_frames_go(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page, "dragon-volcano")
    seen = page.evaluate(
        """() => {
          const fair = world.fair, volcano = fair.ticks[0], puff = volcano.children[volcano.children.length - 1];
          // the camera put by it at once -- it glides there otherwise, and one far off is not drawn: read before it
          // came, the walker's place was the one it was built at (review, 2026-12-06)
          const walker = fair.animals.find(a => a.move === 'walk');
          me.s = walker.s; cam.cinit = false; cam.init = false; drawFrame(16);
          const seen = walker.g.visible, x0 = walker.g.position.x, z0 = walker.g.position.z, y0 = puff.position.y;
          for (let i = 0; i < 40; i++) drawFrame(100); // four seconds: a hedgehog's 0.4 m/s, a turn of 1.2 s among them
          const p = walker.g.position, ground = fair.stand(p.x, p.z), moved = Math.hypot(p.x - x0, p.z - z0);
          const stands = Math.abs(p.y - ground) < .01, smokes = puff.position.y !== y0;
          return [seen, walker.g.visible, moved > .5 && moved < 10, stands, smokes];
        }"""
    )
    assert seen == [True, True, True, True, True], seen


@pytest.mark.django_db(transaction=True)
def test_a_plate_by_the_road_is_told_as_the_rider_comes_to_it(page: Page, live_server):
    # its words on a board were too small to read on a phone held sideways (review, 2026-12-06): they are told as a
    # sight is, on the side it stands
    _trainer_in_its_menu(page, live_server)
    _riding(page, "flower-kitties")
    # the free ride's own word, said 4.5 s on, first: said later, it came over the plate's
    expect(page.locator("#toast")).to_have_text(page.evaluate("t('toast.free')"), timeout=15000)
    name = page.evaluate(
        """() => {
          const p = world.fair.plates[0];
          // the free ride's word read out first: a plate's, as a sight's, wait till no others are on the screen
          for (let i = 0; i < 200 && toastT > 0; i++) drawFrame(50);
          me.s = p.s - 60; me.v = 8;
          for (let i = 0; i < 400 && me.s < p.s - 30; i++) drawFrame(50);
          return p.name;
        }"""
    )
    expect(page.locator("#toast")).to_have_text(f"Ahead on the right: {name}", timeout=15000)
    # on its board its words in two lines where long: never a line begun with a dash or ended on a little word
    lines = page.evaluate(
        """() => ["Don't pick the flowers, smell them!", 'A \u2014 b', world.fair.plates.map(p => p.name).join(' ')]
          .map(text => fairyLines(text, FAIRY_PLATE_CHARS))"""
    )
    assert lines[0] == ["Don't pick the flowers,", "smell them!"], lines
    assert all(not line.startswith(("\u2014", "\u2013")) for pair in lines for line in pair), lines


@pytest.mark.django_db(transaction=True)
def test_a_star_is_taken_as_the_rider_rides_through_it_and_counted(page: Page, live_server):
    _trainer_in_its_menu(page, live_server)
    _riding(page, "around-the-world")
    expect(page.locator("#hudStars")).to_be_visible()
    seen = page.evaluate(
        """() => {
          // ridden: the rider 10 m before the first star at 8 m/s, the ride's steps taking them on through it
          const fair = world.fair, first = fair.stars.list[0];
          me.s = first.s - 10; me.v = 8;
          for (let i = 0; i < 400 && me.s < first.s + 3; i++) drawFrame(50);
          const one = fair.starsGot, text = ['i', 'span', 'b'].map(e => $('#hudStars ' + e).textContent);
          me.s += 2000; drawFrame(16); // a jump, not a ride through: none taken
          const jumped = fair.starsGot;
          // the ride's steps alone, no frame drawn -- a hidden page's: the next star taken all the same
          const next = fair.stars.list.find(p => p.s > me.s % world.T.L) || fair.stars.list[0];
          me.s = Math.floor(me.s / world.T.L) * world.T.L + next.s - 5; me.v = 8;
          const inp = { P: 200, cad: 85, mode: 'demo' };
          for (let i = 0; i < 40 && fair.starsGot === jumped; i++) advanceRide(.05, inp, clockT);
          return [one, text, jumped, fair.starsGot];
        }"""
    )
    assert seen == [1, ["\u2605", "Stars", "1"], 1, 2], seen
    # and the ride's results say how many were taken -- a free ride's, as this one is, and a race's
    page.evaluate("() => { raceT = 120; finishFree(); }")
    expect(page.locator("#resStats")).to_contain_text("stars")
    figures = page.evaluate(
        """() => [...document.querySelectorAll('#resStats .stat')]
          .map(e => [e.querySelector('.v').textContent, e.querySelector('.u').textContent])"""
    )
    assert ["2", "stars"] in figures, figures
    assert ["2", "stars"] in page.evaluate("() => raceResult().sx.map(([v, u]) => [String(v), u])")


@pytest.mark.django_db(transaction=True)
def test_a_ride_together_taken_up_again_keeps_its_stars(page: Page, live_server):
    # a page gone off in the middle of a ride together comes back to it, its distance, time and track carried on -- and
    # its stars, which started from none again (review, 2026-12-06)
    _trainer_in_its_menu(page, live_server)
    _riding(page, "candy-kingdom")
    kept = page.evaluate(
        """() => {
          groupRide = { gid: 5 }; world.fair.starsGot = 7; keptRideAt = 0; mpKeepRide();
          world.fair.starsGot = 0; mpResume(me.s + 1);
          const n = world.fair.starsGot;
          groupRide = null; mpForgetRide();
          return n;
        }"""
    )
    assert kept == 7, kept
    # a route without stars -- another map's: every kids' route has them now -- hides the count
    page.evaluate("() => { startMenu(); pickRoute('sokol'); startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    expect(page.locator("#hudStars")).to_be_hidden()


@pytest.mark.django_db(transaction=True)
def test_a_kids_route_runs_across_hills_and_where_its_land_is_flat_so_is_the_land(page: Page, live_server):
    # the routes lay on a plain (the maintainer, 2026-12-06): along each hilly biome's road -- its relief in
    # scripts/virtual_ride/fairyland.py 0.4 or more -- the land as drawn lies 3 m or more higher 60 m on one side than
    # 60 m on the other somewhere, the road along a slope, and rises 12 m or more within 400 m (6 m and 20 m where its
    # hills are 0.7 whole or more): ten of Around the World's twelve lands and the Ice Cream Mountains were level by
    # their road, a test of the route as a whole passing them (review, 2026-12-06). Along a flat biome's road (a
    # savanna, the steppe of home, a river: relief 0) it stays within 4 m of the road's own ground 200 m out
    _page(page, live_server)
    relief = {rid: shape["relief"] for rid, shape in _generator().SHAPES.items()}
    seen = page.evaluate(
        """(relief) => ROUTES.filter(r => relief[r.id]).map(r => {
          buildWorld(r, 7);
          const T = world.T, stand = world.fair.stand, o = {}, B = r.biomes, share = relief[r.id];
          const across = B.map(() => 0), rise = B.map(() => 0);
          let off = 0;
          for (let s = 0; s < T.L; s += 20) {
            sampleAt(T, s, o);
            const at = d => stand(o.x + o.rx * d, o.z + o.rz * d), k = fairyBiome(r, T.L, s);
            const own = o.y - (T.hump ? T.hump(s) : 0);
            across[k] = Math.max(across[k], Math.abs(at(60) - at(-60)));
            for (const d of [-400, -250, -120, 120, 250, 400]) rise[k] = Math.max(rise[k], at(d) - own);
            const from = B[k].m, to = k + 1 < B.length ? B[k + 1].m : T.L;
            if (share[k] === 0 && s - from > 400 && to - s > 400)
              for (const d of [-200, -100, -50, 50, 100, 200]) off = Math.max(off, Math.abs(at(d) - own + 1.2));
          }
          const whole = k => share[k] >= .7;
          const low = k => across[k] < (whole(k) ? 6 : 3) || rise[k] < (whole(k) ? 20 : 12);
          const level = B.filter((b, k) => share[k] >= .4 && low(k));
          return [r.id, level.map(b => b.name.en), off <= 4];
        })""",
        relief,
    )
    assert seen == [[rid, [], True] for rid, *_ in seen], seen


@pytest.mark.django_db(transaction=True)
def test_a_humpbacked_bridge_carries_the_road_over_its_puddle_seen_but_not_felt(page: Page, live_server):
    # a puddle and a little arched bridge over it on Thumbelina (the maintainer's daughter, 2026-12-06): the road rises
    # over it in an arc and the land under it stays at the road's own level, its puddle there; the grade -- the
    # trainer's -- and the ride's climb leave the arch out: a hump of 2.4 m over 30 m, a kick a trainer answers late
    _trainer_in_its_menu(page, live_server)
    _riding(page, "thumbelina")
    seen = page.evaluate(
        """() => {
          const T = world.T, o = {}, b = world.route.biomes.find(x => x.bridges), mid = b.m + b.bridges[0].m;
          const at = s => sampleAt(T, s, o).y;
          const arch = at(mid) - (at(mid - 25) + at(mid + 25)) / 2;
          // the trainer's grade there the road's own, its heights without the arch: what was left of it came to 0.32 %
          // and 0.77 m of climb a pass (review, 2026-12-06). Read here from the road's own points, not through the
          // page's helper: one that read nothing gave a grade of 0 everywhere and passed its own check
          const ownY = s => {
            s = ((s % T.L) + T.L) % T.L; let i = 0; while (T.D[i + 1] <= s) i++;
            return T.Yroad[i] + (T.Yroad[i + 1] - T.Yroad[i]) * (s - T.D[i]) / (T.D[i + 1] - T.D[i]);
          };
          const own = s => (ownY(s + 15) - ownY(s - 15)) / 30;
          const off = d => Math.abs(gradeAt(T, mid + d) - own(mid + d)) * 100;
          const felt = Math.max(...[-12, -6, 0, 6, 12].map(off));
          sampleAt(T, mid, o);
          const beside = world.fair.stand(o.x + o.rx * 9, o.z + o.rz * 9), clear = o.y - beside;
          // the land under it at the road's own level less 1.2 m, as its walls and puddle are laid: it lost the arch
          // twice, a metre lower (review, 2026-12-06)
          const level = Math.abs(beside - (o.y - T.hump(mid) - 1.2)) < .3;
          me.s = mid - 40; me.v = 8; me.stats.gain = 0;
          const inp = { P: 200, cad: 85, mode: 'demo' };
          for (let i = 0; i < 400 && me.s < mid + 40; i++) advanceRide(.05, inp, clockT);
          let climb = 0;
          const rise = s => Math.max(0, ownY(s + .5) - ownY(s));
          for (let s = mid - 40; s < me.s - .5; s += .5) climb += rise(s);
          const puddle = scene.getObjectByName('puddle');
          // and the road's own grade there, not nothing: the trainer is given the route's hills
          let steepest = 0;
          for (let s = 0; s < T.L; s += 50) steepest = Math.max(steepest, Math.abs(gradeAt(T, s)));
          const felt0 = felt < .001 && steepest > .003, climbed = Math.abs(me.stats.gain - climb) < .05 && climb > 0;
          // its walls past the arch's ends, the bank's face there: the bank stopped a metre short of them (review)
          const Q = scene.getObjectByName('bridge').geometry.attributes.position, half = b.bridges[0].len / 2;
          let first = Infinity, last = -Infinity;
          for (let i = 0; i < Q.count; i += 3) {
            const n = routeNearest(T, Q.getX(i), Q.getZ(i)), u = ((n.s - mid) % T.L + T.L * 1.5) % T.L - T.L / 2;
            if (Math.abs(u) < 60) { first = Math.min(first, u); last = Math.max(last, u); }
          }
          const walled = first < -half - 3 && last > half + 3;
          // and the ride's file has the road's own height there, as its climb does
          me.s = mid; const filed = Math.abs(trackPoint({ P: 0, cad: 0, hr: 0 })[3] - ownY(mid)) < .15;
          // a rider's figure pitched by the arch as drawn, the trainer's grade left as it is
          const pitched = slopeAt(T, mid - 7.5) > .15 && Math.abs(slopeAt(T, mid - 60) - gradeAt(T, mid - 60)) < 1e-6;
          return [arch > 2.2, felt0, clear > 3, climbed, !!puddle, level, pitched, walled, filed];
        }"""
    )
    assert seen == [True, True, True, True, True, True, True, True, True], seen


@pytest.mark.django_db(transaction=True)
def test_the_candy_kingdom_has_its_river_across_geysers_lemonade_and_clouds(page: Page, live_server):
    # the maintainer's daughter's wishes (2026-12-06): a chocolate river crossing the road under a humpbacked bridge --
    # on one side of the road before it and on the other after --, tea geysers bursting now and then, bears lying in
    # donut rings on a lemonade pond, at its water, and cotton candy clouds over the land, its hills too
    _page(page, live_server)
    seen = page.evaluate(
        """() => {
          const r = ROUTES.find(x => x.id === 'candy-kingdom'); buildWorld(r, 5);
          const T = world.T, fair = world.fair, B = r.biomes, river = B.find(b => b.river && b.river.cross != null);
          const at = river.m + river.river.cross, off = river.river.off;
          const wet = (s, lat) => fairyInRiver(river, s, lat, 0), before = wet(at - 100, off) && !wet(at - 100, -off);
          const crosses = before && wet(at + 100, -off) && !wet(at + 100, off) && wet(at, 0);
          let geysers = 0, bursts = 0;
          scene.traverse(o => {
            if (o.name !== 'geyser') return;
            const hs = []; geysers++;
            for (let t = 0; t < 12; t += .5) { o.userData.tick(t); hs.push(o.children[1].scale.y); }
            if (Math.max(...hs) > 5 && Math.min(...hs) < 1) bursts++;
          });
          const pond = fair.ponds.find(p => !p.nohome && (B[p.biome].ponds || [])[0] && B[p.biome].ponds[0].drink);
          const bears = fair.animals.filter(a => a.kind === 'ringbear');
          const on = a => a.y === pond.water && Math.hypot(a.x - pond.x, a.z - pond.z) < pond.r;
          const afloat = bears.length && bears.every(on);
          // its ice lit by nothing, as ice shines: lit, the cubes were grey stones (review, 2026-12-06)
          const figs = [];
          const there = f => Math.hypot(f.position.x - pond.x, f.position.z - pond.z) < 1;
          scene.traverse(f => { if (f.name === 'pond' && there(f)) figs.push(f); });
          const unlit = m => m.material && !m.material.isMeshLambertMaterial;
          const shines = figs.length === 1 && figs[0].children.some(unlit);
          const P = scene.getObjectByName('clouds').children[0].geometry.attributes.position;
          let over = Infinity;
          for (let i = 0; i < P.count; i += 97) over = Math.min(over, P.getY(i) - terrainH(T, P.getX(i), P.getZ(i)));
          return [crosses, T.hump(at) > 2, geysers >= 5 && bursts === geysers, !!afloat && shines, over > 5];
        }"""
    )
    assert seen == [True, True, True, True, True], seen


@pytest.mark.django_db(transaction=True)
def test_every_kids_route_has_clouds_over_its_land_and_none_over_a_clear_sky(page: Page, live_server):
    # clouds on every route, as fits its land (the maintainer, 2026-12-06): over the land under them, its hills and
    # mountains too, and none overhead along a desert -- seen far off over the next lands
    _page(page, live_server)
    seen = page.evaluate(
        """() => ROUTES.filter(r => r.biomes && !r.of).map(r => {
          buildWorld(r, 3);
          const T = world.T, mesh = scene.getObjectByName('clouds');
          const P = mesh && mesh.children[0].geometry.attributes.position;
          let over = Infinity, clear = 0, inSight = 0;
          // over the whole box they drift over, 120 m east and west, 60 m north and south: drifting, they went 16 m
          // into hills, and they stood in the volcano's cone (review, 2026-12-06)
          const drift = [[0, 0], [-120, 0], [120, 0], [0, -60], [0, 60], [-120, 60], [120, -60]];
          const sights = world.lms.filter(l => (l.r || 0) >= 100);
          for (let i = 0; P && i < P.count; i += 53) {
            const x = P.getX(i), z = P.getZ(i), n = routeNearest(T, x, z);
            drift.forEach(([dx, dz]) => { over = Math.min(over, P.getY(i) - terrainH(T, x + dx, z + dz)); });
            if (n.d < 1100 && r.biomes[fairyBiome(r, T.L, n.s)].clear) clear++;
            if (sights.some(l => Math.hypot(l.x - x, l.z - z) < l.r)) inSight++;
          }
          // lit by nothing, as clouds shine: lit as the land is, from below they were grey lumps (review, 2026-12-06)
          const unlit = mesh.children.every(m => !m.material.isMeshLambertMaterial);
          return [r.id, !!P, over > 5, clear + inSight, unlit];
        })"""
    )
    assert seen == [[rid, True, True, 0, True] for rid, *_ in seen], seen


@pytest.mark.django_db(transaction=True)
def test_a_kids_house_s_roof_rises_to_its_ridge(page: Page, live_server):
    # a cottage's and a gingerbread house's roof halves met at the eaves, the roof upside down (the maintainer,
    # 2026-12-06): its eaves a metre or more below its ridge
    _page(page, live_server)
    seen = page.evaluate(
        """() => ['cottage', 'gingerhouse'].map(kind => {
          const [parts] = fairyModel(FAIRY_PLANTS[kind].build), ys = { ridge: -Infinity, eaves: -Infinity };
          ['lit', 'tint'].forEach(n => {
            const g = parts[n], P = g && g.attributes.position;
            for (let i = 0; P && i < P.count; i++) {
              const y = P.getY(i), z = Math.abs(P.getZ(i));
              if (y < 2) continue; // the door and the windows left out
              if (z < .3) ys.ridge = Math.max(ys.ridge, y);
              if (z > 1.6) ys.eaves = Math.max(ys.eaves, y);
            }
          });
          return [kind, ys.ridge - ys.eaves > 1];
        })"""
    )
    assert seen == [["cottage", True], ["gingerhouse", True]], seen


@pytest.mark.django_db(transaction=True)
def test_a_rainbow_stands_high_over_the_rider_on_a_slope_too(page: Page, live_server):
    # its feet on a hill's downhill side, a rainbow's violet band came down to 1.8 m over the rider's lane (review,
    # 2026-12-06): it stands no lower than the road's own land, its innermost band 3.3 m or more over the lane
    _page(page, live_server)
    low = page.evaluate(
        """() => {
          let low = Infinity;
          ROUTES.filter(r => r.biomes && !r.of).forEach(r => {
            for (let seed = 1; seed <= 8; seed++) {
              const w = buildWorld(r, seed), W = r.width, inner = W / 2 + 7 - 6 * .55 - .3, o = {};
              w.fair.rainbows.forEach(({ s, g }) => {
                sampleAt(w.T, s, o);
                low = Math.min(low, g.position.y + Math.sqrt(inner * inner - 1.5 * 1.5) - o.y);
              });
            }
          });
          return low;
        }"""
    )
    assert low > 3.3, low


@pytest.mark.django_db(transaction=True)
def test_a_rainbow_by_the_sea_stands_over_the_open_road_on_any_day(page: Page, live_server):
    """On no day on the bridge, in a tunnel or close by either's ends, whichever way the route is ridden: on one day in
    five it stood in a tunnel through the rock, its bands out of the roof over the road; nor by the start's arch, whose
    words it hid every other day (review, 2027-01-03)."""
    _page(page, live_server)
    amiss = page.evaluate(
        """() => ['sea-of-monsters', 'sea-of-monsters-reverse'].flatMap(id => {
          const { fair, T, route } = buildWorld(ROUTES.find(r => r.id === id), 1), amiss = [], o = {};
          for (let day = 1; day <= 200; day++) {
            const bows = [];
            const other = { ...fair, rnd: rng(day), rainbows: bows, stars: null };
            fairyFun(other, new THREE.Group(), route.width, fair.stand);
            if (bows.length !== route.fun.rainbows) amiss.push([id, day, bows.length]);
            bows.forEach(({ s }) => {
              sampleAt(T, s, o);
              const past = Math.min(...route.through.map(p => Math.max(p.from - s, s - p.to)));
              const dry = [12, -12].every(d => fair.stand(o.x + o.rx * d, o.z + o.rz * d) > 0);
              if (past < 25 || !dry || Math.min(s, T.L - s) < 80) amiss.push([id, day, Math.round(s)]);
            });
          }
          return amiss;
        })"""
    )
    assert not amiss, (len(amiss), amiss[:8])


@pytest.mark.django_db(transaction=True)
def test_a_little_elf_is_shorter_than_its_mushroom_house_s_door(page: Page, live_server):
    # Thumbelina's "little elves" stood 4-5 m tall, three times their doors (review, 2026-12-06): every elf shorter
    # than the door of the smallest of their houses
    _page(page, live_server)
    seen = page.evaluate(
        """() => {
          const w = buildWorld(ROUTES.find(r => r.id === 'thumbelina'), 3);
          const box = new THREE.Box3(), size = new THREE.Vector3();
          const elves = w.fair.animals.filter(a => a.kind === 'elf').map(a => box.setFromObject(a.g).getSize(size).y);
          const door = (1.3 + .45) * FAIRY_PLANTS.elfhouse.size[0]; // its arch's top, at the smallest house's size
          return [elves.length > 0, Math.max(...elves) < door];
        }"""
    )
    assert seen == [True, True], seen


@pytest.mark.django_db(transaction=True)
def test_a_kids_plant_chunk_out_of_the_camera_s_view_is_not_drawn(page: Page, live_server):
    # drawn behind the camera too, 39 to 74 % of the plants' triangles were for nothing (review, 2026-12-06): a chunk
    # wholly behind it is hidden, and the one the rider rides through is drawn
    _trainer_in_its_menu(page, live_server)
    _riding(page, "flower-kitties")
    seen = page.evaluate(
        """() => {
          me.s = 2500; me.vis = null; cam.cinit = false; cam.init = false;
          for (let i = 0; i < 4; i++) drawFrame(50);
          const ahead = new THREE.Vector3(); camera.getWorldDirection(ahead);
          const p = camera.position, chunks = world.fair.chunks.filter(c => c.R != null);
          const side = c => (c.x - p.x) * ahead.x + (c.y - p.y) * ahead.y + (c.z - p.z) * ahead.z;
          const behind = chunks.filter(c => side(c) < -c.R && Math.hypot(c.x - p.x, c.z - p.z) - c.r < c.far);
          const here = chunks.filter(c => Math.hypot(c.x - p.x, c.z - p.z) < c.r * .5 && c.far >= 300);
          const hidden = behind.every(c => c.meshes.every(m => !m.visible));
          return [behind.length > 0, hidden, here.some(c => c.meshes[0].visible)];
        }"""
    )
    assert seen == [True, True, True], seen


@pytest.mark.django_db(transaction=True)
def test_the_words_of_a_kids_ride_stay_off_the_countdown_on_a_phone_held_upright(page: Page, live_server):
    # raised over the star count, a ride together's first words ran across the countdown's digits at 360 by 640
    # (review, 2026-12-06): a line said while the countdown shows keeps its own place to its end -- moved as the
    # countdown went, it jumped 42 px while read (review, 2026-12-06) --, and one said after it stands over the map
    # card and its stars, as tall as the card is (the maintainer, 2026-12-08: 292 px left it 16 px over in Kazakh)
    page.set_viewport_size({"width": 360, "height": 640})
    _trainer_in_its_menu(page, live_server)
    page.evaluate("() => { pickRoute('thumbelina'); settings.mode = 'free'; $('#bots').value = '0'; startRace(); }")
    page.wait_for_function("phase === 'countdown'", polling=100)
    rect = "s => { const b = $(s).getBoundingClientRect(); return [Math.round(b.top), Math.round(b.bottom)]; }"
    page.evaluate("() => { drawFrame(16); toast('first words', 4); }")
    said, place = page.evaluate(rect, "#toast"), page.evaluate("() => getComputedStyle($('#toast')).bottom")
    page.evaluate("() => { phase = 'race'; cdT = -1; drawFrame(16); }")
    gone = page.evaluate(rect, "#toast")
    page.evaluate("() => toast('later words', 4)")
    page.wait_for_timeout(100)  # the map card's height taken (--tr-h)
    later, card = page.evaluate(rect, "#toast"), page.evaluate(rect, "#hudTR")
    assert place == "250px" and said == gone, (place, said, gone)  # under the digits, kept while read
    assert later[1] <= card[0] < said[1], (later, card, said)  # over the card with its stars, raised from there


@pytest.mark.django_db(transaction=True)
def test_a_kids_ride_s_star_count_stays_clear_of_the_demo_panel_on_a_phone_held_sideways(page: Page, live_server):
    # at the map card's foot, which a phone held sideways lays the demo power panel over, the count was hidden at 568
    # by 320 and 640 by 360 (review, 2026-12-06): there it goes under the grade, whole
    page.set_viewport_size({"width": 568, "height": 320})
    _trainer_in_its_menu(page, live_server, "kk")
    _riding(page, "candy-kingdom")
    for width, height in ((568, 320), (640, 360)):
        page.set_viewport_size({"width": width, "height": height})
        seen = page.evaluate(
            """() => {
              world.fair.starsGot = 12; drawFrame(200);
              const box = q => $(q).getBoundingClientRect();
              const n = box('#hudStars b'), d = box('#demo'), c = box('.mapcard');
              const apart = n.bottom <= d.top || d.bottom <= n.top || n.right <= d.left || d.right <= n.left;
              const whole = n.left >= c.left && n.right <= c.right && n.top >= c.top && n.bottom <= c.bottom;
              return [!$('#demo').classList.contains('hidden'), apart, whole, $('#hudStars b').textContent];
            }"""
        )
        assert seen == [True, True, True, "12"], (width, seen)


@pytest.mark.django_db(transaction=True)
def test_a_kids_house_stands_at_its_door_s_ground_on_a_plinth_down_its_slope(page: Page, live_server):
    # stood at the lowest ground round it, a house's door faced the road's bank or a slope up to it, buried up to 2.2 m
    # (review, 2026-12-06): its floor is the ground before its door, its plinth reaching the ground behind it
    _page(page, live_server)
    seen = page.evaluate(
        """() => {
          const m = new THREE.Matrix4(), p = new THREE.Vector3(), q = new THREE.Quaternion(), k = new THREE.Vector3();
          const ahead = new THREE.Vector3(), v = new THREE.Vector3();
          const out = { houses: 0, buried: 0, hanging: 0, stones: 0, plinths: [] };
          for (const [kind, def] of Object.entries(FAIRY_PLANTS).filter(([, d]) => d.face)) {
            let low = 0;
            Object.values(fairyModel(def.build)[0]).forEach(g => {
              if (g && g.attributes) g.computeBoundingBox(), low = Math.min(low, g.boundingBox.min.y);
            });
            if (low > -2.2) out.plinths.push(kind);
          }
          for (const seed of [1, 4]) for (const r of ROUTES.filter(r => r.biomes && !r.of)) {
            const w = buildWorld(r, seed), stand = w.fair.stand;
            scenery.traverse(o => {
              if (!o.isInstancedMesh || o.name !== 'plants' || o.material !== w.fair.mats.inst) return;
              const def = FAIRY_PLANTS[o.userData.kind];
              if (!def.face) return;
              for (let i = 0; i < o.count; i++) {
                o.getMatrixAt(i, m); m.decompose(p, q, k);
                const floor = p.y + (def.sink != null ? def.sink : .05), f = def.room * k.x;
                ahead.set(0, 0, 1).applyQuaternion(q); out.houses++;
                // the ground from its front wall to past its door's step, a quarter of a metre at a time
                for (let d = .45 * f; d <= 1.1 * f; d += .25) {
                  if (stand(p.x + ahead.x * d, p.z + ahead.z * d) > floor + .3) { out.buried++; break; }
                }
                // and none lower round it than its plinth reaches
                for (let a = 0; a < Math.PI * 2; a += Math.PI / 8) {
                  const g = stand(p.x + Math.sin(a) * f * .8, p.z + Math.cos(a) * f * .8);
                  if (g < floor - 2.5 * k.x) { out.hanging++; break; }
                }
                // an elf house's stepping stones down in the land before its door, as deep as its model sets them
                // (review, 2026-12-06)
                const stones = o.userData.kind === 'elfhouse' ? [[0, 1.95, .38], [.25, 2.6, .32], [-.1, 3.2, .3]] : [];
                stones.forEach(([x, z, r]) => {
                  const pos = o.geometry.attributes.position;
                  let low = 0;
                  for (let n = 0; n < pos.count; n++) {
                    if (Math.hypot(pos.getX(n) - x, pos.getZ(n) - z) < r + .01) low = Math.min(low, pos.getY(n));
                  }
                  v.set(x, 0, z).multiplyScalar(k.x).applyQuaternion(q).add(p);
                  if (stand(v.x, v.z) < p.y + low * k.x) out.stones++;
                });
              }
            });
          }
          return out;
        }"""
    )
    assert seen["houses"] > 100 and not seen["plinths"], seen
    assert seen["buried"] == seen["hanging"] == seen["stones"] == 0, seen


@pytest.mark.django_db(transaction=True)
def test_every_kids_plant_lies_within_its_chunk_s_view_sphere(page: Page, live_server):
    # a chunk is hidden when its sphere leaves the camera's view: sized 10 m round and 16 m up whatever its plants, a
    # pyramid reached 34 m past it and vanished at the screen's edge while in view (review, 2026-12-06)
    _page(page, live_server)
    past = page.evaluate(
        """() => {
          const v = new THREE.Vector3(), m = new THREE.Matrix4(), mid = new THREE.Vector3(), past = {};
          for (const r of ROUTES.filter(r => r.biomes && !r.of)) {
            buildWorld(r, 3).fair.chunks.forEach(c => {
              mid.set(c.x, c.y, c.z);
              c.meshes.forEach(o => {
                const pos = o.geometry.attributes.position;
                for (let j = 0; j < (o.count || 1); j++) {
                  if (o.isInstancedMesh) o.getMatrixAt(j, m); else { o.updateMatrixWorld(); m.copy(o.matrixWorld); }
                  for (let i = 0; i < pos.count; i++) {
                    const d = v.fromBufferAttribute(pos, i).applyMatrix4(m).distanceTo(mid) - c.R;
                    if (d > .01) past[o.userData.kind] = Math.max(past[o.userData.kind] || 0, +d.toFixed(1));
                  }
                }
              });
            });
          }
          return past;
        }"""
    )
    assert past == {}, past


@pytest.mark.django_db(transaction=True)
def test_a_low_cotton_candy_cloud_floats_clear_of_the_land_under_it(page: Page, live_server):
    # hung 5 m over the lowest ground under it, a big one lay 10 m deep in a hillside (review, 2026-12-06)
    _page(page, live_server)
    deepest = page.evaluate(
        """() => {
          const v = new THREE.Vector3(), m = new THREE.Matrix4(); let deepest = -Infinity, n = 0;
          for (const seed of [1, 2, 3]) {
            const w = buildWorld(ROUTES.find(r => r.id === 'candy-kingdom'), seed);
            scenery.traverse(o => {
              if (!o.isInstancedMesh || o.userData.kind !== 'cottoncloud') return;
              const pos = o.geometry.attributes.position;
              for (let j = 0; j < o.count; j++, n++) {
                o.getMatrixAt(j, m);
                for (let i = 0; i < pos.count; i++) {
                  v.fromBufferAttribute(pos, i).applyMatrix4(m);
                  deepest = Math.max(deepest, w.fair.stand(v.x, v.z) - v.y);
                }
              }
            });
          }
          return [n, +deepest.toFixed(2)];
        }"""
    )
    assert deepest[0] > 100 and deepest[1] < 0, deepest


@pytest.mark.django_db(transaction=True)
def test_a_low_cotton_candy_cloud_keeps_the_balls_it_is_built_of(page: Page, live_server):
    # as the sky's clouds keep theirs: the desktop app draws each ball as a soft puff where it is
    _page(page, live_server)
    kept = page.evaluate(
        """() => {
          buildWorld(ROUTES.find(r => r.id === 'candy-kingdom'), 1);
          let puffs = null, outside = 0, others = 0;
          scenery.traverse(o => {
            if (!o.isInstancedMesh || o.name !== 'plants') return;
            if (o.userData.kind !== 'cottoncloud') { if (o.userData.puffs) others++; return; }
            puffs = o.userData.puffs; o.geometry.computeBoundingBox();
            const box = o.geometry.boundingBox, v = new THREE.Vector3();
            // each ball's middle inside the figure, and the figure no further out than its balls reach
            for (const p of puffs) if (!box.containsPoint(v.set(p[0], p[1], p[2]))) outside++;
            const reach = (k, r) => Math.max(...puffs.map(p => p[k] + p[r]));
            if (box.max.x > reach(0, 3) + .01 || box.max.y > reach(1, 4) + .01) outside++;
            if (box.min.y < Math.min(...puffs.map(p => p[1] - p[4])) - .01) outside++;
          });
          return { n: puffs && puffs.length, outside, others, colour: puffs && typeof puffs[0][6] };
        }"""
    )
    assert kept == {"n": 7, "outside": 0, "others": 0, "colour": "number"}, kept


@pytest.mark.django_db(transaction=True)
def test_every_band_of_a_kids_rainbow_comes_down_to_the_land(page: Page, live_server):
    # stood no lower than the road's own land, a rainbow on a hill's side hung its downhill foot 1.5 m over the land
    # (review, 2026-12-06): each band goes on down to it
    _page(page, live_server)
    worst = page.evaluate(
        """() => {
          const v = new THREE.Vector3(), feet = new THREE.Vector3(); let worst = -Infinity, n = 0;
          ROUTES.filter(r => r.biomes && !r.of).forEach(r => {
            for (let seed = 1; seed <= 4; seed++) {
              const w = buildWorld(r, seed), R = r.width / 2 + 7;
              w.fair.rainbows.forEach(({ g }) => {
                g.updateMatrixWorld(true);
                const pts = [];
                g.traverse(o => {
                  if (!o.isMesh) return;
                  const pos = o.geometry.attributes.position;
                  for (let i = 0; i < pos.count; i++) {
                    pts.push(v.fromBufferAttribute(pos, i).applyMatrix4(o.matrixWorld).clone());
                  }
                });
                for (let j = 0; j < 7; j++) for (const side of [1, -1]) {
                  feet.set(side * (R - j * .55), 0, 0).applyMatrix4(g.matrixWorld); n++;
                  let low = Infinity;
                  pts.forEach(p => { if (Math.hypot(p.x - feet.x, p.z - feet.z) < .32) low = Math.min(low, p.y); });
                  worst = Math.max(worst, low - w.fair.stand(feet.x, feet.z));
                }
              });
            }
          });
          return [n, +worst.toFixed(2)];
        }"""
    )
    assert worst[0] > 100 and worst[1] <= 0, worst


@pytest.mark.django_db(transaction=True)
def test_a_lemon_slice_on_the_lemonade_has_a_lemon_s_yellow_rind_darker_than_the_drink(page: Page, live_server):
    # their rind olive green, the slices read as limes (review, 2026-12-06); as yellow as the drink, they vanished in it
    _page(page, live_server)
    rinds = page.evaluate(
        """() => {
          buildWorld(ROUTES.find(r => r.id === 'candy-kingdom'), 2);
          const c = new THREE.Color(), hsl = {}, out = [];
          const lum = col => [col.r, col.g, col.b].map(v => v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)
            .reduce((a, v, i) => a + v * [.2126, .7152, .0722][i], 0), drink = lum(new THREE.Color(0xfff59d));
          scenery.traverse(o => {
            if (o.name !== 'pond') return;
            o.traverse(m => {
              if (!m.isMesh || !m.geometry.attributes.color) return;
              const pos = m.geometry.attributes.position, col = m.geometry.attributes.color;
              for (let i = 0; i < pos.count; i++) {
                if (Math.abs(pos.getY(i) - .05) > .001) continue; // a slice's rind, under its flesh
                c.fromBufferAttribute(col, i); c.getHSL(hsl);
                out.push([Math.round(hsl.h * 360), +((drink + .05) / (lum(c) + .05)).toFixed(2)]);
              }
            });
          });
          return out;
        }"""
    )
    assert rinds and all(40 <= hue <= 60 and apart >= 1.3 for hue, apart in rinds), sorted(set(map(tuple, rinds)))


@pytest.mark.django_db(transaction=True)
def test_a_giant_leader_dragon_circles_over_the_volcano_s_dragons_breathing_fire_now_and_then(page: Page, live_server):
    # the maintainer's daughter, 2026-12-06: one giant leader over the volcano's dragons, flames out of its mouth ahead
    _page(page, live_server)
    seen = page.evaluate(
        """() => {
          const w = buildWorld(ROUTES.find(r => r.id === 'dragon-volcano'), 3);
          const v = w.lms.find(l => l.type === 'volcano');
          const over = w.fair.animals.filter(a => a.move === 'fly' && Math.hypot(a.x - v.x, a.z - v.z) < 1);
          const lead = over.find(a => a.leader), others = over.filter(a => !a.leader);
          const span = (a, f, start) => {
            let x = start;
            for (let t = 0; t < 200; t += .5) x = f(x, FAIRY_MOVES.fly(a, t).up);
            return x;
          };
          const lowest = span(lead, Math.min, Infinity);
          const highest = Math.max(...others.map(a => span(a, Math.max, -Infinity)));
          // its fire on and off over two of its rounds of breath, and when on, out of its head ahead of it
          let on = 0, off = 0, ahead = 1;
          const body = new THREE.Vector3(), flame = new THREE.Vector3();
          for (let t = 0; t < 18; t += .25) {
            const p = FAIRY_MOVES.fly(lead, t);
            lead.g.position.set(p.x, p.up, p.z); lead.g.rotation.set(0, p.head, p.bank || 0, 'YXZ');
            fairyPose(lead, p, t);
            if (!lead.fire.visible) { off++; continue; }
            on++; lead.g.updateMatrixWorld(true);
            // from its head to the flame's farthest billow: at the snout, the fire's own place is ahead whichever way
            // the flame points (review, 2026-12-06)
            lead.g.userData.parts.head.getWorldPosition(body);
            lead.fire.children[lead.fire.children.length - 1].getWorldPosition(flame);
            const dx = flame.x - body.x, dz = flame.z - body.z, l = Math.hypot(dx, dz);
            ahead = Math.min(ahead, (Math.sin(p.head) * dx + Math.cos(p.head) * dz) / l);
          }
          const bigger = lead.sc / Math.max(...others.map(a => a.sc));
          const leaders = over.filter(a => a.leader).length;
          // and the others over the volcano too: the leader's branch let a low flier's flight take theirs, inside it
          // (review, 2026-12-06)
          const under = Math.min(...others.map(a => span(a, Math.min, Infinity))) - v.h;
          const fire = on > 0 && off > 0;
          const tall = +bigger.toFixed(1), aim = +ahead.toFixed(2);
          return [leaders, tall, lowest > highest, fire, aim, others.length, +under.toFixed(1)];
        }"""
    )
    leaders, bigger, over, flames, ahead, others, under = seen
    assert leaders == 1 and bigger >= 1.5 and over and flames and ahead > 0.9, seen
    assert others >= 2 and under > 0, seen


@pytest.mark.django_db(transaction=True)
def test_dragon_volcano_s_lands_hold_tents_banners_ruins_smoking_vents_and_bones(page: Page, live_server):
    # "it is somewhat empty round Dragon Volcano" (the maintainer's daughter, 2026-12-06)
    _page(page, live_server)
    counts = page.evaluate(
        """() => {
          const w = buildWorld(ROUTES.find(r => r.id === 'dragon-volcano'), 3), n = {};
          // a kind's instances: each chunk's lit mesh once
          scenery.traverse(o => {
            const kind = o.userData.kind;
            if (!o.isInstancedMesh || o.name !== 'plants' || o.material !== w.fair.mats.inst) return;
            if (['tent', 'banner', 'ruin', 'fumarole', 'bones'].includes(kind)) n[kind] = (n[kind] || 0) + o.count;
          });
          return n;
        }"""
    )
    # each kept off the road by as far as its model reaches: the bones' and a ruin's fallen blocks lay on the shoulder
    # (review, 2026-12-06)
    past = page.evaluate(
        """() => ['tent', 'banner', 'ruin', 'fumarole', 'bones']
          .map(k => [k, +(fairyBounds(fairyModel(FAIRY_PLANTS[k].build)[0]).reach - FAIRY_PLANTS[k].room).toFixed(2)])
          .filter(([, d]) => d > 0)"""
    )
    assert past == [], past
    assert counts.get("tent", 0) >= 15 and counts.get("banner", 0) >= 20, counts
    assert counts.get("ruin", 0) >= 6 and counts.get("fumarole", 0) >= 40 and counts.get("bones", 0) >= 20, counts


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", ["ru", "kk", "en"])
def test_a_kids_route_starts_and_finishes_under_an_old_portal_its_words_in_runes(page: Page, live_server, lang: str):
    # the maintainer's daughter, 2026-12-06: an old abandoned portal, "start" and "finish" in runes on it; its pillars
    # end under the lintel -- through it, their tops hid its words' ends -- and stand off the road; and it is drawn in
    # a few calls, its stone one mesh -- a mesh a block, it took 16-18 (review, 2026-12-06)
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang={lang}")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    page.evaluate(_SCENE)
    seen = page.evaluate(
        """() => {
          const a = buildWorld(ROUTES.find(r => r.id === 'thumbelina'), 3).arches.both, w = a.userData.w;
          const at = a.position.clone(), turn = a.rotation.clone(), v = new THREE.Vector3();
          a.position.set(0, 0, 0); a.rotation.set(0, 0, 0); a.updateMatrixWorld(true);
          const foot = new THREE.Box3().setFromObject(a.getObjectByName('lintel')).min.y;
          let high = -Infinity, inner = Infinity, calls = 0;
          a.getObjectByName('stone').traverse(m => {
            if (!m.isMesh) return;
            const pos = m.geometry.attributes.position;
            for (let i = 0; i < pos.count; i++) {
              v.fromBufferAttribute(pos, i).applyMatrix4(m.matrixWorld);
              high = Math.max(high, v.y); inner = Math.min(inner, Math.abs(v.x));
            }
          });
          a.traverse(m => { if (m.isMesh) calls += m.geometry.groups.length || 1; });
          a.position.copy(at); a.rotation.copy(turn); a.updateMatrixWorld(true);
          const other = buildWorld(ROUTES.find(r => r.id === 'center')).arches.both;
          const words = a.userData.text.replace(/ /g, ''), over = +(high - foot).toFixed(3);
          const off = +(inner - w / 2).toFixed(2);
          return [a.userData.portal, a.userData.runes.join(''), words, over, off, calls, other.userData.portal,
            !!other.getObjectByName('lintel')];
        }"""
    )
    portal, runes, words, over, off_road, calls, other_portal, other_lintel = seen
    assert portal and runes == words and over <= 0.01 and off_road >= 0.2 and calls <= 4, seen
    assert not other_portal and not other_lintel, seen


@pytest.mark.django_db(transaction=True)
def test_a_kids_portal_is_the_same_stone_in_every_language(page: Page, live_server):
    # seeded by its words' length, riders of one ride in two languages saw its blocks set apart (review, 2026-12-06)
    _page(page, live_server)
    same = page.evaluate(
        """() => {
          const stone = text => {
            const g = new THREE.Group(); g.userData = { text, size: ARCH, w: null, portal: true }; archParts(g, 6);
            return Array.from(g.getObjectByName('stone').children[0].geometry.attributes.position.array).join(',');
          };
          const en = stone('START / FINISH');
          const ru = stone('\u0421\u0422\u0410\u0420\u0422 / \u0424\u0418\u041d\u0418\u0428');
          // and built again over a road of another width -- a ride started elsewhere: its old parts freed, nothing
          // thrown (review, 2026-12-06)
          const g = new THREE.Group(); g.userData = { text: 'START / FINISH', size: ARCH, w: null, portal: true };
          archParts(g, 6);
          let owned = 0, freed = 0;
          g.traverse(o => { if (o.geometry) { owned++; o.geometry.addEventListener('dispose', () => freed++); } });
          archParts(g, 9);
          return [ru === en, stone('START') === en, owned > 0 && freed === owned && !!g.getObjectByName('stone')];
        }"""
    )
    assert same == [True, True, True], same


# Dragon Volcano's eggs (js/fairy.js fairyEggs; the maintainer, 2026-12-07), its world built for the test's own seed
_VOLCANO = "ROUTES.find(r => r.id === 'dragon-volcano')"


@pytest.mark.django_db(transaction=True)
def test_dragon_volcano_s_lair_keeps_a_dozen_eggs_by_its_road_the_same_on_every_page(page: Page, live_server):
    # baby dragons hatch now and then from its eggs: a dozen lie in its lair at a time, past the road's shoulder, each
    # at one of twice as many places, and each next one where none lies -- the same places and turns on every page
    _page(page, live_server)
    seen = page.evaluate(
        f"""() => {{
          const r = {_VOLCANO}, k = r.biomes.findIndex(b => b.eggs), lair = r.biomes[k];
          const w = buildWorld(r, 5), eg = w.fair.eggs, to = k + 1 < r.biomes.length ? r.biomes[k + 1].m : w.T.L;
          const inLair = eg.places.every(p => p.s >= lair.m && p.s < to);
          const clear = Math.min(...eg.places.map(p => routeGap(w.T, p.x, p.z))) - (r.width / 2 + 2.5);
          const apartM = (p, i) => eg.places.slice(i + 1).map(q => Math.hypot(p.x - q.x, p.z - q.z));
          const nearest = Math.min(...eg.places.flatMap(apartM));
          const turns = e => Array.from({{ length: 300 }}, (_, m) => fairyEggPlace(e, m).s).join();
          const once = turns(eg), same = turns(buildWorld(r, 5).fair.eggs) === once;
          let apart = true; // the n lying, those in their turns and the one rising, each at a place of its own
          const there = eg.n + EGG_AT_ONCE + 1;
          const lying = m => new Set(Array.from({{ length: there }}, (_, i) => fairyEggPlace(eg, m + i))).size;
          for (let m = 0; m < 300; m++) apart = apart && lying(m) === there;
          return [eg.n, eg.places.length, inLair, clear > 0, nearest >= 5, same, apart];
        }}"""
    )
    assert seen == [12, 24, True, True, True, True, True], seen


@pytest.mark.django_db(transaction=True)
def test_an_egg_hatches_its_baby_burrows_and_another_rises_elsewhere_three_in_their_turns_at_a_time(
    page: Page, live_server
):
    # it rocks, its cap flies off, its baby looks round, hops out towards the road and burrows, the shell going down
    # with it; as it hides an egg rises at another place -- three eggs in their turns at a time, each baby its own
    _page(page, live_server)
    seen = page.evaluate(
        f"""() => {{
          const w = buildWorld({_VOLCANO}, 5), fair = w.fair, eg = fair.eggs, N = 400, t0 = N * EGG_EVERY_S;
          const p = fairyEggPlace(eg, N), q = fairyEggPlace(eg, N + eg.n), egg = m => eg.slots[m % eg.slots.length];
          const at = (u, c) => fairyEggsTick(fair, t0 + u, c.x, c.z);
          // the baby of the egg whose turn began at t0: the others in their turns may be in sight too
          const out = () => [eg.babies[N % eg.babies.length]].filter(g => g.visible);
          const seen = {{}};
          at(1, p); seen.rocks = egg(N).visible && egg(N).rotation.z !== 0 && out().length === 0;
          at(EGG_T.OPEN - .05, p); seen.capFirst = out().length === 0; // its baby up once its cap is off
          // its cap lies upside down on the land where it fell, its height over it -- the egg's whose cap falls the
          // furthest up or down a bank among the next 60
          const slope = m => Math.abs(fairyEggPlace(eg, m).capY);
          let M = N;
          for (let m = N; m < N + 60; m++) if (slope(m) > slope(M)) M = m;
          const pm = fairyEggPlace(eg, M), capTall = (EGG_MID + EGG_R * EGG_TALL - EGG_CRACK_M) * pm.sc;
          fairyEggsTick(fair, M * EGG_EVERY_S + 5, pm.x, pm.z);
          const cap = egg(M).userData.parts.cap.getWorldPosition(new THREE.Vector3());
          const lies = Math.abs(cap.y - capTall - fair.stand(cap.x, cap.z));
          seen.capDown = slope(M) > .05 && lies < .02 * pm.sc + .01;
          at(5, p); const b = out();
          seen.hatched = b.length === 1 && egg(N).userData.parts.cap.position.x > .5
            && Math.hypot(b[0].position.x - p.x, b[0].position.z - p.z) < 1;
          // going down with its shell, out where it hopped to, nearer the road
          at(9, p); const d = out()[0], gap = o => routeGap(w.T, o.x, o.z);
          seen.burrows = out().length === 1 && d.position.y < p.land && egg(N).position.y < p.y
            && gap(d.position) < gap(p) - .5;
          at(10.2, p); seen.gone = out().length === 0 && !egg(N).visible;
          at(10.6, q); seen.rises = egg(N + eg.n).visible && egg(N + eg.n).position.y < q.y;
          at(12.5, q); seen.risen = Math.abs(egg(N + eg.n).position.y - q.y) < 1e-6;
          seen.elsewhere = Math.hypot(p.x - q.x, p.z - q.z) > 5;
          // every egg in its turn has a baby of its own, out from its cap's fall till it has burrowed -- three in
          // their turns at a time, a turn taking longer than the eggs are apart
          let own = true, outS = 0;
          for (let u = 0; u < 120; u += .1) {{
            const t = t0 + u, last = Math.floor(t / EGG_EVERY_S);
            for (let m = last - EGG_AT_ONCE + 1; m <= last; m++) {{
              const um = t - m * EGG_EVERY_S, pm = fairyEggPlace(eg, m), baby = eg.babies[m % eg.babies.length];
              fairyEggsTick(fair, t, pm.x, pm.z);
              own = own && baby.visible === (um >= EGG_T.OPEN && um < EGG_T.DUG);
              const off = Math.hypot(baby.position.x - pm.x, baby.position.z - pm.z);
              if (baby.visible) {{ outS += .1; own = own && off < 3; }}
            }}
          }}
          seen.eachItsOwn = own && EGG_AT_ONCE === 3; seen.outShare = +(outS / 120).toFixed(2);
          // seconds before its day's start the eggs lie as they will at it: wrapped to the day's end, they all moved
          // at once at midnight (review, 2026-12-07)
          const first = fairyEggPlace(eg, 0), lie = t => {{
            fairyEggsTick(fair, t, first.x, first.z);
            return eg.slots.map(g => g.visible && g.position.toArray().join()).join();
          }};
          seen.beforeTheDay = lie(-3) === lie(0);
          // its turn as it ends looking round, and its roll as it starts to burrow, with no jump: they jumped 24 and 15
          // degrees (review, 2026-12-07)
          const pose = u => {{ at(u, p); const g = out()[0]; return [g.rotation.y, g.rotation.z]; }};
          const jump = (u, k) => Math.abs(pose(u + .002)[k] - pose(u - .002)[k]);
          seen.smooth = jump(EGG_T.LOOK, 0) < .03 && jump(EGG_T.HOP, 1) < .03;
          return seen;
        }}"""
    )
    share = seen.pop("outShare")
    assert all(seen.values()) and 1.5 < share < 1.9, (seen, share)  # babies out at a time, on average


@pytest.mark.django_db(transaction=True)
def test_a_rider_meets_some_five_hatchings_a_lap(page: Page, live_server):
    # one or two a lap were hardly ever seen (the maintainer, 2026-12-13): riding round at 25 km/h from ten times of
    # the day, a baby out within 100 m ahead of the rider
    _page(page, live_server)
    laps = page.evaluate(
        f"""() => {{
          const w = buildWorld({_VOLCANO}, 5), eg = w.fair.eggs, L = w.T.L, v = 25 / 3.6, C = EGG_EVERY_S;
          return Array.from({{ length: 10 }}, (_, k) => {{
            const start = 3600 + k * 7777, met = new Set();
            for (let t = 0; t < L / v; t += .5) {{
              const now = start + t, last = Math.floor(now / C);
              for (let N = last - EGG_AT_ONCE + 1; N <= last; N++) {{
                const u = now - N * C, p = fairyEggPlace(eg, N);
                if (u > EGG_T.ROCK && u < EGG_T.DUG && ((p.s - v * t) % L + L) % L < 100) met.add(N);
              }}
            }}
            return met.size;
          }});
        }}"""
    )
    # on average: every 12 s came to one or two a lap; and no lap in which none is met
    assert 3.5 <= sum(laps) / len(laps) <= 8.0 and min(laps) >= 1, laps
