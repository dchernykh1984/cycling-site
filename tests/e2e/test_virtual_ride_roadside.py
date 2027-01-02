"""What a route's data says of its road by stretches (js/roadside.js): its marks, shoulders, rails, blocks and walls,
what grows by it and round it: each where its points say, on its own side, once on a road ridden out and back."""

import itertools

import pytest
from playwright.sync_api import Page

pytestmark = pytest.mark.scenes

# A road 1200 m long ridden out and back round a circle at its far end, on a slope of its own. Its points stand every
# 60 m; the last two before the circle are a metre and a half apart, as a road's end may have them. `more` is what the
# test says of it
ROAD = """more => {
  const origin = { lat: 43.29, lon: 76.79 }, at = (x, z) => {
    const { lat, lon } = unproj(x, z, origin); return [lat, lon, 902 + x * .02];
  };
  const there = Array.from({ length: 21 }, (_, k) => [k * 60, 30 * Math.sin(k / 4)]);
  const [ex, ez] = there[20], round = Array.from({ length: 13 }, (_, k) => {
    const a = Math.PI * (k / 12 * 1.7 - .85); return [ex + 14 + 11 * Math.cos(Math.PI - a), ez + 11 * Math.sin(a)];
  });
  there.splice(20, 0, [ex - 1.5, ez]);
  const grid = { lat: [43.33, -.002, 41], lon: [76.75, .002, 56] };
  const h = Array.from({ length: 41 * 56 }, (_, k) => {
    const p = proj(43.33 - Math.floor(k / 56) * .002, 76.75 + k % 56 * .002, origin);
    return 900 + p.x * .02 + p.z * .05;
  });
  const route = {
    id: 'side-test', city: 'almaty', name: 'side', names: { en: 'side' }, desc: '', loop: true, width: 7, lanes: 2,
    scenery: 'gorge', origin, pts: [...there, ...round, ...there.slice().reverse()].map(p => at(...p)),
    trees: { firs: [] }, relief: { ...grid, h }, fine: 6,
    land: { tones: [[600, '#a39a66'], [1200, '#7c8650']], by: [[0, '#a0965f', '#93866a', '#a79a7a']] },
  };
  // `line`: places on the ground alone, a line's, a ring's or a tree's
  Object.assign(route, eval(more)((...p) => p.map(q => at(...q).slice(0, 2))));
  if (!scene) {
    scene = new THREE.Scene(); renderer = { capabilities: { getMaxAnisotropy: () => 1 } }; makeMaterials();
  }
  ROUTES.push(route);
  window.T = buildWorld(route).T;
  window.named = name => { const all = []; scenery.traverse(o => { if (o.name === name) all.push(o); }); return all; };
  // every corner of a mesh, or the middle of each of its instances
  window.corners = m => {
    if (m.isInstancedMesh) {
      const M = new THREE.Matrix4(), out = [];
      for (let i = 0; i < m.count; i++) { m.getMatrixAt(i, M); out.push(M.elements.slice(12, 15)); }
      return out;
    }
    const p = m.geometry.attributes.position;
    return Array.from({ length: p.count }, (_, i) => [p.getX(i), p.getY(i), p.getZ(i)]);
  };
  // where a place is by the road there: metres along it, past its edge, on which side of it, over it
  window.by = ([x, y, z]) => {
    let i = 0, d = 1e9;
    for (let k = 0; k < T.N; k++) {
      const e = T.again[k] ? 1e9 : Math.hypot(T.X[k] - x, T.Z[k] - z); if (e < d) { d = e; i = k; }
    }
    const out = (x - T.X[i]) * -T.TZ[i] + (z - T.Z[i]) * T.TX[i];
    return { s: T.D[i], off: Math.abs(out) - halfAt(T, T.D[i]), side: Math.sign(out), up: y - T.Y[i] };
  };
  window.range = (all, key) => [Math.min(...all.map(p => p[key])), Math.max(...all.map(p => p[key]))];
}"""

# a hump's boards: the side of the road, the point they stand at, which way their riders go
HUMPS = [[1, 4, 1], [-1, 7, 1], [1, 10, -1], [-1, 13, -1]]


def _near(value):
    return pytest.approx(value, abs=0.012)


def _road(page: Page, live_server, more: str) -> None:
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof ROUTES !== 'undefined' && typeof buildWorld === 'function'")
    page.evaluate(ROAD, more)


@pytest.mark.django_db(transaction=True)
def test_a_road_is_marked_by_its_stretches_and_none_of_it_twice(page: Page, live_server):
    _road(
        page,
        live_server,
        """() => ({ marks: [
          [0, { centre: 'dash' }], [5.5, { centre: 'line', edge: null, road: '#8b8e8c' }], [10, { centre: 'dash' }],
        ] })""",
    )
    found = page.evaluate("""() => named('road').map(m => {
      const p = m.geometry.attributes.position, I = m.geometry.index.array, s = [];
      for (let k = 0; k < I.length; k += 6) s.push(by([p.getX(I[k]), p.getY(I[k]), p.getZ(I[k])]).s);
      return s.filter(v => v > 30 && v < 1190).map(Math.round); // clear of the lap's own seam and the circle
    })""")
    dashed, solid = found  # one mesh a kind of marking, the first and the last stretch in one
    assert min(solid) >= 325 and max(solid) <= 605, (min(solid), max(solid))
    assert not [s for s in dashed if 338 < s < 592], "the dashes go on under the line"
    drawn = sorted(dashed + solid)
    twice = [a for a, b in itertools.pairwise(drawn) if a == b]
    assert twice == [] and max(b - a for a, b in itertools.pairwise(drawn)) <= 5


@pytest.mark.django_db(transaction=True)
def test_an_edge_line_may_be_of_one_colour_on_the_left_and_another_on_the_right(page: Page, live_server):
    """Yellow by the barrier on the left and none on the right, as below the eco post on the way to the Big Almaty Lake
    (the maintainer's film of it, 2026-12-26)."""
    _road(page, live_server, "() => ({})")
    found = page.evaluate("""() => [['#ff0000', null], [null, '#ff0000'], '#ff0000', null].map(edge => {
      const pic = roadTexture(2, false, null, { edge, road: '#101010', centre: false }).image, w = pic.width;
      const row = pic.getContext('2d').getImageData(0, 5, w, 1).data, at = [];
      for (let x = 0; x < w; x++) {
        if (row[4 * x] > 200 && !(at.length && x / w - at[at.length - 1] < .02)) at.push(x / w);
      }
      return at;
    })""")
    assert found == [[_near(0.02)], [_near(0.97)], [_near(0.02), _near(0.97)], []], found


@pytest.mark.django_db(transaction=True)
def test_an_edge_line_stands_in_from_the_kerb_by_the_strip_its_stretch_says(page: Page, live_server):
    _road(page, live_server, "() => ({})")
    found = page.evaluate("""() => [{}, { strip: .2 }].map(more => {
      const pic = roadTexture(3, true, null, { edge: '#ff0000', road: '#101010', ...more }).image, w = pic.width;
      const row = pic.getContext('2d').getImageData(0, 5, w, 1).data, at = [[], []]; // its edge lines, its dashes
      for (let x = 0; x < w; x++) {
        const [r, g] = row.slice(4 * x, 4 * x + 2); if (r > 200) at[g > 200 ? 1 : 0].push(x / w);
      }
      return at.map(all => all.filter((x, i) => !i || x - all[i - 1] > .02));
    })""")
    assert found[0] == [[_near(0.02), _near(0.97)], [_near(0.33), _near(0.66)]], found
    assert found[1] == [[_near(0.02), _near(0.79)], [_near(0.26), _near(0.53)]], found  # its lanes left of the line


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("sides", ["", "sides: [[0, 2.5, 2.5]],"], ids=["shoulders not told", "shoulders told"])
def test_a_house_right_by_the_road_is_drawn_and_one_on_it_is_not(page: Page, live_server, sides):
    # by the route's width and 5.5 m beside it, fifty houses along the Cosmostation's lanes were not (2026-12-26)
    house = """([x, off]) => {
      const z = 30 * Math.sin(x / 240) + off;
      return { h: 6, pts: line([x, z], [x + 5, z], [x + 5, z + 5], [x, z + 5]) };
    }"""
    _road(page, live_server, f"line => ({{ {sides} buildings: [[300, 5.5], [420, 3], [540, 20]].map({house}) }})")
    assert page.evaluate("world_osmKept") == 2


EDGES = """() => ({ sides: [[0, 1.5, 1.5]], edges: [
  { k: 'rail', side: 1, from: 1, to: 2, off: .6 },
  { k: 'rail', side: -1, from: 1, to: 2, off: .6, c: ['#fff', '#222'] },
  { k: 'blocks', side: 1, from: 3, to: 4, off: .4, c: ['#ddd', '#222'] },
  { k: 'wall', side: -1, from: 3, to: 4, off: 2, h: 1.2, c: '#999' },
  { k: 'fence', side: 1, from: 5, to: 6, off: 4, h: 2, c: ['#a33', '#3a3'], of: 'sheet' },
  { k: 'hedge', side: -1, from: 5, to: 6, off: 3, h: 1, c: '#353' },
  { k: 'pipe', side: 1, from: 7, to: 8, off: 3, h: 2.2, d: .1, c: '#cc2' },
  { k: 'posts', side: -1, from: 7, to: 8, off: 1, h: .8, every: 6, c: '#fff' },
  { k: 'chevrons', side: 1, from: 9, to: 10, off: 1.2 },
  { k: 'path', side: -1, from: 9, to: 10, off: 0, w: 3, c: '#777', line: 1.5 },
  { k: 'cut', side: 1, from: 11, to: 12, off: 1.5, h: 6, c: '#876' },
] })"""


@pytest.mark.django_db(transaction=True)
def test_what_runs_along_a_road_stands_on_its_side_between_its_two_points(page: Page, live_server):
    _road(page, live_server, EDGES)
    found = page.evaluate("""() => {
      const out = {}, names = 'rails railPosts blocks wall fence hedge pipe edgePosts chevrons path cut';
      for (const name of names.split(' ')) {
        out[name] = named(name).map(m => {
          const all = corners(m).map(by), sides = [...new Set(all.map(p => p.side))];
          return { sides, s: range(all, 's'), off: range(all, 'off'), up: range(all, 'up'), n: all.length };
        });
      }
      const rails = named('rails').flatMap(corners), M = new THREE.Matrix4();
      out.behind = named('railPosts').flatMap(m => Array.from({ length: m.count }, (_, i) => {
        m.getMatrixAt(i, M); const [wide] = M.elements, [x, , z] = M.elements.slice(12, 15);
        return Math.min(...rails.map(r => Math.hypot(r[0] - x, r[2] - z))) - wide * Math.SQRT1_2;
      }));
      return out;
    }""")
    where = {
        "blocks": (1, 180, 240, 0.4, 0.4),
        "wall": (-1, 180, 240, 1.85, 2.15),
        "fence": (1, 300, 360, 4, 4),
        "hedge": (-1, 300, 360, 2.5, 3.5),
        "pipe": (1, 420, 480, 2.95, 3.05),
        "chevrons": (1, 540, 600, 1.2, 1.2),
        "path": (-1, 540, 600, -0.15, 4.2),
        "cut": (1, 660, 720, 0.4, 14),
    }
    for name, (side, s0, s1, near, far) in where.items():
        (one,) = found[name]
        assert one["sides"] == [side], (name, one)
        # its points stand 60 m apart, a little more along the road's bends
        assert s0 - 4 <= one["s"][0] and one["s"][1] <= s1 + 24 and one["s"][1] - one["s"][0] > 45, (name, one)
        assert near - 0.25 <= one["off"][0] and one["off"][1] <= far + 0.4, (name, one)
    # a rail of each look on its own side, its posts behind it
    assert sorted(rail["sides"] for rail in found["rails"]) == [[-1], [1]], found["rails"]
    assert all(0.4 < rail["up"][0] < rail["up"][1] < 0.9 for rail in found["rails"]), found["rails"]
    # and wholly: no post is turned with the road, and where that runs askew its corner came through the rail in a line
    assert min(found["behind"]) > 0, found["behind"]
    assert found["blocks"][0]["n"] == pytest.approx(60 / 3, abs=2)
    # its foot under the ground, its crest as high as said, a little more or less
    assert found["cut"][0]["up"][0] < 0 and 3.5 < found["cut"][0]["up"][1] < 8, found["cut"]
    # and its face, seven corners of the nine across it, comes down to the ground at both ends: no open end to look into
    ends = page.evaluate("""() => {
      const all = corners(named('cut')[0]).map(by); return range([...all.slice(0, 7), ...all.slice(-9, -2)], 'up');
    }""")
    assert ends[1] < 0.1, ends


