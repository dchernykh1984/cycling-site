// three.js, served by the site (../../vendor/three/<version>/, issue #618), as the global THREE the page's scripts were
// written for. virtual-ride.html defers those scripts, so they run after this module, in their order.
import * as THREE from '../../vendor/three/0.187.0/three.module.min.js';

THREE.ColorManagement.enabled = false; // colours as given, as r128 drew them (its linear output: newRenderer, js/helpers.js)
window.THREE = THREE;

// The desktop app's own part of the page -- its sky, its lights -- once the page's scripts have all run (issue #618)
if (window.desktop) document.addEventListener('DOMContentLoaded', () => import('../../app/app.js'), { once: true });
// the ride's keys written small on its controls, in the app and on the web where a mouse is (js/keys.js)
document.addEventListener('DOMContentLoaded', () => import('./keys.js').then(keys => keys.startKeys()), { once: true });
