/* The riders of timing by tracks on the event's map (issue #447, research R11): their marks polled every 15 s while
   the page is seen, a rider's track drawn when their mark is tapped -- no line across a break --, full screen, by
   the browser's own where it has it, else the map fixed over the page, and a time slider (issue #679). What a reader
   is given is the site's to say: nothing here asks for more. */
(function () {
  'use strict';

  var data = JSON.parse(document.getElementById('tracking-riders-data').textContent);
  var map = window.competitionMap;
  var note = document.getElementById('tracking-riders-note');
  var button = document.getElementById('tracking-full-screen');
  var frame = document.getElementById('competition-map-frame');
  var colour = getComputedStyle(document.body).getPropertyValue('--bs-primary').trim() || undefined;
  var gates = L.layerGroup().addTo(map);  // under the riders: a tap on a rider is never a gate's
  var marks = L.layerGroup().addTo(map);
  var trackLayer = L.layerGroup().addTo(map);
  var opened = null;
  var fitted = false;
  var EVERY_MS = 15000;
  // half a finger's 44 px: a rider's mark is drawn smaller, and opens their track across the whole of it
  var REACH_PX = 22;
  // a track drawn takes no tap: the marks under it are still the riders'
  var LINE = { color: colour, interactive: false };

  // what the organizer chose a mark to say: bib, name, team
  function fieldWords(rider) {
    return Object.keys(rider.fields).map(function (k) { return rider.fields[k]; }).filter(Boolean).join(' ');
  }

  function label(rider) {
    var words = fieldWords(rider);
    if (rider.help) {
      words = '! ' + note.dataset.help + ': ' + words + (data.late_min ? ' \u2014 ' + note.dataset.helpLate : '');
    }
    var silent = typeof rider.silent_s === 'number' && rider.silent_s >= data.silent_after_s;
    if (rider.finished) { words += ' — ' + note.dataset.finished; }
    else if (rider.stopped) { words += ' — ' + note.dataset.stopped; }
    else if (!silent && typeof rider.at === 'number') {
      var ago = Math.floor((Date.now() - rider.at) / 60000);  // how long ago the place was (FR-035)
      if (ago >= 1) { words += ' — ' + ago + ' ' + note.dataset.ago; }
    }
    if (silent) {
      words = '! ' + words + ' — ' + note.dataset.silent + ' ' + Math.floor(rider.silent_s / 60);  // FR-037
    }
    return words;
  }

  // Leaflet sets a string as HTML: the words are what riders typed, given as text
  function asText(words) {
    var span = document.createElement('span');
    span.textContent = words;
    return span;
  }

  function drawTrack(answer) {
    trackLayer.clearLayers();
    var run = [];
    answer.line.forEach(function (p, i) {
      if (answer.breaks.indexOf(i) !== -1 && run.length) { L.polyline(run, LINE).addTo(trackLayer); run = []; }
      run.push([p[0], p[1]]);
    });
    if (run.length) { L.polyline(run, LINE).addTo(trackLayer); }
    answer.points.forEach(function (p) { L.circleMarker([p[0], p[1]], { radius: 3, color: colour, interactive: false }).addTo(trackLayer); });
  }

  // the event's gates, as those who see the riders see them (FR-033): each named on a tap, as on the settings page
  function drawGates(list) {
    var lang = document.documentElement.lang;
    list.forEach(function (gate) {
      var name = gate.name[lang] || gate.name.ru || gate.name.en || gate.name.kk || '';
      var look = { color: colour, dashArray: '6', className: 'tracking-gate-shape', bubblingMouseEvents: false };
      var shape = gate.kind === 'circle'
        ? L.circle(gate.centre, Object.assign({ radius: gate.radius_m }, look))
        : L.polyline([gate.a, gate.b], Object.assign({ weight: 4 }, look));
      if (name) { shape.bindTooltip(asText(name)); }
      shape.addTo(gates);
    });
  }

  // what the site no longer gives is taken off the map, never left standing as if live
  function close() { opened = null; trackLayer.clearLayers(); }

  // the site's word that this reader may see it no more (404, 403): false; a passing refusal -- a limit, a fault, no
  // network -- keeps what is drawn till the next answer: null
  function given(r) { return r.ok ? r.json() : (r.status === 404 || r.status === 403 ? false : null); }

  function open(registration) {
    opened = registration;
    fetch(data.tracks + registration, { credentials: 'same-origin' })
      .then(given)
      .then(function (answer) {
        if (opened !== registration) { return; }
        if (answer) { drawTrack(answer); } else if (answer === false) { close(); }  // the rider hidden, or not to be seen
      });
  }

  // each { registration, at: [lat, lon], words, help }
  function drawMarks(list) {
    marks.clearLayers();
    // every reach first, every mark over them: a tap on a rider's own mark is that rider's, whoever is near
    list.forEach(function (m) {
      var reach = L.circleMarker(m.at, { radius: REACH_PX, stroke: false, fillOpacity: 0 });
      reach.on('click', function () { open(m.registration); });
      reach.addTo(marks);
    });
    list.forEach(function (m) {
      var mark = L.circleMarker(m.at, { radius: m.help ? 14 : 9, color: colour, weight: m.help ? 5 : 3, fillOpacity: 0.6 });
      mark.bindTooltip(asText(m.words), { permanent: true, direction: 'right' });
      mark.on('click', function () { open(m.registration); });
      mark.addTo(marks);
    });
  }

  function draw(answer) {
    if (past) {
      // the slider's moment is on the map, the live marks waiting till it is closed -- but a rider the site gives this
      // reader no more (hidden, rejected) leaves the slider too, and their open track with them
      var given = answer.riders.map(function (rider) { return rider.registration; });
      var kept = past.filter(function (rider) { return given.indexOf(rider.registration) !== -1; });
      if (!kept.length) { closePast(); return; }  // nobody left on it
      if (kept.length !== past.length) { past = kept; drawPast(); }
      if (opened !== null && given.indexOf(opened) === -1) { close(); }
      return;
    }
    var list = answer.riders.map(function (rider) {
      return { registration: rider.registration, at: [rider.lat, rider.lon], words: label(rider), help: rider.help };
    });
    drawMarks(list);
    var bounds = list.map(function (m) { return m.at; });
    if (!fitted && bounds.length) { map.fitBounds(bounds, { maxZoom: 15, padding: [30, 30] }); fitted = true; }
    var given = answer.riders.some(function (rider) { return rider.registration === opened; });
    if (opened !== null && given) { open(opened); } else if (opened !== null) { close(); }
  }

  // The time slider (issue #679): every rider where they were at the moment picked, from the ways the site gives the
  // reader -- an editor's whole, anyone else's from their window's opening to their shown moment, no later --; between
  // two points of a way the place is drawn on the straight line by the time, never across a break
  var timeButton = document.getElementById('tracking-time');
  var timePanel = document.getElementById('tracking-time-panel');
  var range = document.getElementById('tracking-time-range');
  var daySelect = document.getElementById('tracking-time-day');
  var said = document.getElementById('tracking-time-said');
  var lang = document.documentElement.lang;
  var past = null;  // while the slider is open: each rider's { registration, words, way }
  var HOLE_MS = 360000;  // a way's points are 5 min apart at most (a line point a 250 m or 5 min): more is a hole
  var STEP_MS = 60000;  // the slider's step, a minute
  var first = 0;
  var last = 0;
  var floor = 0;  // the day's first moment shown
  var asked = 0;  // the latest fetch of the ways: an older one's answer comes to nothing

  // the line's points, then the positions ahead of it, in time; a point after a break, or after a hole in the coverage
  // -- an hour in a gorge with no network --, is cut from the one before: the rider never slides across it
  function wayOf(rider) {
    var way = rider.line.map(function (p, i) { return { lat: p[0], lon: p[1], t: p[2], cut: rider.breaks.indexOf(i) !== -1 }; });
    rider.points.forEach(function (p) { way.push({ lat: p[0], lon: p[1], t: p[2], cut: false }); });
    way.sort(function (a, b) { return a.t - b.t; });
    way.forEach(function (p, i) { if (i && p.t - way[i - 1].t > HOLE_MS) { p.cut = true; } });
    return way;
  }

  function placeAt(way, t) {
    if (!way.length || t < way[0].t) { return null; }  // their window not open yet
    var lo = 0;
    var hi = way.length - 1;
    while (lo < hi) {
      var mid = (lo + hi + 1) >> 1;
      if (way[mid].t <= t) { lo = mid; } else { hi = mid - 1; }
    }
    var a = way[lo];
    var b = way[lo + 1];
    if (!b || b.cut || b.t === a.t) { return [a.lat, a.lon]; }  // the last place known by then
    var k = (t - a.t) / (b.t - a.t);
    return [a.lat + (b.lat - a.lat) * k, a.lon + (b.lon - a.lon) * k];
  }

  // a day in words: Chrome has no Kazakh month names ("M12 15") and puts a Kazakh day's numbers month first ("12-17")
  // -- a Kazakh day is written as Kazakhstan writes it, 17.12; the others by the browser (review)
  function dayWords(t) {
    var d = new Date(t);
    if (lang === 'kk') { return ('0' + d.getDate()).slice(-2) + '.' + ('0' + (d.getMonth() + 1)).slice(-2); }
    return new Intl.DateTimeFormat(lang, { day: 'numeric', month: 'long' }).format(d);
  }

  // a day of the reader's own clock, and the next one's first moment
  function dayOf(t) { var d = new Date(t); return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(); }
  function nextDay(day) { var d = new Date(day); return new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1).getTime(); }

  function drawPast() {
    if (!past) { return; }  // the ways not come yet
    var t = Math.max(+range.value, floor);  // the slider's left end, under a minute before the day: the day's first
    var list = [];
    past.forEach(function (rider) {
      var at = placeAt(rider.way, t);
      if (at) { list.push({ registration: rider.registration, at: at, words: rider.words, help: false }); }
    });
    drawMarks(list);
    var many = daySelect.options.length > 1;
    var time = new Intl.DateTimeFormat(lang, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(new Date(t));
    said.textContent = many ? dayWords(t) + ' ' + time : time;
    range.setAttribute('aria-valuetext', said.textContent);  // a moment read out, not its milliseconds
  }

  // the day's moments by whole minutes back from its last: the slider reaches the riders' last moment -- a minimum off
  // the minute rounded the maximum down, a minute behind them
  function showDay(day, at) {
    var hi = Math.min(nextDay(day) - 1, last);
    var lo = Math.max(day, first);
    floor = lo;
    range.min = String(hi - Math.ceil((hi - lo) / STEP_MS) * STEP_MS);
    range.max = String(hi);
    range.value = String(Math.min(Math.max(at, +range.min), hi));
    drawPast();
  }

  function openPast(answer) {
    past = answer.riders.map(function (rider) {
      return { registration: rider.registration, words: fieldWords(rider), way: wayOf(rider) };
    }).filter(function (rider) { return rider.way.length; });
    if (!past.length) { closePast(); return; }
    first = Math.min.apply(null, past.map(function (rider) { return rider.way[0].t; }));
    last = Math.max.apply(null, past.map(function (rider) { return rider.way[rider.way.length - 1].t; }));
    daySelect.textContent = '';
    for (var day = dayOf(first); day <= last; day = nextDay(day)) {
      var option = document.createElement('option');
      option.value = String(day);
      option.textContent = dayWords(day);
      daySelect.appendChild(option);
    }
    daySelect.hidden = daySelect.options.length < 2;
    map.invalidateSize();  // the day's choice, come with the ways, took some more of the map's height
    daySelect.value = String(dayOf(last));
    showDay(dayOf(last), last);  // it opens where the riders were last: nothing jumps
  }

  function closePast() {
    past = null;
    timeButton.setAttribute('aria-expanded', 'false');
    timePanel.hidden = true;
    map.invalidateSize();  // the panel gone, the map has its height back
    poll();
  }

  if (timeButton) {
    timeButton.addEventListener('click', function () {
      if (timeButton.getAttribute('aria-expanded') === 'true') { closePast(); return; }
      timeButton.setAttribute('aria-expanded', 'true');
      timePanel.hidden = false;
      map.invalidateSize();  // the panel took some of the map's height: full screen's foot is seen
      range.disabled = true;  // till the ways come: a moment picked before them was nobody's
      var mine = ++asked;
      var done = function (answer) {
        if (mine !== asked || timeButton.getAttribute('aria-expanded') !== 'true') { return; }  // closed or asked again
        if (answer && answer.moments) { range.disabled = false; openPast(answer); } else { closePast(); }
      };
      fetch(data.history, { credentials: 'same-origin' }).then(given).then(done, function () { done(null); });
    });
    range.addEventListener('input', drawPast);
    daySelect.addEventListener('change', function () {
      var day = +daySelect.value;
      showDay(day, nextDay(day) - 1);  // the day's last moment the riders were seen
    });
  }

  function poll() {
    if (document.hidden) { return; }
    fetch(data.positions, { credentials: 'same-origin' })
      .then(given)
      .then(function (answer) {
        if (answer) { draw(answer); }
        else if (answer === false) {  // no longer to be seen: nothing left as live, nor as it was
          if (past) { past = null; timeButton.setAttribute('aria-expanded', 'false'); timePanel.hidden = true; map.invalidateSize(); }
          marks.clearLayers();
          close();
        }
      });
  }

  function fullScreen(on) {
    button.setAttribute('aria-pressed', on ? 'true' : 'false');
    button.textContent = on ? button.dataset.leave : button.dataset.enter;
    frame.classList.toggle('competition-map-fixed', on && !document.fullscreenElement);
    setTimeout(function () { map.invalidateSize(); }, 50);
  }

  button.addEventListener('click', function () {
    var on = button.getAttribute('aria-pressed') !== 'true';
    if (on && frame.requestFullscreen) {
      frame.requestFullscreen().then(function () { fullScreen(true); }, function () { fullScreen(true); });
    } else if (!on && document.fullscreenElement) {
      document.exitFullscreen();
    } else {
      fullScreen(on);
    }
  });
  document.addEventListener('fullscreenchange', function () { fullScreen(!!document.fullscreenElement); });
  document.addEventListener('visibilitychange', poll);

  fetch(data.gates, { credentials: 'same-origin' })
    .then(function (r) { return r.ok ? r.json() : null; })
    .then(function (list) { if (list) { drawGates(list); } });
  poll();
  setInterval(poll, EVERY_MS);
})();