# a mountain road's own rails, where the land falls away beside it: `h` is the land's heights (ROAD), a ridge here
PAINTED = """() => {
  h.forEach((_, k) => {
    const p = proj(43.33 - Math.floor(k / 56) * .002, 76.75 + k % 56 * .002, origin);
    h[k] = 890 + p.x * .02 - Math.abs(p.z) * .3;
  });
  return {
    rails: { from: at(...there[1]), to: at(...there[4]) }, edges: [
      { k: 'rail', side: 1, from: 6, to: 9, off: .6, c: ['#fff', '#000'] },
      { k: 'rail', side: -1, from: 6, to: 9, off: .6, c: ['#fff', '#000'], stripes: [1, 1] },
      { k: 'blocks', side: 1, from: 11, to: 13, off: .4, c: ['#fff', '#000'] },
    ],
  };
}"""


@pytest.mark.django_db(transaction=True)
def test_a_road_s_barriers_are_painted_two_metres_of_white_to_one_of_black(page: Page, live_server):
    """As the rules mark them (GOST R 51256-2018, 2.5) and the maintainer's photos of the way to the Cosmostation show
    them: the rails were striped a metre of each."""
    _road(page, live_server, PAINTED)
    found = page.evaluate("""() => {
      // metres of the first colour and of the second in one turn of a rail's paint: its picture's, over the road
      const rail = m => {
        const all = corners(m), u = m.geometry.attributes.uv, wide = m.material.map.image.width, far = (a, b) =>
          Math.hypot(a[0] - b[0], a[2] - b[2]);
        const turn = far(all[0], all[2]) / (u.getX(2) - u.getX(0));
        const row = m.material.map.image.getContext('2d').getImageData(0, 16, wide, 1).data;
        const white = Array.from({ length: wide }, (_, i) => row[i * 4] > 128), n = white.filter(Boolean).length;
        const up = m.userData.sky && m.geometry.attributes.normal.getY(0) > .9;
        return { first: white[0] && !white[wide - 1], up, metres: [turn * n / wide, turn * (1 - n / wide)] };
      };
      // a block's: white between its black ends
      const { position: p, color: c } = named('blocks')[0].geometry.attributes;
      const ends = on => range(Array.from({ length: p.count }, (_, i) => i).filter(i => c.getX(i) > .5 === on).map(i =>
        ({ z: p.getZ(i) })), 'z'), middle = ends(true), whole = ends(false), long = middle[1] - middle[0];
      return { rails: named('rails').map(rail), block: [long, whole[1] - whole[0] - long] };
    }""")
    # its white first, and lit by the sky: on the side away from the sun a flat strip's came out grey
    assert all(rail["first"] and rail["up"] for rail in found["rails"]), found
    usual, told = [2, 1], [1, 1]
    assert sorted(rail["metres"] for rail in found["rails"]) == [
        pytest.approx(metres, rel=0.03) for metres in (told, usual, usual)
    ], found
    assert found["block"] == pytest.approx([2, 1], abs=0.1), found


@pytest.mark.django_db(transaction=True)
def test_a_line_told_by_its_points_goes_to_its_last_one_and_blocks_and_posts_keep_their_step(page: Page, live_server):
    """Laid every two metres, a line ended up to two short: every second stripe of the crossing by Medeu's fountain came
    out half as long as the others (2026-12-28)."""
    _road(
        page,
        live_server,
        """line => ({ edges: [
          { k: 'wall', pts: line([100, 40], [107, 40]), h: 1, c: '#999' },
          { k: 'blocks', pts: line([100, 50], [110, 50]), c: ['#ddd', '#222'] },
          { k: 'posts', pts: line([100, 60], [110, 60]), h: .8, every: 3, c: '#fff' },
        ] })""",
    )
    found = page.evaluate("""() => ['wall', 'blocks', 'edgePosts'].map(name => {
      const xs = named(name).flatMap(corners).map(p => p[0]); return [Math.min(...xs), Math.max(...xs), xs.length];
    })""")
    assert found[0][:2] == [pytest.approx(100, abs=0.2), pytest.approx(107, abs=0.2)], found
    assert found[1] == [pytest.approx(101.5, abs=0.2), pytest.approx(107.5, abs=0.2), 3], found  # their middles
    assert found[2] == [pytest.approx(100, abs=0.2), pytest.approx(109, abs=0.2), 4], found


@pytest.mark.django_db(transaction=True)
def test_a_bend_s_board_has_its_front_to_the_riders_of_its_way_and_its_arrows_to_the_road(page: Page, live_server):
    """Along the road and seen from both sides, the boards pointed against the turn on the way back from the Big Almaty
    Lake (review, 2026-12-27). A board for those riding out on their right, one for those riding back on theirs."""
    board = "k: 'chevrons', off: 1.2, h: 1.5"
    _road(
        page,
        live_server,
        f"""() => ({{ edges: [{{ {board}, side: 1, from: 9, to: 9.01, way: 1 }},
          {{ {board}, side: -1, from: 14, to: 14.01, way: -1 }}] }})""",
    )
    found = page.evaluate("""() => {
      const [m] = named('chevrons'), uv = m.geometry.attributes.uv, ray = new THREE.Raycaster();
      const boards = [...named('chevrons'), ...named('posts')];
      return [0, 4].map(at => { // its four corners: the lower and the upper one of either end
        const all = corners(m).slice(at, at + 4), ends = [all[0], all[2]].map(p => by(p)), way = at ? -1 : 1;
        const mid = [0, 1, 2].map(k => (all[0][k] + all[3][k]) / 2), seen = d => {
          const o = sampleAt(T, ends[0].s - d * way, {}), eye = new THREE.Vector3(o.x, mid[1], o.z);
          ray.set(eye, new THREE.Vector3(...mid).sub(eye).normalize());
          return ray.intersectObjects(boards)[0].object.name;
        };
        const near = ends[0].off < ends[1].off ? 0 : 1; // the arrow's tip is at u .9 of its picture
        return { before: seen(15), past: seen(-15), tip: uv.getX(at + 2 * near) - uv.getX(at + 2 - 2 * near),
          up: range(all.map(by), 'up') };
      });
    }""")
    for board in found:
        assert (board["before"], board["past"]) == ("chevrons", "posts"), found
        assert board["tip"] == pytest.approx(1), found
        assert board["up"] == [pytest.approx(1, abs=0.1), pytest.approx(1.5, abs=0.1)], found


@pytest.mark.django_db(transaction=True)
def test_a_hump_s_board_is_read_by_its_riders_on_either_side_of_the_road(page: Page, live_server):
    """Before each hump of Polis's sea road stands a yellow board (ticket 812). Its "30" stood mirrored on the right."""
    board = "k: 'chevrons', of: 'hump', off: 2"
    edges = [f"{{ {board}, side: {side}, from: {at}, to: {at}.01, way: {way} }}" for side, at, way in HUMPS]
    _road(page, live_server, f"() => ({{ edges: [{', '.join(edges)}] }})")
    found = page.evaluate(
        """humps => {
      const [m] = named('chevrons'), uv = m.geometry.attributes.uv, all = corners(m);
      return humps.map(([side, at, way]) => {
        const s = routeAt(T, at), mine = all.map((p, i) => ({ ...by(p), p, i })).filter(q => Math.abs(q.s - s) < 3);
        const o = sampleAt(T, s, {}), on = way > 0 ? 1 : -1; // o.rx, o.rz: to the right of one riding as the points run
        const right = q => ((q.p[0] - o.x) * o.rx + (q.p[2] - o.z) * o.rz) * on;
        const mid = mine.reduce((a, q) => a + right(q), 0) / mine.length;
        const ends = [-1, 1].map(k => mine.find(q => Math.sign(right(q) - mid) === k)).map(q => uv.getX(q.i));
        // it stands square to its riders some metres before it, not to the road
        const wide = Math.max(...mine.flatMap(a => mine.map(b => Math.hypot(a.p[0] - b.p[0], a.p[2] - b.p[2]))));
        return { side: mine.map(q => q.side), up: range(mine, 'up'), wide, ends };
      });
    }""",
        HUMPS,
    )
    for (side, *_), board in zip(HUMPS, found, strict=True):
        assert set(board["side"]) == {side} and board["wide"] == pytest.approx(1, abs=0.05), found
        assert board["up"] == [pytest.approx(1, abs=0.15), pytest.approx(2.5, abs=0.15)], found
        assert board["ends"] == pytest.approx([0, 1]), found  # its picture from its riders' left to right


@pytest.mark.django_db(transaction=True)
def test_a_kerb_is_painted_by_turns_a_post_has_its_bands_and_a_tooth_its_point(page: Page, live_server):
    """Polis's promenade has a black and white kerb and red posts with white bands, its humps have white teeth."""
    _road(
        page,
        live_server,
        """line => ({ edges: [
          { k: 'path', side: 1, from: 5, to: 7, off: .1, w: 2, c: '#999999', kerb: ['#1f2022', '#efeee8'] },
          { k: 'posts', side: 1, from: 9, to: 10, off: 1, h: .9, every: 10, c: '#c0392b',
            bands: [[.3, .1, '#ffffff'], [.6, .1, '#ffffff']] },
          { k: 'paint', pts: line([700, 20], [701, 20]), w: [.4, 0], c: '#eeeeee', mid: true },
        ] })""",
    )
    found = page.evaluate("""() => {
      const M = new THREE.Matrix4(), S = new THREE.Vector3(), c = new THREE.Color(), posts = named('edgePosts')[0];
      const at = corners(posts).map((p, i) => {
        posts.getMatrixAt(i, M); posts.getColorAt(i, c); return [by(p).up, S.setFromMatrixScale(M).y, c.getHexString()];
      });
      const kerb = named('path').filter(m => m.material.map), long = range(corners(kerb[0]).map(by), 's');
      const tooth = named('paint').flatMap(corners), span = z => Math.max(...z) - Math.min(...z);
      const stones = span(Array.from(kerb[0].geometry.attributes.uv.array).filter((_, i) => i % 2 === 0));
      const wide = x => span(tooth.filter(p => Math.abs(p[0] - x) < .1).map(p => p[2]));
      return { posts: at, kerbs: kerb.length, stones, long, tooth: [700, 701].map(wide) };
    }""")
    white = [(up, h) for up, h, colour in found["posts"] if colour == "ffffff"]
    red = [h for _, h, colour in found["posts"] if colour == "c0392b"]
    assert len(white) == 2 * len(red) > 8 and {round(h, 2) for _, h in white} == {0.1}, found
    assert sorted({round(up, 1) for up, _ in white}) == [0.3, 0.6], found
    assert min(red) == pytest.approx(1.3, abs=0.01), found  # into the ground too
    metres = found["long"][1] - found["long"][0]
    assert found["kerbs"] == 1 and found["stones"] == pytest.approx(metres / 1.5, rel=0.1), found  # each colour .75 m
    assert found["tooth"] == [pytest.approx(0.8, abs=0.02), pytest.approx(0, abs=0.02)], found


@pytest.mark.django_db(transaction=True)
def test_a_rock_face_is_turned_out_on_either_side_of_the_road(page: Page, live_server):
    """The desktop app sets a shadow off along a face: turned in, the rocks on the road's right shaded themselves in
    stripes (review, 2026-12-27)."""
    cut = "k: 'cut', from: 5, to: 8, off: 2, h: 6, c: '#876'"
    _road(page, live_server, f"() => ({{ edges: [{{ {cut}, side: 1 }}, {{ {cut}, side: -1 }}] }})")
    turned = page.evaluate("""() => {
      const [m] = named('cut'), p = m.geometry.attributes.position, n = m.geometry.attributes.normal, out = [[], []];
      for (let i = 0; i < p.count; i += 9) { // nine corners across it: one half way up its face
        const at = [p.getX(i + 3), p.getY(i + 3), p.getZ(i + 3)], o = by(at), road = sampleAt(T, o.s, {});
        const to = (n.getX(i + 3) * road.rx + n.getZ(i + 3) * road.rz) * -o.side; // towards the road
        out[o.side > 0 ? 0 : 1].push(to);
      }
      return out.map(all => [all.length, Math.min(...all.slice(5, -5))]); // its ends go down into the ground
    }""")
    assert all(count > 40 and least > 0 for count, least in turned), turned


