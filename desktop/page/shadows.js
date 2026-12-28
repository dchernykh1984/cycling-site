// Where the sun's shadows are drawn on high (issue #618; desktop/page/post.js draws them): numbers and a rule alone.
// The sun's shadows: one picture of size x size over a square 2 * reach across. The square stands ahead of the
// camera -- its middle `ahead` of its reach along the look -- so shadows are drawn to 1.65 reaches the way the rider
// looks: 270 m, where they were drawn 55 m round the rider and were seen being drawn on the way to them (the
// maintainer, 2026-12-13: three to five times further). A picture four times as large keeps a shadow's edge as fine,
// 8 cm a point for 5.4.
export const SHADOW = { size: 4096, reach: 165, ahead: 0.65, from: 420, jump: 2 * Math.PI / 180, anchorMs: 5000 };
// What of the world casts one: everything but the road -- the land too, on purpose: a hill's shade at a low sun -- and but
// what is drawn over things and seen through, written into no depth: tyre marks shaded the asphalt under them in stripes
export const casts = o => o.name !== 'road' && o.material.depthWrite !== false;
// The light the shadows are cast from, a little a frame: the sky sets the sun every two seconds, and the light goes
// from the last setting to this one over the time between them, one step behind -- set in steps, every edge was drawn
// anew at each and the shadows of the barriers and everything else jumped every two seconds (the maintainer,
// 2026-12-18, Cosmostation at 11 in the morning); held for a degree and let go, a setting sun's shadows stood while it
// set (the maintainer: a degree is two of the sun's own breadths). A setting further than SHADOW.jump from the last
// -- a moment picked anew, another place -- is taken at once. from and to are [x, y, z], unit long; k 0 to 1.
export function between(from, to, k) {
  const e = k <= 0 ? 0 : k >= 1 ? 1 : k, v = from.map((f, i) => f + (to[i] - f) * e);
  const n = Math.hypot(...v) || 1;
  return v.map(x => x / n);
}
// whether the sky's new sun is a jump -- a moment picked anew, another place -- rather than its turn of two seconds
export const jumped = (from, to, jump = SHADOW.jump) => from[0] * to[0] + from[1] * to[1] + from[2] * to[2] < Math.cos(jump);
// Where the shadows' square has its middle: `ahead` of the camera's look from the rider, moved on by whole points of
// the picture alone, across the sun's light -- a square that slides by less redraws every edge a little elsewhere,
// and shadows crawl as the rider rides. at, look and sun are [x, y, z]; look lies flat, sun points to the sun.
// The grid is counted from `anchor` -- the rider a few seconds ago, put onto the grid as drawn (SHADOW.anchorMs):
// counted from the world's origin, 20 km off on a long route, a light turning by a few thousandths of a degree moved the
// grid by tens of points and every edge was drawn anew (review); from a few hundred metres off it moves by a thousandth
// of a point a frame, and the shadows creep as the sun goes.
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
