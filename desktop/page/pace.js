// Low on a card too weak for it (issue #864): under 22 frames a second in a ride, the picture is made cheaper a step at a time -- its
// edges no longer smoothed, then the picture smaller, stretched to the window --, and steps that have not helped are taken back: it is
// not the card that holds that computer up. Medium and high are the member's own choice, and have low below them
// shortcut: a picture made cheaper stays so till the app is started anew; look again for a dearer one once somebody is left with it
export const STEPS = [{ samples: 4, size: 1 }, { samples: 0, size: 1 }, { samples: 0, size: .8 }, { samples: 0, size: .64 }, { samples: 0, size: .5 }];
// 22: between the turns of every screen -- of one at 60 Hz a frame takes two, 33 ms, or three, 50; at 50, 75 or 24 Hz, 40 or 42
const SLOW_MS = 1000 / 22, LOOK_MS = 3000, LOOK_FRAMES = 5, EARLY = 3, HELPED = .9, AGAIN_MS = 60000;

// how long a frame takes here: the mean of the middle half, whatever the longest built of the road ahead or drew for the first time
export function usual(gaps) {
  const cut = Math.floor(gaps.length / 4), kept = [...gaps].sort((a, b) => a - b).slice(cut, gaps.length - cut);
  return kept.reduce((sum, gap) => sum + gap, 0) / kept.length;
}

// the step a ride is drawn at, by the moments its frames come at
export class Pace {
  step = 0;
  #was = null; // while cheaper steps are tried: the one left for them, and how long its frames took
  #gaps = []; #last = 0; #since = 0; #early = 0; #rest = 0;

  frame(now, riding) {
    const gap = now - this.#last; this.#last = now;
    // another ride, or this one after a pause, is looked at anew; a step not judged yet is taken back
    if (!riding) { this.#early = EARLY; this.#rest = 0; if (this.#was) this.#back(); }
    // a look begins past a ride's first frames: the world built before them, each thing in it drawn for the first time
    if (!riding || this.#early-- > 0 || now < this.#rest) { this.#since = now; this.#gaps = []; return; }
    this.#gaps.push(gap);
    if (now - this.#since < LOOK_MS || this.#gaps.length < LOOK_FRAMES) return;
    const ms = usual(this.#gaps), cheaper = this.step < STEPS.length - 1;
    this.#since = now; this.#gaps = [];
    if (this.#was && ms > this.#was.ms * HELPED) {
      // one step more: smoothing may cost a card next to nothing where the picture's size costs it much. Nor has that helped: back, and
      // tried again a minute on -- a dearer place come to meanwhile hides what they give
      if (cheaper && this.step === this.#was.step + 1) this.step++;
      else { this.#back(); this.#rest = now + AGAIN_MS; }
    } else if (ms > SLOW_MS && cheaper) { this.#was = { step: this.step, ms }; this.step++; }
    else this.#was = null;
  }
  #back() { this.step = this.#was.step; this.#was = null; }
}

export function startPace() {
  const pace = new Pace();
  if (quality() !== 'low') return pace;
  const sharp = renderer.getPixelRatio();
  let drawn = 0;
  appHooks.frame.push(() => {
    // from the countdown on: a ride begins with the picture its card can draw
    pace.frame(performance.now(), ['countdown', 'race'].includes(phase) && !paused);
    if (pace.step === drawn) return;
    drawn = pace.step; appHooks.samples = STEPS[drawn].samples; renderer.setPixelRatio(sharp * STEPS[drawn].size); onResize();
  });
  return pace;
}