@pytest.mark.django_db(transaction=True)
def test_a_wall_and_a_fence_are_turned_to_the_road_on_either_side_of_it(page: Page, live_server):
    """The desktop app moves a point along its face's normal before it asks for its shade: on the road's right every
    wall, hedge and fence stood dark in its own (2026-12-27)."""
    kinds = {"wall": "h: 2, thick: .6, c: '#999'", "hedge": "h: 1.5, thick: .8, c: '#465'", "fence": "h: 2, c: '#777'"}
    edges = ", ".join(
        f"{{ k: '{kind}', side: {side}, from: 4 + {i} * 4, to: 7 + {i} * 4, off: 2, {how} }}"
        for i, (kind, how) in enumerate(kinds.items())
        for side in (1, -1)
    )
    _road(page, live_server, f"() => ({{ edges: [{edges}] }})")
    turned = page.evaluate("""() => {
      const out = {}, a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
      for (const name of ['wall', 'hedge', 'fence']) {
        const m = named(name)[0], p = m.geometry.attributes.position, I = m.geometry.index.array, all = [0, 0, 0, 0];
        for (let t = 0; t < I.length; t += 3) {
          a.fromBufferAttribute(p, I[t]); b.fromBufferAttribute(p, I[t + 1]); c.fromBufferAttribute(p, I[t + 2]);
          const mid = a.clone().add(b).add(c).divideScalar(3), n = b.clone().sub(a).cross(c.clone().sub(a)).normalize();
          const at = by(mid.toArray()), road = sampleAt(T, at.s, {}), away = (n.x * road.rx + n.z * road.rz) * at.side;
          if (Math.abs(away) < .9) continue; // a top, an end
          const near = name === 'fence' || at.off < 2; // a fence is one sheet, turned to the road
          all[(at.side > 0 ? 0 : 2) + (near === away < 0 ? 0 : 1)]++;
        }
        out[name] = all; // on the right those turned out and in, on the left the same
      }
      return out;
    }""")
    assert all(right > 20 and left > 20 and not (a or b) for right, a, left, b in turned.values()), turned


@pytest.mark.django_db(transaction=True)
def test_a_lane_split_off_is_marked_as_its_stretch_is_and_what_stands_by_it_follows_it(page: Page, live_server):
    """Medeu's split lanes were drawn in the old asphalt between white lines wherever its data said the new one between
    yellow lines, and a rail stood by the route's line, not by the lane, where that lies off it (2026-12-27)."""
    rail = (
        "{ k: 'rail', from: 6, to: 11, off: .5, c: '#888', side: 1 }, { k: 'rail', from: 6, to: 11, off: .5, side: -1 }"
    )
    marks = "[[0, {}], [5, { road: '#707070', edge: '#c0a030' }]]"
    _road(page, live_server, f"() => ({{ narrow: [[5, 12, 4, 1]], marks: {marks}, edges: [{rail}] }})")
    found = page.evaluate("""() => {
      const lanes = T.lane ? [...T.lane].filter(Boolean).length : 0, colours = [];
      for (const m of named('road')) {
        const im = m.material.map && m.material.map.image; if (!im || !im.getContext || im.width > 200) continue;
        const [r, g, b] = im.getContext('2d').getImageData(5, 9, 1, 1).data; colours.push([r, g, b]);
      }
      const off = named('rail').flatMap(corners).map(p => {
        const n = routeNearest(T, p[0], p[2]), i = sampleOf(T, n.s), o = sampleAt(T, n.s, {});
        const out = (p[0] - o.x) * o.rx + (p[2] - o.z) * o.rz; return Math.abs(out - T.mid[i]) - T.laneW[i] / 2;
      });
      return { lanes, colours, off: [Math.min(...off), Math.max(...off)] };
    }""")
    assert found["lanes"] > 20, found
    assert found["colours"] and all(c == [0xC0, 0xA0, 0x30] for c in found["colours"]), found
    assert 0.2 < found["off"][0] and found["off"][1] < 1.1, found


@pytest.mark.django_db(transaction=True)
def test_the_houses_whose_colour_a_route_tells_are_known_to_the_app(page: Page, live_server):
    """The desktop app drew every fourth house of brick, a grey kiosk on the way to the Cosmostation too (review)."""
    house = """(x, c) => ({ h: 6, pts: line([x, 60], [x + 8, 60], [x + 8, 68], [x, 68]), ...(c ? { c } : null) })"""
    three = "[house(300), house(400, '#bdbdc0'), house(500)]"
    _road(page, live_server, f"line => {{ const house = {house}; return {{ buildings: {three} }}; }}")
    first = page.evaluate("""() => scenery.children.filter(m => m.material === osmMat).map(m => {
      const c = m.geometry.attributes.color, at = new THREE.Color();
      return [...m.userData.told].map(i => at.fromBufferAttribute(c, i).getHexString());
    })""")
    assert first == [["bdbdc0"]], first


@pytest.mark.django_db(transaction=True)
def test_a_wall_and_a_hedge_are_closed_at_their_ends(page: Page, live_server):
    """Past a step down to a lower wall one saw into the hollow of the taller one, on the way to the Cosmostation at
    19.10 and 45.53 km (2026-12-27)."""
    _road(page, live_server, EDGES)
    # looked at along the road from three metres before its first point and after its last, at half its height
    seen = page.evaluate("""() => ['wall', 'hedge'].map(name => {
      const m = named(name)[0], all = corners(m).map(p => ({ ...by(p), p })), [s0, s1] = range(all, 's');
      return [[s0, 1], [s1, -1]].map(([s, way]) => {
        const end = all.filter(q => Math.abs(q.s - s) < .1).map(q => q.p), mid = [0, 1, 2].map(k => {
          const v = end.map(p => p[k]); return (Math.min(...v) + Math.max(...v)) / 2;
        });
        const o = sampleAt(T, s, {}), to = new THREE.Vector3(o.tx, 0, o.tz).normalize().multiplyScalar(way);
        m.updateMatrixWorld();
        const from = new THREE.Vector3(...mid).addScaledVector(to, -3), ray = new THREE.Raycaster(from, to);
        const hit = ray.intersectObject(m)[0]; return hit ? hit.distance : null;
      });
    })""")
    assert seen == [[pytest.approx(3, abs=1.2)] * 2] * 2, seen  # an end is known to a sample of the road


@pytest.mark.django_db(transaction=True)
def test_a_bed_of_flowers_hangs_on_a_rail_in_boxes_so_many_steps_apart(page: Page, live_server):
    """The eastern ring road's median (a race's film, 2026-12-27): a box a step long, then "skip" steps without one, its
    foot "up" over the ground."""
    _road(
        page,
        live_server,
        """() => ({ sides: [[0, 3, 3]], edges: [
          { k: 'hedge', side: 1, from: 3, to: 5, off: 1, of: 'flowers', up: .6, h: .5, thick: .4, skip: 3, c: '#e7a' },
        ] })""",
    )
    boxes = page.evaluate("""() => {
      const out = [];
      corners(named('hedge')[0]).forEach(p => {
        const last = out.length && out[out.length - 1];
        if (last && Math.hypot(p[0] - last[0][0], p[2] - last[0][2]) < 4) last.push(p); else out.push([p]);
      });
      return out.map(b => {
        const up = range(b.map(by), 'up');
        return { long: Math.max(...b.map(p => Math.hypot(p[0] - b[0][0], p[2] - b[0][2]))), up };
      });
    }""")
    assert len(boxes) == 15, len(boxes)  # 120 m, a box of 2 m to every 8
    for box in boxes:
        assert 1.8 < box["long"] < 2.3, box
        assert box["up"] == [pytest.approx(0.6, abs=0.15), pytest.approx(1.1, abs=0.15)], box


@pytest.mark.django_db(transaction=True)
def test_a_painted_wall_is_of_its_own_colours_and_each_paint_is_drawn_apart(page: Page, live_server):
    _road(
        page,
        live_server,
        """() => ({ sides: [[0, 3, 3]], edges: [
          { k: 'wall', side: 1, from: 3, to: 5, off: 1, h: 4, of: 'mural', c: ['#336699', '#ffffff', '#cc3333'] },
          { k: 'wall', side: -1, from: 3, to: 5, off: 1, h: 3, of: 'mural', c: ['#115522', '#eeee00'] },
        ] })""",
    )
    walls = page.evaluate("""() => named('wall').map(m => {
      const im = m.material.map.image, d = im.getContext('2d').getImageData(0, 0, im.width, im.height).data, n = {};
      for (let i = 0; i < d.length; i += 4) {
        const k = [d[i], d[i + 1], d[i + 2]].join(); n[k] = (n[k] || 0) + 4 / d.length;
      }
      const { color: c, uv } = m.geometry.attributes, at = corners(m).map(by), face = Math.min(...at.map(p => p.off));
      const v = at.map((p, i) => [p.off, uv.getY(i)]).filter(([off]) => off < face + .05).map(([, y]) => y);
      return { of: n, tint: Math.min(...c.array), side: at[0].side, high: Math.max(...v) - Math.min(...v) };
    })""")
    assert sorted(w["side"] for w in walls) == [-1, 1], len(walls)
    for wall in walls:
        ground = {1: "51,102,153", -1: "17,85,34"}[wall["side"]]
        assert 0.1 < wall["of"][ground] < 0.9, wall["of"][ground]  # its first colour under the patches of the others
        assert wall["tint"] == 1, wall["tint"]  # and none of them tinted
        assert wall["high"] == pytest.approx(1, abs=0.2), wall[
            "high"
        ]  # its picture once from its foot to its top, on the road's side


@pytest.mark.django_db(transaction=True)
def test_a_piece_of_a_cutting_shorter_than_it_is_high_is_left_out(page: Page, live_server):
    """Between the two mouths of a side road one 4 m long stood 7 m high: a spike of rock alone by the road (review)."""
    cut = "k: 'cut', side: 1, off: 1.5, h: 6, c: '#876'"
    _road(page, live_server, f"() => ({{ edges: [{{ {cut}, from: 5, to: 5.15 }}, {{ {cut}, from: 11, to: 12 }}] }})")
    s0, s1 = page.evaluate("() => range(corners(named('cut')[0]).map(by), 's')")
    assert 650 < s0 < s1 < 750, (s0, s1)


@pytest.mark.django_db(transaction=True)
def test_a_rock_face_leans_back_as_its_stretch_says(page: Page, live_server):
    """The cuttings on the way to the Big Almaty Lake lie back at 40 to 65 degrees (the maintainer's films of it,
    2026-12-26): all of them stood as steep as Ushkonyr's rock."""
    cut = "k: 'cut', side: 1, off: 1.5, h: 6, c: '#876'"
    more = f"() => ({{ edges: [{{ {cut}, from: 3, to: 5 }}, {{ {cut}, lean: 1.1, from: 11, to: 13 }}] }})"
    _road(page, live_server, more)
    steep, leaning = page.evaluate("""() => {
      const all = corners(named('cut')[0]).map(by), lean = [[], []];
      for (let i = 0; i < all.length; i += 9) { // nine corners across it, its foot first, its crest the eighth
        const foot = all[i], crest = all[i + 7], up = crest.up - foot.up;
        if (up > 3) lean[foot.s < 500 ? 0 : 1].push((crest.off - foot.off) / up);
      }
      return lean.map(v => v.sort((a, b) => a - b)[v.length >> 1]);
    }""")
    assert 0.3 < steep < 0.7 and 0.9 < leaning < 1.4, (steep, leaning)


@pytest.mark.django_db(transaction=True)
def test_the_road_s_level_ground_goes_on_under_a_rock_face_by_it_and_not_out_to_one_far_off(page: Page, live_server):
    """Ending before the foot it let the slope out through the rock in teeth of grass (2026-12-27); out to Ushkonyr's
    crags, 34 m off, it would cut the slope between them and the road down to the road, 12 m deep."""
    cut = "k: 'cut', side: 1, h: 6, c: '#876'"
    more = f"() => ({{ edges: [{{ {cut}, off: 4, from: 3, to: 5 }}, {{ {cut}, off: 34, from: 11, to: 13 }}] }})"
    _road(page, live_server, more)
    by, far = page.evaluate("() => [240, 720].map(s => T.fenced[1][sampleOf(T, s)])")
    assert 5 < by < 8 and far < 3, (by, far)


@pytest.mark.django_db(transaction=True)
def test_a_pipe_over_the_road_lies_level_on_a_post_at_either_side(page: Page, live_server):
    """The gas pipe by the way to the Big Almaty Lake goes over the road on two posts eight times (the maintainer's
    films of it, 2026-12-26): a lorry passes under it, and nothing of it stands on the asphalt."""
    pipe = "{ k: 'pipe', arch: true, pts: line([600, 8], [600, 28]), h: 5.5, d: .3, c: '#cc2' }"
    _road(page, live_server, f"line => ({{ edges: [{pipe}] }})")
    found = page.evaluate("""() => {
      const all = [...named('pipe'), ...named('edgePosts')].flatMap(corners).map(by);
      const over = all.filter(p => p.off < .5), low = all.filter(p => p.up < 4.5), sides = low.map(p => p.side);
      return { over: over.length && range(over, 'up'), sides: [...new Set(sides)].sort(), off: range(low, 'off') };
    }""")
    assert found["over"] and 5 < found["over"][0] <= found["over"][1] < 7, found
    assert found["sides"] == [-1, 1] and found["off"][0] > 1, found


