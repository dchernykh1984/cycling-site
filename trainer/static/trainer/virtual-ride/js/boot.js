// three.js, served by the site (../../vendor/three/<version>/, issue #618), as the global THREE the page's scripts were
// written for. virtual-ride.html defers those scripts, so they run after this module, in their order.
import * as THREE from '../../vendor/three/0.187.0/three.module.min.js';

THREE.ColorManagement.enabled = false; // colours as given, as r128 drew them (its linear output: newRenderer, js/helpers.js)
window.THREE = THREE;

// The first of the page's scripts that did not run, for js/start.js to say on the loading screen. One the browser would not
// run, or did not get, leaves its names missing, and the screen told of the first of them another script missed: "Can't
// find variable: AVG_CHOICES" and not a word of why (a rider's iPhone, 2026-12-26). Put there at once as well: the script
// that did not come may be the one that says it
window.addEventListener('error', e => {
  const lost = e.target.tagName === 'SCRIPT', at = lost ? e.target.src : e.filename;
  // an iPhone's engine names no file for a script it would not run; a browser's own script is named, and none of ours
  if (window.scriptFailed || !(lost || e.message) || (at && !at.includes('/virtual-ride/'))) return;
  const file = (at || '').split('?')[0].split('/').pop();
  window.scriptFailed = { file, said: lost ? '' : e.message + (file && ' (' + file + ')') };
  document.getElementById('loading').textContent = window.scriptFailed.said || file + ': not loaded';
}, true);

// The desktop app's own part of the page -- its sky, its lights -- once the page's scripts have all run (issue #618)
if (window.desktop) document.addEventListener('DOMContentLoaded', () => import('../../app/app.js'), { once: true });
