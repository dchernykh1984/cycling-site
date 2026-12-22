// The power curves of the years as one surface (FR-712-081, decision 17): power over the effort's length and the year,
// drawn on a canvas in a fixed slant -- the same numbers as the lines and the table beside it.
window.drawCurve3d = function (canvas, years, lengths) {
  'use strict';
  var ctx = canvas.getContext('2d'), w = canvas.width, h = canvas.height, style = getComputedStyle(document.body);
  var ink = style.getPropertyValue('--bs-body-color').trim() || '#222', line = style.getPropertyValue('--bs-link-color').trim() || '#06c';
  var top = 0;
  years.forEach(function (y) { y.peaks.forEach(function (p) { top = Math.max(top, p.watts); }); });
  if (!top || !lengths.length) return;
  ctx.clearRect(0, 0, w, h);
  ctx.font = '12px ' + style.fontFamily;
  // x: the effort's length (log), depth: the year, up: the watts
  var left = 60, bottom = h - 40, across = w - 160, deep = Math.min(120, 30 * years.length), tall = h - 110;
  function at(i, k, watts) {
    var x = left + (lengths.length > 1 ? i / (lengths.length - 1) : 0) * across + (years.length > 1 ? k / (years.length - 1) : 0) * deep;
    var y = bottom - (years.length > 1 ? k / (years.length - 1) : 0) * deep * 0.6 - watts / top * tall;
    return [x, y];
  }
  function watts(year, s) { var hit = year.peaks.filter(function (p) { return p.seconds === s; })[0]; return hit ? hit.watts : null; }
  // the farthest year first, so a nearer one is drawn over it
  for (var k = years.length - 1; k >= 0; k--) {
    var row = lengths.map(function (s) { return watts(years[k], s); });
    ctx.beginPath();
    var started = false;
    row.forEach(function (value, i) {
      if (value === null) return;
      var p = at(i, k, value);
      if (started) ctx.lineTo(p[0], p[1]); else { ctx.moveTo(p[0], p[1]); started = true; }
    });
    ctx.globalAlpha = 0.25 + 0.75 * (years.length > 1 ? 1 - k / (years.length - 1) : 1);
    ctx.strokeStyle = line; ctx.lineWidth = 2; ctx.stroke();
    // the year's own floor line, so the depth reads
    var a = at(0, k, 0), b = at(lengths.length - 1, k, 0);
    ctx.globalAlpha = 0.3; ctx.strokeStyle = ink; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
    ctx.globalAlpha = 1; ctx.fillStyle = ink; ctx.fillText(String(years[k].year), b[0] + 6, b[1] + 4);
  }
  // the lengths along the nearest floor, the watts up its left
  ctx.fillStyle = ink;
  lengths.forEach(function (s, i) {
    if (i % Math.ceil(lengths.length / 7)) return;
    var p = at(i, 0, 0);
    ctx.fillText(s < 60 ? s + 's' : s < 3600 ? (s / 60) + 'm' : (s / 3600) + 'h', p[0] - 8, p[1] + 16);
  });
  [0, 0.5, 1].forEach(function (f) { var p = at(0, 0, top * f); ctx.fillText(Math.round(top * f) + ' W', 4, p[1] + 4); });
};
