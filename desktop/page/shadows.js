// Where the sun's shadows are drawn on high (issue #618; desktop/page/post.js draws them): numbers and a rule alone.
// The sun's shadows: one picture of size x size over a square 2 * reach across. The square stands ahead of the
// camera -- its middle `ahead` of its reach along the look -- so shadows are drawn to 1.65 reaches the way the rider
// looks: 270 m, where they were drawn 55 m round the rider and were seen being drawn on the way to them (the
// maintainer, 2026-12-13: three to five times further). A picture four times as large keeps a shadow's edge as fine,
// 8 cm a point for 5.4.
export const SHADOW = { size: 4096, reach: 165, ahead: 0.65, from: 420, turn: Math.PI / 180, glideMs: 3000 };
// The sun the shadows are cast from: the one held until the true sun has turned `turn` from it, then the true one. The
// sky sets the sun every two seconds, and each set turned the shadows' picture a little -- every edge drawn anew a
// little elsewhere: the shadows of the barriers and everything else jumped every two seconds (the maintainer,
// 2026-12-18, Cosmostation at 11 in the morning). Held, the picture stands; the sun turns a degree in about four
// minutes, and a moment picked a degree or more away is let go to at once, the light gliding to it (glide). held and
// sun are [x, y, z], unit long.
export function heldSun(held, sun, turn = SHADOW.turn) {
  if (!held) return sun.slice();
  const cos = held[0] * sun[0] + held[1] * sun[1] + held[2] * sun[2];
  return cos < Math.cos(turn) ? sun.slice() : held;
}
// The light the shadows have between a held sun and the next: from `from` to `to` as k goes 0 to 1, eased at both
// ends, unit long -- the held sun let go, a low sun's shadows grew a tenth and more in one frame (review): over
// SHADOW.glideMs they grow as the sun goes.
export function glide(from, to, k) {
  const e = k <= 0 ? 0 : k >= 1 ? 1 : k * k * (3 - 2 * k), v = from.map((f, i) => f + (to[i] - f) * e);
  const n = Math.hypot(...v) || 1;
  return v.map(x => x / n);
}
// Where the shadows' square has its middle: `ahead` of the camera's look from the rider, moved on by whole points of
// the picture alone, across the sun's light -- a square that slides by less redraws every edge a little elsewhere,
// and shadows crawl as the rider rides. at, look and sun are [x, y, z]; look lies flat, sun points to the sun.
// The grid is counted from `anchor` -- the rider where the held sun was last let go: counted from the world's origin,
// 20 km off on a long route, a light turning by a few thousandths of a degree a frame in its glide moved the grid by tens
// of points every frame and every edge was drawn anew (review). Between let-goes the light stands, and any anchor holds.
export function shadowMiddle(at, look, sun, reach = SHADOW.reach, ahead = SHADOW.ahead, size = SHADOW.size, anchor = [0, 0, 0]) {
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const unit = a => { const n = Math.hypot(...a) || 1; return a.map(v => v / n); };
  const mid = at.map((v, k) => v + look[k] * reach * ahead), point = 2 * reach / size;
  // the picture's own right and up, as its camera has them: across the light
  const right = unit(cross(Math.abs(sun[1]) > 0.99 ? [1, 0, 0] : [0, 1, 0], sun)), up = cross(sun, right);
  const from = mid.map((v, k) => v - anchor[k]);
  const slip = axis => Math.round(dot(from, axis) / point) * point - dot(from, axis);
  const dx = slip(right), dy = slip(up);
  return mid.map((v, k) => v + right[k] * dx + up[k] * dy);
}
