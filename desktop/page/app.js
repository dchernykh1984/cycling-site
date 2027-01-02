// The desktop app's own part of the trainer page (issue #618), loaded by js/boot.js once the page's scripts have run
import { byProcessor, cardName } from './card.js';
import { startClouds } from './clouds.js';
import { startCreatures } from './creatures.js';
import { startCrystals } from './crystals.js';
import { startDeepSpace } from './deep-space.js';
import { startDragons } from './dragons.js';
import { startFarSun } from './farsun.js';
import { startGrass } from './grass.js';
import { startHeadlight } from './headlight.js';
import { startKits } from './kits.js';
import { startLamps } from './lamps.js';
import { startMonsters } from './monsters.js';
import { startPace } from './pace.js';
import { startPortal } from './portal.js';
import { startPost } from './post.js';
import { startProps } from './props.js';
import { startPuffs } from './puffs.js';
import { startRails } from './rails.js';
import { startRiders } from './riders.js';
import { startRocks } from './rocks.js';
import { startScenery } from './scenery.js';
import { startSky } from './sky.js';
import { startSkyTime } from './sky-time.js';
import { startSnowBanks } from './snowbanks.js';
import { startSounds } from './sounds.js';
import { startGround } from './ground.js';
import { startSoil } from './soil.js';
import { startSideRoads } from './sideroads.js';
import { startStreams } from './streams.js';
import { startSurfaces } from './surfaces.js';
import { startTrees } from './trees.js';
import { startVolcano } from './volcano.js';
import { startWater } from './water.js';
import { startWindows } from './windows.js';

window.appPuffs = startPuffs(); // smoke and flame as puffs that rise and thin: the volcano's, the fumaroles', a dragon's
startScenery(); // first of all: how wide the scenery stands is read as a world is built
startCreatures(); // first: the kids' creatures are cut as their world is built
startDragons(); // and its dragons dressed as the creatures pack's models
startMonsters(); // and the sea's two giants in finer models of their own
window.appProps = startProps(); // and its cupcakes, cactuses and palms as the pack's
startKits(); // and the riders' kits painted finer, before any rider is made
window.appRiders = startRiders(); // and near the camera a rider a figure on a road bike, once the models have come
window.appSky = startSky();
startSkyTime(window.appSky);
window.appFarSun = startFarSun(window.appSky); // a far ridge's shade on the land and all on it, medium and high
window.appDeepSpace = startDeepSpace(window.appSky); // a kids' map's night deep space, a real map's its real stars
window.appCrystals = startCrystals(window.appSky); // the kids' crystals, lights of their own colours at night
window.appPortal = startPortal(window.appSky); // and their start and finish's portal, aglow round the clock
window.appHeadlight = startHeadlight(window.appSky);
window.appLamps = startLamps(window.appSky);
window.appSurfaces = startSurfaces();
window.appGround = startGround(); // a kids' map's land a surface: grain, patches, cracks on burnt land, ripples on sand
window.appSoil = startSoil(); // the grain of grass and rock on a land in its route's own colours
window.appSideRoads = startSideRoads(); // the roads beside the route: asphalt, lines, a verge and a bank down to the land
window.appPost = startPost(window.appSky);
window.appPace = startPace(); // low made cheaper on a card too weak for it
window.appWindows = startWindows(window.appSky);
startTrees();
startWater(window.appSky);
window.appStreams = startStreams(window.appSky); // a river as a river: its water running, pebbles and stones on its banks
window.appClouds = startClouds(window.appSky); // the clouds as soft puffs, see-through at their edges
startSnowBanks();
startRails();
window.appRocks = startRocks(); // a mountain road's stones and drifts of snow
window.appVolcano = startVolcano(window.appSky); // a kids' map's volcano as a mountain of rock, its lava alight
window.appGrass = startGrass(); // tufts of grass round the rider on a real map's green land
startSounds(window.appSky); // a zone's night, and each thing's sound where it stands (audio/sound.js the rest)
// the menu's music as an account's settings arrive, at the volume they keep (#823): a browser lets a page sound from its
// first touch only, the app lets its own sound at once. And now, for settings that came before this file had run
appHooks.filled.push(playMusic);
playMusic();
// the setup page's last line, on every system: the app's version -- the menu names it on a Mac alone (the maintainer, 2026-12-25) --
// and what draws, the first thing to ask of a picture that stutters (issue #864)
const gl = renderer.getContext(), named = gl.getExtension('WEBGL_debug_renderer_info'); // neither where the card's process has just failed
const drawnBy = named && gl.getParameter(named.UNMASKED_RENDERER_WEBGL);
const version = Object.assign(document.createElement('p'), { id: 'appVersion', className: 'attr', textContent: [`Virtual Ride ${window.desktop.version}`, drawnBy && (byProcessor(drawnBy) ? t('app.byProcessor') : cardName(drawnBy))].filter(Boolean).join(' · ') });
document.querySelector('.setup-in').append(version);
// a double click where the page has no control -- the scene, the loading screen, the menu outside its sections --
// turns the window full screen or back, as a video player's (the maintainer, 2026-12-16); a control, a section, a
// window over the page and the ride's own controls keep their double clicks. Both clicks count: a control's first may
// uncover the scene -- Start shows the loading screen -- and the second land there (review, 2026-12-16)
const backdrop = ['gl', 'loading'].map(id => document.getElementById(id)), menu = document.getElementById('menu');
const bare = t => !!t && (backdrop.includes(t) || (menu.contains(t) && !t.closest('button, a, input, select, textarea, label, summary, .box')));
let pressed = null; // what a double click's first press fell on
document.addEventListener('mousedown', e => {
  if (e.detail === 1) pressed = e.target;
  else if (bare(pressed) && bare(e.target)) e.preventDefault(); // nor does the second press pick out a word of the menu's
}, true);
document.addEventListener('dblclick', e => { if (bare(pressed) && bare(e.target)) window.desktop.toggleFullScreen(); });
window.appReady = true; // every part of the app's page has started: what waits for them waits for this
