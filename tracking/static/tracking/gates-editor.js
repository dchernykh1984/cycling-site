/* The gates of timing by tracks on the settings page's map (issue #447, FR-022): the event's gates drawn with their
   names and points, a gate's place set by taps -- a line's two ends, from its left to its right, or a circle's
   centre --, saved, changed and removed through the gates' API (contracts/event-tracking-api.md). */
(function () {
  'use strict';

  var data = JSON.parse(document.getElementById('tracking-gates-data').textContent);
  var form = document.getElementById('gate-form');
  var hint = document.getElementById('gate-pick-hint');
  var list = document.getElementById('gates-list');
  var title = document.getElementById('gate-form-title');
  var error = document.getElementById('gate-error');
  var colour = getComputedStyle(document.body).getPropertyValue('--bs-primary').trim() || undefined;

  var map = L.map('gates-map');
  _addMapLayers(map);
  if (data.centre) { map.setView(data.centre, 15); } else { map.setView([20, 0], 2); }
  var shapes = L.layerGroup().addTo(map);
  var picked = L.layerGroup().addTo(map);
  var picks = [];
  var editing = null;

  function kind() { return form.elements.kind.value; }
  function needed() { return kind() === 'circle' ? 1 : 2; }

  function csrf() {
    var match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  function showFields() {
    form.querySelectorAll('.gate-for-circle').forEach(function (el) { el.hidden = kind() !== 'circle'; });
    form.querySelectorAll('.gate-for-line-either').forEach(function (el) { el.hidden = kind() !== 'line_either'; });
    var text = picks.length >= needed() ? (kind() === 'line_one_way' ? hint.dataset.doneWay : hint.dataset.done)
      : kind() === 'circle' ? hint.dataset.centre
      : picks.length === 0 ? hint.dataset.lineA : hint.dataset.lineB;
    hint.textContent = text;
  }

  // which way a one-way line is passed, across its middle: from the left of its first end to its second, to the right
  function drawWay(ends, layer) {
    var a = map.project(ends[0], 18), b = map.project(ends[1], 18);
    var turn = Math.atan2(b.x - a.x, a.y - b.y) * 180 / Math.PI;  // none: to the right of the screen
    L.marker(map.unproject(a.add(b).divideBy(2), 18), {
      interactive: false,
      keyboard: false,
      icon: L.divIcon({
        className: 'gate-way',
        iconSize: [40, 40],
        html: '<svg viewBox="0 0 40 40" width="40" height="40" aria-hidden="true" style="transform: rotate(' + turn + 'deg)">'
          + '<path d="M4 16h18V7l15 13-15 13v-9H4z" fill="' + (colour || 'currentColor') + '" stroke="white" stroke-width="2"/></svg>',
      }),
    }).addTo(layer);
  }

  function drawPicks() {
    picked.clearLayers();
    picks.forEach(function (p) { L.circleMarker(p, { radius: 6, color: colour }).addTo(picked); });
    if (kind() !== 'circle' && picks.length === 2) { L.polyline(picks, { color: colour, dashArray: '6' }).addTo(picked); }
    if (kind() === 'line_one_way' && picks.length === 2) { drawWay(picks, picked); }
    var radius = Number(form.elements.radius_m.value);
    if (kind() === 'circle' && picks.length === 1 && radius) { L.circle(picks[0], { radius: radius, color: colour }).addTo(picked); }
  }

  function label(gate) {
    var name = gate.name[document.documentElement.lang] || gate.name.ru || gate.name.en || gate.name.kk || '';
    var points = [gate.point, gate.point_back].filter(function (p) { return p !== null; }).join(' / ');
    return [name, points !== '' ? list.dataset.point + ' ' + points : ''].filter(Boolean).join(' — ');
  }

  function drawGates() {
    shapes.clearLayers();
    list.textContent = '';
    if (!data.gates.length) {
      var empty = document.createElement('li');
      empty.className = 'small';
      empty.textContent = list.dataset.none;
      list.appendChild(empty);
    }
    data.gates.forEach(function (gate) {
      // a tap on a gate shows its name and stays there: it is no tap on the map, which would set a place
      var shape = gate.kind === 'circle'
        ? L.circle(gate.centre, { radius: gate.radius_m, color: colour, bubblingMouseEvents: false })
        : L.polyline([gate.a, gate.b], { color: colour, weight: 4, bubblingMouseEvents: false });
      var words = document.createElement('span');
      words.textContent = label(gate);
      // Leaflet sets a string as HTML: the gate's name is an editor's words, given as text
      shape.bindTooltip(words.cloneNode(true)).addTo(shapes);
      if (gate.kind === 'line_one_way') { drawWay([gate.a, gate.b], shapes); }
      var row = document.createElement('li');
      row.className = 'd-flex flex-wrap align-items-center gap-2 mb-2 tracking-gate';
      row.appendChild(words);
      row.appendChild(button(list.dataset.change, 'btn-outline-primary', function () { edit(gate); }));
      row.appendChild(button(list.dataset.delete, 'btn-outline-primary', function () { remove(gate); }));
      list.appendChild(row);
    });
  }

  function button(text, look, act) {
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'btn btn-sm ' + look;
    b.textContent = text;
    b.addEventListener('click', act);
    return b;
  }

  function edit(gate) {
    editing = gate.id;
    title.textContent = title.dataset.change;
    error.textContent = '';
    form.elements.kind.value = gate.kind;
    ['point', 'point_back', 'radius_m', 'pause_s', 'burst_s', 'burst_percent'].forEach(function (name) {
      form.elements[name].value = gate[name] === null ? '' : gate[name];
    });
    ['ru', 'kk', 'en'].forEach(function (code) { form.elements['name_' + code].value = gate.name[code]; });
    form.elements.is_start.checked = gate.is_start;
    form.elements.starts_groups.checked = gate.starts_groups;
    form.querySelectorAll('input[name="categories"]').forEach(function (box) {
      box.checked = gate.categories.indexOf(Number(box.value)) !== -1;
    });
    picks = gate.kind === 'circle' ? [gate.centre] : [gate.a, gate.b];
    drawPicks();
    showFields();
    form.scrollIntoView();
  }

  function number(name) {
    var value = form.elements[name].value;
    return value === '' ? null : Number(value);
  }

  function payload() {
    var body = {
      kind: kind(),
      point: number('point'),
      point_back: kind() === 'line_either' ? number('point_back') : null,
      pause_s: number('pause_s'),
      burst_s: number('burst_s'),
      burst_percent: number('burst_percent'),
      is_start: form.elements.is_start.checked,
      starts_groups: form.elements.starts_groups.checked,
      name: { ru: form.elements.name_ru.value, kk: form.elements.name_kk.value, en: form.elements.name_en.value },
      categories: Array.prototype.map.call(form.querySelectorAll('input[name="categories"]:checked'), function (box) { return Number(box.value); }),
    };
    if (kind() === 'circle') {
      body.centre = picks[0] || null;
      body.radius_m = number('radius_m');
    } else {
      body.a = picks[0] || null;
      body.b = picks[1] || null;
    }
    return body;
  }

  // a gate not saved is told under its form's button; one not deleted as its deletion was asked about, by the browser:
  // its button is far above the form (review)
  function send(method, url, body) {
    error.textContent = '';
    function failed(answer) {
      if (method === 'DELETE') { window.alert(list.dataset.failed); }
      else { error.textContent = refusal(answer, error.dataset.failed); }
    }
    return fetch(url, {
      method: method,
      credentials: 'same-origin',
      // the page's language: a refusal comes in the page's words, its fields' labels with them
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf(), 'Accept-Language': document.documentElement.lang },
      body: body ? JSON.stringify(body) : undefined,
    }).then(function (resp) {
      if (resp.ok) { return refresh(); }
      if (method === 'DELETE' && resp.status === 404) {  // gone already -- or the event is theirs to edit no more
        return refresh().then(function () {
          if (data.gates.some(function (gate) { return url === data.api + '/' + gate.id; })) { failed(); }
        });
      }
      return resp.json().catch(function () { return null; }).then(failed);
    }, function () { failed(null); });  // no answer at all: no connection
  }

  // the gates as the site now holds them, drawn again without leaving the page: what the organizer typed in the
  // settings above and has not saved yet stays where it is
  function refresh() {
    return fetch(data.api, { credentials: 'same-origin' })
      .then(function (resp) { return resp.ok ? resp.json() : null; })
      .then(function (gates) {
        if (gates) { data.gates = gates; }
        form.reset();
        drawGates();
      });
  }

  // a field the site names in its answer, by the words the page gives it; none for a field the page does not show
  function labelOf(name) {
    var field = form.elements[name];
    if (!field || !field.getAttribute) { return ''; }  // none, or a list of boxes
    var label = field.id ? form.querySelector('label[for="' + field.id + '"]') : null;
    return label ? label.textContent.trim() : (field.getAttribute('aria-label') || '');
  }

  // the site's refusal in the page's words: "field: words; ..." with each field's label, a type check of a number
  // as the page's own words, anything else as ``otherwise``
  function refusal(answer, otherwise) {
    var detail = answer && answer.detail;
    if (typeof detail === 'string' && detail) {
      return detail.split('; ').map(function (part) {
        var at = part.indexOf(': ');
        if (at < 0) { return part; }
        var label = labelOf(part.slice(0, at));
        return label ? label + ': ' + part.slice(at + 2) : part.slice(at + 2);
      }).join('; ');
    }
    return Array.isArray(detail) ? error.dataset.numbers : otherwise;
  }

  function remove(gate) {
    if (window.confirm(list.dataset.confirm)) { send('DELETE', data.api + '/' + gate.id); }
  }

  map.on('click', function (e) {
    if (picks.length >= needed()) { picks = []; }
    picks.push([e.latlng.lat, e.latlng.lng]);
    drawPicks();
    showFields();
  });
  form.elements.kind.addEventListener('change', function () { picks = []; drawPicks(); showFields(); });
  form.elements.radius_m.addEventListener('input', drawPicks);
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    send(editing ? 'PATCH' : 'POST', editing ? data.api + '/' + editing : data.api, payload());
  });
  form.addEventListener('reset', function () {
    editing = null;
    picks = [];
    title.textContent = title.dataset.new;
    error.textContent = '';
    setTimeout(function () { drawPicks(); showFields(); });
  });

  drawGates();
  showFields();
})();
