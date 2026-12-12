// The desktop app's own part of the trainer page (issue #618), loaded by js/boot.js once the page's scripts have run
import { startHeadlight } from './headlight.js';
import { startLamps } from './lamps.js';
import { startPost } from './post.js';
import { startSky } from './sky.js';
import { startSkyTime } from './sky-time.js';
import { startSurfaces } from './surfaces.js';
import { startTrees } from './trees.js';
import { startWindows } from './windows.js';

window.appSky = startSky();
startSkyTime(window.appSky);
window.appHeadlight = startHeadlight(window.appSky);
window.appLamps = startLamps(window.appSky);
window.appSurfaces = startSurfaces();
window.appPost = startPost(window.appSky);
window.appWindows = startWindows(window.appSky);
startTrees();
