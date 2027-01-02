// Low on a card too weak for it (issue #864): under 25 frames a second in a ride, the picture is made cheaper a step at a time -- its
// edges no longer smoothed, then the picture smaller, stretched to the window --, and a step that has not helped is taken back: it is
// not the card that holds that computer up. Medium and high are the member's own choice, and have low below them
// shortcut: a picture made cheaper stays so till the app is started anew; look again for a dearer one once somebody is left with it
export const STEPS = [{ samples: 4, size: 1 }, { samples: 0, size: 1 }, { samples: 0, size: .8 }, { samples: 0, size: .64 }, { samples: 0, size: .5 }];
const SLOW_MS = 1000 / 25, LOOK_MS = 3000, LOOK_FRAMES = 5, HELPED = .9;

// how long a frame takes here: the longest tenth left out -- the road ahead built, a sign's picture drawn
export function usual(gaps) {
  const kept = [...gaps].sort((a, b) => a - b).slice(0, Math.floor(gaps.length * .9));
  return kept.reduce((sum, gap) => sum + gap, 0) / kept.length;
}
// the step to draw at after a look: at step, its frames take ms; before is what they took one step back, 0 when it was not just made
export function nextStep(step, ms, before) {
  if (before && ms > before * HELPED) return step - 1;
  return ms > SLOW_MS && step < STEPS.length - 1 ? step + 1 : step;
}

export function startPace() {
  if (quality() !== 'low') return { step: () => 0 };
  const sharp = renderer.getPixelRatio();
  let step = 0, before = 0, settled = null, gaps = [], last = 0, since = 0;
  appHooks.frame.push(() => {
    const now = performance.now(), gap = now - last; last = now;
    // from the countdown on: a ride begins with the picture its card can draw
    if (!['countdown', 'race'].includes(phase) || paused || settled === world) { gaps = []; since = now; return; }
    gaps.push(gap);
    if (now - since < LOOK_MS || gaps.length < LOOK_FRAMES) return;
    const ms = usual(gaps), to = nextStep(step, ms, before);
    gaps = []; since = now; before = to > step ? ms : 0;
    if (to === step) return;
    if (to < step) settled = world; // no more of it in this ride
    step = to; appHooks.samples = STEPS[step].samples; renderer.setPixelRatio(sharp * STEPS[step].size); onResize();
  });
  return { step: () => step };
}
