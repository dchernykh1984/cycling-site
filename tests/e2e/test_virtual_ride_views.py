"""A ride's views switched (js/camera.js; the maintainer, 2026-12-06): the camera flies from where it was to where the
new view keeps it, eased over VIEW_FLY_S, a view from behind trailing its place as it always does -- put at its place
without its trailing, it fell back after the cut, read as a jerk toward the rider and away again. And what stands nearer
in any of them hides what is farther, by either way a browser keeps depth."""

import itertools

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# a free ride at speed, the view given
_AT_SPEED = """async view => {
  pickRoute('center'); settings.mode = 'free'; $('#bots').value = '0';
  $('#view').value = view; startRace(); // a start reads the view from the setup page
}"""
# the camera's place along and over the rider: [metres behind the rider, metres over the rider's foot, the figure
# shown, the bars shown]
_PLACE = """() => { window.camPlace = () => {
  const vm = me.vis || me, o = riderPos(vm, {}), d = sampleAt(world.T, vm.s, {});
  const dx = camera.position.x - o.px, dz = camera.position.z - o.pz;
  return [-(dx * d.tx + dz * d.tz), camera.position.y - o.py, playerAvatar.g.visible, bars.visible];
}; }"""
# the camera's place each frame of 16 ms as the button is pressed at the frames given, a frame given twice pressed twice
_TRACE = """([presses, frames]) => {
  const out = [camPlace()];
  for (let i = 0; i < frames; i++) {
    presses.filter(p => p === i).forEach(() => $('#btnView').click());
    drawFrame(16); out.push(camPlace());
  }
  return out;
}"""


def _riding(page: Page, live_server, view: str) -> None:
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_AT_SPEED, view)
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(_PLACE)
    # no picture drawn, the places are all these tests read: hundreds of frames kept the browser's graphics busy for
    # minutes after them, and the next tests' pages did not open
    page.evaluate("() => { renderer.render = () => {}; phase = 'race'; cdT = -1; setDemo(450); me.v = 7.5; }")
    page.evaluate("() => { for (let i = 0; i < 120; i++) drawFrame(16); }")


def _steady(page: Page, view: str) -> list:
    """Where a camera in the view all along stands now: its trailing settled."""
    return page.evaluate(
        f"""() => {{
          const keep = cam.from; cam.from = null; viewMode = '{view}'; cam.cinit = false;
          for (let i = 0; i < 120; i++) drawFrame(16);
          cam.from = keep;
          return camPlace();
        }}"""
    )


@pytest.mark.django_db(transaction=True)
def test_a_switch_from_the_near_view_to_the_far_one_flies_with_no_jump_and_ends_trailed(page: Page, live_server):
    _riding(page, live_server, "near")
    speed = page.evaluate("me.v")
    trace = page.evaluate(_TRACE, [[0], 60])
    steps = [abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in itertools.pairwise(trace)]
    # no frame's step a jump: the old cut moved it 2 m in one frame, then slid it back 1.2 m
    assert max(steps) < 0.35, (speed, max(steps), trace[:6])
    # and from 0.7 s on, where the far view's camera trails at this speed
    far = _steady(page, "chase")
    assert speed > 5 and all(abs(row[0] - far[0]) < 0.25 for row in trace[45:]), (speed, far, trace[40:])


@pytest.mark.django_db(transaction=True)
def test_first_person_comes_straight_in_and_shows_the_bars_for_the_figure_within_a_metre_of_its_eyes(
    page: Page, live_server
):
    # the cycle: the far view's next is first person; on past its steady one to the near view
    _riding(page, live_server, "chase")
    trace = page.evaluate(_TRACE, [[0, 45, 45], 90])
    came, went = trace[:46], trace[45:]
    # straight in, never back: the pose it left, left standing, fell 0.24 m further behind the rider before it came in,
    # the world stopping at the press; it arrives at the rider's eyes
    assert all(b[0] <= a[0] + 0.01 for a, b in itertools.pairwise(came)), came[:8]
    assert abs(came[-1][0]) < 0.05 and 1.2 < came[-1][1] < 2, came[-1]
    # the figure seen while the camera is over a metre from its eyes, the bars within it, always one of the two: out of
    # first person, the back of its head filled the view at the press
    assert all(row[2] != row[3] for row in trace), trace
    hidden, shown = [row[2] for row in came].index(False), [row[2] for row in went].index(True)
    assert came[hidden - 1][0] > 0.5 and came[hidden][0] < 1, came[hidden - 2 : hidden + 2]
    assert went[shown - 1][0] < 1 and went[shown][0] > 0.5, went[shown - 2 : shown + 2]


@pytest.mark.django_db(transaction=True)
def test_a_press_mid_flight_flies_on_and_a_quiet_switch_puts_a_camera_behind_where_it_trails(page: Page, live_server):
    _riding(page, live_server, "near")
    # pressed again 0.2 s into the flight to the far view: on to first person from where it is, no jump, and there
    trace = page.evaluate(_TRACE, [[0, 12], 60])
    steps = [abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in itertools.pairwise(trace)]
    assert max(steps) < 0.35, (max(steps), trace[10:16])
    assert abs(trace[-1][0]) < 0.05 and trace[-1][3], trace[-1]
    # a ride's start and the setup page switch quietly: no flight, and a camera behind at once where it trails at this
    # speed -- put at its place untrailed, it fell back from there over a second
    at_once = page.evaluate("() => { setView('chase', true); drawFrame(16); return camPlace(); }")
    trailing = _steady(page, "chase")
    assert abs(at_once[0] - trailing[0]) < 0.1, (at_once, trailing)


