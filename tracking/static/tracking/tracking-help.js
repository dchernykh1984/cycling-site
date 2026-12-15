/* The calls-for-help banner (issue #447, R12): the open calls of the events this member may edit, asked when the page
   loads and every 30 seconds while it is seen; each opens its event's settings page, where it is answered. */
(function () {
  'use strict';

  var banner = document.getElementById('tracking-help-banner');
  var EVERY_MS = 30000;

  function show(calls) {
    banner.textContent = '';
    calls.forEach(function (call) {
      var line = document.createElement('div');
      var link = document.createElement('a');
      link.href = banner.dataset.settings.replace('/0/', '/' + call.event + '/') + '#tracking-help';
      link.className = 'alert-link';
      var when = new Date(call.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
      link.textContent = banner.dataset.title + ': ' + [call.name, call.bib].filter(Boolean).join(' ') +
        ' — ' + call.event_title + ', ' + when;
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
