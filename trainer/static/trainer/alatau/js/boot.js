// three.js, served by the site (../../vendor/three/<version>/, issue #618), as the global THREE the page's scripts were
// written for. alatau.html defers those scripts, so they run after this module, in their order.
import * as THREE from '../../vendor/three/0.187.0/three.module.min.js';

window.THREE = THREE;
