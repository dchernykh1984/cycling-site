// The power curves of the years as one surface (FR-712-081, decision 17): the watts over the effort's length and the year,
// turned about by the pointer, by a finger sideways, by the arrow keys and by its buttons (issue #813) -- the same numbers
// as the lines and the table beside it. Drawn on a canvas in the screen's own pixels at the size its box has, in the skin's
// colours, whole inside it from every side.
// of: { years: [{ year, peaks: [{ seconds, watts }] }], lengths, view: { turn, tilt }, words: { name, length(seconds), w,
// left, right, up, down, drag }, moved({ turn, tilt }), picked(year, seconds, canvas) }; gives the element to put on the page
window.curveSurface = function (of) {
  'use strict';
  var TILT = [5, 85], ACROSS = 1.5, DEEP = 1, TALL = 0.8; // the box the surface stands in, the watts up it
  var DRAG = 0.5, STILL = 4, NEAR = 22; // degrees a pixel; a press moves less than this; how near a press picks a point
  var turn = of.view.turn, tilt = of.view.tilt, over = null, held = null, asked = 0;
  // one year is a strip as wide as a year of ten
  var years = of.years.length > 1 ? of.years : [of.years[0], of.years[0]], deep = of.years.length > 1 ? DEEP : DEEP / 10;
  var watts = years.map(function (year) {
    return of.lengths.map(function (s) { var hit = year.peaks.filter(function (p) { return p.seconds === s; })[0]; return hit ? hit.watts : null; });
  });
  var most = Math.max.apply(null, [].concat.apply([], watts));
  var step = [10, 20, 50, 100, 200, 250, 500, 1000].filter(function (one) { return most / one <= 6; })[0] || 2000, top = Math.ceil(most / step) * step;

  function make(tag, look, attrs) {
    var node = document.createElement(tag);
    node.className = look;
    Object.keys(attrs || {}).forEach(function (name) { node.setAttribute(name, attrs[name]); });
    return node;
  }
  var box = make('div', 'training-surface mb-2'), canvas = make('canvas', 'training-3d', { role: 'img', 'aria-label': of.words.name });
  var said = make('div', 'training-3d-said', { hidden: '' }), turns = make('div', 'd-flex flex-wrap align-items-center gap-2 mt-1');
  [['left', '\u2190', -15, 0], ['right', '\u2192', 15, 0], ['up', '\u2191', 0, -10], ['down', '\u2193', 0, 10]].forEach(function (one) {
    var node = make('button', 'btn btn-sm btn-outline-secondary', { type: 'button', 'aria-label': of.words[one[0]] });
    node.textContent = one[1];
    node.addEventListener('click', function () { see(turn + one[2], tilt + one[3]); of.moved({ turn: turn, tilt: tilt }); });
    turns.appendChild(node);
  });
  turns.appendChild(make('span', 'small text-body-secondary')).textContent = of.words.drag;
  box.appendChild(canvas); box.appendChild(said); box.appendChild(turns);

  function draw() { if (!asked) asked = requestAnimationFrame(function () { asked = 0; paint(); }); }
  function see(turned, tilted) {
    turn = Math.round((turned % 360 + 360) % 360) % 360;
    tilt = Math.round(Math.min(TILT[1], Math.max(TILT[0], tilted)));
    draw();
  }
  // where a place of the box is on the canvas, and how far from the eye; the scale is by the tilt alone, so that a turn
  // makes nothing grow or shrink
  var wide = 0, high = 0, at = function () {};
  function aim() {
    var t = turn * Math.PI / 180, f = tilt * Math.PI / 180, round = Math.hypot(ACROSS, DEEP) / 2;
    var rise = round * 2 * Math.sin(f) + TALL * Math.cos(f), room = high - 48;
    var scale = Math.min((wide - 96) / (round * 2), room / rise), foot = high - 34 - (room - rise * scale) / 2 - round * Math.sin(f) * scale;
    at = function (x, y, z) {
      var far = x * Math.sin(t) + z * Math.cos(t);
      return [wide / 2 + (x * Math.cos(t) - z * Math.sin(t)) * scale, foot - (y * Math.cos(f) + far * Math.sin(f)) * scale, far];
    };
    return { away: Math.cos(t) >= 0 ? 1 : -1, side: Math.sin(t) >= 0 ? 1 : -1 }; // which end of the years, of the lengths, is farther
  }
  function xOf(i) { return of.lengths.length > 1 ? (i / (of.lengths.length - 1) - 0.5) * ACROSS : 0; }
  function zOf(k) { return deep / 2 - k / (years.length - 1) * deep; } // the newest year nearest at no turn
  function point(i, k) { return at(xOf(i), watts[k][i] / top * TALL, zOf(k)); }

  function paint() {
    var ctx = canvas.getContext('2d'), dpr = window.devicePixelRatio || 1, style = getComputedStyle(document.body);
    wide = canvas.clientWidth; high = canvas.clientHeight;
    if (!wide || !high) return;
    canvas.width = Math.round(wide * dpr); canvas.height = Math.round(high * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    function skin(name, instead) { return style.getPropertyValue(name).trim() || instead; }
    var ink = skin('--bs-body-color', '#222'), paper = skin('--bs-body-bg', '#fff'), hue = skin('--bs-link-color', '#06c');
    var ends = aim(), n = of.lengths.length, m = years.length, half = [ACROSS / 2 * ends.side, deep / 2 * ends.away];
    function line(points, colour, width, alpha) {
      ctx.globalAlpha = alpha; ctx.strokeStyle = colour; ctx.lineWidth = width;
      ctx.beginPath();
      points.forEach(function (p, k) { if (k) ctx.lineTo(p[0], p[1]); else ctx.moveTo(p[0], p[1]); });
      ctx.stroke();
      ctx.globalAlpha = 1;
    }
    // the floor under every length and year, and the two walls behind with the watts across them
    of.lengths.forEach(function (_s, i) { line([at(xOf(i), 0, -deep / 2), at(xOf(i), 0, deep / 2)], ink, 1, 0.15); });
    years.forEach(function (_y, k) { line([at(-ACROSS / 2, 0, zOf(k)), at(ACROSS / 2, 0, zOf(k))], ink, 1, 0.15); });
    for (var up = 0; up <= top; up += step) {
      var y = up / top * TALL;
      line([at(-half[0], y, half[1]), at(half[0], y, half[1]), at(half[0], y, -half[1])], ink, 1, up ? 0.15 : 0.4);
    }
    // from the farthest year to the nearest: its line, then the strip to the next, itself from its far end; a length that a
    // year has no power for leaves a hole. The colour goes from the page's own to the link's with the watts
    function strip(k, next) {
      for (var j = 0; j + 1 < n; j++) {
        var i = ends.side > 0 ? n - 2 - j : j, four = [[i, k], [i + 1, k], [i + 1, next], [i, next]];
        if (four.some(function (c) { return watts[c[1]][c[0]] === null; })) continue;
        ctx.beginPath();
        four.forEach(function (c, corner) { var p = point(c[0], c[1]); if (corner) ctx.lineTo(p[0], p[1]); else ctx.moveTo(p[0], p[1]); });
        ctx.closePath();
        ctx.fillStyle = paper; ctx.fill();
        ctx.globalAlpha = 0.25 + 0.75 * four.reduce(function (sum, c) { return sum + watts[c[1]][c[0]]; }, 0) / 4 / top;
        ctx.fillStyle = hue; ctx.fill();
        ctx.globalAlpha = 0.5; ctx.strokeStyle = paper; ctx.lineWidth = 1; ctx.stroke();
        ctx.globalAlpha = 1;
      }
    }
    function curve(k) {
      var row = [];
      of.lengths.forEach(function (_s, i) { if (watts[k][i] !== null) row.push(point(i, k)); });
      line(row, ink, 1.5, 0.8);
      if (row.length !== 1 || k && of.years.length === 1) return;
      ctx.beginPath(); ctx.arc(row[0][0], row[0][1], 3, 0, Math.PI * 2); ctx.fillStyle = ink; ctx.fill(); // power at one length alone is a dot
    }
    for (var j = 0; j < m; j++) {
      var k = ends.away > 0 ? j : m - 1 - j, next = k + ends.away;
      curve(k);
      if (j + 1 < m) strip(k, next);
    }
    // the words: the lengths and the years along the floor's near edges, the watts up the left end of the walls; one that
    // would lie on another is left out, the first and the last of either row the last to be. Each in an outline of the page's
    // colour: from some sides a corner of the surface lies under them
    ctx.font = '12px ' + style.fontFamily;
    ctx.fillStyle = ink; ctx.strokeStyle = paper; ctx.lineWidth = 4; ctx.lineJoin = 'round';
    ctx.textBaseline = 'middle';
    var put = [], rows = [];
    function word(text, p, dx, dy) { // beyond ``p`` in the direction given, whole inside the canvas
      var long = ctx.measureText(text).width, x = Math.min(wide - long - 2, Math.max(2, p[0] + dx * 8 + (dx - 1) / 2 * long)), y = p[1] + dy * 12;
      if (put.some(function (one) { return x < one[0] + one[2] + 6 && one[0] < x + long + 6 && Math.abs(y - one[1]) < 14; })) return false;
      put.push([x, y, long]);
      ctx.strokeText(text, x, y);
      ctx.fillText(text, x, y);
      return true;
    }
    // ``place(k, side)``, where the k-th of a row stands on the floor's edge of that side, 0 its middle. A near edge seen
    // from its end stands upright at the left, where the watts are: the row goes to the other
    function row(words, place) {
      var first = place(0, 1), last = place(words.length - 1, 1), upright = Math.abs(last[0] - first[0]) < Math.abs(last[1] - first[1]);
      var side = upright && first[0] + last[0] < wide ? -1 : 1;
      words.forEach(function (text, k) {
        var p = place(k, side), middle = place(k, 0), dx = p[0] - middle[0], dy = p[1] - middle[1], size = Math.hypot(dx, dy) || 1;
        rows.push({ inner: k && k < words.length - 1 ? 1 : 0, text: text, p: p, dx: dx / size, dy: side < 0 ? 0 : Math.max(0.6, dy / size) });
      });
    }
    row(of.lengths.map(of.words.length), function (i, side) { return at(xOf(i), 0, -half[1] * side); });
    row(of.years.map(function (year) { return String(year.year); }), function (k, side) { return at(-half[0] * side, 0, of.years.length > 1 ? zOf(k) : 0); });
    rows.sort(function (a, b) { return a.inner - b.inner; }).forEach(function (one) {
      (one.inner ? [0] : [0, 1.2, 1.6, 2.2]).some(function (down) { return word(one.text, one.p, one.dx, one.dy + down); }); // two rows end at a corner: its second word goes lower
    });
    var walls = [[-half[0], half[1]], [half[0], -half[1]]].sort(function (a, b) { return at(a[0], 0, a[1])[0] - at(b[0], 0, b[1])[0]; })[0];
    for (up = top; up >= 0; up -= step) word(up + ' ' + of.words.w, at(walls[0], up / top * TALL, walls[1]), -1, 0);
    if (over) {
      var p = point(over[0], over[1]);
      ctx.beginPath(); ctx.arc(p[0], p[1], 6, 0, Math.PI * 2);
      ctx.strokeStyle = paper; ctx.lineWidth = 4; ctx.stroke();
      ctx.strokeStyle = ink; ctx.lineWidth = 2; ctx.stroke();
    }
  }

  // the point of the surface in sight nearest to a place on the canvas: one behind a nearer strip is not pointed at
  function nearest(x, y) {
    var ends = aim(), all = [];
    watts.forEach(function (row, k) { row.forEach(function (value, i) { if (value !== null) all.push([i, k, point(i, k)]); }); });
    function hides(p, i, k) {
      for (var next = k; next !== (ends.away > 0 ? years.length - 1 : 0); next += ends.away) {
        for (var j = 0; j + 1 < of.lengths.length; j++) {
          var four = [[j, next], [j + 1, next], [j + 1, next + ends.away], [j, next + ends.away]];
          if (four.some(function (c) { return watts[c[1]][c[0]] === null || c[0] === i && c[1] === k; })) continue;
          if (inside(p, four.map(function (c) { return point(c[0], c[1]); }))) return true;
        }
      }
      return false;
    }
    return all.map(function (one) { return one.concat(Math.hypot(one[2][0] - x, one[2][1] - y)); })
      .filter(function (one) { return one[3] <= NEAR && !hides(one[2], one[0], one[1]); })
      .sort(function (a, b) { return a[3] - b[3]; })[0] || null;
  }
  function inside(p, corners) {
    var is = false;
    corners.forEach(function (a, k) {
      var b = corners[(k + 3) % 4];
      if (a[1] > p[1] !== b[1] > p[1] && p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]) is = !is;
    });
    return is;
  }
  function tell(hit) {
    over = hit;
    canvas.style.cursor = held && held.moved ? 'grabbing' : hit ? 'pointer' : 'grab';
    said.hidden = !hit;
    if (hit) {
      said.textContent = years[hit[1]].year + ', ' + of.words.length(of.lengths[hit[0]]) + ': ' + watts[hit[1]][hit[0]] + ' ' + of.words.w;
      said.style.left = Math.min(wide - said.offsetWidth, Math.max(0, hit[2][0] - said.offsetWidth / 2)) + 'px';
      said.style.top = Math.max(0, hit[2][1] - said.offsetHeight - 12) + 'px';
    }
    draw();
  }
  // held by the one that took it: a second finger turns nothing (review)
  canvas.addEventListener('pointerdown', function (event) {
    if (event.button || held) return;
    held = { by: event.pointerId, x: event.clientX, y: event.clientY, turn: turn, tilt: tilt, moved: false };
    canvas.setPointerCapture(event.pointerId);
  });
  // its end not told: the page's scroll took the finger, a menu of the browser's (ctrl and a click on a Mac) the mouse
  function lost(event) {
    if (!held || event.pointerId !== held.by) return;
    if (held.moved) of.moved({ turn: turn, tilt: tilt });
    held = null;
  }
  canvas.addEventListener('pointermove', function (event) {
    if (!event.buttons) lost(event);
    if (!held) { if (event.pointerType !== 'touch') tell(nearest(event.offsetX, event.offsetY)); return; }
    if (event.pointerId !== held.by) return;
    var dx = event.clientX - held.x, dy = event.pointerType === 'touch' ? 0 : event.clientY - held.y; // up and down, a finger scrolls the page
    if (!held.moved && Math.hypot(dx, dy) < STILL) return;
    held.moved = true;
    tell(null);
    see(held.turn + dx * DRAG, held.tilt + dy * DRAG);
  });
  canvas.addEventListener('pointerup', function (event) {
    var was = held;
    if (!was || event.pointerId !== was.by) return;
    held = null;
    if (was.moved) { of.moved({ turn: turn, tilt: tilt }); canvas.style.cursor = 'grab'; return; }
    var hit = nearest(event.offsetX, event.offsetY);
    tell(hit);
    if (hit) of.picked(years[hit[1]], of.lengths[hit[0]], canvas);
  });
  canvas.addEventListener('pointercancel', lost);
  canvas.addEventListener('pointerleave', function () { if (!held) tell(null); });
  box.addEventListener('keydown', function (event) {
    var by = { ArrowLeft: [-5, 0], ArrowRight: [5, 0], ArrowUp: [0, -5], ArrowDown: [0, 5] }[event.key];
    if (!by || event.ctrlKey || event.metaKey || event.altKey) return;
    event.preventDefault();
    see(turn + by[0], tilt + by[1]);
    of.moved({ turn: turn, tilt: tilt });
  });
  new ResizeObserver(draw).observe(canvas);
  return box;
};