@pytest.mark.django_db(transaction=True)
def test_a_thick_pipe_by_the_road_is_a_closed_tank_on_the_ground(page: Page, live_server):
    """A steel tank lies by the Industrialka (the maintainer's film of it): as a pipe of its thickness it would stand on
    posts, and one would see through it from its end."""
    tank = "{ k: 'pipe', side: 1, from: 10, to: 10.2, off: 6, h: 1.25, d: 2.5, c: '#753' }"
    _road(page, live_server, f"() => ({{ edges: [{tank}] }})")
    found = page.evaluate("""() => {
      const all = named('pipe').flatMap(corners).map(by), off = range(all, 'off'), up = range(all, 'up');
      const mid = [(off[0] + off[1]) / 2, (up[0] + up[1]) / 2];
      const closed = range(all, 's').map(s => all.some(p =>
        Math.abs(p.s - s) < .5 && Math.abs(p.off - mid[0]) < .05 && Math.abs(p.up - mid[1]) < .05));
      return { posts: named('edgePosts').length, closed, up, wide: off[1] - off[0] };
    }""")
    assert found["posts"] == 0 and found["closed"] == [True, True], found
    assert found["wide"] == pytest.approx(2.5, abs=0.1) and -0.3 < found["up"][0] < 0.3 < 2.2 < found["up"][1], found


@pytest.mark.django_db(transaction=True)
def test_a_bridge_carries_the_path_beside_its_road_and_the_rail_past_it(page: Page, live_server):
    """Ushkonyr's bicycle path crosses the river with the road: the bridge's side stood between the two, the path's bank
    hung over the water, and the rail beyond it went down to the river and up again (2026-12-27)."""
    path = "{ k: 'path', side: 1, from: 1, to: 8, off: 0, w: 4 }"
    rail = "{ k: 'rail', side: 1, from: 3, to: 4, off: 4.3, c: '#ccc' }"
    river = "water: [{ w: 5, pts: line([210, -70], [210, 120]) }]"
    _road(page, live_server, f"line => ({{ bridges: [[3, 4]], parapet: 0, edges: [{path}, {rail}], {river} }})")
    found = page.evaluate("""() => {
      const on = name => named(name).flatMap(corners).map(by).filter(p => p.s > 186 && p.s < 236 && p.off < 9);
      const deck = on('structures').filter(p => p.up > -.7), sides = [-1, 1].map(k => deck.filter(p => p.side === k));
      return {
        sides: sides.map(all => range(all.filter(p => p.off > 0), 'off')), deck: range(deck, 'up'),
        rail: range(on('rails'), 'up'), path: range(on('path'), 'up'), water: range(on('water'), 'up'),
      };
    }""")
    assert found["sides"] == [[_near(near - 0.18), _near(near + 0.18)] for near in (0.3, 4.3)], found
    assert found["deck"][1] < 0.05 and 0.4 < found["rail"][0] < found["rail"][1] < 0.9, found
    assert -0.3 < found["path"][0] and found["water"][1] < -3, found


@pytest.mark.django_db(transaction=True)
def test_an_unpaved_road_beside_the_route_has_its_own_colour(page: Page, live_server):
    """Every track in the mountains was drawn of asphalt, a ramp up the slope (the maintainer's films of the way to the
    Big Almaty Lake, 2026-12-26)."""
    roads = "[{ w: 3.5, c: '#75684f', pts: line([300, 60], [300, 160]) }, { w: 6, pts: line([600, 60], [600, 160]) }]"
    _road(page, live_server, f"line => ({{ roads: {roads} }})")
    found = page.evaluate("""() => {
      const m = named('roads')[0], c = m.geometry.attributes.color, at = new THREE.Color();
      const all = s => Array.from({ length: 2 * s.n }, (_, k) => at.fromBufferAttribute(c, s.at + k).getHexString());
      return m.userData.strips.map(s => [...new Set(all(s))]);
    }""")
    assert found == [["75684f"], ["55575b"]], found


@pytest.mark.django_db(transaction=True)
def test_a_block_stands_upright_whichever_way_its_road_climbs(page: Page, live_server):
    """Turned the shortest way onto a road that climbs due north, a block went over onto its head, into the ground: a
    hundred metres of Ushkonyr's gorge had black specks on the shoulder for its blocks."""
    _road(
        page,
        live_server,
        """() => {
      const up = Array.from({ length: 21 }, (_, k) => {
        const { lat, lon } = unproj(k % 2, -60 * k, { lat: 43.29, lon: 76.79 }); return [lat, lon, 900 + k * 6];
      });
      return { pts: [...up, ...up.slice().reverse()], edges: [{ k: 'blocks', side: 1, from: 2, to: 18, off: .4 }] };
    }""",
    )
    ups = page.evaluate("""() => {
      const [m] = named('blocks'), M = new THREE.Matrix4();
      return Array.from({ length: m.count }, (_, i) => { m.getMatrixAt(i, M); return M.elements[5]; });
    }""")
    assert len(ups) > 300 and min(ups) > 0.95, min(ups)


@pytest.mark.django_db(transaction=True)
def test_a_street_lamp_s_post_holds_its_head_out_over_the_road(page: Page, live_server):
    lamps = "{ k: 'posts', side: 1, from: 7, to: 8, off: 3, h: 8, every: 30, c: '#bbb', arm: 1.5 }"
    _road(page, live_server, f"() => ({{ edges: [{lamps}] }})")
    arms, posts = page.evaluate("""() => {
      return ['posts', 'edgePosts'].map(name => named(name).flatMap(corners).map(by)); // the arms and heads, the posts
    }""")
    assert len(posts) == pytest.approx(60 / 30, abs=1) and {round(p["off"]) for p in posts} == {3}, posts
    assert {p["side"] for p in arms} == {1}
    ends = [p for p in arms if p["off"] < 1.1]  # the heads' far ends: the arm and the head out from the post
    assert len(ends) == 2 * len(posts) and all(7.8 < p["up"] < 8.6 for p in ends), arms


@pytest.mark.django_db(transaction=True)
def test_an_edge_ending_between_two_points_a_metre_apart_ends_there(page: Page, live_server):
    """Both points fall on one of the track's samples: a place between them was read as the route's end, and Ushkonyr's
    last blocks ran on over the whole way back."""
    edge = "{ k: 'blocks', side: 1, from: 18, to: 20.6, off: .4 }"
    _road(page, live_server, f"() => ({{ sides: [[0, 1.5, 1.5], [20.5, 3, 3]], edges: [{edge}] }})")
    found = page.evaluate("""() => {
      const all = corners(named('blocks')[0]).map(by);
      return { sides: [...new Set(all.map(p => p.side))], s: range(all, 's'), n: all.length };
    }""")
    assert found["sides"] == [1] and found["s"][0] > 1070, found
    assert found["n"] == pytest.approx(120 / 3, abs=4), found


@pytest.mark.django_db(transaction=True)
def test_an_edge_opens_where_a_road_meets_the_route_and_may_run_along_a_line_of_its_own(page: Page, live_server):
    _road(
        page,
        live_server,
        """line => ({ roads: [{ w: 8, lanes: 2, pts: line([600, 16], [600, 120]) }], edges: [
          { k: 'blocks', side: 1, from: 8, to: 12, off: .4 },
          { k: 'fence', pts: line([300, 60], [330, 60], [330, 90]), h: 2, c: '#777', of: 'bars' },
        ] })""",
    )
    found = page.evaluate("""() => {
      const all = corners(named('blocks')[0]).map(p => p[0]).sort((a, b) => a - b);
      const [w, x] = all.slice(1).map((v, i) => [v - all[i], v]).sort((a, b) => b[0] - a[0])[0];
      const line = corners(named('fence')[0]), ground = named('land')[0].userData.ground;
      // each of its corners from its foot, .3 m under the ground, or its top, 2 m over it
      const off = line.map(([x, y, z]) => Math.min(...[-.3, 2].map(h => Math.abs(y - h - ground(x, z)))));
      return { w, x, line: [range(line, 0), range(line, 2)], off: Math.max(...off) };
    }""")
    assert 8 < found["w"] < 16 and 600 < found["x"] < 612, found  # the road's eight metres, a block at either side
    assert found["line"] == [pytest.approx([300, 330], abs=0.5), pytest.approx([60, 90], abs=2.1)], found
    assert found["off"] < 0.05, found


@pytest.mark.django_db(transaction=True)
def test_a_town_s_path_lies_over_its_pavement_and_a_lawn_level_behind_the_kerb_up_to_a_road(page: Page, live_server):
    """Al-Farabi's paths and lawns lay under its pavement, the ground a metre down behind the kerb (2026-12-27)."""
    paved = "{ k: 'path', side: 1, from: 2, to: 5, off: .15, w: 2, c: '#6a6c6e' }"
    lawn = "{ k: 'path', side: 1, from: 8, to: 12, off: .15, w: 8, lawn: true }"
    rail = "{ k: 'rail', side: 1, from: 8, to: 9.5, off: 4, c: '#ccc' }"
    street = "roads: [{ w: 6, pts: line([600, 30], [660, 23.4], [735, 14]) }]"
    olives = "plants: [{ from: 8.2, to: 9.8, side: 1, grow: [['olive', 12, 3, 6]] }]"
    island = "{ k: 'hatch', side: 1, from: 10.7, to: 11.6, off: .1, w: 8, c: ['#a01010', '#f0f0f0'], flat: true }"
    behind = "{ k: 'path', side: 1, from: 6, to: 7.5, off: 3, w: 2, c: '#6a6c6e' }"
    edges = f"edges: [{paved}, {lawn}, {rail}, {island}, {behind}]"
    _road(page, live_server, f"line => ({{ scenery: 'city', sides: [[0, 1, 1]], {edges}, {street}, {olives} }})")
    found = page.evaluate("""() => {
      const all = name => named(name).flatMap(corners).map(by).filter(p => p.side === 1);
      const on = (name, s0, s1) => all(name).filter(p => p.s > s0 && p.s < s1);
      const grass = on('lawn', 490, 735), level = (s0, s1) => grass.filter(p => p.s > s0 && p.s < s1 && p.up > .1);
      const M = new THREE.Matrix4(), feet = named('grown').flatMap(m => Array.from({ length: m.count }, (_, i) => {
        m.getMatrixAt(i, M); const [x, y, z] = M.elements.slice(12, 15), size = M.elements[5] / GROWS.olive.up;
        return by([x, y - GROWS.olive.foot * size + ROOT_M, z]).up;
      }));
      // all across the foot of the lawn's first end: how far over the land or the bank it lies
      const tops = name => named(name).map(({ geometry: g }) => surfaceOf(g.attributes.position.array, g.index.array));
      const [turf] = tops('lawn'), under = ['land', 'land near', 'fills'].flatMap(tops), over = [];
      const [foot] = named('lawn').flatMap(corners).sort((a, b) => a[0] - b[0]), o = sampleAt(T, 480, {});
      for (let a = .5; a < 8; a += .5) {
        const x = foot[0] + .03 + o.rx * a, z = foot[2] + o.rz * a;
        over.push((turf(x, z) ?? 1e9) - Math.max(...under.map(f => f(x, z) ?? -1e9)));
      }
      return {
        over: over.map(d => Math.round(d * 100) / 100), island: ['off', 'up'].map(k => range(on('hatch', 645, 692), k)),
        tar: range(on('path', 645, 692), 'up'),
        pavement: range(on('shoulders', 130, 290), 'up'),
        path: range(on('path', 130, 290).filter(p => p.off > .3 && p.off < 2.2), 'up'),
        foot: range(on('path', 100, 130).filter(p => p.off > .3 && p.off < 2.2), 'up'),
        kerb: range(on('path', 365, 445).filter(p => p.off < 2.95), 'up'),
        free: range(level(495, 585), 'off'), up: range(level(495, 585), 'up'), met: range(level(640, 700), 'off'),
        ends: range(on('lawn', 470, 486), 'up'), rail: range(on('rails', 490, 570), 'up'), feet: [feet.length, ...feet],
      };
    }""")
    slope = 0.045  # the road's own between a corner and its nearest sample
    assert found["path"] == [pytest.approx(0.2, abs=slope)] * 2 and found["pavement"][1] < 0.19, found
    assert found["foot"][0] < -0.3, found  # its end goes down to the ground: open, it showed dark under its corner
    assert found["kerb"][0] < -0.4 and found["kerb"][1] > 0.05, found  # a pavement 3 m off: a bank up to its bare kerb
    assert found["free"] == [pytest.approx(0.15, abs=0.05), pytest.approx(8.15, abs=0.1)], found
    assert found["up"] == [pytest.approx(0.2, abs=slope)] * 2 and 3 < found["met"][1] < 6.5, found  # the street 6 m off
    assert found["ends"][0] < 0, found  # down to the ground at its end, not a sheet in the air
    assert len(found["over"]) == 15 and max(found["over"]) < 0.05, found["over"]  # by one line it hung in the air
    off, up = found["island"]  # at the road's level, short of the street, on asphalt down to the land
    assert off[1] < 6.5 and up == [pytest.approx(0.1, abs=slope)] * 2 and found["tar"][0] < -0.3, found
    assert found["rail"][0] > 0.4, found
    number, *feet = found["feet"]
    assert number > 5 and all(foot == pytest.approx(0.2, abs=0.05) for foot in feet), found  # on the lawn, not under it


