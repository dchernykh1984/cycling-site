/* The settings form's readers' delay (issue #447): muted while only those who may edit the event see the riders -- they
   see them at once (tracking/access.py) --, unless the delay carries an error to put right. Its fields are sent all the
   same, as they stand: a disabled field the browser leaves out would be saved empty, its box unticked. */
(function () {
  'use strict';

  var form = document.getElementById('tracking-settings-form');
  var delay = document.getElementById('tracking-delay');
  if (!form || !delay) return;
  var inputs = delay.querySelectorAll('input');

  function mute() {
    var off = !('errors' in delay.dataset) && form.elements.audience.value === form.dataset.editorsOnly;
    delay.classList.toggle('tracking-muted', off);
    inputs.forEach(function (input) { input.disabled = off; });
  }

  form.addEventListener('change', function (event) {
    if (event.target.name === 'audience') mute();
  });
  form.addEventListener('submit', function () {
    inputs.forEach(function (input) { input.disabled = false; });
  });
  mute();
})();
