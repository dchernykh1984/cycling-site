/* The riders of timing by tracks on the event's map (issue #447, research R11): their marks polled every 15 s while
   the page is seen, a rider's track drawn when their mark is tapped -- no line across a break --, full screen, by
   the browser's own where it has it, else the map fixed over the page, and a time slider live at its right end
   (issue #679). What a reader is given is the site's to say: nothing here asks for more. */
(function () {
  'use strict';

  var data = JSON.parse(document.getElementById('tracking-riders-data').textContent);
  var map = window.competitionMap;
  var note = document.getElementById('tracking-riders-note');
  var button = document.getElementById('tracking-full-screen');
  var frame = document.getElementById('competition-map-frame');
  var colour = getComputedStyle(document.body).getPropertyValue('--bs-primary').trim() || undefined;
  // one over another, whichever is drawn first: the gates -- a tap on a rider is never a gate's --, every rider's
  // reach, every mark -- a tap on a rider's own mark is that rider's, whoever is near --, the track opened
  ['reach', 'mark', 'track'].forEach(function (name, i) { map.createPane('riders-' + name).style.zIndex = 401 + i; });
  var gates = L.layerGroup().addTo(map);
  var marks = L.layerGroup().addTo(map);
  var trackLayer = L.layerGroup().addTo(map);
  var opened = null;
  var fitted = false;
  var EVERY_MS = 15000;
  // half a finger's 44 px: a rider's mark is drawn smaller, and opens their track across the whole of it
  var REACH_PX = 22;
  // a track drawn takes no tap: the marks under it are still the riders'
  var LINE = { color: colour, interactive: false, pane: 'riders-track' };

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
    answer.points.forEach(function (p) { L.circleMarker([p[0], p[1]], Object.assign({ radius: 3 }, LINE)).addTo(trackLayer); });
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

  // the marks on the map, by rider: each is kept and moved, one made only for a rider come -- made anew at every poll
  // and every step of the slider, three hundred held a phone still for two thirds of a second
  var drawn = {};

  function newMark(m) {
    var reach = L.circleMarker(m.at, { radius: REACH_PX, stroke: false, fillOpacity: 0, pane: 'riders-reach' });
    var mark = L.circleMarker(m.at, { color: colour, fillOpacity: 0.6, pane: 'riders-mark' });
    mark.bindTooltip(asText(m.words), { permanent: true, direction: 'right' });
    [reach, mark].forEach(function (layer) {
      layer.on('click', function () { open(m.registration); });
      layer.addTo(marks);
    });
    return { reach: reach, mark: mark, words: m.words };
  }

  // each { registration, at: [lat, lon], words, help }
  function drawMarks(list) {
    var kept = {};
    list.forEach(function (m) {
      var one = kept[m.registration] = drawn[m.registration] || newMark(m);
      one.reach.setLatLng(m.at);
      one.mark.setLatLng(m.at);
      if (one.words !== m.words) { one.words = m.words; one.mark.setTooltipContent(asText(m.words)); }
      if (one.help !== !!m.help) {
        one.help = !!m.help;
        one.mark.setStyle({ radius: m.help ? 14 : 9, weight: m.help ? 5 : 3 });
      }
    });
    Object.keys(drawn).forEach(function (id) {
      if (!kept[id]) { marks.removeLayer(drawn[id].reach); marks.removeLayer(drawn[id].mark); }
    });
    drawn = kept;
  }

  function draw(answer) {
    latest = answer;
    var at = Date.now();
    if (past && answeredAt && at - answeredAt > HOLE_MS) { stale = true; }  // the polls left a gap: riders came meanwhile
    answeredAt = at;
    var ids = answer.riders.map(function (rider) { return rider.registration; });
    if (opened !== null && ids.indexOf(opened) === -1) { close(); }  // the rider hidden, or not to be seen
    if (past) { keepOn(answer); }
    if (stale || (!past && ids.length)) { askWays(); }
    if (live) { drawLive(answer); }
  }

  // the riders as the site gives this reader now: the slider at its right end, or a map with no slider
  function drawLive(answer) {
    var list = answer.riders.map(function (rider) {
      return { registration: rider.registration, at: [rider.lat, rider.lon], words: label(rider), help: rider.help };
    });
    drawMarks(list);
    var bounds = list.map(function (m) { return m.at; });
    if (!fitted && bounds.length) { map.fitBounds(bounds, { maxZoom: 15, padding: [30, 30] }); fitted = true; }
    if (opened !== null) { open(opened); }  // the open track drawn on to the rider's newest place
  }

  // The time slider (issue #679), with no button to open it (the maintainer, 2026-12-20): at its right end the map is
  // live, as the site gives this reader now; left of it every rider stands where they were at the moment picked, from
  // the ways the site gives the reader -- an editor's whole, anyone else's from their window's opening to their shown
  // moment, no later -- and the live places come since; between two points of a way the place is drawn on the
  // straight line by the time, never across a break. Before the riders set off it waits, disabled: nothing shows and
  // goes again.
  var range = document.getElementById('tracking-time-range');
  var daySelect = document.getElementById('tracking-time-day');
  var said = document.getElementById('tracking-time-said');
  var lang = document.documentElement.lang;
  var past = null;  // once the ways have come: each rider's { registration, words, way }
  var live = true;  // the slider at its right end on the last day, or no slider: the live marks
  var latest = null;  // the last live answer, drawn again when the slider comes back to its right end
  var HOLE_MS = 360000;  // a way's points are 5 min apart at most (a line point a 250 m or 5 min): more is a hole
  var STEP_MS = 60000;  // the slider's step, a minute
  var ASK_AGAIN_MS = 60000;  // an ask answered with nothing, or refused: the next no sooner than a minute later
  var ASKS_FOR_A_STRETCH = 15;  // for the stretch a phone rode without a network and is still sending, a minute apart
  var tries = ASKS_FOR_A_STRETCH;  // those left
  var awaited = false;  // a stretch was still on its way in the ways taken last
  var first = 0;
  var last = 0;
  var floor = 0;  // the day's first moment shown
  var asking = false;
  var quietUntil = 0;
  var asked = 0;  // the latest fetch of the ways: an older one's answer comes to nothing
  // a way the polls left a gap in -- the page hidden, the phone locked, polls refused -- or a rider come back after the
  // site gave them no more: their way is the site's to give again, the slider would stand them still across it. A
  // rider come since asks nothing: their way starts with their first place, as riders reach the start one by one.
  var stale = false;
  var answeredAt = 0;  // the last live answer's moment, by this page's clock
  var left = {};  // the riders the site gave this reader no more since the ways came

  // the line's points, then the positions ahead of it, in time; a point after a break, or after a hole in the coverage
  // -- an hour in a gorge with no network --, is cut from the one before: the rider never slides across it
  function wayOf(rider) {
    var way = rider.line.map(function (p, i) { return { lat: p[0], lon: p[1], t: p[2], cut: rider.breaks.indexOf(i) !== -1 }; });
    var end = way.length ? way[way.length - 1].t : 0;
    rider.points.forEach(function (p) { way.push({ lat: p[0], lon: p[1], t: p[2], cut: false, ahead: p[2] > end }); });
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

  // a day in the day's choice, its month short ("Dec 29", "29 dek."), as Kazakh is anyway: a long month's name did not
  // fit the choice on a 360 px phone and cut its day off ("December") (review)
  function dayShort(t) {
    if (lang === 'kk') { return dayWords(t); }
    return new Intl.DateTimeFormat(lang, { day: 'numeric', month: 'short' }).format(new Date(t));
  }

  // a day of the reader's own clock, and the next one's first moment
  function dayOf(t) { var d = new Date(t); return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(); }
  function nextDay(day) { var d = new Date(day); return new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1).getTime(); }

  // the moment in the 24-hour clock, its day in the day's choice beside it where the ways span more than one; the
  // slider reads both out as words
  function say(t) {
    var time = new Intl.DateTimeFormat(lang, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(new Date(t));
    said.textContent = time;
    // a moment read out, not its milliseconds
    range.setAttribute('aria-valuetext', daySelect.options.length > 1 ? dayWords(t) + ' ' + time : time);
  }

  function drawPast() {
    var t = Math.max(+range.value, floor);  // the slider's left end, under a minute before the day: the day's first
    var list = [];
    past.forEach(function (rider) {
      var at = placeAt(rider.way, t);
      if (at) { list.push({ registration: rider.registration, at: at, words: rider.words, help: false }); }
    });
    drawMarks(list);
  }

  // the slider's moment on the map: live at its right end on the last day, else every rider where they were then
  function show() {
    live = +range.value >= +range.max && daySelect.selectedIndex >= daySelect.options.length - 1;
    if (live) { toLast(); }  // back at its right end: on to the riders' newest moment, which polls brought meanwhile
    if (!live) { drawPast(); } else if (latest) { drawLive(latest); }
    say(Math.max(+range.value, floor));
  }

  // the day's moments by whole minutes back from its last: the slider reaches the riders' last moment -- a minimum off
  // the minute rounded the maximum down, a minute behind them
  function setDay(day, at) {
    var hi = Math.min(nextDay(day) - 1, last);
    var lo = Math.max(day, first);
    floor = lo;
    range.min = String(hi - Math.ceil((hi - lo) / STEP_MS) * STEP_MS);
    range.max = String(hi);
    range.value = String(Math.min(Math.max(at, +range.min), hi));
  }

  // the slider at the riders' last moment, on the last of the days their ways span by the reader's clock -- a choice
  // of the days where more than one --: where it opens, and where it goes on while it stands at its right end
  function toLast() {
    first = Math.min.apply(null, past.map(function (rider) { return rider.way[0].t; }));
    last = Math.max.apply(null, past.map(function (rider) { return rider.way[rider.way.length - 1].t; }));
    daySelect.textContent = '';
    for (var day = dayOf(first); day <= last; day = nextDay(day)) {
      var option = document.createElement('option');
      option.value = String(day);
      option.textContent = dayShort(day);
      daySelect.appendChild(option);
    }
    daySelect.value = String(dayOf(last));
    daySelect.classList.toggle('invisible', daySelect.options.length < 2);  // in its place all along: nothing moves
    setDay(dayOf(last), last);
  }

  // nobody left to show on it, or no longer to be seen: the slider waits again, as before the riders set off
  function forget() {
    past = null;
    live = true;
    stale = false;
    left = {};
    asked++;
    range.disabled = true;
    range.min = range.max = range.value = '0';
    range.removeAttribute('aria-valuetext');
    said.textContent = said.dataset.waiting;  // what it waits for, as before the riders set off
    daySelect.textContent = '';
    daySelect.classList.add('invisible');
  }

  // each live answer once the ways have come: a rider the site gives this reader no more leaves them, a newer place
  // goes on the end of its rider's way -- a rider come since starts one --; at its right end the slider goes on with
  // them, looking back it keeps the moment picked, the range standing still
  function keepOn(answer) {
    var known = {};
    past.forEach(function (rider) { known[rider.registration] = rider; });
    var seen = {};
    past = answer.riders.map(function (now) {
      seen[now.registration] = true;
      var rider = known[now.registration];
      if (!rider) {
        rider = { registration: now.registration, way: [] };
        stale = stale || !!left[now.registration];  // come back: their way while away is the site's
        delete left[now.registration];
      }
      rider.words = fieldWords(now);
      var end = rider.way[rider.way.length - 1];
      if (typeof now.at === 'number' && (!end || now.at > end.t)) {
        var gap = !!end && now.at - end.t > HOLE_MS;
        if (gap) { stale = true; tries = ASKS_FOR_A_STRETCH; }
        var place = { lat: now.lat, lon: now.lon, t: now.at, cut: gap, ahead: true, polled: true };
        // a place within the slider's minute of the one before the last a poll brought takes the last one's place,
        // its break kept: a page open through a day's race keeps no point every 15 s for every rider (review)
        var before = rider.way[rider.way.length - 2];
        if (end && end.polled && !gap && before && now.at - before.t < STEP_MS) {
          place.cut = end.cut;
          rider.way[rider.way.length - 1] = place;
        } else {
          rider.way.push(place);
        }
      }
      return rider;
    }).filter(function (rider) { return rider.way.length; });
    Object.keys(known).forEach(function (id) { if (!seen[id]) { left[id] = true; } });
    if (!past.length) { forget(); return; }
    if (live) { toLast(); say(+range.value); } else { drawPast(); }
  }

  // a phone back in the coverage tells its newest place first and sends the stretch before it a piece at a time: a hole
  // after the line's end is that stretch still on its way, one the line goes on past is the coverage's own
  function sending(rider) { return rider.way.some(function (p) { return p.ahead && p.cut; }); }

  // the ways the site gives: the slider opened with them, at the riders' last moment, live -- the marks drawn stay,
  // nothing drawn again --, or taken anew, the moment picked kept
  function takeWays(answer) {
    var opening = !past;
    past = answer.riders.map(function (rider) {
      return { registration: rider.registration, words: fieldWords(rider), way: wayOf(rider) };
    });
    var meanwhile = stale;  // a gap or a rider come back while the ask was on its way: asked again at the next poll
    if (latest) { keepOn(latest); }  // the places come meanwhile, and the riders still given alone
    stale = meanwhile;  // a gap left in the ways just given asks nothing at once: the site gives the same for a minute
    // and once more after the hole has closed: the stretch's last minutes, under HOLE_MS, leave none
    var coming = !!past && past.some(sending);
    if (!stale && tries && (coming || awaited)) { stale = true; tries--; quietUntil = Date.now() + ASK_AGAIN_MS; }
    awaited = coming;
    if (!past || !past.length) { past = null; quietUntil = Date.now() + ASK_AGAIN_MS; return; }  // none yet
    if (opening) {
      range.disabled = false;
      toLast();
      say(+range.value);
    }
  }

  // the ways, from GET .../tracking/history: once there are riders to show, again when the polls left a gap or a rider
  // came back -- never two asks at once, and no sooner than a minute after one answered with nothing or refused
  function askWays() {
    if (!range || asking || Date.now() < quietUntil) { return; }
    asking = true;
    var wanted = stale;  // what this ask is for: kept if it comes to nothing
    stale = false;
    var mine = ++asked;
    var done = function (answer) {
      asking = false;
      if (mine !== asked) { return; }  // forgotten meanwhile
      if (answer && answer.moments) { takeWays(answer); }
      else { quietUntil = Date.now() + ASK_AGAIN_MS; stale = stale || wanted; }
    };
    fetch(data.history, { credentials: 'same-origin' }).then(given).then(done, function () { done(null); });
  }

  if (range) {
    range.addEventListener('input', show);
    daySelect.addEventListener('change', function () {
      var day = +daySelect.value;
      setDay(day, nextDay(day) - 1);  // the day's last moment the riders were seen
      show();
    });
  }

  function poll() {
    if (document.hidden) { return; }
    fetch(data.positions, { credentials: 'same-origin' })
      .then(given)
      .then(function (answer) {
        if (answer) { draw(answer); }
        else if (answer === false) {  // no longer to be seen: nothing left as live, nor as it was
          if (past) { forget(); }
          latest = null;
          drawMarks([]);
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