@pytest.mark.django_db(transaction=True)
def test_the_ground_is_level_out_to_a_fence_past_a_dual_road_s_other_half(page: Page, live_server):
    fence = "{ k: 'fence', of: 'sheet', side: -1, past: true, from: 8, to: 12, off: 6, h: 2, c: '#ccc' }"
    _road(page, live_server, f"() => ({{ other: [[0, 2, 7, {{ by: 1 }}]], edges: [{fence}] }})")
    under = page.evaluate("""() => [600, 200].map(s => {
      const own = named('land')[0].userData;
      const o = sampleAt(T, s, {}), a = -(halfAt(T, s) + 18); return own.ground(o.x + o.rx * a, o.z + o.rz * a) - o.y;
    })""")
    assert under[0] > -0.5 > under[1], under  # 3 m past the fence; and as far off where none stands


@pytest.mark.django_db(transaction=True)
def test_a_shoulder_is_as_wide_as_its_stretch_says_and_the_ground_begins_past_it_and_a_path(page: Page, live_server):
    path = "{ k: 'path', side: 1, from: 12, to: 16, off: .5, w: 4 }"
    _road(page, live_server, f"() => ({{ sides: [[0, .5, 1], [5, 6, 1], [10, .5, .5]], edges: [{path}] }})")
    found = page.evaluate("""() => {
      const own = named('land')[0].userData, back = T.D[T.N - 1], out = {};
      const at = s => T.shoulders.map(side => Math.round(side[sampleOf(T, s)] * 100) / 100);
      out.there = [100, 420, 700].map(at); out.back = [100, 420, 700].map(s => at(back - s));
      // the shoulders as drawn, by their outer corners, on the left and the right of the way out
      const all = named('shoulders').flatMap(corners).map(by);
      const near = (s, side) => all.filter(p => p.side === side && Math.abs(p.s - s) < 20).map(p => p.off);
      out.drawn = [100, 420, 700].map(s => [-1, 1].map(side => Math.max(...near(s, side))));
      const spot = (s, side, off) => {
        const o = sampleAt(T, s, {}), a = (halfAt(T, s) + off) * side; return [o.x + o.rx * a, o.z + o.rz * a, o.y];
      };
      // how far a place 6 m past the road's edge is past what lies beside it: a path's far side, or the shoulder's
      out.past = [[850, 1, 6], [850, -1, 6], [420, -1, 6]].map(q => own.past(...spot(...q)));
      // and the ground beside the road lies under it as far as they reach
      out.under = [[850, 1, 4.4], [420, -1, 5.9]].map(q => {
        const [x, z, y] = spot(...q); return y - own.ground(x, z);
      });
      return out;
    }""")
    assert found["there"] == [[0.5, 1], [6, 1], [0.5, 0.5]], found
    assert found["back"] == [[1, 0.5], [1, 6], [0.5, 0.5]], found  # the same shoulders, met from the other end
    assert found["drawn"] == [pytest.approx(pair, abs=0.2) for pair in found["there"]], found
    assert found["past"] == [pytest.approx(far, abs=0.3) for far in (1.5, 5.5, 0)], found
    assert all(0 < under < 0.5 for under in found["under"]), found


@pytest.mark.django_db(transaction=True)
def test_what_grows_by_a_road_stands_where_its_stretch_its_rows_and_its_places_say(page: Page, live_server):
    _road(
        page,
        live_server,
        """line => ({
          plants: [
            { from: 2, to: 7, side: -1, grow: [['cypress', 10, 4, 9]] },
            { from: 8, to: 13, grow: [['olive', 5, 6, 6, 1, 1]] },
          ],
          groves: [{ k: 'vine', pts: line([200, 150], [320, 150], [320, 230], [200, 230]), rows: 3, way: 90 }],
          lone: [[...line([500, 200])[0], 'pine', 1.5], [...line([520, 200])[0], 'p', 1],
            [...line([540, 200])[0], 'rock', 2]], // on a street: one lay on the asphalt by the Cosmostation's road
          roads: [{ w: 6, pts: line([540, 100], [540, 300]) }],
        })""",
    )
    found = page.evaluate("""() => {
      const of = k => named('grown').filter(m => m.userData.grows === k).flatMap(corners), vine = of('vine');
      const rows = [...new Set(vine.map(p => Math.round(p[2])))].sort((a, b) => a - b), cells = named('cell');
      const out = { cypress: of('cypress').map(by), olive: of('olive').map(by) };
      out.pine = of('pine').map(p => [p[0], p[2]]); out.vine = [vine.length, range(vine, 0), range(vine, 2)];
      out.rows = rows.slice(1).map((v, i) => v - rows[i]);
      out.kinds = [...new Set(named('grown').map(m => m.userData.grows))].sort();
      // each cell is drawn while it is near the camera
      camera = camera || new THREE.PerspectiveCamera(); camera.position.set(0, 0, 0); cellsSeen = -1e9; showCells(1e6);
      out.near = cells.every(c => c.visible); camera.position.set(30000, 0, 0); showCells(2e6);
      out.far = cells.some(c => c.visible); out.cells = cells.length;
      return out;
    }""")
    cypresses = found["cypress"]
    assert len(cypresses) == pytest.approx(30, abs=3)  # ten to a hundred metres of the one side, 300 m of it
    assert {tree["side"] for tree in cypresses} == {-1}
    assert all(3.4 < tree["off"] < 9.6 and 115 < tree["s"] < 445 for tree in cypresses), cypresses
    olives = found["olive"]
    assert {tree["side"] for tree in olives} == {-1, 1}  # no side said: both
    assert all(5.4 < tree["off"] < 6.6 for tree in olives), olives
    number, across, along = found["vine"]
    assert number > 600 and across[0] > 199 and across[1] < 321 and along[0] > 149 and along[1] < 231, found["vine"]
    assert set(found["rows"]) == {3}, found["rows"]
    assert found["pine"] == [pytest.approx([500, 200], abs=0.5)]
    assert found["kinds"] == ["cypress", "olive", "pine", "vine"]
    assert found["cells"] >= 1 and found["near"] and not found["far"], found


@pytest.mark.django_db(transaction=True)
def test_a_bush_s_leaves_end_at_the_asphalt_s_edge(page: Page, live_server):
    """A stretch says how near its middle may stand: sown half a metre off, bushes 2.5 m across either way hung over
    the way back's lane of Ushkonyr (review)."""
    _road(page, live_server, "() => ({ plants: [{ from: 2, to: 18, grow: [['bush', 30, .5, 4, 2.1]] }] })")
    gaps = page.evaluate("""() => named('grown').filter(m => m.userData.grows === 'bush').flatMap(m => {
        const M = new THREE.Matrix4(), S = new THREE.Vector3(), all = corners(m).map(by);
        return all.map((p, i) => { m.getMatrixAt(i, M); return p.off - S.setFromMatrixScale(M).x; }); })""")
    assert len(gaps) > 200 and min(gaps) > -0.2, (len(gaps), min(gaps))


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("off", [2.2, 5])
@pytest.mark.parametrize(
    ("of", "half"), [("k: 'fence', of: 'boards'", 0), ("k: 'wall', thick: .6", 0.3), ("k: 'hedge'", 0.5)]
)
def test_no_bush_grows_through_a_fence_of_boards_a_wall_or_a_hedge(
    page: Page, live_server, off: float, of: str, half: float
):
    """Leaves stuck out of the middle of a blue board fence on the way to the Cosmostation: the bushes of its stretch
    stand where the fence does (review, 2026-12-27); out of the yards' walls on Polis (ticket 812). Behind it where the
    road leaves them no room before it."""
    fence = f"{{ {of}, side: 1, from: 5, to: 12, off: {off}, h: 1.7, c: '#33498f' }}"
    plants = "{ from: 2, to: 18, side: 1, grow: [['bush', 60, .5, 8, 1.4]] }"
    _road(page, live_server, f"() => ({{ edges: [{fence}], plants: [{plants}] }})")
    bushes = page.evaluate("""() => {
        const from = routeAt(T, 5), to = routeAt(T, 12);
        return named('grown').filter(m => m.userData.grows === 'bush').flatMap(m => {
          const M = new THREE.Matrix4(), S = new THREE.Vector3(), all = corners(m).map(by);
          const leaves = i => { m.getMatrixAt(i, M); return S.setFromMatrixScale(M).x; };
          return all.map((p, i) => [p.off, leaves(i), p.s > from && p.s < to]);
        });
    }""")
    by_it = [(at, leaves) for at, leaves, fenced in bushes if fenced]
    assert len(by_it) > 50 and all(abs(at - off) > leaves + half - 0.1 for at, leaves in by_it), sorted(by_it)
    assert any(at < off for at, _ in by_it) == (off == 5), sorted(by_it)  # before it too, where there is room
    assert any(abs(at - off) < leaves - 0.1 for at, leaves, fenced in bushes if not fenced)  # past it as it was


@pytest.mark.django_db(transaction=True)
def test_no_tree_s_leaves_hang_low_over_the_asphalt(page: Page, live_server):
    """Two crowns hung in the rider's own lane on Shirokaya Shchel, from 1.8 m up: their stems stood down the slope
    beside it, as near the road as their stretch lets them (review, 2026-12-26)."""
    _road(
        page,
        live_server,
        "() => ({ sides: [[0, .5, .5]], plants: [{ from: 2, to: 18, grow: [['d', 20, 1, 5], ['s', 5, 1, 5]] }] })",
    )
    found = page.evaluate("""() => {
      const M = new THREE.Matrix4(), v = new THREE.Vector3(), out = [], over = []; let crowns = 0;
      for (let a = 0; a <= 5; a++) for (let b = 0; a + b <= 5; b++) over.push([a / 5, b / 5]); // places over a face
      scenery.traverse(o => {
        if (!o.isInstancedMesh || !['IcosahedronGeometry', 'ConeGeometry'].includes(o.geometry.type) || o.name) return;
        const p = o.geometry.attributes.position, index = o.geometry.index;
        const corner = (k, i) => new THREE.Vector3().fromBufferAttribute(p, index ? index.getX(k + i) : k + i);
        for (let n = 0; n < o.count; n++, crowns++) {
          o.getMatrixAt(n, M);
          for (let k = 0; k < (index || p).count; k += 3) for (const [a, b] of over) {
            v.set(0, 0, 0).addScaledVector(corner(k, 0), a).addScaledVector(corner(k, 1), b)
              .addScaledVector(corner(k, 2), 1 - a - b).applyMatrix4(M);
            const at = routeNearest(T, v.x, v.z), past = pastRoad(T, v.x, v.z, at), up = v.y - at.y;
            if (past < -.3 && up < 2.8) out.push([+past.toFixed(2), +up.toFixed(2)]);
          }
        }
      });
      return { crowns, out: out.slice(0, 5), n: out.length };
    }""")
    assert found["crowns"] > 200 and not found["out"], found