@pytest.mark.django_db(transaction=True)
def test_a_switch_in_a_pause_puts_the_camera_there_at_once(page: Page, live_server):
    # a paused ride's frames pass no time: the flight stood still, the toast naming a view not shown till the ride went
    # on (review, 2026-12-06)
    _riding(page, live_server, "near")
    page.evaluate("() => $('#btnPause').click()")
    page.keyboard.press("v")
    seen = page.evaluate("() => { for (let i = 0; i < 3; i++) drawFrame(16); return [paused, viewMode, camPlace()]; }")
    far = _steady(page, "chase")
    assert seen[:2] == [True, "chase"] and abs(seen[2][0] - far[0]) < 0.1, (seen, far)


# the camera against the figure's eyes -- over to the inside of a bend as it leans (#783), the steady view's upright
# over the wheels --, each frame of 16 ms: [metres off them, the camera's roll in radians, the bars' but for the bike's
# lean: half of it in the swaying view, all of it in the steady one]
_HELD = """frames => {
  const out = [], e = new THREE.Euler(0, 0, 0, 'YXZ');
  for (let i = 0; i < frames; i++) {
    drawFrame(16);
    const vm = me.vis || me, o = riderPos(vm, {}), h = look.h * ((playerAvatar.ch && playerAvatar.ch.size) || 1);
    const bike = playerAvatar.g.rotation.z, [head, hands] = viewMode === 'steady' ? [0, bike] : [bike, bike / 2];
    const over = h * Math.sin(head), up = h * Math.cos(head);
    const eyes = new THREE.Vector3(o.px + o.rx * over, o.py + up, o.pz + o.rz * over);
    e.setFromQuaternion(camera.quaternion);
    out.push([camera.position.distanceTo(eyes), e.z, bars.rotation.z + hands]);
  }
  return out;
}"""


@pytest.mark.django_db(transaction=True)
def test_the_steady_first_person_holds_the_camera_still_at_the_eyes_as_the_swaying_one_does_not(
    page: Page, live_server
):
    """(the maintainer, 2026-12-14) first person in two: the swaying one bobs, leans and rolls with the pedals, the
    steady one -- the next press of the button -- none of it, the bars still too but for the bike's lean."""
    _riding(page, live_server, "fpv")
    swaying = page.evaluate(_HELD, 60)
    page.click("#btnView")
    page.evaluate("() => { for (let i = 0; i < 60; i++) drawFrame(16); }")  # its flight over, from the swaying pose
    steady = page.evaluate(_HELD, 60)
    assert page.evaluate("viewMode") == "steady"
    worst = [max(abs(row[i]) for row in rows) for rows in (swaying, steady) for i in range(3)]
    # swaying: some millimetres off the eyes and a third of a degree of roll at the pedals' beat; steady: none
    assert worst[0] > 0.003 and worst[1] > 0.003 and worst[2] > 0.003, worst
    assert worst[3] < 1e-4 and worst[4] < 1e-3 and worst[5] < 1e-9, worst


# two sheets across the view, the second a little farther, drawn into the ride's own picture, either of them first: is
# the nearer one seen in its middle, 20 m off, 2 km and 40 km
_SHEETS = """() => {
  const sheet = (z, colour, order) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(-z, -z), new THREE.MeshBasicMaterial({ color: colour }));
    m.position.z = z; m.renderOrder = order; return m;
  };
  const px = new Uint8Array(4), eye = new THREE.PerspectiveCamera(60, 1, camera.near, camera.far);
  const seen = [[20, .01], [2000, .1], [40000, 3]].flatMap(([far, gap]) => [[0, 1], [1, 0]].map(([first, second]) => {
    const two = new THREE.Scene(); two.add(sheet(-far, 0xff0000, first), sheet(-far - gap, 0x00ff00, second));
    renderer.setRenderTarget(rt); renderer.render(two, eye);
    renderer.readRenderTargetPixels(rt, rt.width >> 1, rt.height >> 1, 1, 1, px);
    renderer.setRenderTarget(null); return px[0] > 200 && px[1] < 50;
  }));
  const { reversedDepthBuffer: turned, logarithmicDepthBuffer: log } = renderer.capabilities;
  return { seen, ways: [turned, log], float: rt.depthTexture.type === THREE.FloatType, samples: rt.samples };
}"""


@pytest.mark.parametrize("reversible", [True, False])
@pytest.mark.django_db(transaction=True)
def test_what_is_nearer_hides_what_is_farther_by_either_depth_a_browser_has(page: Page, live_server, reversible):
    # the logarithmic depth is written by each pixel's shader: a card drew all a hill hides, three frames' time for one
    # (2027-01-02). The reversed one needs EXT_clip_control; a browser without it keeps the logarithmic one
    if not reversible:
        page.add_init_script("""const was = WebGL2RenderingContext.prototype.getExtension;
          WebGL2RenderingContext.prototype.getExtension = function (name) {
            return name === 'EXT_clip_control' ? null : was.call(this, name);
          };""")
    _trainer_in_its_menu(page, live_server)
    drawn = page.evaluate(_SHEETS)
    assert drawn["seen"] == [True] * 6, drawn
    assert sum(drawn["ways"]) == 1 and (reversible or drawn["ways"] == [False, True]), drawn
    assert drawn["float"], drawn  # the drivers here keep 32 bits whatever is asked, a card with 24 loses the far sheets
    # the web smooths its edges on any card: only the app's low leaves that out (#864)
    assert drawn["samples"] == 4, drawn
