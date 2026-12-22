// The power curves of the years as one surface (FR-712-081, decision 17): power over the effort's length and the year,
// drawn on a canvas in a fixed slant -- the same numbers as the lines and the table beside it. Drawn at the size its box
// shows, in the screen's own pixels, so its words keep their size on a phone and nothing is stretched on a desktop; the
// newest year in front, all of it inside the canvas (review)
// units: { length(seconds), w } in the page's language
window.drawCurve3d = function (canvas, years, lengths, units) {
  'use strict';
  var box = canvas.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
  var w = Math.max(240, box.width), h = Math.max(160, box.height);
  canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
  var ctx = canvas.getContext('2d'), style = getComputedStyle(document.body);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  var ink = style.getPropertyValue('--bs-body-color').trim() || '#222', line = style.getPropertyValue('--bs-link-color').trim() || '#06c';
  var top = 0;
  years.forEach(function (y) { y.peaks.forEach(function (p) { top = Math.max(top, p.watts); }); });
  if (!top || !lengths.length) return;
  ctx.clearRect(0, 0, w, h);
  ctx.font = '12px ' + style.fontFamily;
  // x: the effort's length (log), depth: the year's age, up: the watts -- room kept right of the floors for the years'
  // labels and above the farthest curve
  var left = 60, labels = 44, bottom = h - 40, deep = Math.min(120, 30 * years.length, w * 0.2);
  var across = w - left - labels - deep, tall = bottom - deep * 0.6 - 16;
  // the newest year (the list's last) in front, at no depth; the oldest farthest back
  function depthOf(k) { return years.length > 1 ? (years.length - 1 - k) / (years.length - 1) : 0; }
  function at(i, k, watts) {
    var d = depthOf(k);
    var x = left + (lengths.length > 1 ? i / (lengths.length - 1) : 0) * across + d * deep;
    return [x, bottom - d * deep * 0.6 - watts / top * tall];
  }
  function watts(year, s) { var hit = year.peaks.filter(function (p) { return p.seconds === s; })[0]; return hit ? hit.watts : null; }
  // the farthest year first, so a nearer one is drawn over it
  for (var k = 0; k < years.length; k++) {
    var row = lengths.map(function (s) { return watts(years[k], s); });
    ctx.beginPath();
    var started = false;
    row.forEach(function (value, i) {
      if (value === null) return;
      var p = at(i, k, value);
      if (started) ctx.lineTo(p[0], p[1]); else { ctx.moveTo(p[0], p[1]); started = true; }
    });
    ctx.globalAlpha = 0.25 + 0.75 * (1 - depthOf(k));
    ctx.strokeStyle = line; ctx.lineWidth = 2; ctx.stroke();
    // the year's own floor line, so the depth reads
    var a = at(0, k, 0), b = at(lengths.length - 1, k, 0);
    ctx.globalAlpha = 0.3; ctx.strokeStyle = ink; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
    ctx.globalAlpha = 1; ctx.fillStyle = ink; ctx.fillText(String(years[k].year), b[0] + 6, b[1] + 4);
  }
  // the lengths along the nearest floor, the watts up its left
  var near = years.length - 1, lastEnd = -Infinity;
  ctx.fillStyle = ink;
  lengths.forEach(function (s, i) {
    if (i % Math.ceil(lengths.length / 7)) return;
    // a length's label only where the one before it leaves room: on a phone some are left out, none run together
    // (review)
    var text = units.length(s), p = at(i, near, 0), x = p[0] - 8;
    if (x < lastEnd + 6) return;
    ctx.fillText(text, x, p[1] + 16);
    lastEnd = x + ctx.measureText(text).width;
  });
  [0, 0.5, 1].forEach(function (f) { var p = at(0, near, top * f); ctx.fillText(Math.round(top * f) + ' ' + units.w, 4, p[1] + 4); });
};