@pytest.mark.django_db(transaction=True)
def test_a_far_tree_is_a_lump_down_to_the_ground_without_a_trunk_and_a_bush_is_drawn_near_alone(
    page: Page, live_server
):
    """A long route's forest is tens of thousands of trees: their trunks and lumps were most of what a phone drew."""
    _road(
        page,
        live_server,
        """ring => ({
          trees: { pine: [ring([200, 40], [600, 40], [600, 500], [200, 500])] },
          plants: [{ from: 2, to: 7, grow: [['bush', 10, 4, 9], ['elm', 4, 180, 200]] }],
        })""",
    )
    found = page.evaluate("""() => {
      const of = k => named('grown').filter(m => m.userData.grows === k), M = new THREE.Matrix4(), out = { pines: [] };
      out.elms = of('elm').reduce((n, m) => n + m.count, 0);
      const ground = named('land')[0].userData.ground, box = new THREE.Box3();
      for (const m of of('pine')) {
        const gaps = corners(m).map(([x, y, z]) => routeGap(T, x, z)), foot = []; m.geometry.computeBoundingBox();
        for (let i = 0; i < m.count; i++) {
          m.getMatrixAt(i, M); const [x, , z] = M.elements.slice(12, 15);
          foot.push(box.copy(m.geometry.boundingBox).applyMatrix4(M).min.y - ground(x, z));
        }
        const faces = (m.geometry.index || m.geometry.attributes.position).count / 3;
        out.pines.push({ n: m.count, gap: [Math.min(...gaps), Math.max(...gaps)], foot: Math.max(...foot), faces });
      }
      out.stems = named('stems').reduce((sum, m) => sum + m.count, 0);
      camera = camera || new THREE.PerspectiveCamera();
      const drawn = x => {
        camera.position.set(x, 0, 0); cellsSeen = -1e9; showCells(1e6);
        return ['bush', 'pine'].map(k => of(k).some(m => m.visible && m.parent.visible));
      };
      out.drawn = [300, 3500, 9000].map(drawn);
      return out;
    }""")
    near, far = sorted(found["pines"], key=lambda pines: pines["gap"][0])
    assert near["gap"][1] <= 150 < far["gap"][0] and near["n"] and far["n"], found
    assert far["faces"] < near["faces"] and found["stems"] == near["n"] and found["elms"] > 9, found
    assert far["foot"] < 0.2, found  # stands on the ground
    assert found["drawn"] == [[True, True], [False, True], [False, False]], found


@pytest.mark.django_db(transaction=True)
def test_a_house_with_a_roof_s_colour_has_it_pitched_and_one_with_wings_keeps_it_flat(page: Page, live_server):
    _road(
        page,
        live_server,
        """ring => ({ buildings: [
          { h: 3, pts: ring([300, 60], [312, 60], [312, 68], [300, 68]), c: '#eeeeee', roof: '#a03020' },
          { h: 3, pts: ring([400, 60], [430, 60], [430, 66], [406, 66], [406, 90], [400, 90]), roof: '#a03020' },
          { h: 3, pts: ring([500, 60], [512, 60], [512, 68], [500, 68]), c: '#eeeeee' },
        ] })""",
    )
    found = page.evaluate("""() => {
      const roofs = named('roofs'), all = roofs.flatMap(corners), n = roofs[0].geometry.attributes.normal.array;
      const ground = named('land')[0].userData.ground(306, 64), up = range(all, 1).map(v => v - ground);
      const least = Math.min(...n.filter((_, i) => i % 3 === 1));
      return { meshes: roofs.length, x: range(all, 0), z: range(all, 2), up, least };
    }""")
    assert found["meshes"] == 1
    # its eaves a little out over the walls, its ridge over them: the first house alone
    assert found["x"] == pytest.approx([299.55, 312.45], abs=0.1)
    assert found["z"] == pytest.approx([59.55, 68.45], abs=0.1)
    assert found["up"][0] == pytest.approx(3, abs=0.9) and 4.3 < found["up"][1] < 6.2, found
    assert found["least"] > -0.01, found  # no face of it looks down


@pytest.mark.django_db(transaction=True)
def test_a_round_house_has_a_round_roof_and_a_shed_no_windows(page: Page, live_server):
    # the gorge's yurts stood as round blocks of two storeys, a shed of 9 square metres as a little block of flats
    # (issue #802); four slopes over a ring of walls came out in lobes. A hall of eight corners 40 m by 21 is not round
    _road(
        page,
        live_server,
        """ring => {
          const turn = Math.PI / 5, round = Array.from({ length: 10 }, (_, k) => k * turn)
            .map(a => [300 + 4 * Math.cos(a), 60 + 4 * Math.sin(a)]);
          return { buildings: [
            { h: 1.8, pts: ring(...round), roof: '#eeeeee', kind: 'hall' },
            { h: 2.5, pts: ring([400, 60], [403, 60], [403, 63], [400, 63]) },
            { h: 3, pts: ring([500, 60], [508, 60], [508, 66], [500, 66]) },
            { h: 5, roof: '#eeeeee', kind: 'hall', pts: ring([606, 60], [634, 60], [640, 66], [640, 75], [634, 81],
              [606, 81], [600, 75], [600, 66]) },
          ] }; }""",
    )
    found = page.evaluate("""() => {
      const all = named('roofs').flatMap(corners), roof = all.filter(p => p[0] < 500);
      const long = all.filter(p => p[0] > 500), top = range(long, 1)[1], ridge = long.filter(p => p[1] > top - .05);
      const ground = named('land')[0].userData.ground(300, 60);
      const normals = named('roofs').flatMap(m => Array.from(m.geometry.attributes.normal.array));
      const n = normals.filter((_, i) => i % 3 === 1);
      const out = roof.map(p => Math.hypot(p[0] - 300, p[2] - 60));
      const rim = roof.filter((_, i) => out[i] > 1).map(p => p[1] - ground), tip = range(roof, 1)[1] - ground;
      const walls = m => range(corners(m), 0), houses = scenery.children.filter(m => m.material === osmMat);
      return {
        faces: roof.length / 3, wide: Math.max(...out), rim: [Math.min(...rim), Math.max(...rim)], tip,
        up: Math.min(...n.filter((_, i) => all[i][0] < 500)), ridge: range(ridge, 0),
        halls: named('halls').map(walls), windows: houses.map(walls),
      };
    }""")
    assert found["ridge"][1] - found["ridge"][0] > 15, found  # the long hall's roof has a ridge, not one point
    assert found["faces"] == 10 and found["up"] > 0.5, found  # one cone, every face of it up
    assert found["wide"] == pytest.approx(4.45, abs=0.05), found
    assert found["rim"][1] - found["rim"][0] < 0.01 < 1.5 < found["rim"][0] < 2.1 < 3 < found["tip"] < 4.2, found
    assert len(found["halls"]) == len(found["windows"]) == 1, found
    assert found["halls"][0] == pytest.approx([296, 640], abs=0.5), found  # the yurt, the shed and the long hall
    assert found["windows"][0] == pytest.approx([500, 508], abs=0.5), found  # the house alone


@pytest.mark.django_db(transaction=True)
def test_a_hall_stands_in_plain_sheets_with_none_of_a_house_s_windows(page: Page, live_server):
    """The Industrial Zone's warehouses stood with a block of flats' windows and balconies (2026-12-27): "kind": "hall"
    (js/maps.js) stands apart from the houses, whose fronts are drawn with them, a plinth at its foot."""
    built = "(x, more) => ({ h: 8, pts: line([x, 60], [x + 30, 60], [x + 30, 80], [x, 80]), ...more })"
    two = "[built(300, { kind: 'hall' }), built(500)]"
    _road(page, live_server, f"line => {{ const built = {built}; return {{ buildings: {two} }}; }}")
    got = page.evaluate("""() => {
      const [hall, ...more] = named('halls'), houses = scenery.children.filter(m => m.material === osmMat);
      const v = hall.geometry.attributes.uv, heights = Array.from({ length: v.count }, (_, i) => v.getY(i));
      return {
        halls: 1 + more.length, sheets: !!hall.material.map, windows: hall.material === osmMat,
        at: [hall, ...houses].map(m => range(corners(m).map(by), 's')), tall: range(corners(hall).map(by), 'up'),
        picture: [Math.min(...heights), Math.max(...heights)],
      };
    }""")
    assert (got["halls"], got["sheets"], got["windows"], len(got["at"])) == (1, True, False, 2), got
    (a, b), (c, d) = got["at"]
    assert 280 < a < b < 380 and 480 < c < d < 600, got  # each stands in its own mesh alone
    assert got["picture"][0] <= 0 and got["picture"][1] > 5, got  # its plinth lies in the picture's lowest piece
    assert 8 <= got["tall"][1] - got["tall"][0] < 11, got


@pytest.mark.django_db(transaction=True)
def test_a_village_s_house_has_whole_windows_floor_by_floor_and_a_greenhouse_none(page: Page, live_server):
    """Polis's plain by the sea has three thousand of them (ticket 812): drawn as the city's blocks, a low house's
    windows were cut by its roof, and a greenhouse was a long grey house. "kind": "home", "greenhouse" (js/maps.js)."""
    _road(
        page,
        live_server,
        """ring => ({ buildings: [
          { h: 6.3, kind: 'home', pts: ring([300, 60], [312, 60], [312, 70], [300, 70]) },
          { h: 3.3, kind: 'home', roof: '#a03020', pts: ring([400, 60], [400, 70], [412, 70], [412, 60]) },
          { h: 4.5, kind: 'greenhouse', pts: ring([500, 60], [540, 60], [540, 84], [500, 84]) },
          { h: 2.5, kind: 'home', pts: ring([600, 60], [605, 60], [605, 64], [600, 64]) },
        ] })""",
    )
    found = page.evaluate("""() => {
      const ground = named('land')[0].userData.ground, M = new THREE.Matrix4(), box = new THREE.Box3(), out = {};
      const houses = [[300, 12, 10, 6.3], [400, 12, 10, 3.3], [600, 5, 4, 2.5]]
        .map(([x0, w, d, h]) => ({ x: x0 + w / 2, z: 60 + d / 2, w, d, top: ground(x0 + w / 2, 60 + d / 2) + h }));
      out.set = ['pane', 'shut', 'glass', 'door'].flatMap(k => named(k).flatMap(m => corners(m).map(([x, , z], i) => {
        m.getMatrixAt(i, M); m.geometry.computeBoundingBox(); box.copy(m.geometry.boundingBox).applyMatrix4(M);
        const at = houses.findIndex(b => Math.abs(b.x - x) < 7), b = houses[at];
        const n = new THREE.Vector3(0, 0, 1).transformDirection(M), { min, max } = box;
        return { k, at, floor: Math.round((min.y - b.top) * 10) / 10, over: max.y - b.top, sunk: min.y - ground(x, z),
          off: Math.min(Math.abs(Math.abs(x - b.x) - b.w / 2), Math.abs(Math.abs(z - b.z) - b.d / 2)),
          out: n.x * (x - b.x) + n.z * (z - b.z), z };
      })));
      // every face of theirs looks the way its normal says: none is seen through
      out.inside = ['homes', 'film'].flatMap(named).map(m => {
        const p = corners(m).map(q => new THREE.Vector3(...q)), n = m.geometry.attributes.normal; let wrong = 0;
        for (let i = 0; i < p.length; i += 3) {
          const face = p[i + 1].clone().sub(p[i]).cross(p[i + 2].clone().sub(p[i]));
          if (face.dot(new THREE.Vector3().fromBufferAttribute(n, i)) <= 0) wrong++;
        }
        return wrong;
      });
      const film = named('film').flatMap(corners);
      out.film = [range(film, 0), range(film, 2), range(film, 1)[1] - ground(520, 72)];
      out.blocks = scenery.children.filter(m => m.material === osmMat).length;
      out.tiles = range(named('roofs').flatMap(corners), 0);
      return out;
    }""")
    for place, floors in enumerate((2, 1)):
        house = [one for one in found["set"] if one["at"] == place]
        assert len([one for one in house if one["k"] == "door"]) == 1, house
        # the door is in the wall that looks to the road, and each floor has its row
        assert next(one["z"] for one in house if one["k"] == "door") == pytest.approx(60, abs=0.1), house
        assert len({round((one["floor"] - (one["k"] in ("pane", "shut")) * 0.95) / 3) for one in house}) == floors, (
            house
        )
    # a shed has a door and a window or two: with the door alone it was a blank box from every other side
    assert sorted({one["k"] for one in found["set"] if one["at"] == 2}) == ["door", "pane"], found["set"]
    for one in found["set"]:  # on a wall, looking out of it, whole between the ground and the roof
        assert one["off"] < 0.05 and one["out"] > 0 and one["over"] < -0.1 and one["sunk"] > 0, one
    assert len(found["set"]) > 12 and not any(found["inside"]) and found["blocks"] == 0, found
    assert found["film"][0] == pytest.approx([500, 540], abs=0.2) and found["film"][1] == pytest.approx(
        [60, 84], abs=0.2
    )
    assert found["film"][2] == pytest.approx(4.5, abs=0.2) and found["tiles"][0] > 390, found


