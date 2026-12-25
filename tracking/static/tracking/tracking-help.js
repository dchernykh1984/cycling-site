/* The calls-for-help banner (issue #447, R12): the open calls of the events this member may edit, asked when the page
   loads and every 30 seconds while it is seen; each opens its event's settings page, where it is answered. */
(function () {
  'use strict';

  var banner = document.getElementById('tracking-help-banner');
  var EVERY_MS = 30000;
  // the page's language, not the browser's: English with the day before the month and the 24-hour clock
  var LOCALES = { en: 'en-GB' };
  var locale = LOCALES[document.documentElement.lang] || document.documentElement.lang || undefined;

  // a call's moment on the 24-hour clock, with its day when it is not today's: an open call stays a week
  function when(ms) {
    var moment = new Date(ms);
    var options = { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }, day = '';
    if (moment.toDateString() !== new Date().toDateString()) {
      if (locale === 'kk') {  // Chrome has no Kazakh dates ("M12 24"): 24.12, as the riders' map writes a day
        day = ('0' + moment.getDate()).slice(-2) + '.' + ('0' + (moment.getMonth() + 1)).slice(-2) + ' ';
      } else { options.day = 'numeric'; options.month = 'long'; }
    }
    return day + moment.toLocaleString(locale, options);
  }

  function show(calls) {
    var ids = calls.map(function (call) { return call.id; }).join(',');
    if (ids === banner.dataset.ids) { return; }  // as the page drew them: nothing to move
    banner.dataset.ids = ids;
    banner.textContent = '';
    // a row of its words and a button, as the site's other banners of things to do
    calls.forEach(function (call) {
      var line = document.createElement('div');
      line.className = 'd-flex justify-content-between align-items-center flex-wrap gap-2 tracking-help-call';
      var words = document.createElement('span');
      words.textContent = banner.dataset.title + ': ' + [call.name, call.bib].filter(Boolean).join(' ') +
        ' — ' + call.event_title + ', ' + when(call.at);
      var link = document.createElement('a');
      // by its own address: on the settings page itself, drawn before the call, the anchor alone went nowhere (review)
      link.href = banner.dataset.settings.replace('/0/', '/' + call.event + '/') + '?call=' + call.id + '#tracking-help';
      link.className = 'btn btn-sm btn-outline-dark';
      link.textContent = banner.dataset.answer;
      line.appendChild(words);
      line.appendChild(link);
      banner.appendChild(line);
    });
    banner.hidden = !calls.length;
  }

  function ask() {
    if (document.hidden) { return; }
    fetch(banner.dataset.api, { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (calls) { if (calls) { show(calls); } });
  }

  document.addEventListener('visibilitychange', ask);
  ask();
  setInterval(ask, EVERY_MS);
})();
