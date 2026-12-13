// Where the sun's shadows are drawn on high (issue #618; desktop/page/post.js draws them): numbers and a rule alone.
// The sun's shadows: one picture of size x size over a square 2 * reach across. The square stands ahead of the
// camera -- its middle `ahead` of its reach along the look -- so shadows are drawn to 1.65 reaches the way the rider
// looks: 270 m, where they were drawn 55 m round the rider and were seen being drawn on the way to them (the
// maintainer, 2026-12-13: three to five times further). A picture four times as large keeps a shadow's edge as fine,
// 8 cm a point for 5.4.
export const SHADOW = { size: 4096, reach: 165, ahead: 0.65, from: 420 };
// Where the shadows' square has its middle: `ahead` of the camera's look from the rider, moved on by whole points of
// the picture alone, across the sun's light -- a square that slides by less redraws every edge a little elsewhere,
// and shadows crawl as the rider rides. at, look and sun are [x, y, z]; look lies flat, sun points to the sun.
export function shadowMiddle(at, look, sun, reach = SHADOW.reach, ahead = SHADOW.ahead, size = SHADOW.size) {
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const unit = a => { const n = Math.hypot(...a) || 1; return a.map(v => v / n); };
  const mid = at.map((v, k) => v + look[k] * reach * ahead), point = 2 * reach / size;
  // the picture's own right and up, as its camera has them: across the light
  const right = unit(cross(Math.abs(sun[1]) > 0.99 ? [1, 0, 0] : [0, 1, 0], sun)), up = cross(sun, right);
  const slip = axis => Math.round(dot(mid, axis) / point) * point - dot(mid, axis);
  const dx = slip(right), dy = slip(up);
  return mid.map((v, k) => v + right[k] * dx + up[k] * dy);
}
