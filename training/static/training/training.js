// The Training page (issue #712): Plan, Progress and Records drawn from /api/v1/training/. Every word comes translated
// in #training-words; what the page shows of a member's data goes in as text, never as markup.
(function () {
  'use strict';
  var W = JSON.parse(document.getElementById('training-words').textContent);
  var C = JSON.parse(document.getElementById('training-config').textContent);
  var main = document.getElementById('training-main');
  var past = document.getElementById('training-history'), redraw = null; // redraw: the numbers on screen, asked for and drawn anew
  var LANGUAGES = ['ru', 'kk', 'en'];
  var PARTS = ['warmup', 'interval', 'rest', 'cooldown'];
  var LONGEST_S = 6 * 3600; // a workout's, and so a step's: training/steps.py MAX_SECONDS

  function say(key, values) {
    var text = W[key] || key;
    Object.keys(values || {}).forEach(function (name) { text = text.split('%(' + name + ')s').join(values[name]); });
    return text;
  }
  // a tiny builder: strings become text, never markup
  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (name) {
      var value = attrs[name];
      if (value === null || value === undefined || value === false) return;
      if (name === 'on') Object.keys(value).forEach(function (kind) { node.addEventListener(kind, value[kind]); });
      else if (name === 'text') node.textContent = value;
      else node.setAttribute(name, value === true ? '' : value);
    });
    [].concat(children || []).forEach(function (child) {
      if (child === null || child === undefined || child === false) return;
      node.appendChild(typeof child === 'string' || typeof child === 'number' ? document.createTextNode(String(child)) : child);
    });
    return node;
  }
  function today() { return dayOf(new Date()); }
  function dayOf(d) {
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }
  // the plan's days in the site's words (calendar_app.views.date_range_words), what was measured in figures
  function inWords(day) {
    var parts = day.split('-'), text = Number(parts[2]) + ' ' + C.date_words.months[parts[1] - 1];
    return C.date_words.year_first ? parts[0] + ' ' + text : text + ' ' + parts[0];
  }
  function inFigures(day) { return day.split('-').reverse().join('.'); } // a month too: 10.2026
  // Chrome has no Kazakh numbers and would write them the English way
  var NUMBERS = document.documentElement.lang.slice(0, 2) === 'en' ? 'en' : 'ru';
  function figure(n) { return n.toLocaleString(NUMBERS, { useGrouping: false, maximumFractionDigits: 2 }); }
  function atTime(iso) { var at = new Date(iso); return inFigures(dayOf(at)) + ', ' + at.toTimeString().slice(0, 5); } // on the reader's clock
  function csrf() { return (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || ''; }
  // a call of /api/v1/training/, as the member a coach reads for; an answer that is not ok throws its detail
  function api(path, options) {
    options = options || {};
    var url = C.api + path;
    if (C.member && !options.own) url += (url.indexOf('?') < 0 ? '?' : '&') + 'member=' + C.member;
    var init = { method: options.method || 'GET', credentials: 'same-origin', keepalive: !!options.keepalive, headers: { 'X-CSRFToken': csrf(), 'Accept-Language': document.documentElement.lang } };
    if (options.body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(options.body); }
    // no connection, an answer cut off: the browser's own error is a program's English
    function lost() { throw new Error(say('no_site')); }
    return fetch(url, init).then(function (response) {
      if (response.status === 204) return null;
      // a save's answer cut off: the site has done it, and pressed again it would do it twice (review)
      if (response.ok) return (options.raw ? response.blob() : response.json()).catch(init.method === 'GET' || options.read ? lost : function () { return null; });
      return response.json().catch(function () { return {}; }).then(function (body) {
        // a refused field comes as a list of its reasons: each said, not the bare status (review)
        var why = typeof body.detail === 'string' ? body.detail : Array.isArray(body.detail) && body.detail.length
          ? body.detail.map(function (d) { return d && d.msg ? d.msg : String(d); }).join('; ') : String(response.status);
        // the sign-in lost, the browser's cookies with it or not: the API's own refusal is a program's too
        if (response.status === 401 || response.status === 403 && !init.headers['X-CSRFToken']) why = say('signed_out');
        if (response.status === 404) why = say('gone');
        var error = new Error(why); error.status = response.status; throw error;
      });
    }, lost);
  }
  // what the last press failed with goes as the next one fails, comes off or opens another tab: pressed again, it stood
  // there twice. One that comes off takes away what stood there as it asked the site, not what has failed since
  function failure() { return main.querySelector(':scope > .alert-danger'); }
  function unsay(said) { if (said) said.remove(); }
  function failed(error) {
    unsay(failure());
    var box = el('div', { class: 'alert alert-danger', role: 'alert', text: say('failed', { why: error.message }) });
    var waiting = main.querySelector('.training-loading');
    if (waiting) waiting.remove();
    main.insertBefore(box, main.querySelector(':scope > .training-data') || main.firstChild);
    box.scrollIntoView({ block: 'nearest' });
  }
  // a view or a box with fields keeps how they stood when it was drawn: other than that, something is filled in there
  // and not saved -- a day typed without its year, too, which has no value yet (review)
  function fieldsOf(box) { return JSON.stringify([].map.call(box.querySelectorAll('input, select, textarea'), function (f) { return f.value || f.validity.badInput; })); }
  function keep(box) { box.dataset.drawn = fieldsOf(box); return box; }
  // about to be drawn anew: what was filled in is saved by now, or given up (review)
  function letGo() { [].forEach.call(main.querySelectorAll('[data-drawn]'), keep); }
  function filled() { return [].some.call(main.querySelectorAll('[data-drawn]'), function (box) { return fieldsOf(box) !== box.dataset.drawn; }); }
  // another person or another part takes the page away with what is filled in on it: asked first (the maintainer, 2026-12-28)
  function mayGo() { return !filled() || window.confirm(say('unsaved')); }
  // all at once: one by one, Chromium moved the page by the height of those already out as the pressed button went
  function clear(node) { node.textContent = ''; return node; }
  function button(text, onClick, look) {
    var node = el('button', { type: 'button', class: 'btn btn-sm ' + (look || 'btn-outline-secondary'), on: { click: function () { waits(node, onClick(node)); } }, text: text });
    return node;
  }
  // a button that asked the site waits, greyed, till what came of it is drawn: pressed again before that, "Save",
  // "Take" and "Copy" made the same workout once more at every press (the maintainer, 2026-12-29)
  function waits(node, asked) {
    if (!asked) return;
    var had = document.activeElement === node; // a disabled button drops the focus
    node.disabled = true;
    asked.finally(function () {
      node.disabled = false;
      if (had && document.activeElement === document.body) node.focus({ preventScroll: true });
    });
  }
  // how the reader likes Training shown, whoever's is open (FR-712-074): each choice goes to their account as it is made, one
  // call at a time and the rest in the next; with no connection it waits for the next choice
  var D = C.display, unkept = null, keeping = false;
  // each choice over the one before it, each fold by itself (training/display.py _over)
  function over(was, chosen) { return Object.assign(was, chosen, chosen && chosen.folds && { folds: Object.assign({}, was.folds, chosen.folds) }); }
  function like(chosen) {
    over(D, chosen);
    unkept = over(unkept || {}, chosen);
    if (keeping) return;
    var going = unkept;
    unkept = null;
    keeping = true;
    api('/display', { method: 'PATCH', own: true, keepalive: true, body: going }).then(function () {
      keeping = false;
      if (unkept) like({});
    }, function (error) {
      keeping = false;
      if (!error.status) unkept = over(going, unkept);
    });
  }
  // folded or open as the reader left it: a table by the line over it, a section by its header (training/display.py Fold)
  function folds(key, look, head, inside) {
    return el('details', { class: look, 'data-fold': key, open: D.folds[key], on: { toggle: function (event) {
      var one = {};
      one[key] = event.target.open;
      if (one[key] !== D.folds[key]) like({ folds: one });
    }, keydown: function (event) { // held down on a button gone from here, Enter folded and unfolded this on and on (review)
      if (event.repeat && event.key === 'Enter' && event.target === head) event.preventDefault();
    } } }, [head, inside]);
  }
  function fold(key, words, inside) { return folds(key, null, el('summary', { text: words }), inside); }
  // a section of Progress or Records, drawn as the cabinet's are, a list's with its count; gives the box for what is in it
  function section(box, key, title, count) {
    var inside = el('div', { class: 'card-body' });
    box.appendChild(folds(key, 'card mb-4 cabinet-section', el('summary', { class: 'card-header' }, [el('h2', { class: 'cabinet-section-title', text: title })].concat(
      count ? [' ', el('span', { class: 'badge bg-secondary', text: String(count) })] : [])), inside));
    return inside;
  }
  function table(head, rows) {
    return el('div', { class: 'table-responsive' }, el('table', { class: 'table table-sm' }, [
      el('thead', {}, el('tr', {}, head.map(function (h) { return el('th', { text: h }); }))),
      el('tbody', {}, rows.map(function (row) { return el('tr', {}, row.map(function (cell) { return el('td', {}, cell); })); }))
    ]));
  }

  // whose training: chosen, the same part of theirs comes at once, no button to press (the maintainer, 2026-12-28), and
  // the list keeps the focus a keyboard or a screen reader had on it
  var whose = document.getElementById('training-member');
  if (whose) {
    whose.addEventListener('change', function () {
      if (!mayGo()) { whose.form.reset(); return; } // the list names the one whose training stays under it
      sessionStorage.setItem('training-whose', '1');
      whose.form.submit();
    });
    if (sessionStorage.getItem('training-whose')) { sessionStorage.removeItem('training-whose'); whose.focus({ preventScroll: true }); }
    // brought back by Back, the list names whose training is under it, not who was chosen on leaving: chosen again, they
    // would be no change
    window.addEventListener('pageshow', function () { whose.form.reset(); });
  }

  document.querySelector('.training-parts').addEventListener('click', function (event) {
    var apart = event.ctrlKey || event.metaKey || event.shiftKey; // in a tab or a window of its own: nothing goes from here
    if (event.target.closest('a') && !apart && !mayGo()) event.preventDefault();
  });

  // the one-time line about the mentor (FR-712-004)
  var notice = document.querySelector('.training-notice-close');
  if (notice) notice.addEventListener('click', function () {
    api('/notice/seen', { method: 'POST', own: true }).then(function () { notice.closest('.training-notice').remove(); }).catch(failed);
  });

  // ---------------------------------------------------------------- Plan
  function statusLine(workout) {
    var bits = [];
    if (workout.status) bits.push(say(workout.status));
    else bits.push(say('ridden', { n: workout.rides }));
    if (workout.tss !== null) bits.push(say('tss', { n: workout.tss }));
    if (workout.needs_ftp && workout.tss === null) bits.push(say('needs_ftp'));
    if (workout.intervals_event_id) bits.push(say('sent_intervals'));
    return bits.join(' - ');
  }
  function download(workout, kind) {
    return api('/workouts/' + workout.id + '/file.' + kind, { raw: true }).then(function (blob) {
      // the name as it is, in any language, but for what a file's name cannot hold (review)
      var name = workout.name.replace(/[\\/:*?"<>|\u0000-\u001f]+/g, ' ').trim() || 'workout-' + workout.id;
      var link = el('a', { href: URL.createObjectURL(blob), download: name + '.' + kind });
      document.body.appendChild(link); link.click(); link.remove();
    }).catch(failed);
  }
  // what could not be read says so in its own place
  function unread(error) { return el('div', { class: 'alert alert-danger py-1 px-2 mb-2', role: 'alert', text: say('failed', { why: error.message }) }); }
  // -- a workout looked at in its list (issue #800): it unfolds in its place, any number of them at once
  // its words in the page's language, else in the first there is, as the ride says them (training/steps.py _said)
  function saidIn(holder, key) {
    var languages = [document.documentElement.lang.slice(0, 2)].concat(LANGUAGES);
    return holder[key] || languages.map(function (lang) { return holder[key + '_' + lang]; }).find(Boolean) || '';
  }
  // the steps as they are ridden: every block's repeats one after another (training/steps.py flatten)
  function laid(steps) {
    return steps.reduce(function (all, step) { for (var k = step.times || 1; k; k--) all = all.concat(step.steps || step); return all; }, []);
  }
  // a step's power at both its ends -- a range's, a ramp's --, null for a step without one
  function endsOf(step) {
    if (step.kind === 'ramp') return [step.from, step.to];
    if (step.kind !== 'power') return null;
    var unit = 'pct' in step ? 'pct' : 'w', low = {}, top = {};
    low[unit] = step[unit];
    top[unit] = step[unit + '_hi'] === undefined ? step[unit] : step[unit + '_hi'];
    return [low, top];
  }
  function inShare(end) { return 'pct' in end; }
  // a half to the even watt, as the site rounds them for the ride (training/steps.py _watts, _power)
  function whole(value) { var up = Math.round(value); return value % 1 === .5 && up % 2 ? up - 1 : up; }
  function wattsOf(end) { return inShare(end) ? whole(end.pct * C.ftp / 100) : end.w; }
  // in watts, a share of FTP with the share after it; the share alone while there is no FTP to turn it into watts; a ramp
  // between watts and a share tells each of its ends by itself
  function powerWords(ends, joint) {
    function span(of) { var a = of(ends[0]), b = of(ends[1]); return a === b ? a : a + joint + b; }
    if (inShare(ends[0]) !== inShare(ends[1])) return ends.map(function (end) { return powerWords([end, end], ''); }).join(joint);
    var share = inShare(ends[0]) ? say('of_ftp', { share: span(function (end) { return figure(end.pct); }) + '%' }) : '';
    if (share && !C.ftp) return share;
    return span(wattsOf) + ' ' + say('w') + (share ? ' (' + share + ')' : '');
  }
  function far(metres) { return metres < 1000 ? metres + ' ' + say('m') : figure(metres / 1000) + ' ' + say('unit_km'); }
  // a step in the ride's own order (js/workout.js): its name or its part, its length, what to ride it by
  function stepWords(step) {
    var ends = endsOf(step), head = saidIn(step, 'name') || (step.role ? say(step.role) : '');
    function low(key) { return say(key).charAt(0).toLowerCase() + say(key).slice(1); } // the editor's own word, inside a line
    function asked(key, unit) { return step[key] ? (step[key + '_hi'] && step[key + '_hi'] !== step[key] ? step[key] + '\u2013' + step[key + '_hi'] : step[key]) + ' ' + unit : ''; }
    return [
      head,
      step.min ? clock(step.min * 60) : step.dist_m ? far(step.dist_m) : head ? low('open') : say('open'),
      ends ? powerWords(ends, step.kind === 'ramp' ? ' \u2192 ' : '\u2013') : step.kind === 'gear' ? low('kind_gear') + ' ' + step.f + '\u00d7' + step.r : low('kind_free'),
      asked('cad', say('rpm')), asked('hr', say('bpm'))
    ].filter(Boolean).join(', ');
  }
  // the ride's own picture of a workout (js/workouts.js renderPlanChart): a bar a step, as long as the step and as high as
  // its power -- a range's middle, a ramp's slope --, or its cadence in a workout with no power; a step without either no
  // bar, one of metres or an open one as long as a minute; with nothing to draw, the length alone
  function picture(steps) {
    var rows = laid(steps), powered = rows.some(endsOf), width = 600, height = 80, x = 0;
    var shares = !C.ftp && rows.some(function (step) { return (endsOf(step) || []).some(inShare); });
    function size(end) { return shares ? end.pct : wattsOf(end); }
    function lasts(step) { return step.min ? step.min * 60 : 60; }
    function heights(step) {
      if (!powered) return step.cad ? [step.cad, step.cad] : null;
      var ends = endsOf(step), sizes = ends && ends.map(size);
      if (!ends || sizes.some(isNaN)) return null; // watts beside shares, and no FTP to measure one by the other
      var held = (sizes[0] + sizes[1]) / 2; // a range is held at its middle
      return step.kind === 'ramp' ? sizes : shares ? [held, held] : [whole(held), whole(held)];
    }
    var total = rows.reduce(function (sum, step) { return sum + lasts(step); }, 0);
    var timed = clock(rows.reduce(function (sum, step) { return sum + (step.min || 0) * 60; }, 0)) + (rows.every(function (step) { return step.min; }) ? '' : '+');
    var all = [].concat.apply([], rows.map(heights).filter(Boolean)), low = Math.min.apply(null, all), high = Math.max.apply(null, all);
    if (!all.length) return el('p', { class: 'text-body-secondary mb-2', text: say('look_time', { time: timed }) });
    var range = low === high ? figure(high) : figure(low) + '\u2013' + figure(high);
    var words = say(powered ? 'look_power' : 'look_cadence', { time: timed,
      range: shares ? say('of_ftp', { share: range + '%' }) : range + ' ' + say(powered ? 'w' : 'rpm') });
    function shape(name, attrs) {
      var node = document.createElementNS('http://www.w3.org/2000/svg', name);
      Object.keys(attrs).forEach(function (key) { node.setAttribute(key, attrs[key]); });
      return node;
    }
    function y(value) { return height - value / high * (height - 4); }
    var svg = shape('svg', { viewBox: '0 0 ' + width + ' ' + height, preserveAspectRatio: 'none', 'aria-hidden': 'true' }); // the words under it say it
    rows.forEach(function (step) {
      var long = lasts(step) / total * width, ends = heights(step), gap = Math.min(2, long / 4); // a sprint keeps most of its bar
      if (ends) {
        var bar = svg.appendChild(shape('polygon', { points: [x, height, x, y(ends[0]), x + long - gap, y(ends[1]), x + long - gap, height].join(' ') }));
        bar.appendChild(shape('title', {})).textContent = stepWords(step);
      }
      x += long;
    });
    return el('figure', { class: 'training-picture mb-2' }, [svg, el('figcaption', { class: 'text-body-secondary', text: words })]);
  }
  function stepList(steps) {
    return el('ul', { class: 'training-steps' }, steps.map(function (step) {
      if (step.steps) return el('li', {}, [step.times + ' \u00d7', stepList(step.steps)]);
      return el('li', {}, [stepWords(step)].concat((step.cues || []).map(function (cue) {
        return el('div', { class: 'text-body-secondary ps-3', text: (cue.at_s ? clock(cue.at_s) + ' ' : '') + saidIn(cue, 'text') });
      })));
    }));
  }
  // ``head`` unfolds into the workout ``read`` gives -- or promises: intervals.icu's are asked for as they are opened, and
  // again after a read that failed. ``about``, the workout's description, stays right under the head, folded or not. One
  // left open under ``key`` stands open as its list is drawn anew
  var unfolded = {};
  function unfolding(key, head, about, read) {
    var inside = el('div', { class: 'small', 'aria-live': 'off' }), drawn = false; // the page's live region would read every step
    var fold = el('details', { class: 'training-fold', open: unfolded[key] }, [el('summary', {}, el('span', { class: 'training-fold-head' }, head)), inside]);
    about = about && el('div', { class: 'small mb-1 training-description', text: about });
    var box = el('div', { class: 'training-look' }, [fold, about]);
    function show(workout) {
      clear(inside);
      if (workout.about) inside.appendChild(el('div', { class: 'mb-1 training-description', text: workout.about }));
      inside.appendChild(picture(workout.steps));
      inside.appendChild(stepList(workout.steps));
    }
    function draw() {
      if (about) (fold.open ? fold : box).insertBefore(about, fold.open ? inside : null);
      if (drawn || !fold.open) return;
      drawn = true;
      var workout = read();
      if (!workout.then) return show(workout);
      clear(inside).appendChild(el('p', { class: 'text-body-secondary', text: say('loading') }));
      workout.then(show).catch(function (error) {
        drawn = false;
        clear(inside).appendChild(unread(error));
      });
    }
    fold.addEventListener('toggle', function () { unfolded[key] = fold.open; draw(); });
    draw(); // at once: drawn a moment later, a list drawn anew would move the page
    return box;
  }
  function workoutRow(workout) {
    var actions = el('div', { class: 'd-flex flex-wrap gap-2 mt-2' }, [
      button(say('edit'), function (pressed) { overPlan(pressed, workout, false, list); }),
      button('.zwo', function () { return download(workout, 'zwo'); }),
      button('.fit', function () { return download(workout, 'fit'); }),
      C.intervals && C.mine ? button(say('send_intervals'), function () { // the member alone sends (a mentor does not)
        var date = workout.date || window.prompt(say('date'), today());
        while (date && !/^\d{4}-\d{2}-\d{2}$/.test(date.trim())) date = window.prompt(say('date'), today()); // asked again until it is a date
        if (!date) return;
        date = date.trim();
        return api('/workouts/' + workout.id + '/intervals?date=' + encodeURIComponent(date), { method: 'POST' }).then(list).catch(failed);
      }) : null,
      C.mine && C.mentees.length ? button(say('copy_to'), function () { copyTo(workout, actions); }) : null,
      button(say('delete'), function () {
        if (!window.confirm(say('confirm_delete', { name: workout.name }))) return;
        return api('/workouts/' + workout.id, { method: 'DELETE' }).then(list).catch(failed);
      }, 'btn-outline-danger')
    ]);
    return el('li', { id: 'training-workout-' + workout.id, class: 'list-group-item' }, [
      unfolding('own-' + workout.id, [
        el('strong', { text: workout.name }), workout.date ? el('span', { class: 'text-body-secondary', text: inWords(workout.date) }) : null,
        el('small', { class: 'text-body-secondary', text: statusLine(workout) }),
        // two edit it, the member and their mentor: a last change not the reader's own says whose and when (decision 9)
        workout.changed_by_name && workout.changed_by_id !== C.me ? el('small', { class: 'text-body-secondary',
          text: say('changed_by', { name: workout.changed_by_name, day: inFigures(dayOf(new Date(workout.changed_at))) }) }) : null
      ], workout.description, function () { return workout; }),
      actions
    ]);
  }
  // under its workout's buttons, one at a time
  function copyTo(workout, under) {
    var select = el('select', { class: 'form-select form-select-sm' }, C.mentees.map(function (m) { return el('option', { value: m.id, text: m.name }); }));
    var date = el('input', { type: 'date', class: 'form-control form-control-sm', value: today() });
    var other = main.querySelector('.training-copy'), box = el('div', { class: 'card card-body mt-2 training-copy' }, [
      el('h4', { class: 'h6', text: say('copy_to') + ': ' + workout.name }), select, date,
      el('div', { class: 'd-flex gap-2 mt-2' }, [
        button(say('copy'), function () {
          // a date cleared gives an undated copy, as the API takes one (review)
          return api('/workouts/' + workout.id + '/copy-to/' + select.value + (date.value ? '?date=' + date.value : ''), { method: 'POST', own: true }).then(list).catch(failed);
        }, 'btn-primary'),
        button(say('cancel'), function () { box.remove(); })
      ])
    ]);
    if (other) other.remove();
    under.after(keep(box));
    box.scrollIntoView({ block: 'nearest' });
  }
  // Plan (issue #813): the ways to add a workout, a tab each, a new one open on every visit; beside them -- under them on a
  // phone, a link leading there -- the member's list. Each is drawn anew by itself: what is typed in one stays
  function plan() {
    var ways = [['new', say('new_workout'), newWorkout], ['ready', say('ready'), readyList]]
      .concat(C.intervals || C.connect ? [['intervals', say('from_intervals'), fromIntervals]] : [], [['file', say('plan_tab'), planFile]]);
    var panels = ways.map(function (way, k) {
      return el('div', { id: 'training-panel-' + way[0], class: 'tab-pane' + (k ? '' : ' active'), role: 'tabpanel', 'aria-labelledby': 'training-tab-' + way[0] });
    });
    var tabs = ways.map(function (way, k) {
      return el('button', { id: 'training-tab-' + way[0], type: 'button', class: 'btn btn-outline-secondary' + (k ? '' : ' active'), role: 'tab', text: way[1],
        'data-bs-toggle': 'tab', 'data-bs-target': '#' + panels[k].id, on: { 'show.bs.tab': function () { unsay(failure()); if (k) way[2](panels[k]); } } });
    });
    clear(main).appendChild(el('div', { class: 'training-plan', 'aria-live': 'off' }, [ // read out whole, a list drawn anew would be too much: what comes of a press says so itself
      el('div', {}, [
        el('div', { class: 'btn-group btn-group-sm view-switcher training-tabs mb-2', role: 'tablist', 'aria-label': say('add_workout') }, tabs),
        el('a', { class: 'training-to-list', href: '#training-list', text: say('workouts_list') }),
        el('div', { class: 'tab-content' }, panels)
      ]),
      el('section', { id: 'training-list', 'aria-labelledby': 'training-list-name' }, [
        el('h2', { id: 'training-list-name', class: 'h5', text: say('workouts_list') }),
        el('div', { class: 'training-workouts' }, el('p', { class: 'text-body-secondary training-loading', text: say('loading') }))
      ])
    ]));
    if (window.bootstrap) tabs.forEach(function (tab) { bootstrap.Tab.getOrCreateInstance(tab); }); // the arrow keys go from one to the next
    newWorkout(panels[0]);
    return list();
  }
  var listed = 0;
  function list() {
    var mine = ++listed, before = failure();
    return api('/workouts?today=' + today()).then(function (workouts) {
      if (mine !== listed) return; // read again since
      var box = clear(main.querySelector('.training-workouts'));
      main.querySelector('.training-to-list').textContent = say('workouts_list') + ': ' + workouts.length;
      unsay(before);
      if (!workouts.length) box.appendChild(el('p', { class: 'text-body-secondary', text: say('no_workouts') }));
      [[say('dated'), workouts.filter(function (w) { return w.date; })], [say('undated'), workouts.filter(function (w) { return !w.date; })]].forEach(function (group) {
        if (!group[1].length) return;
        box.appendChild(el('h3', { class: 'h6 mt-3', text: group[0] }));
        box.appendChild(el('ul', { class: 'list-group' }, group[1].map(workoutRow)));
      });
      // where they are ridden is said nowhere else on the page (the maintainer, 2026-12-24); a mentor rides their own
      if (C.mine && workouts.length) box.appendChild(el('a', { class: 'training-ride d-inline-block py-2 mt-2', href: C.ride, text: say('ride_them') }));
    }).catch(function (error) { if (mine === listed) failed(error); });
  }
  // what a press has added, said where it was pressed, with the way to it in the list -- once the list has it: pressed
  // before, that way led nowhere
  function added(name, made) {
    return el('div', { class: 'alert alert-success py-2 px-3 my-2 training-added', role: 'status' }, [say('added') + ' ',
      made ? el('a', { class: 'alert-link', href: '#training-workout-' + made.id, text: made.name }) : name]);
  }
  // a new workout's editor; saved or cleared, it stands empty again, under the line that says what is saved
  function newWorkout(panel, said) {
    function anew(said) {
      newWorkout(panel, said);
      var tab = document.getElementById('training-tab-new');
      (said || tab).scrollIntoView({ block: 'nearest' });
      (said && said.querySelector('a') || tab).focus({ preventScroll: true });
    }
    var form = editor(null, false, function (made, name) {
      keep(form); // saved: nothing to ask about while the list is read
      return list().then(function () { anew(added(name, made)); });
    }, function () { if (fieldsOf(form) === form.dataset.drawn || window.confirm(say('unsaved'))) anew(); });
    clear(panel);
    if (said) panel.appendChild(said);
    panel.appendChild(form);
  }
  // a workout there is, or a ready one, in the editor in the whole plan's place: the plan waits under it as it stood, with
  // all that is typed there. ``read`` draws the list it is of anew; then the reader is back at it
  function overPlan(pressed, workout, ready, read) {
    var under = main.querySelector('.training-plan');
    function close(made) {
      var of = made || workout, row = of && document.getElementById('training-' + (ready ? 'ready-' : 'workout-') + of.id);
      var to = row ? row.querySelector('summary') : pressed;
      form.remove();
      under.hidden = false;
      to.scrollIntoView({ block: 'center' });
      to.focus({ preventScroll: true });
    }
    var form = editor(workout, ready, function (made) {
      keep(form); // saved: nothing to ask about while the list is read
      return read().then(function () { close(made); });
    }, function () { close(); });
    unsay(failure());
    under.hidden = true;
    main.insertBefore(form, under);
    form.scrollIntoView({ block: 'start' });
  }
  function planFile(panel) {
    if (panel.firstChild) return;
    var said = el('div', { 'aria-live': 'polite' });
    var load = button(say('plan_file'), function () { file.click(); }, 'btn-primary');
    var file = el('input', { type: 'file', accept: '.json,application/json', class: 'd-none', on: { change: function () { waits(load, takeFile(file, said)); } } });
    [el('p', { class: 'text-body-secondary', text: say('plan_file_why') }), load, file, said].forEach(function (one) { panel.appendChild(one); });
  }
  function takeFile(input, said) {
    var chosen = input.files[0];
    if (!chosen) return;
    input.value = ''; // the same file chosen again is a change again
    clear(said);
    return chosen.text().then(function (text) {
      var data;
      try { data = JSON.parse(text); } catch (error) { throw new Error(error.message); }
      return api('/workouts/import', { method: 'POST', body: data });
    }).then(function (made) {
      if (made) said.appendChild(el('div', { class: 'alert alert-success py-2 px-3 my-2', role: 'status', text: say('plan_file_taken', { n: made.length }) }));
      return list();
    }).catch(failed);
  }
  // a tab's list, read as the tab is opened; one on its way is not asked for again
  function reading(panel, path, own, draw) {
    if (panel.getAttribute('aria-busy') === 'true') return;
    panel.setAttribute('aria-busy', 'true');
    clear(panel).appendChild(el('p', { class: 'text-body-secondary', text: say('loading') }));
    api(path, { own: own }).then(draw).catch(function (error) { return unread(error); }).then(function (made) {
      panel.removeAttribute('aria-busy');
      clear(panel).appendChild(made);
    });
  }
  // read anew each time: planned there meanwhile, a workout is here too
  function fromIntervals(panel) {
    if (!C.intervals) return clear(panel).appendChild(el('p', {}, el('a', { href: C.connect, text: say('unconnected') })));
    reading(panel, '/intervals/workouts', false, function (planned) {
      if (!planned.length) return el('p', { class: 'text-body-secondary', text: say('none_yet') });
      function here(id) { return el('a', { class: 'btn btn-sm btn-link', href: '#training-workout-' + id, text: say('already_here') }); }
      return el('div', { class: 'card card-body' }, [el('h2', { class: 'h6', text: say('planned_intervals') })].concat(planned.map(function (row) {
        return el('div', { class: 'training-planned border-top py-1' }, [
          unfolding('planned-' + row.id, [el('strong', { text: row.name }), el('span', { class: 'text-body-secondary', text: inWords(row.date) })], '',
            function () { return api('/intervals/workouts/' + row.id).then(function (found) { return { about: found.description, steps: found.steps }; }); }),
          row.workout_id ? here(row.workout_id) : button(say('bring'), function (pressed) {
            return api('/intervals/fetch/' + row.id, { method: 'POST' }).then(function (made) {
              return list().then(function () {
                if (!made) return;
                var link = here(made.id);
                pressed.replaceWith(link);
                link.focus({ preventScroll: true });
              });
            }).catch(failed);
          })
        ]);
      })));
    });
  }

  // ready workouts: grouped, taken into the list, read once; the owner adds, changes, hides and shows them again (T031b) --
  // drawn ``again`` in the place of the list on the page, which stands till then: taken away first, it left the page
  // short, and the browser threw the owner to its foot or its top (review)
  function readyList(panel) {
    if (panel.querySelector('.training-ready')) return;
    reading(panel, READY, true, function (rows) { return readyBox(panel, rows); });
  }
  var READY = '/ready' + (C.edits_ready ? '?hidden=true' : '');
  function readyBox(panel, rows) {
    function again() { return api(READY, { own: true }).then(function (found) { box.replaceWith(readyBox(panel, found)); }).catch(failed); }
    var lang = document.documentElement.lang.slice(0, 2), box = el('div', { class: 'card card-body training-ready' });
    C.groups.forEach(function (group) {
      var mine = rows.filter(function (r) { return r.group === group[0]; });
      if (!mine.length) return;
      box.appendChild(el('h2', { class: 'h6 mt-2', text: group[1] }));
      mine.forEach(function (ready) {
        var name = ready.name[lang] || ready.name.en;
        var date = el('input', { type: 'date', class: 'form-control form-control-sm w-auto', value: '', 'aria-label': say('date') });
        var row = box.appendChild(el('div', { id: 'training-ready-' + ready.id, class: 'border-top py-2' + (ready.active ? '' : ' opacity-50') }, [
          unfolding('ready-' + ready.id, el('strong', { text: name }), ready.description[lang] || ready.description.en, function () { return ready; }),
          el('div', { class: 'd-flex flex-wrap gap-2 mt-1 align-items-center' }, [
            date,
            ready.active ? button(say('take'), function () {
              var query = '?lang=' + lang + (date.value ? '&date=' + date.value : '');
              return api('/ready/' + ready.id + '/take' + query, { method: 'POST' }).then(function (made) {
                date.value = ''; // it was for the workout taken
                return list().then(function () {
                  var said = row.querySelector('.training-added');
                  if (said) said.remove();
                  row.appendChild(added(name, made)).scrollIntoView({ block: 'nearest' });
                });
              }).catch(failed);
            }, 'btn-primary') : null,
            C.edits_ready ? button(say('edit'), function (pressed) { overPlan(pressed, ready, true, again); }) : null,
            C.edits_ready ? button(say(ready.active ? 'hide' : 'show'), function () {
              return api('/ready/' + ready.id + (ready.active ? '' : '/show'), { method: ready.active ? 'DELETE' : 'POST', own: true }).then(again).catch(failed);
            }) : null
          ])
        ]));
      });
    });
    if (C.edits_ready) box.appendChild(el('div', { class: 'mt-2' }, button(say('add_ready'), function (pressed) { overPlan(pressed, null, true, again); })));
    return keep(box);
  }

  // ------------------------------------------------------------ the editor
  function number(value) { return value === '' || value === null ? undefined : Number(value); }
  function field(label, input) { return el('label', { class: 'form-label small d-block mb-1' }, [label, input]); }
  function input(holder, key, attrs) {
    return el('input', Object.assign({ class: 'form-control form-control-sm', value: holder[key] === undefined ? '' : holder[key],
      on: { input: function (event) { var v = attrs && attrs.type === 'number' ? number(event.target.value) : event.target.value; if (v === undefined || v === '') delete holder[key]; else holder[key] = v; } } }, attrs || {}));
  }
  function select(holder, key, options, onChange) {
    return el('select', { class: 'form-select form-select-sm', on: { change: function (event) {
      if (event.target.value === '') delete holder[key]; else holder[key] = event.target.value;
      if (onChange) onChange();
    } } }, options.map(function (option) {
      return el('option', { value: option[0], selected: String(holder[key] === undefined ? '' : holder[key]) === option[0], text: option[1] });
    }));
  }
  // a range's top is no lower than its bottom and never without it: the browser says so at the field, as it says a limit
  function above(low, top) {
    var needed = low.required;
    function follow() { top.min = low.value || low.getAttribute('data-min'); low.required = needed || top.value !== ''; }
    low.setAttribute('data-min', low.min);
    low.addEventListener('input', follow);
    top.addEventListener('input', follow);
    follow();
    return top;
  }
  function range(holder, key, label, attrs) {
    var low = input(holder, key, Object.assign({ type: 'number' }, attrs));
    var top = input(holder, key + '_hi', Object.assign({ type: 'number' }, attrs, { required: false }));
    return el('div', { class: 'training-row' }, [field(label, low), field(say('up_to'), above(low, top))]);
  }
  function words(holder, key, label, languages) {
    if (!languages) return field(label, input(holder, key, { maxlength: key === 'text' ? 200 : 80 }));
    return el('div', {}, LANGUAGES.map(function (lang) { return field(label + ' (' + lang + ')', input(holder, key + '_' + lang, { maxlength: key === 'text' ? 200 : 80 })); }));
  }
  function hms(total) {
    var s = Math.round(total);
    return [Math.floor(s / 3600), Math.floor(s % 3600 / 60), s % 60].map(function (n, k) { return String(n).padStart(k ? 2 : 1, '0'); }).join(':');
  }
  // a time typed and shown as hours:minutes:seconds (the maintainer, 2026-12-28), kept in ``holder[key]`` in units of
  // ``unit`` seconds. A phone's digits bring no colon: they come in from the right, as on a timer, and the colons stand
  // where they belong; 90:00 becomes 1:30:00 once the field is left
  function time(holder, key, unit, least) {
    var fresh = false; // the first press takes the whole time: typed over, not into
    function digitsOf(text) { return text.replace(/\D/g, ''); }
    function typed() {
      fresh = false;
      var digits = digitsOf(box.value), after = digitsOf(box.value.slice(box.selectionStart)).length, wrong = '';
      if (digits) {
        box.value = digits.slice(-6).replace(/^0+/, '').padStart(5, '0').replace(/(\d\d)(\d\d)$/, ':$1:$2');
        // the caret keeps the digits it had after it, before a colon: a backspace takes a digit, never the colon alone
        for (var at = box.value.length; at && after; at--) if (box.value[at - 1] !== ':') after--;
        if (box.value[at - 1] === ':') at--;
        box.setSelectionRange(at, at);
        var total = box.value.split(':').reduce(function (sum, part) { return sum * 60 + Number(part); }, 0);
        holder[key] = total / unit;
        if (total < least || total > LONGEST_S) wrong = say('time_wrong', { least: hms(least), most: hms(LONGEST_S) });
      } else delete holder[key];
      box.setCustomValidity(wrong);
    }
    var box = el('input', { type: 'text', inputmode: 'numeric', autocomplete: 'off', class: 'form-control form-control-sm', required: true,
      placeholder: hms(0), value: key in holder ? hms(holder[key] * unit) : '', on: { input: typed,
        focus: function () { fresh = true; }, click: function () { if (fresh) box.select(); fresh = false; },
        keydown: function (event) { // Delete before a colon takes the digit after it: the colon would stand there again
          var at = box.selectionStart;
          if (event.key === 'Delete' && at === box.selectionEnd && box.value[at] === ':') box.setSelectionRange(at + 1, at + 1);
        },
        blur: function () { if (key in holder) box.value = hms(holder[key] * unit); } } }); // Safari sends no change: the script wrote the value
    return box;
  }
  function lengthOf(step, redraw) {
    var how = 'min' in step ? 'min' : 'dist_m' in step ? 'dist_m' : 'open';
    var kinds = [['min', say('time')]].concat(step.kind === 'ramp' ? [] : [['dist_m', say('distance')], ['open', say('open')]]);
    var chooser = el('select', { class: 'form-select form-select-sm', on: { change: function (event) {
      delete step.min; delete step.dist_m; delete step.open;
      if (event.target.value === 'open') step.open = true; else step[event.target.value] = event.target.value === 'min' ? 5 : 1000;
      settle(step, ['length', 'check'], event.target, redraw);
    } } }, kinds.map(function (k) { return el('option', { value: k[0], selected: k[0] === how, text: k[1] }); }));
    return el('div', { class: 'training-row' }, [field(say('length'), chooser),
      how === 'min' ? field(say('time_typed'), time(step, 'min', 60, 1)) : how === 'dist_m' ? field(say('distance_m'), input(step, 'dist_m', { type: 'number', min: 10, max: 200000, required: true })) : null]);
  }
  function target(holder, redraw, ranged) {
    var unit = 'pct' in holder ? 'pct' : 'w';
    var chooser = el('select', { class: 'form-select form-select-sm', on: { change: function (event) {
      var value = holder[unit], top = holder[unit + '_hi'];
      delete holder.w; delete holder.pct; delete holder.w_hi; delete holder.pct_hi;
      holder[event.target.value] = value; if (top !== undefined && ranged) holder[event.target.value + '_hi'] = top;
      redraw();
    } } }, [['w', say('watts')], ['pct', say('pct')]].map(function (k) { return el('option', { value: k[0], selected: k[0] === unit, text: k[1] }); }));
    var label = unit === 'w' ? say('watts') : say('pct');
    // a share of FTP may be a fraction (a plan file's, a .zwo's): no step of its own; watts are whole
    var grid = { type: 'number', min: 1, max: unit === 'pct' ? 300 : 3000, step: unit === 'pct' ? 'any' : 1 };
    var low = input(holder, unit, Object.assign({ required: true }, grid));
    return el('div', { class: 'training-row' }, [field(say('unit'), chooser), field(label, low),
      ranged ? field(say('up_to'), above(low, input(holder, unit + '_hi', grid))) : null]);
  }
  // what the member is to set or look over in a step the words made (FR-712-018), by step: said at the top of its card
  var marks = new Map();
  function marksOf(step) { return marks.get(step) || []; }
  function mark(step, what) { if (marksOf(step).indexOf(what) < 0) marks.set(step, marksOf(step).concat(what)); }
  function recount(control) { control.dispatchEvent(new Event('recount', { bubbles: true })); } // the field's own line counts the steps still marked
  function flat(steps) { return steps.reduce(function (all, step) { return all.concat(step, step.steps || []); }, []); }
  // what comes or goes above ``control`` as ``draw`` runs moves the page by as much: the control, or the one drawn in its
  // place, stays where it was
  function steady(control, draw, anew) {
    var same = main.getElementsByTagName(control.tagName), place = [].indexOf.call(same, control);
    var top = control.getBoundingClientRect().top;
    draw();
    var now = control.isConnected ? control : anew ? anew() : same[place];
    // to a place and not by a step: of a page grown shorter Safari went past the end (review)
    if (now) window.scrollTo({ top: now.getBoundingClientRect().top - top + window.scrollY, behavior: 'instant' });
  }
  // the member has set it, at ``control``: its line goes
  function settle(step, whats, control, redraw) {
    steady(control, function () {
      marks.set(step, marksOf(step).filter(function (one) { return whats.indexOf(one) < 0; }));
      recount(control);
      redraw();
    });
  }
  function stepCard(steps, index, redraw, languages, inBlock) {
    var step = steps[index];
    var kinds = ['power', 'ramp', 'free', 'gear'].concat(inBlock ? [] : ['repeat']);
    var kindSelect = select(step, 'kind', kinds.map(function (k) { return [k, say('kind_' + k)]; }), function () {
      var kind = step.kind, was = Object.assign({}, step);
      Object.keys(step).forEach(function (key) { delete step[key]; });
      Object.assign(step, fresh(kind));
      if (kind !== 'repeat' && !was.steps) {
        // its length, part, name, cadence and the rest stay: a step left free gets its power, not another step
        var length = ['min', 'dist_m', 'open'].filter(function (key) { return key in was && (kind !== 'ramp' || key === 'min'); })[0];
        if (length) { delete step.min; step[length] = was[length]; }
        if ('f' in was && was.cad === fresh('gear').cad && !('cad_hi' in was)) delete was.cad; // the gear's own, which nobody set
        Object.keys(was).forEach(function (key) { if (/^(cad|hr)(_hi)?$|^role$|^name|^cues$/.test(key)) step[key] = was[key]; });
      }
      settle(step, ['power', 'check'].concat(kind === 'ramp' || kind === 'repeat' ? ['length'] : []), kindSelect, redraw);
    });
    var body = [el('div', { class: 'training-row' }, [field(say('kind'), kindSelect)]),
      el('div', { class: 'd-flex flex-wrap gap-2 mb-2' }, [
        button(say('up'), function () { if (index) { steps.splice(index - 1, 0, steps.splice(index, 1)[0]); redraw(); } }),
        button(say('down'), function () { if (index + 1 < steps.length) { steps.splice(index + 1, 0, steps.splice(index, 1)[0]); redraw(); } }),
        button(say('remove'), function (pressed) { steps.splice(index, 1); recount(pressed); redraw(); }, 'btn-outline-danger')])];
    var notes = el('div', {});
    function drawNotes() {
      clear(notes);
      marksOf(step).forEach(function (what) { notes.appendChild(el('div', { class: 'alert alert-warning small py-1 px-2 mb-2', text: say('unsaid_' + what) })); });
    }
    drawNotes();
    body.unshift(notes);
    if (step.kind === 'repeat') {
      body.push(field(say('times'), input(step, 'times', { type: 'number', min: 2, max: 100, required: true })));
      var inner = el('div', { class: 'ms-3' });
      (function drawInner() {
        clear(inner);
        step.steps.forEach(function (_s, k) { inner.appendChild(stepCard(step.steps, k, drawInner, languages, true)); });
        inner.appendChild(button(say('add_step'), function () { step.steps.push(fresh('power')); drawInner(); }));
      }());
      body.push(inner);
    } else {
      body.push(lengthOf(step, redraw));
      if (step.kind === 'power') body.push(target(step, redraw, true));
      if (step.kind === 'ramp') { body.push(el('div', {}, [say('from'), target(step.from, redraw, false)])); body.push(el('div', {}, [say('to'), target(step.to, redraw, false)])); }
      if (step.kind === 'gear') body.push(el('div', { class: 'training-row' }, [field(say('chainring'), input(step, 'f', { type: 'number', min: 1, max: 3, required: true })), field(say('sprocket'), input(step, 'r', { type: 'number', min: 1, max: 15, required: true }))]));
      body.push(range(step, 'cad', say('cadence'), { min: 20, max: 200, required: step.kind === 'gear' }));
      body.push(range(step, 'hr', say('heart_rate'), { min: 20, max: 250 }));
      body.push(field(say('part'), select(step, 'role', [['', say('part_none')]].concat(PARTS.map(function (p) { return [p, say(p)]; })))));
      body.push(words(step, 'name', say('step_name'), languages));
      step.cues = step.cues || [];
      var cues = el('div', {});
      (function drawCues() {
        clear(cues);
        cues.appendChild(el('div', { class: 'small fw-semibold', text: say('cues') }));
        step.cues.forEach(function (cue, k) {
          cues.appendChild(el('div', { class: 'training-row' }, [field(say('cue_at'), time(cue, 'at_s', 1, 0)), words(cue, 'text', say('words'), languages),
            button(say('remove'), function () { // as a field typed in: the step's note may have been of this cue
              step.cues.splice(k, 1); drawCues(); cues.dispatchEvent(new Event('input', { bubbles: true }));
            }, 'btn-outline-danger')]));
        });
        cues.appendChild(button(say('add_cue'), function () { step.cues.push({ at_s: 0 }); drawCues(); }));
      }());
      body.push(cues);
    }
    var card = el('fieldset', { class: 'border rounded p-2 mb-2' }, body);
    card.addEventListener('input', function (event) { // a field of this step's own: the member has looked it over
      if (event.target.closest('fieldset') === card && marksOf(step).indexOf('check') >= 0) settle(step, ['check'], event.target, drawNotes);
    });
    return card;
  }
  function fresh(kind) {
    return { power: { kind: 'power', min: 5, w: 150 }, ramp: { kind: 'ramp', min: 10, from: { pct: 50 }, to: { pct: 75 } },
      free: { kind: 'free', min: 5 }, gear: { kind: 'gear', min: 5, f: 1, r: 3, cad: 85 },
      repeat: { kind: 'repeat', times: 3, steps: [{ kind: 'power', min: 3, pct: 105 }, { kind: 'power', min: 2, pct: 55 }] } }[kind];
  }
  function tidy(steps) {
    // a cue left empty -- no words in any language -- or a list of none is no step's: dropped before saving (review)
    function said(cue) { return ['text', 'text_ru', 'text_kk', 'text_en'].some(function (key) { return (cue[key] || '').trim(); }); }
    return steps.map(function (step) {
      var out = JSON.parse(JSON.stringify(step));
      if (out.steps) out.steps = tidy(out.steps);
      if (out.cues) out.cues = out.cues.filter(said);
      if (out.cues && !out.cues.length) delete out.cues;
      return out;
    });
  }
  // a step's own figures and words, in whatever order they came, its length in whole seconds and its words with no spare
  // spaces ("Spin " of a phone's keyboard) as the site keeps them; a block's, without the steps in it; ``withSteps``,
  // with them
  function own(step) {
    return JSON.stringify(step, function (key, value) {
      if (key === 'steps') return key;
      if (key === 'min') return Math.round(value * 60);
      if (typeof value === 'string') return value.trim().replace(/\s+/g, ' ');
      if (!value || typeof value !== 'object' || Array.isArray(value)) return value;
      return Object.keys(value).sort().reduce(function (out, one) { out[one] = value[one]; return out; }, {});
    });
  }
  function withSteps(step) { return [own(step)].concat((step.steps || []).map(own)).join(); }
  // the field that fills the steps in from the member's words (FR-712-018), and the date from the day they name: all
  // lands in the editor, nothing is saved. ``hold`` keeps the steps and the save as they are while the answer is awaited
  function askBox(draft, workout, name, date, drawSteps, hold) {
    var untouched = JSON.stringify(tidy([fresh('power')])); // a new workout's first step is the editor's, not theirs
    var at = 'training-ask' + (workout ? '-' + workout.id : ''); // a new workout's editor may wait under it
    var sent = '', given = '', dated = '', filling = null; // the day the last answer set; what the line under the field says of it, null: something else
    var text = el('textarea', { class: 'form-control form-control-sm', rows: 3, maxlength: C.words_max, placeholder: say(workout ? 'ask_change_example' : 'ask_example'), 'aria-describedby': at + '-hint ' + at + '-answer' });
    var answer = el('div', { id: at + '-answer', 'aria-live': 'polite' }), undo = el('div', {});
    function tell(look, message) {
      filling = null;
      clear(answer).appendChild(el('div', { class: 'alert alert-' + look + ' py-2 px-3 mt-2 mb-0', role: look === 'danger' ? 'alert' : 'status', text: message }));
    }
    var fields = { name: name, date: date }, did = {}; // what of them the words that changed the steps last have set, till it is changed
    function set(what, value) {
      if (draft[what] !== value) did[what] = '';
      fields[what].value = draft[what] = value;
    }
    // what must not move as the line under the field comes: what the member is at, or, with the line out of sight above
    // -- behind the site's menu, too -- and nothing below it in hand, all that is there
    function held() {
      var at = document.activeElement, menu = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0;
      return (at === document.body || at === text) && answer.getBoundingClientRect().bottom < menu ? name : at;
    }
    function filled() {
      var now = flat(draft.steps).filter(function (step) { return marksOf(step).length; }).length;
      var day = dated && draft.date === dated ? ' ' + say('ask_dated', { day: inWords(dated) }) : '';
      var words = say('ask_done') + day + (now ? ' ' + say('ask_marked', { n: now }) : '');
      if (words === filling) return; // a screen reader reads the line out each time it is drawn
      tell(now ? 'warning' : 'success', words);
      filling = words;
    }
    function again() { if (filling !== null) filled(); }
    name.addEventListener('input', function () { did.name = ''; });
    date.addEventListener('input', function () { did.date = ''; steady(date, again); }); // the line says the words' day no longer
    // the former steps stay a press away until an answer changes them again, whatever is said of the presses between
    // (review). The press takes back what its own answer did and no more: ``its`` is the name and the date that one set
    function offerUndo(before, its) {
      var as = JSON.stringify(tidy(draft.steps));
      did = its;
      clear(undo).appendChild(el('div', { class: 'mt-2' }, button(say('ask_undo'), function () {
        if (JSON.stringify(tidy(draft.steps)) !== as && !window.confirm(say('ask_undo_sure'))) return;
        draft.steps = before.steps;
        if (did.name) { set('name', before.name); given = before.given; }
        if (did.date) set('date', before.date);
        drawSteps();
        clear(undo);
        tell('success', say('ask_undone'));
        ask.focus();
      })));
    }
    var ask = button(say('ask_fill'), function () {
      if (!text.value.trim()) { tell('danger', say('ask_empty')); text.focus(); return; }
      var mine = tidy(draft.steps), words = text.value;
      if (!workout && JSON.stringify(mine) === untouched) mine = [];
      hold(undo.inert = ask.disabled = true);
      tell('info', say('ask_filling')); // the button alone does not show it: a disabled one is hardly seen in some skins
      api('/workouts/from-words', { method: 'POST', own: true, read: true, body: { text: words, steps: mine, today: today() } }).then(function (made) {
        var before = { steps: draft.steps, name: draft.name || '', given: given, date: draft.date || '' }, was = flat(draft.steps), asked = flat(mine);
        var at = [], changed = mine.map(withSteps).join() !== made.steps.map(withSteps).join(); // where each step was
        sent = words;
        // one that came back as it was is as little set or looked over as before
        [withSteps, own].forEach(function (as) { // a block with the steps it had brings their notes, too; then each by itself
          flat(made.steps).forEach(function (step, i, all) {
            if (at[i] >= 0 || as === withSteps && !step.steps) return;
            function is(one) { return one && as(one) === as(step); }
            var next = i ? at[i - 1] + 1 : 0; // of two alike, the one after the last found, or in the same place, comes first
            var k = is(asked[next]) ? next : all.length === asked.length && is(asked[i]) ? i : asked.findIndex(is);
            if (k < 0) { if (as === own) at[i] = next; return; }
            for (var j = as === own ? 0 : step.steps.length; j >= 0; j--) {
              marksOf(was[k + j]).forEach(mark.bind(null, all[i + j]));
              at[i + j] = k + j;
              asked[k + j] = null;
            }
          });
        });
        draft.steps = made.steps;
        made.missing.forEach(function (one) {
          var step = made.steps[one.step[0]];
          mark(one.step.length > 1 ? step.steps[one.step[1]] : step, one.what);
        });
        // the name is the member's as soon as they type one, while the answer is awaited too
        var named = !before.name.trim() || before.name === given ? made.name : '';
        if (named) set('name', given = named);
        dated = made.date || '';
        if (dated) set('date', dated); // over one typed before, too: the words say it
        steady(held(), function () {
          drawSteps();
          filled();
          if (changed) offerUndo(before, { name: named, date: dated }); // "put it back", say, changes nothing: the former steps stay a press away
        });
      }).catch(function (error) {
        // a refusal is the site's own whole sentence; a connection lost, a sign-in gone are said as everywhere here
        var whole = [422, 429, 503].indexOf(error.status) >= 0 && error.message !== String(error.status);
        steady(held(), function () { tell('danger', whole ? error.message : say('failed', { why: error.message })); });
      }).then(function () {
        hold(undo.inert = ask.disabled = false);
        // a disabled button drops the focus; the member may be far below by now, among the steps
        if (document.activeElement === document.body) ask.focus({ preventScroll: true });
      });
    });
    text.addEventListener('input', function () { // a paste is cut at the field's length without a word
      if (text.value.length >= C.words_max) tell('warning', say('ask_full', { n: C.words_max }));
    });
    return {
      box: el('div', { class: 'training-ask border rounded p-2 mb-3' }, [field(say('ask_label'), text),
        el('div', { id: at + '-hint', class: 'form-text mt-0 mb-2', text: say('ask_hint') }), ask, answer, undo]),
      unsent: function () { return text.value.trim() && text.value !== sent; },
      recount: again
    };
  }
  // a member's workout, or -- ready -- one of the site's ready workouts (the owner's). ``done`` is told what was saved, and
  // its name, which an answer cut off does not bring; ``back`` is the button beside "Save": "Clear" of a new workout, whose
  // editor stands on the page, else "Cancel"
  function editor(workout, ready, done, back) {
    var draft = workout ? JSON.parse(JSON.stringify(workout)) : (ready ? { group: C.groups[0][0], name: { ru: '', kk: '', en: '' }, description: { ru: '', kk: '', en: '' }, steps: [fresh('power')], test_rule: '' } : { name: '', description: '', date: '', steps: [fresh('power')] });
    var stepsBox = el('div', { 'aria-live': 'off' }); // drawn anew at every change: the page's live region would read it all
    function drawSteps() {
      clear(stepsBox);
      draft.steps.forEach(function (_s, k) { stepsBox.appendChild(stepCard(draft.steps, k, drawSteps, ready, false)); });
      stepsBox.appendChild(el('div', { class: 'training-row' }, [button(say('add_step'), function () { draft.steps.push(fresh('power')); drawSteps(); }), button(say('add_block'), function () { draft.steps.push(fresh('repeat')); drawSteps(); })]));
    }
    drawSteps();
    var name = ready ? null : input(draft, 'name', { maxlength: 120, required: true, pattern: '.*\\S.*' });
    var date = ready ? null : input(draft, 'date', { type: 'date' });
    var head = ready ? [
      field(say('group'), select(draft, 'group', C.groups)),
      field(say('test_rule'), select(draft, 'test_rule', [['', say('no_test')]].concat(C.test_rules))),
      el('div', {}, LANGUAGES.map(function (lang) { return field(say('name') + ' (' + lang + ')', input(draft.name, lang, { maxlength: 120, required: true })); })),
      el('div', {}, LANGUAGES.map(function (lang) { return field(say('description') + ' (' + lang + ')', el('textarea', { class: 'form-control form-control-sm', rows: 2, on: { input: function (e) { draft.description[lang] = e.target.value; } } }, draft.description[lang] || '')); }))
    ] : [
      field(say('name'), name),
      field(say('date'), date),
      field(say('description'), el('textarea', { class: 'form-control form-control-sm', rows: 3, maxlength: 5000, on: { input: function (e) { draft.description = e.target.value; } } }, draft.description || ''))
    ];
    var save = el('button', { type: 'submit', class: 'btn btn-primary', text: say('save') });
    var ask = ready || !C.words_max ? null : askBox(draft, workout, name, date, drawSteps, function (on) { stepsBox.inert = save.disabled = on; });
    var form = el('form', { class: 'card card-body mb-3 training-editor', on: { recount: function () { if (ask) ask.recount(); }, submit: function (event) {
      event.preventDefault();
      if (ask && ask.unsent() && !window.confirm(say('ask_unsent'))) return;
      var body = ready ? { group: draft.group, name: draft.name, description: draft.description, steps: tidy(draft.steps), test_rule: draft.test_rule || '', order: draft.order || 0 }
        : { name: draft.name, description: draft.description || '', date: draft.date || null, steps: tidy(draft.steps) };
      var path = ready ? '/ready' + (workout ? '/' + workout.id : '') : '/workouts' + (workout ? '/' + workout.id : '');
      waits(save, api(path, { method: workout ? 'PUT' : 'POST', body: body, own: !!ready }).then(function (made) { return done(made || workout, draft.name); }).catch(failed));
    } } }, [ask && ask.box].concat(head, [el('h2', { class: 'h6 mt-2', text: say('steps') }), stepsBox,
      el('div', { class: 'd-flex gap-2 mt-2' }, [save, button(say(workout || ready ? 'cancel' : 'clear'), function () { back(); })])]));
    return keep(form);
  }

  // --------------------------------------------- the days of Progress and Records
  // a period goes on to the reader's own today, as the statistics' do (stats/report.py), but for the two days they chose;
  // nothing is cut off there: east of the reader a member's rides and weight are a day ahead
  var LASTS = { week: 7, month: 30, quarter: 90, year: 365 };
  function spanOf(chosen) {
    if (chosen.period === 'custom') return [chosen.since, chosen.until];
    if (chosen.period === 'all') return ['', ''];
    var first = new Date();
    if (chosen.period === 'ytd') first.setMonth(0, 1); else first.setDate(first.getDate() - LASTS[chosen.period] + 1);
    return [dayOf(first), ''];
  }
  function daysOf(chosen) {
    var span = spanOf(chosen);
    return (span[0] && '?since=' + span[0]) + (span[1] && '&until=' + span[1]);
  }
  // Progress or Records (issue #813): the period over them and, under it, what ``draw`` makes of what ``read`` gives for its
  // days. Another period reads those numbers alone anew: the control stays as it stands, the old numbers wait greyed for the
  // new ones, and the choice is kept once they are here. Gives what reads them again after a change -- the page held still by
  // ``anchor()``, which finds the control pressed, or the one now in its place; with neither, by the period over the numbers.
  // The keyboard goes on from there too, or from ``onward()``
  function board(read, draw) {
    var shown = { period: D.period, since: D.since, until: D.until }, asked = shown, turn = 0;
    var data = el('div', { class: 'training-data' }, el('p', { class: 'text-body-secondary training-loading', text: say('loading') }));
    var period = el('select', { class: 'form-select', autocomplete: 'off', on: { change: function () {
      // the days to begin with are those looked at, of the whole history its last three months
      var span = spanOf(asked.period === 'all' ? { period: 'quarter' } : asked);
      choose(period.value === 'custom' ? { period: 'custom', since: span[0], until: span[1] || today() } : { period: period.value });
    } } }, C.periods.map(function (one) { return el('option', { value: one[0], text: one[1] }); }));
    // a year half typed is before the first day there can be: nothing is asked for it
    var ends = ['since', 'until'].map(function (key) {
      return el('input', { type: 'date', class: 'form-control', min: '1990-01-01', max: '2100-12-31', autocomplete: 'off', 'aria-describedby': 'training-days', on: { change: function () {
        choose({ period: 'custom', since: ends[0].value, until: ends[1].value });
      } } });
    });
    var typed = ends.map(function (end, k) { return el('label', { class: 'form-label mb-0' }, [say(k ? 'until' : 'since'), end]); });
    var line = el('p', { id: 'training-days', class: 'small mb-3', 'aria-live': 'polite' });
    function put(chosen) {
      var span = spanOf(chosen), custom = chosen.period === 'custom';
      period.value = chosen.period;
      typed.forEach(function (label, k) { label.hidden = !custom; if (custom && ends[k].value !== span[k]) ends[k].value = span[k]; });
      tell(custom || !span[0] ? '' : inFigures(span[0]) + ' \u2013 ' + inFigures(today()));
    }
    function tell(text, wrong) {
      line.textContent = text || '\u00a0'; // the line holds its place
      line.className = 'small mb-3 ' + (wrong ? 'text-danger' : 'text-body-secondary');
    }
    function choose(chosen) {
      if (!mayGo()) return put(asked);
      if (chosen.period === 'custom') {
        var wrong = !chosen.since || !chosen.until ? 'both_days' : chosen.since > chosen.until ? 'days_reversed' : '';
        if (wrong || ends.some(function (end) { return !typed[0].hidden && !end.validity.valid; })) {
          if (typed[0].hidden) put(chosen);
          return tell(wrong && say(wrong), true);
        }
      }
      put(asked = chosen);
      if (data.dataset.drawn) data.inert = true;
      else like(shown = chosen); // no numbers here yet to wait greyed, nor days of theirs to go back to
      renew().catch(failed);
    }
    function renew(anchor, onward) {
      var mine = ++turn, days = asked, before = failure();
      letGo(); // what was typed is saved by now, or given up
      return read(daysOf(days)).then(function (found) {
        if (mine !== turn) return; // asked for again since
        if (days !== shown) like(shown = days);
        unsay(before);
        // drawn again they are not read out whole: the days are, over them, and where the keyboard goes on from (review)
        var made = el('div', { class: 'training-data', 'aria-live': mine > 1 && 'off' });
        draw(made, found, renew);
        // whole, off the page, and shown in one step: drawn piece by piece, Chromium threw a mentor up the page (review)
        function swap() { data.replaceWith(made); undraw(data); data = keep(made); }
        if (mine === 1) return swap(); // the first: the browser puts a reader who comes back where they were
        // held still all the same: Safari lays an open table out with no height at first and goes up to the end of what is left
        steady(anchor && anchor() || period, swap, anchor);
        var now = anchor && document.activeElement === document.body && (onward || anchor)(); // the pressed one is gone
        if (now) now.focus({ preventScroll: true });
      }, function (error) {
        if (mine !== turn) return;
        data.inert = false;
        put(asked = shown);
        throw error;
      });
    }
    clear(main).appendChild(el('div', { class: 'training-period d-flex flex-wrap align-items-end gap-2 mb-1' }, [el('label', { class: 'form-label mb-0' }, [say('period'), period])].concat(typed)));
    main.appendChild(line);
    main.appendChild(data);
    put(shown);
    // as the history is here: the old numbers wait greyed, nothing typed into what goes, ``go``, its button, stays where it is
    // in sight under them -- not yet there, before the first numbers, it took the page to its foot --, and the keyboard in
    // the section it was in (review)
    redraw = function (go) {
      var there = go.offsetParent, at = document.activeElement, inside = data.contains(at) && at.closest('[data-fold]');
      data.inert = true;
      return renew(function () { return there && go.getBoundingClientRect().top < window.innerHeight && go; },
        inside && function () { return data.querySelector('[data-fold="' + inside.dataset.fold + '"] > summary'); });
    };
    return renew;
  }

  // ------------------------------------------------------------- Progress
  function skin(name) { return getComputedStyle(document.body).getPropertyValue(name).trim(); }
  if (window.Chart) {
    Chart.defaults.color = skin('--bs-body-color'); // its own grey is lost on a dark skin
    Chart.defaults.locale = NUMBERS;
  }
  // Chart.js holds on to a chart till it is told to let it go: every period chosen left the last one's behind (review)
  function undraw(box) {
    if (window.Chart) box.querySelectorAll('canvas').forEach(function (canvas) { var was = Chart.getChart(canvas); if (was) was.destroy(); });
    return box;
  }
  // a part with nothing in it yet says what will fill it (FR-712-073), one of chosen days that they are what is empty
  function nothing(empty, always) {
    var ofDays = always || D.period === 'all' ? [] : [say('empty_period')];
    return el('p', { class: 'text-body-secondary', text: ofDays.concat(empty ? say(empty) : []).join(' ') });
  }
  // a chart and, folded under it, the same numbers as a table (FR-712-072), or the ``whole`` one they are of; with no
  // number at all -- watts per kilogram without a weight --, words, not an empty frame over a head without rows
  function chart(key, points, names, empty, whole) {
    if (!points.some(function (p) { return p.slice(1).some(function (v) { return v !== null && v !== undefined; }); })) return nothing(empty);
    points = points.map(function (p) { return [inFigures(p[0])].concat(p.slice(1)); });
    var holder = el('div', {});
    if (points.length > 1 && window.Chart) {
      var canvas = el('canvas', { role: 'img', 'aria-label': names.join(', ') });
      holder.appendChild(el('div', { class: 'training-chart mb-2' }, canvas));
      // told apart by more than colour: solid, dashed, dotted
      var looks = [[skin('--bs-link-color'), []], [skin('--bs-secondary-color'), [6, 4]], [skin('--bs-secondary-color'), [2, 3]]];
      new Chart(canvas, { type: 'line', data: { labels: points.map(function (p) { return p[0]; }), datasets: names.map(function (name, k) {
        return { label: name, data: points.map(function (p) { return p[k + 1]; }), borderColor: looks[k % 3][0], borderDash: looks[k % 3][1], backgroundColor: 'transparent', borderWidth: 2, pointRadius: 2, spanGaps: true };
      }) }, options: { maintainAspectRatio: false, animation: false, interaction: { mode: 'index', intersect: false }, plugins: { legend: { display: names.length > 1 } } } });
    }
    holder.appendChild(fold(key + '_table', say('as_table'), whole || table([say('day')].concat(names), points.map(function (p) {
      return p.map(function (v, k) { return k ? (v === null || v === undefined ? '' : figure(v)) : v; });
    }))));
    return holder;
  }
  function progress() {
    var read = null; // what the week's read from intervals.icu says, once
    var renew = board(function (days) {
      return synced.then(function () { // whatever the days: drawn once, not again under the reader's hands as the week comes (review)
        // the member's own entries, each to delete when it was a mistake (FR-712-050, review)
        return Promise.all([api('/progress' + days), api('/ftp'), api('/threshold-hr'), api('/weight')]);
      });
    }, function (box, found, renew) {
      if (read && read.came) box.appendChild(el('div', { class: 'alert alert-success', role: 'status', text: say('week_read', { came: read.came }) }));
      // a read that went well answers its failures as an empty list: nothing to say then (review)
      if (read && read.failed && read.failed.length) box.appendChild(el('div', { class: 'alert alert-warning', role: 'status', text: say('failed', { why: read.failed.join('; ') }) }));
      read = null;
      ftpPart(box, found[0], found[1], renew);
      thresholdPart(box, found[0], found[2]);
      weightPart(box, found[0], found[3], renew);
      volumePart(box, found[0]);
      if (past && past.hidden) { main.appendChild(past); past.hidden = false; } // under the numbers, not drawn anew with them
    });
    // the week's read from intervals.icu: asked a moment ago (429) it says nothing, failed it says why -- either way the
    // rest of Progress is drawn (review)
    var synced = (C.intervals ? api('/sync/week', { method: 'POST' }).catch(function (error) { return error.status === 429 ? null : { failed: [error.message] }; }) : Promise.resolve(null))
      .then(function (said) { read = said; });
    return renew();
  }
  // the FTP the ride uses and the one waiting, whatever the days; under them the days' own, and those per kilogram
  function ftpPart(all, p, ftp, renew) {
    var box = section(all, 'ftp', say('ftp'));
    box.appendChild(el('p', { class: 'training-ftp', tabindex: '-1', text: ftp.reference ? say('ftp_now', { w: ftp.reference }) : say('no_ftp') }));
    if (ftp.waiting) box.appendChild(el('div', { class: 'd-flex gap-2 align-items-center mb-2' }, [
      el('span', { text: say('waiting', { w: ftp.waiting.watts }) + ' (' + say('kind_' + ftp.waiting.kind) + ', ' + inFigures(ftp.waiting.day) + ')' }),
      button(say('accept'), function () { return api('/ftp/' + ftp.waiting.id + '/accept', { method: 'POST' }).then(function () { return renew(function () { return main.querySelector('.training-ftp'); }); }).catch(failed); }, 'btn-primary')
    ]));
    var estimates = p.ftp.filter(function (v) { return v.kind === 'estimate'; });
    var accepted = p.ftp.filter(function (v) { return v.kind === 'accepted'; });
    // another service's FTP, as a point beside them where the site shows it (FR-712-042)
    var services = p.ftp.filter(function (v) { return v.kind === 'service'; });
    var days = Array.from(new Set(estimates.concat(accepted, services).map(function (v) { return v.day; }))).sort();
    function on(list, day, key) { var hit = list.filter(function (v) { return v.day === day; }).pop(); return hit ? hit[key] : null; }
    var withServices = services.length ? [say('kind_service') + ', ' + say('w')] : [];
    if (days.length) box.appendChild(chart('ftp', days.map(function (d) { return [d, on(estimates, d, 'watts'), on(accepted, d, 'watts')].concat(services.length ? [on(services, d, 'watts')] : []); }), [say('kind_estimate') + ', ' + say('w'), say('kind_accepted') + ', ' + say('w')].concat(withServices)));
    else if (ftp.history.length && D.period !== 'all') box.appendChild(nothing());
    section(all, 'w_per_kg', say('w_per_kg')).appendChild(chart('w_per_kg', days.map(function (d) { return [d, on(estimates, d, 'w_per_kg'), on(accepted, d, 'w_per_kg')]; }), [say('kind_estimate'), say('kind_accepted')], 'empty_w_per_kg'));
  }
  // the threshold heart rate and its zones as they are now; under them the days' own
  function thresholdPart(box, p, all) {
    box = section(box, 'threshold', say('threshold'));
    if (!all.length) { box.appendChild(nothing('empty_threshold', true)); return; }
    var last = all[all.length - 1];
    box.appendChild(el('p', { text: last.bpm + ' ' + say('bpm') + ' (' + inFigures(last.day) + ')' }));
    // a zone runs from its start to below the next one's: no beat in two zones (review)
    box.appendChild(table([say('zones'), say('bpm')], last.zones.map(function (z, k) { return [say('zone', { n: k + 1 }), z[0] === null ? '<' + z[1] : z[1] === null ? z[0] + '+' : z[0] + '\u2013' + (z[1] - 1)]; })));
    box.appendChild(chart('threshold', p.threshold_hr.map(function (v) { return [v.day, v.value]; }), [say('threshold')]));
  }
  // the weight: the member types it, or their mentor
  function weightPart(box, p, entries, renew) {
    box = section(box, 'weight', say('weight'));
    function typed() { return main.querySelector('.training-data form button'); }
    function log(kg, day) { return api('/weight', { method: 'POST', body: { kg: kg, day: day } }).then(function () { return renew(typed); }).catch(failed); }
    // nothing logged yet: the ride's kept weight, for one press of the member's (FR-712-051); with none kept, typed
    if (C.mine && !entries.length && p.ride_kg !== null) box.appendChild(el('div', { class: 'd-flex flex-wrap gap-2 align-items-center mb-2' }, [
      el('span', { text: say('weight_confirm', { kg: figure(p.ride_kg) }) }),
      button(say('weight_yes'), function () { return log(p.ride_kg, today()); }, 'btn-primary')
    ]));
    var kg = el('input', { type: 'number', step: '0.1', min: 10, max: 160, inputmode: 'decimal', class: 'form-control form-control-sm', required: true });
    var day = el('input', { type: 'date', class: 'form-control form-control-sm', value: today(), max: today(), required: true });
    var add = el('button', { type: 'submit', class: 'btn btn-sm btn-primary mb-1', text: say('add') });
    box.appendChild(el('form', { class: 'd-flex gap-2 mb-2 align-items-end', on: { submit: function (event) {
      event.preventDefault();
      waits(add, log(Number(kg.value), day.value));
    } } }, [field(say('weight') + ', ' + say('kg'), kg), field(say('day'), day), add]));
    box.appendChild(chart('weight', p.weight.map(function (v) { return [v.day, v.value]; }), [say('weight') + ', ' + say('kg')], 'empty_weight'));
    var span = spanOf(D);
    entries = entries.filter(function (entry) { return (!span[0] || entry.day >= span[0]) && (!span[1] || entry.day <= span[1]); });
    // a delete asks first, as a workout's does
    if (entries.length) box.appendChild(fold('weight_entries', say('weight_entries'),
      table([say('day'), say('weight') + ', ' + say('kg'), ''], entries.sort(function (a, b) { return a.day < b.day ? 1 : -1; }).map(function (entry, k) {
        // the next one's button in the place of the deleted one's; of the last, the one before it
        function left() { var all = main.querySelectorAll('[data-fold="weight_entries"] button'); return all[k] || all[k - 1] || typed(); }
        return [inFigures(entry.day), figure(entry.kg), button(say('delete'), function () {
          if (!window.confirm(say('confirm_delete_weight', { day: inFigures(entry.day) }))) return;
          return api('/weight/' + entry.id, { method: 'DELETE' }).then(function () { return renew(left); }).catch(failed);
        }, 'btn-outline-danger')];
      }))));
  }
  // the volume by weeks; over more than a year, by months (issue #813): five years of weeks were a table of 260 rows
  function volumePart(box, p) {
    var weeks = p.weeks, long = weeks.length && new Date(weeks[weeks.length - 1].week) - new Date(weeks[0].week) > 366 * 864e5;
    var by = long ? 'month' : 'week', rows = long ? p.months.map(function (m) { return Object.assign({}, m, { month: m.month.slice(0, 7) }); }) : weeks;
    // hours alone on the chart: kilometres on the same axis flattened them; every sum is in the table
    section(box, 'volume', say(long ? 'volume_months' : 'volume')).appendChild(chart('volume', rows.map(function (w) { return [w[by], w.hours]; }), [say('hours')], 'empty_volume',
      table([say(by), say('rides'), say('hours'), say('km'), say('climb'), say('kcal')], rows.slice().reverse().map(function (w) {
        return [inFigures(w[by]), String(w.rides), figure(w.hours), figure(w.km), figure(w.climb_m), w.kcal + (w.estimate ? ' (' + say('estimate') + ')' : '')];
      }))));
  }
  // The whole history, a year at a time, newest first, until intervals.icu has nothing older (FR-712-060): over the parts
  // until it is here, then at the foot of Progress (training/views.py). What came is said in the line that says what it is
  // for: over the parts, a line more with every year moved the page under its reader. A year read within the hour is told
  // at once, so pressed again, or gone on with in another part, it starts where it was
  if (past) (function () {
    // whose rides are read and for whom: another account signed in in the same tab goes on with nothing of theirs (review)
    var line = past.querySelector('p'), go = past.querySelector('button'), left = 'training-history-' + [C.me, C.intervals].join('-');
    function read() {
      var newest = new Date().getFullYear(), year = newest, came = 0, already = 0, asked = false, before = failure();
      sessionStorage.setItem(left, '1');
      return (function next() {
        return api('/sync/year/' + year, { method: 'POST', read: true }).then(function (found) {
          came += found.came;
          already += found.already;
          asked = asked || !found.kept;
          line.style.minHeight = line.getBoundingClientRect().height + 'px'; // a shorter text moves nothing under it
          line.textContent = !found.older && !asked ? say('history_kept') : [found.older ? '' : say('history_done'), found.older || came + already ? say('history_year', { year: year < newest ? year + ' \u2013 ' + newest : year, came: came, already: already }) : ''].join(' ').trim();
          year -= 1;
          if (found.older) return next();
          sessionStorage.removeItem(left);
          unsay(before);
          // the numbers it was read for, unless something is being filled in among them
          if (redraw && !filled()) return redraw(go);
        }, function (error) {
          if (error.status !== 423) throw error;
          return new Promise(function (on) { setTimeout(on, 2000); }).then(next); // it is being read for the part left
        });
      }()).catch(function (error) {
        // no answer at all: no connection, or another part opened, which breaks the year's request off -- Safari before it
        // tells the page it is left (review). The run goes on by itself in the next part with its button
        if (error.status) sessionStorage.removeItem(left);
        failed(error);
      });
    }
    go.addEventListener('click', function () { waits(go, read()); });
    if (sessionStorage.getItem(left)) go.click();
    // a page kept and come back to: the run Safari broke off as it was left goes on (review)
    window.addEventListener('pageshow', function (event) {
      if (!event.persisted || go.disabled || !sessionStorage.getItem(left)) return;
      unsay(failure());
      go.click();
    });
  }());

  // -------------------------------------------------------------- Records
  function seconds(s) { return s < 60 ? say('len_s', { seconds: s }) : s < 3600 ? say('len_min', { minutes: s / 60 }) : say('len_h', { hours: s / 3600 }); }
  function clock(total) { return hms(total).replace(/^0:0?/, ''); } // a ride's: 32:13, from an hour on 1:02:13
  // what a record is of, and when it was set under it, small: a column of its own put a phone's last one out of sight
  // (#778 review), and this first column is wide enough for both
  function setAt(what, iso) { return [what, el('div', { class: 'small text-body-secondary', text: atTime(iso) })]; }
  // a ride as its power is judged by (FR-712-083): where and when it was, how long, how high and how hard, its pages at the
  // services and, pressed, its power counted no more or again
  function rideCard(ride, count) {
    function link(url, text) { return url ? el('a', { href: url, class: 'fw-semibold text-nowrap', target: '_blank', rel: 'noopener', text: text }) : null; }
    var facts = [ride.kind.toLowerCase(), clock(ride.duration_s), figure(Math.round(ride.distance_m / 100) / 10) + ' ' + say('unit_km'),
      ride.climb_m ? say('ride_climb', { n: ride.climb_m }) : '', ride.avg_power_w ? say('ride_power', { n: ride.avg_power_w }) + (ride.measured ? '' : ' (' + say('estimate') + ')') : ''];
    return el('div', { class: 'training-ride small' }, [
      el('div', { class: 'training-ride-name', tabindex: '-1' }, [el('strong', { text: ride.name || say('ride_intervals') }), ' ', el('span', { class: 'text-body-secondary', text: atTime(ride.finished_at) })]),
      el('div', { text: facts.filter(Boolean).join(', ') }),
      el('div', {}, ride.peaks.reduce(function (all, p, k) { return all.concat(k ? ', ' : ' ', el('span', { class: 'text-nowrap', text: seconds(p.seconds) + ' \u2013 ' + p.watts + ' ' + say('w') })); }, [say('peaks') + ':'])),
      el('div', { class: 'd-flex flex-wrap align-items-center gap-3 mt-1' }, [
        button(say(ride.power_counts ? 'uncount' : 'count'), count),
        link(ride.strava_url, 'View on Strava'), link(ride.intervals_url, say('view_intervals'))
      ]),
      el('div', { class: 'form-text mt-1', text: say(ride.power_counts ? 'uncount_why' : 'uncounted') })
    ]);
  }
  var looked = null; // the power pressed, the ride it was set on under it: that one left out, the next one is there
  var TWICE_MS = 250; // the second press of a double one comes no later than this after the first has done its work
  function records() {
    return board(function (days) { return api('/records' + days); }, drawRecords)();
  }
  function drawRecords(box, r, renew) {
    var rides = {}, powers = [], places = {}, card = null, days = daysOf(D);
    r.rides.forEach(function (ride) { rides[ride.source + '/' + ride.id] = ride; });
    // a ride's power counted no more, or again. The next one ``there``, the ``k``th now, stands in its place, its button where
    // the pressed one was, to be pressed again, and the keyboard and a screen reader go on from its name; the last one gone,
    // from the one before it, and with none left, from the header of the section ``otherwise``
    function counts(ride, there, k, otherwise) {
      function next(what) { return function () {
        var all = main.querySelectorAll(there + ' ' + what);
        return all[k] || all[k - 1] || main.querySelector('[data-fold="' + otherwise + '"] > summary');
      }; }
      return api('/rides/' + ride.source + '/' + ride.id + '/power', { method: 'PUT', body: { counts: !ride.power_counts } }).then(function () {
        return renew(next('button'), next('.training-ride-name'));
      }).then(function () { // a moment more they take no press: a double one's second is meant for what stood here before
        var now = main.querySelector('.training-data');
        now.style.pointerEvents = 'none';
        setTimeout(function () { now.style.pointerEvents = ''; }, TWICE_MS);
      }).catch(failed);
    }
    function same(a, b) { return a && b && a.at === b.at && a.year === b.year && a.seconds === b.seconds; }
    // the ride that has the power of a place now: one left out, the next that counts (the maintainer, 2026-12-31)
    function rideAt(place) {
      var year = r.years.filter(function (y) { return y.year === place.year; })[0];
      var peak = (place.at === 'peaks' ? r.peaks : year ? year.peaks : []).filter(function (p) { return p.seconds === place.seconds; })[0];
      return peak && rides[peak.ride.source + '/' + peak.ride.id];
    }
    // the ride's card under the row of the effort it was asked for at, or under the curves
    function look(place) {
      if (card) card.remove();
      card = null;
      var ride = place && rideAt(place);
      looked = ride ? place : null;
      powers.forEach(function (one) { one.node.setAttribute('aria-expanded', String(!!same(one.place, looked))); });
      if (!looked) return;
      var inside = rideCard(ride, function () { return counts(ride, '.training-looked', 0, 'uncounted'); });
      if (place.at === 'curves') { places.curves.box.appendChild(card = el('div', { class: 'training-looked mb-3' }, inside)); return; }
      var rows = places[place.at].box.querySelector('tbody').rows;
      card = el('tr', { class: 'training-looked' }, el('td', { colspan: rows[0].cells.length }, inside));
      rows[places[place.at].lengths.indexOf(place.seconds)].after(card);
    }
    // pressed again, it closes; what is pressed stays where it was, the card of another ride gone from above it
    function toggle(place, pressed) {
      steady(pressed, function () { look(same(place, looked) ? null : place); });
      if (card) card.scrollIntoView({ block: 'nearest' });
    }
    function power(peak, at, year) {
      if (!peak) return '';
      var place = { at: at, year: year, seconds: peak.seconds, days: days };
      var node = el('button', { type: 'button', class: 'btn btn-link training-power', 'aria-expanded': 'false', text: String(peak.watts), on: { click: function () { toggle(place, node); } } });
      powers.push({ node: node, place: place });
      return node;
    }
    function byLength(at, head, lengths, rows) { places[at] = { box: table(head, rows), lengths: lengths }; return places[at].box; }

    section(box, 'routes', say('route_records')).appendChild(r.routes.length ? table([say('route'), say('time'), say('attempts'), say('best_power')], r.routes.map(function (x) {
      return [setAt(x.route_name, x.finished_at), clock(x.duration_s), String(x.attempts), x.best_avg_power_w === null ? '' : String(x.best_avg_power_w)];
    })) : nothing('empty_routes'));
    var peaks = section(box, 'peaks', say('peaks'));
    if (r.peaks.length) {
      peaks.appendChild(el('p', { class: 'small text-body-secondary mb-1', text: say('peaks_why') }));
      peaks.appendChild(byLength('peaks', [say('effort'), say('w')], r.peaks.map(function (x) { return x.seconds; }),
        r.peaks.map(function (x) { return [setAt(seconds(x.seconds), x.finished_at), power(x, 'peaks')]; })));
    } else peaks.appendChild(nothing('empty_powers'));
    var years = r.years.filter(function (y) { return y.peaks.length; }); // rides without power draw no curve (review)
    section(box, 'curves', say('curves')).appendChild(years.length ? curves(years) : nothing('empty_powers', true));
    var uncounted = r.rides.filter(function (ride) { return !ride.power_counts; });
    if (uncounted.length) {
      section(box, 'uncounted', say('uncounted_rides'), uncounted.length).appendChild(el('ul', { class: 'list-group training-uncounted' }, uncounted.map(function (ride, k) {
        return el('li', { class: 'list-group-item' }, rideCard(ride, function () { return counts(ride, '.training-uncounted', k, 'curves'); }));
      })));
    }
    look(looked && looked.days === days ? looked : null);

    // every year's best of each length, whatever the days: as lines, or as the surface of them all; and as a table
    function curves(years) {
      var lengths = Array.from(new Set([].concat.apply([], years.map(function (y) { return y.peaks.map(function (p) { return p.seconds; }); })))).sort(function (a, b) { return a - b; });
      function peak(year, s) { return year.peaks.filter(function (p) { return p.seconds === s; })[0]; }
      function pick(year, s, pressed) { if (peak(year, s)) toggle({ at: 'curves', year: year.year, seconds: s, days: days }, pressed); }
      var holder = el('div', {}), drawn = el('div', {}), under = el('div', {});
      places.curves = { box: under };
      function lines() {
        var canvas = el('canvas', { role: 'img', 'aria-label': say('curves') });
        function near(event, of) { // the point under the finger or the pointer, if there is one
          var hit = of.getElementsAtEventForMode(event, 'nearest', { intersect: false }, true)[0];
          return hit && Math.hypot(hit.element.x - event.x, hit.element.y - event.y) <= 24 ? hit : null;
        }
        if (window.Chart) new Chart(canvas, { type: 'line', data: { labels: lengths.map(seconds), datasets: years.map(function (year, k) {
          return { label: String(year.year), hidden: D.hidden_years.indexOf(year.year) >= 0, data: lengths.map(function (s) { var hit = peak(year, s); return hit ? hit.watts : null; }),
            borderWidth: 2, pointRadius: 2, spanGaps: true, borderColor: 'hsl(' + (k * 67 % 360) + ' 60% 45%)', backgroundColor: 'transparent' };
        }) }, options: { maintainAspectRatio: false, animation: false, interaction: { mode: 'index', intersect: false },
          onHover: function (event, _all, of) { canvas.style.cursor = near(event, of) ? 'pointer' : ''; },
          onClick: function (event, _all, of) { var hit = near(event, of); if (hit) pick(years[hit.datasetIndex], lengths[hit.index], canvas); },
          plugins: { legend: { onClick: function (event, item, legend) {
            Chart.defaults.plugins.legend.onClick.call(this, event, item, legend);
            var told = years.map(function (y) { return y.year; }); // a year of another member's stays as it was
            like({ hidden_years: D.hidden_years.filter(function (y) { return told.indexOf(y) < 0; }).concat(told.filter(function (_y, k) { return !legend.chart.isDatasetVisible(k); })) });
          } } } } });
        return el('div', { class: 'training-chart mb-2' }, canvas);
      }
      function surface() {
        return window.curveSurface({ years: years, lengths: lengths, view: { turn: D.turn, tilt: D.tilt }, words: { name: say('curves'), length: seconds, w: say('w'),
          left: say('turn_left'), right: say('turn_right'), up: say('turn_up'), down: say('turn_down'), drag: say('turn_drag') }, moved: like, picked: pick });
      }
      function show() {
        var solid = D.curves === 'surface' && !!window.curveSurface;
        clear(undraw(drawn)).appendChild(solid ? surface() : lines());
        swap.textContent = say(solid ? 'show_2d' : 'show_3d');
        swap.setAttribute('aria-pressed', String(solid));
      }
      var swap = button('', function () { like({ curves: D.curves === 'surface' ? 'lines' : 'surface' }); show(); });
      show();
      holder.appendChild(el('div', { class: 'mb-2' }, swap));
      holder.appendChild(drawn);
      holder.appendChild(under);
      holder.appendChild(fold('curves_table', say('as_table'), byLength('table', [say('effort')].concat(years.map(function (y) { return String(y.year); })), lengths, lengths.map(function (s) {
        return [seconds(s)].concat(years.map(function (y) { return power(peak(y, s), 'table', y.year); }));
      }))));
      return holder;
    }
  }

  ({ plan: plan, progress: progress, records: records })[C.part]().catch(failed);
}());