@pytest.mark.django_db(transaction=True)
def test_no_house_s_door_hangs_over_a_slope(page: Page, live_server):
    # a house up the slope from the road had its door two metres over the ground before it (Platres, 2027-01-02)
    _road(page, live_server, "() => ({})")
    found = page.evaluate("""() => [0, .05, .2, .5].map(slope => {
      const ring = [[300, 60], [300, 70], [312, 70], [312, 61.4], [310.6, 61.4], [310.6, 60]]; // a corner of 1.4 m
      const cell = new THREE.Group(), house = { ring, cx: 306, cz: 65, area: 118, h: 6.3, kind: 'home' };
      addHomes(cell, T, [house], (x, z) => slope * z, homeLooks(), () => true);
      const M = new THREE.Matrix4(), set = { door: [], pane: [], shut: [], glass: [] };
      cell.children.filter(m => m.name in set).forEach(m => {
        for (let i = 0; i < m.count; i++) { m.getMatrixAt(i, M); set[m.name].push(M.elements.slice(12, 15)); }
      });
      const windows = [...set.pane, ...set.shut, ...set.glass], out = z => (z > 69.9 ? z + 1 : z < 60.1 ? z - 1 : z);
      const sill = Math.min(...set.pane.concat(set.shut).map(([, y, z]) => y + .95 - slope * out(z)));
      return [set.door.length, windows.length, sill, windows.filter(([x, , z]) => x > 310.5 && z < 61.5).length];
    })""")
    doors, windows, sills, narrow = zip(*found, strict=True)
    assert doors == (1, 1, 0, 0) and windows[2] == windows[0] + 1, found
    # nor is there a window in the ground where it goes up behind the house, nor one wider than its wall
    assert min(sills) > -0.2 and not any(narrow), found


@pytest.mark.django_db(transaction=True)
def test_a_village_s_wires_hang_on_their_poles_by_a_street_narrower_than_the_route(page: Page, live_server):
    # Kedares' street is 5 m wide: poles less than 7 m from its middle, all of its, were left out with their wires and
    # lamps (review, 2027-01-02)
    _road(
        page,
        live_server,
        """line => {
          const at = (k, off) => [60 * k, 30 * Math.sin(k / 4) + off];
          const poles = [[3, 5], [6, 4], [8, 4], [10, 4], [15, 4]];
          return { narrow: [[5, 12, 4, 1]], lines: [{ k: 'minor', pts: line(...poles.map(p => at(...p))) }] };
        }""",
    )
    stand = page.evaluate("() => named('poles').flatMap(corners).map(([x]) => Math.round(x / 60))")
    assert stand == [3, 6, 8, 10], stand  # the last is half a metre from the asphalt, 7 m wide there


@pytest.mark.django_db(transaction=True)
def test_a_village_s_wires_hang_over_the_roofs_of_its_houses(page: Page, live_server):
    # ten spans of the two Cyprus routes went in at one wall of a house and out at the other (review, 2027-01-02)
    _road(
        page,
        live_server,
        """line => {
          const home = (x, h) => ({ h, kind: 'home', roof: '#a5573b',
            pts: line([x, 56], [x + 10, 56], [x + 10, 65], [x, 65]) });
          const wires = [{ k: 'minor', pts: line([300, 60], [350, 60], [400, 60], [450, 60], [500, 60]) }];
          return { lines: wires, buildings: [home(320, 7), home(370, 10)] };
        }""",
    )
    first, second, poles = page.evaluate("""() => {
      const M = new THREE.Matrix4(), [im] = named('poles'), wires = named('wires').flatMap(corners);
      const roofs = named('roofs').flatMap(corners), by = (list, x) => list.filter(p => p[0] > x - 2 && p[0] < x + 12);
      const over = x => Math.min(...by(wires, x).map(p => p[1])) - Math.max(...by(roofs, x).map(p => p[1]));
      const tall = Array.from({ length: im.count }, (_, i) => { im.getMatrixAt(i, M); return M.elements[5]; });
      return [over(320), over(370), tall.map(v => +v.toFixed(1))];
    }""")
    # well over the second's ridge too: its span counts from what the first has raised their pole by, not from the land
    assert first > 2 and second > 1.5, (first, second)
    # by taller poles at the two spans' ends; the last span's other pole is as it was
    assert poles[1] > poles[0] > poles[4] and poles[1] > poles[2] > poles[3] == poles[4], poles


@pytest.mark.django_db(transaction=True)
def test_the_road_is_as_near_a_place_as_all_of_its_points_say(page: Page, live_server):
    # a place asks only the points of the cells round it, and of the whole road only the runs its own cell can have as
    # its nearest: a world is built of millions of such questions (2027-01-02)
    _road(page, live_server, "() => ({})")
    wrong = page.evaluate("""() => {
      const places = Array.from({ length: 1500 }, (_, k) => {
        const i = k * 37 % T.N, far = [6, 40, 400, 6000][k % 4];
        return [T.X[i] + (hash2(k, 1) - .5) * 2 * far, T.Z[i] + (hash2(k, 2) - .5) * 2 * far];
      });
      const ask = () => places.map(([x, z]) => {
        const n = nearest(T, x, z), within = []; coarseWithin(T, x, z, 90, i => within.push(i));
        return [n.d, n.y, n.s, ...within].join();
      });
      const quick = ask(), was = runsBy; runsBy = C => coarseRuns(C); const whole = ask(); runsBy = was;
      const own = places.map(([x, z]) => Math.min(...Array.from(T.X, (X, i) => Math.hypot(X - x, T.Z[i] - z))));
      const close = places.filter((_, k) => own[k] <= ROUTE_CELL);
      const off = places.filter(([x, z], k) => own[k] <= ROUTE_CELL
        && (routeGap(T, x, z) !== own[k] || routeNearest(T, x, z).d !== own[k]));
      const other = quick.filter((v, k) => v !== whole[k]);
      return [other.length, off.length, close.length > 300, new Set(quick).size > 1000];
    }""")
    assert wrong == [0, 0, True, True], wrong


@pytest.mark.django_db(transaction=True)
def test_a_house_s_porch_keeps_off_the_lane_before_it(page: Page, live_server):
    # 174 pieces of porches and balconies lay on the side roads of the two Cyprus routes (review, 2027-01-02)
    _road(page, live_server, "() => ({})")
    pieces = page.evaluate("""() => [40, 57, 58].map(edge => {
      const cell = new THREE.Group(), ring = x => [[x, 60], [x, 70], [x + 12, 70], [x + 12, 60]];
      const house = x => ({ ring: ring(x), cx: x + 6, cz: 65, area: 120, h: 6.3, kind: 'home' });
      const list = [300, 340, 380, 420, 460, 500].map(house), lane = (x, z, m) => z < edge + m; // a porch is 2 m deep
      addHomes(cell, T, list, () => 0, homeLooks(), () => false, lane);
      return cell.children.filter(m => m.name === 'boxes').reduce((n, m) => n + m.count, 0);
    })""")
    assert pieces[0] > 0 and pieces == [pieces[0], pieces[0], 0], pieces


@pytest.mark.django_db(transaction=True)
def test_a_house_with_a_wing_has_its_heaters_on_its_roof(page: Page, live_server):
    # the mean of such a house's corners is out of its walls: 88 heaters of Cyprus's 3300 stood off their roofs
    _road(page, live_server, "() => ({})")
    heaters = page.evaluate("""() => {
      const cell = new THREE.Group(), M = new THREE.Matrix4(), P = new THREE.Vector3(), out = [];
      const ring = x => [[x, 60], [x, 80], [x + 8, 80], [x + 8, 68], [x + 20, 68], [x + 20, 60]];
      const homes = Array.from({ length: 40 }, (_, k) => 300 + 25 * k).map(x => (
        { ring: ring(x), cx: x + 9.3, cz: 69.3, area: 256, h: 3.3, kind: 'home' }));
      addHomes(cell, T, homes, () => 0, homeLooks(), () => false, () => false);
      cell.children.filter(m => m.name === 'heaters').forEach(m => {
        for (let i = 0; i < m.count; i++) {
          m.getMatrixAt(i, M); P.setFromMatrixPosition(M);
          out.push(homes.some(h => insideRing(h.ring, P.x, P.z) && ringGap(h.ring, P.x, P.z) > .9));
        }
      });
      return [out.length, out.filter(x => !x).length];
    }""")
    assert heaters[0] > 10 and heaters[1] == 0, heaters


@pytest.mark.django_db(transaction=True)
def test_a_canopy_is_a_roof_on_posts_open_from_every_side(page: Page, live_server):
    """An old bus stop by Medeu's road is a white slab of concrete on round posts (the maintainer's film of it): it was
    a box with no window."""
    _road(
        page,
        live_server,
        "ring => ({ buildings: [{ h: 3.5, kind: 'canopy', pts: ring([300, 60], [316, 60], [316, 65], [300, 65]) }] })",
    )
    found = page.evaluate("""() => {
      const all = named('canopies'), ground = named('land')[0].userData.ground, ray = new THREE.Raycaster();
      scenery.updateMatrixWorld(true);
      const hits = (from, way) => {
        ray.set(new THREE.Vector3(...from), new THREE.Vector3(...way)); ray.far = 60;
        return ray.intersectObjects(all).length;
      };
      const y = ground(308, 62.5), p = all.flatMap(corners), across = x => hits([x, y + 1.6, 40], [0, 0, 1]);
      return {
        top: range(p, 1)[1] - y, size: [0, 2].map(k => range(p, k)[1] - range(p, k)[0]),
        roof: hits([308, y + 9, 62.5], [0, -1, 0]), across: [303, 308, 313].map(across),
        along: hits([280, y + 1.6, 62.5], [1, 0, 0]),
      };
    }""")
    assert found["roof"] and found["along"] == 0 and 0 in found["across"], found  # seen through, along and across
    assert 3.3 < found["top"] < 4.3 and found["size"] == pytest.approx([17, 6], abs=0.1), found


@pytest.mark.django_db(transaction=True)
def test_a_ruin_has_walls_and_no_roof_a_stone_house_its_blocks_and_bows_no_film(page: Page, live_server):
    """Polis's first climb passes an abandoned village its map had left out, Olympus's road the stone houses of Kedares
    (ticket 812). "kind": "ruin", "stone", "bows" (js/maps.js)."""
    _road(
        page,
        live_server,
        """ring => ({ buildings: [
          { h: 3, kind: 'ruin', pts: ring([300, 60], [312, 60], [312, 70], [300, 70]) },
          { h: 3.3, kind: 'stone', roof: '#a03020', pts: ring([400, 60], [416, 60], [416, 70], [400, 70]) },
          { h: 3.6, kind: 'bows', pts: ring([500, 60], [540, 60], [540, 84], [500, 84]) },
        ] })""",
    )
    found = page.evaluate("""() => {
      const ground = named('land')[0].userData.ground, ray = new THREE.Raycaster(), all = [];
      scenery.updateMatrixWorld(true);
      scenery.traverse(o => { if (o.isMesh && !o.name.startsWith('land')) all.push(o); });
      const over = (x, z) => {
        ray.set(new THREE.Vector3(x, 2000, z), new THREE.Vector3(0, -1, 0));
        const hit = ray.intersectObjects(all)[0]; return hit ? hit.point.y - ground(x, z) : 0;
      };
      const walls = named('ruins').flatMap(g => g.children).flatMap(corners), homes = named('homes');
      const edge = ([x, , z]) => Math.max(Math.abs(x - 306) - 6, Math.abs(z - 65) - 5);
      const up = walls.map(p => p[1] - ground(p[0], p[2])).filter(y => y > 0), film = named('film').flatMap(corners);
      const stone = homes.filter(m => m.material.map), uv = stone[0].geometry.attributes.uv;
      const span = a => [Math.min(...a), Math.max(...a)], stones = corners(stone[0]), at = ground(408, 65);
      const tiles = Array.from(named('roofs')[0].geometry.attributes.normal.array);
      return {
        gable: Math.max(...stones.map(p => p[1])) - at, tiles: Math.min(...tiles.filter((_, i) => i % 3 === 1)),
        courses: Math.max(...stones.map((p, i) => Math.abs(uv.getY(i) - p[1] / FACE_M))),
        over: [[306, 65], [303, 62], [406, 65], [521, 72]].map(p => over(...p)), edge: span(walls.map(edge)),
        up: span(up), broken: new Set(up.map(y => y.toFixed(1))).size,
        walls: [homes.length, stone.length], blocks: span(Array.from({ length: 24 }, (_, i) => uv.getX(i))),
        bows: [range(film, 0), range(film, 1)[1] - ground(520, 72), new Set(film.map(p => p[0].toFixed(1))).size],
        foot: Math.min(...film.map(([x, y, z]) => y - ground(x, z))),
        shade: new Set([...named('ruins').flatMap(g => g.children), ...homes]
          .map(m => m.material.customProgramCacheKey())).size,
        sheets: film.filter((p, i) => i % 3 && Math.abs(film[i - i % 3][0] - p[0]) > 0.1).length,
        stones: Math.max(...named('ruins').flatMap(g => g.children).filter(m => m.material.map).flatMap(m => {
          const p = corners(m), uv = m.geometry.attributes.uv;
          return p.map((q, i) => i % 3 ? Math.hypot(uv.getX(i) - uv.getX(i - 1), uv.getY(i) - uv.getY(i - 1))
            / (Math.hypot(...q.map((v, k) => v - p[i - 1][k])) || 1) : 0);
        })) * STONE_TILE_M,
      };
    }""")
    ruin, its_edge, house, bows = found["over"]
    assert max(ruin, its_edge, bows) <= 0 and house > 3, found  # the sky over both
    assert -0.5 < found["edge"][0] < found["edge"][1] < 0.5, found  # its walls stand along its outline
    assert found["up"][1] < 4.5 and found["broken"] > 9, found
    assert found["stones"] == pytest.approx(1, abs=0.05), found  # its picture's stones are of their own size
    assert found["shade"] == 1, found  # lit in its own shade as the houses are: against the sun one stood near black
    assert found["walls"] == [2, 1] and found["blocks"][1] - found["blocks"][0] >= 5, found  # a picture each 3 m
    # its gables are of its blocks, in their courses, and not of the roof: in the shade one stood dark over its wall
    assert found["gable"] > 4.5 and found["courses"] < 0.01 and found["tiles"] > 0.05, found
    assert found["bows"][0] == pytest.approx([500, 540], abs=0.2), found
    assert found["bows"][1] == pytest.approx(3.6, abs=0.3) and found["bows"][2] == 17, found  # one each 2.5 m
    assert found["foot"] < 0 and not found["sheets"], found  # up from the ground: its arcs hung in the air


