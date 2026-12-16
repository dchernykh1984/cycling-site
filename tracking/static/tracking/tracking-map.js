/* The riders of timing by tracks on the event's map (issue #447, research R11): their marks polled every 15 s while
   the page is seen, a rider's track drawn when their mark is tapped -- no line across a break --, and full screen,
   by the browser's own where it has it, else the map fixed over the page. What a reader is given is the site's to
   say: nothing here asks for more. */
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

  function label(rider) {
    var words = Object.keys(rider.fields).map(function (k) { return rider.fields[k]; }).filter(Boolean).join(' ');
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

  function draw(answer) {
    marks.clearLayers();
    var bounds = [];
    // every reach first, every mark over them: a tap on a rider's own mark is that rider's, whoever is near
    answer.riders.forEach(function (rider) {
      var reach = L.circleMarker([rider.lat, rider.lon], { radius: REACH_PX, stroke: false, fillOpacity: 0 });
      reach.on('click', function () { open(rider.registration); });
      reach.addTo(marks);
    });
    answer.riders.forEach(function (rider) {
      var mark = L.circleMarker([rider.lat, rider.lon], {
        radius: rider.help ? 14 : 9, color: colour, weight: rider.help ? 5 : 3, fillOpacity: 0.6,
      });
      mark.bindTooltip(asText(label(rider)), { permanent: true, direction: 'right' });
      mark.on('click', function () { open(rider.registration); });
      mark.addTo(marks);
      bounds.push([rider.lat, rider.lon]);
    });
    if (!fitted && bounds.length) { map.fitBounds(bounds, { maxZoom: 15, padding: [30, 30] }); fitted = true; }
    var given = answer.riders.some(function (rider) { return rider.registration === opened; });
    if (opened !== null && given) { open(opened); } else if (opened !== null) { close(); }
  }

  function poll() {
    if (document.hidden) { return; }
    fetch(data.positions, { credentials: 'same-origin' })
      .then(given)
      .then(function (answer) {
        if (answer) { draw(answer); }
        else if (answer === false) { marks.clearLayers(); close(); }  // no longer to be seen: nothing left as live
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
