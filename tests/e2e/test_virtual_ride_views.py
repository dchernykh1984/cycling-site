"""A ride's views switched (js/camera.js; the maintainer, 2026-12-06): the camera flies from where it was to where the
new view keeps it, eased over VIEW_FLY_S, a view from behind trailing its place as it always does -- put at its place
without its trailing, it fell back after the cut, read as a jerk toward the rider and away again."""

import itertools

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _trainer_in_its_menu

# a free ride at speed, the view given; then the camera's place along and over the rider each frame of 16 ms as the
# button is pressed: [metres behind the rider, metres over the rider's foot, the figure shown, the bars shown]
_AT_SPEED = """async view => {
  pickRoute('center'); settings.mode = 'free'; $('#bots').value = '0';
  $('#view').value = view; startRace(); // a start reads the view from the setup page
}"""
_TRACE = """([presses, frames]) => {
  const rel = () => {
    const vm = me.vis || me, o = riderPos(vm, {}), d = sampleAt(world.T, vm.s, {});
    const dx = camera.position.x - o.px, dz = camera.position.z - o.pz;
    return [-(dx * d.tx + dz * d.tz), camera.position.y - o.py, playerAvatar.g.visible, bars.visible];
  };
  const out = [rel()];
  for (let i = 0; i < frames; i++) {
    if (presses.includes(i)) $('#btnView').click();
    drawFrame(16); out.push(rel());
  }
  return out;
}"""


def _riding(page: Page, live_server, view: str) -> None:
    _trainer_in_its_menu(page, live_server)
    page.evaluate(_AT_SPEED, view)
    page.wait_for_function("phase === 'countdown'", polling=100)
    page.evaluate(
        "() => { phase = 'race'; cdT = -1; setDemo(450); me.v = 7.5; for (let i = 0; i < 120; i++) drawFrame(16); }"
    )


def _steady(page: Page, view: str) -> list:
    """Where a camera in the view all along stands now: its trailing settled."""
    return page.evaluate(
        f"""() => {{
          const keep = cam.from; cam.from = null; viewMode = '{view}'; cam.cinit = false;
          for (let i = 0; i < 120; i++) drawFrame(16);
          const vm = me.vis || me, o = riderPos(vm, {{}}), d = sampleAt(world.T, vm.s, {{}});
          const dx = camera.position.x - o.px, dz = camera.position.z - o.pz;
          cam.from = keep;
          return [-(dx * d.tx + dz * d.tz), camera.position.y - o.py];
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
    # and from 0.7 s on, where the far view's camera trails at this speed, not falling back from a place untrailed
    far = _steady(page, "chase")
    assert speed > 5 and all(abs(row[0] - far[0]) < 0.25 for row in trace[45:]), (speed, far, trace[40:])


@pytest.mark.django_db(transaction=True)
def test_first_person_comes_straight_in_and_shows_the_bars_for_the_figure_within_a_metre_of_its_eyes(
    page: Page, live_server
):
    # the cycle: the far view's next is first person, and the near view after it
    _riding(page, live_server, "chase")
    trace = page.evaluate(_TRACE, [[0, 45], 90])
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
def test_a_press_mid_flight_flies_on_from_where_the_camera_is_and_a_ride_s_start_puts_it_there(page: Page, live_server):
    _riding(page, live_server, "near")
    # pressed again 0.2 s into the flight to the far view: on to first person from where it is, no jump
    trace = page.evaluate(_TRACE, [[0, 12], 60])
    steps = [abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in itertools.pairwise(trace)]
    assert max(steps) < 0.35, (max(steps), trace[10:16])
    # a ride's start sets its view quietly: no flight, the camera at once where the view keeps it
    flying = page.evaluate("() => { setView('near', true); return cam.from; }")
    assert flying is None