@pytest.mark.django_db(transaction=True)
def test_a_far_cell_is_drawn_simply_however_far_the_preset_sees(page: Page, live_server):
    """The app's high preset draws a long route out to 18 km: with every trunk, lump and window of it a frame by Polis's
    villages took a third longer (ticket 812). Past 900 m a tree is one lump, as one far from the road is."""
    _road(
        page,
        live_server,
        """ring => ({
          trees: { pine: [ring([200, 40], [600, 40], [600, 140], [200, 140])] },
          groves: [{ k: 'olive', pts: ring([200, 200], [300, 200], [300, 260], [200, 260]) }],
          buildings: [{ h: 3.3, kind: 'home', pts: ring([700, 60], [712, 60], [712, 70], [700, 70]) }],
        })""",
    )
    seen = page.evaluate("""() => {
      camera = camera || new THREE.PerspectiveCamera(); const wide = appHooks.wide; appHooks.wide = 4;
      const seen = m => m.visible && m.parent.visible, on = name => named(name).some(seen);
      const faces = m => (m.geometry.index || m.geometry.attributes.position).count / 3;
      const of = k => named('grown').filter(m => m.userData.grows === k && seen(m)).map(faces);
      const out = [300, 3000, 9000, 300].map(x => {
        camera.position.set(x, 0, 0); cellsSeen = -1e9; showCells(1e6);
        const windows = ['pane', 'shut', 'glass'].some(on);
        return [Math.max(...of('pine')), of('olive').length > 0, on('stems'), windows, on('homes')];
      });
      appHooks.wide = wide; return out;
    }""")
    near = [60, True, True, True, True]
    assert seen == [near, [20, True, False, False, True], [20, False, False, False, True], near]


@pytest.mark.django_db(transaction=True)
def test_an_orchard_is_thinner_behind_its_first_rows_and_a_wood_stands_in_none(page: Page, live_server):
    grove = "pts: ring([x, 12], [x + 200, 12], [x + 200, 200], [x, 200]), rows: 10, each: 10, way: 90"
    both = f"(x => ({{ k: 'olive', {grove} }}))(200), (x => ({{ k: 'pine', wild: true, {grove} }}))(600)"
    vines = "Array.from({ length: 20 }, () => ({ k: 'vine', pts: ring([900, 300], [901, 300], [901, 301]) }))"

    def stand(groves):
        _road(page, live_server, f"ring => ({{ groves: [{groves}] }})")
        return page.evaluate("""() => {
          const M = new THREE.Matrix4(), S = new THREE.Vector3();
          const of = k => named('grown').filter(m => m.userData.grows === k);
          return [...['olive', 'pine'].map(k => of(k).flatMap(m => corners(m).map(([x, , z], i) => {
            m.getMatrixAt(i, M); return [routeGap(T, x, z), S.setFromMatrixScale(M).x / GROWS[k].across, x, z];
          }))), named('stems').reduce((n, m) => n + m.count, 0)];
        }""")

    olives, pines, stems = stand(f"{both}, ...{vines}")
    assert stems == len([gap for gap, *_ in olives + pines if gap <= 150]), stems  # farther off each is one lump
    # one for four past thirty metres from the road, for nine past a hundred, half as big again
    for trees in (olives, pines):
        bands = [[t for t in trees if low <= t[0] < high] for low, high in ((0, 30), (30, 100), (100, 999))]
        count = [len(band) for band in bands]
        assert count[0] + 4 * count[1] + 9 * count[2] == pytest.approx(376, rel=0.15) and min(count) > 10, count
        mean = [sum(t[1] for t in band) / len(band) for band in bands]
        assert [m / mean[0] for m in mean[1:]] == pytest.approx([1.5, 1.5], abs=0.15), mean
    rows = [len({round(z) for *_, z in trees}) for trees in (olives, pines)]
    assert rows[0] <= 19 and rows[1] > 60, rows
    # nor far off, where one stands for nine: a hillside's bushes stood there like an orchard
    deep = {round(z) for gap, *_, z in olives if gap >= 100}
    aside = [min(abs(z - row) for row in deep) for gap, *_, z in pines if gap >= 100]
    assert len([d for d in aside if d > 6]) > len(aside) / 3, (sorted(deep), sorted(aside))
    # a route with a few of them has every tree: by the Cosmostation's road three of four had gone (review, 2027-01-02)
    for trees in stand(both)[:2]:
        assert len(trees) == pytest.approx(376, rel=0.1) and max(t[1] for t in trees) < 1.2, len(trees)


@pytest.mark.django_db(transaction=True)
def test_a_crown_is_drawn_from_without_alone_and_a_palm_s_leaves_from_both_sides(page: Page, live_server):
    # a third of a frame among Polis' orchards went to the insides of crowns nobody can see (2027-01-02)
    _road(
        page,
        live_server,
        "() => ({ plants: [{ from: 2, to: 18, side: 1, grow: [['olive', 9, 8, 20], ['palm', 9, 8, 20]] }] })",
    )
    sides = page.evaluate(
        "() => Object.fromEntries(named('grown').map(m => [m.userData.grows, m.material.side === THREE.DoubleSide]))"
    )
    assert sides == {"olive": False, "palm": True}


@pytest.mark.django_db(transaction=True)
def test_a_hedge_is_of_leaves_and_a_yard_s_plastered_wall_is_lit_as_its_house_is(page: Page, live_server):
    _road(
        page,
        live_server,
        """() => ({ edges: [
          { k: 'hedge', side: 1, from: 3, to: 5, off: 2, h: 1.3, c: '#3c5729' },
          { k: 'hedge', side: -1, from: 3, to: 5, off: 2, h: 1.5, of: 'blossom', c: '#d98aa6' },
          { k: 'wall', side: 1, from: 6, to: 8, off: 2, h: .9, of: 'plaster', c: '#e6dfd0' },
          { k: 'wall', side: 1, from: 9, to: 11, off: 2, h: .9, c: '#e6dfd0' },
        ], buildings: [
          { h: 3.3, kind: 'home', pts: [[43.2894, 76.7946], [43.2894, 76.7948], [43.2893, 76.7948]] },
        ] })""",
    )
    found = page.evaluate("""() => {
      const key = m => m.material.customProgramCacheKey(), [homes] = named('homes'), walls = named('wall');
      const [hedge, bloom] = named('hedge'), mean = a => a.reduce((x, y) => x + y, 0) / a.length;
      const picture = i => Array.from(i.getContext('2d').getImageData(0, 0, i.width, i.height).data);
      const px = picture(hedge.material.map.image);
      const petals = picture(bloom.material.map.image) // what is redder than it is green
        .flatMap((v, i, a) => (i % 4 ? [] : [v > a[i + 1]]));
      const green = mean(Array.from(hedge.geometry.attributes.color.array).filter((_, i) => i % 3 === 1));
      const lit = mean(px.filter((_, i) => i % 4 === 1)) / 255 * green / new THREE.Color('#3c5729').g;
      const [r, , b] = bloom.geometry.attributes.color.array, tint = r / b;
      return [!!hedge.material.map, walls.map(m => key(m) === key(homes)).sort(), lit, mean(petals.map(Number)), tint];
    }""")
    assert found[:3] == [True, [False, True], pytest.approx(1, abs=0.12)]  # of its own colour, its leaves and all
    assert 0.1 < found[3] < 0.5, found  # one in flower has green leaves between its flowers
    assert found[4] == pytest.approx(1, abs=0.01)  # and its picture is not coloured over by theirs


@pytest.mark.django_db(transaction=True)
def test_a_pitched_roof_lies_over_its_house_s_walls_alone_and_they_go_up_to_it(page: Page, live_server):
    # over the whole rectangle round a house with a notch it hung metres out over that, and one looked up under it
    # (the maintainer, 2026-12-27, of a mosque's dome)
    page.goto(f"{live_server.url}/static/trainer/virtual-ride.html?lang=en")
    page.wait_for_function("typeof pitchedRoof === 'function'")
    found = page.evaluate("""() => {
      const plans = {
        gable: [[0, 0], [16, 0], [16, 10], [9, 10], [9, 6], [0, 6]], whole: [[0, 0], [16, 0], [16, 10], [0, 10]],
        hipped: [[0, 0], [11, 0], [11, 10], [6, 10], [6, 7], [0, 7]], turned: [[0, 0], [8, 6], [2, 14], [-6, 8]],
      };
      const ray = new THREE.Raycaster(), hit = (m, from, way, far) => {
        ray.set(new THREE.Vector3(...from), new THREE.Vector3(...way)); ray.far = far; return ray.intersectObject(m)[0];
      };
      return Object.entries(plans).map(([name, ring]) => {
        const pos = [], out = [], open = [], next = i => ring[(i + 1) % ring.length]; let area = 0, walls = 0;
        ring.forEach((p, i) => { area += p[0] * next(i)[1] - next(i)[0] * p[1]; });
        // whichever way round it is given
        pitchedRoof(name === 'whole' ? ring.slice().reverse() : ring, area / 2, 3, p => pos.push(...p));
        const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
        const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide })), up = [];
        for (let i = 0; i < pos.length; i += 3) {
          up.push(pos[i + 1]);
          if (!insideRing(ring, pos[i], pos[i + 2])) out.push(ringGap(ring, pos[i], pos[i + 2]));
        }
        ring.forEach((p, i) => { // up each wall from its top to the roof over it: no way in between
          const q = next(i), L = Math.hypot(q[0] - p[0], q[1] - p[1]);
          const nx = (q[1] - p[1]) / L * .02, nz = (p[0] - q[0]) / L * .02;
          for (let k = .3; k < L; k += .3) {
            const x = p[0] + (q[0] - p[0]) * k / L, z = p[1] + (q[1] - p[1]) * k / L;
            const roof = hit(m, [x - nx, 50, z - nz], [0, -1, 0], 99), to = roof ? roof.point.y - .12 : 9;
            for (let y = 3.02; y < to; y += .1) {
              walls++; if (!hit(m, [x + nx, y, z + nz], [-nx * 50, 0, -nz * 50], .04)) open.push([x, y, z]);
            }
          }
        });
        const notch = !!hit(m, [3, 50, 8.5], [0, -1, 0], 99);
        return { name, out: Math.max(...out), notch, walls, open: open.slice(0, 4), up: Math.max(...up) };
      });
    }""")
    for roof in found:
        assert 0.4 < roof["out"] < 0.65 and roof["open"] == [], roof  # its eaves, no further, and no way in under them
        assert 4.9 < roof["up"] < 5.9, roof
    assert [roof["name"] for roof in found if roof["walls"]] == ["gable", "whole", "hipped"], found
    assert [roof["name"] for roof in found if roof["notch"]] == ["whole", "turned"], found
