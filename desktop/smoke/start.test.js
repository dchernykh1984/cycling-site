// The app starts and the trainer reaches its menu as a guest with no site, and keeps to its own page and the site's
// API (issue #618). Run with a display: `npm run smoke` (CI: under xvfb, with software WebGL).
import assert from 'node:assert/strict';
import { execFileSync, spawn, spawnSync } from 'node:child_process';
import { createHash, randomBytes } from 'node:crypto';
import { once } from 'node:events';
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import http from 'node:http';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { after, before, describe, test } from 'node:test';
import { fileURLToPath } from 'node:url';

import ELECTRON from 'electron';
import { _electron as electron } from 'playwright-core';

import { APP_SCHEME } from '../lib/signin.js';
import { BROUGHT, PROGRAM, placeOf, unpackedIn } from '../lib/updates.js';
import { TEXT } from '../text.js';

const here = path.dirname(fileURLToPath(import.meta.url));

describe('the app with no site', () => {
  let app, page;
  const errors = [], away = [];

  before(async () => {
    app = await electron.launch({
      // a Linux runner has no GPU: WebGL in software there; what the tests play is heard by nobody
      args: [path.resolve(here, '..'), '--mute-audio', ...(process.platform === 'linux' ? ['--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'] : [])],
      // a closed port: the site is unreachable, as offline
      env: { ...process.env, VIRTUAL_RIDE_SITE: 'http://127.0.0.1:9', VIRTUAL_RIDE_USER_DATA: mkdtempSync(path.join(tmpdir(), 'virtual-ride-')) },
    });
    // nobody has signed in here: who rides is asked all the same, and Guest, its first row, pressed
    const list = await app.firstWindow(), opened = app.waitForEvent('window');
    await list.click('#list li:first-child button');
    page = await opened;
    page.on('pageerror', error => errors.push(String(error)));
    page.on('request', request => { if (!/^app:/.test(request.url())) away.push(request.url()); });
    await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu' && window.appReady === true, null, { timeout: 60000 });
  });

  after(async () => { await app.close(); });

  test('the trainer opens as a guest and draws with three.js r187', async () => {
    const seen = await page.evaluate(() => ({
      address: location.href, three: THREE.REVISION, app: window.desktop.app,
      drawing: !!renderer && renderer.getContext() instanceof WebGL2RenderingContext,
    }));
    assert.match(seen.address, /^app:\/\/trainer\/virtual-ride\.html\?lang=(ru|kk|en)$/);
    assert.deepEqual([seen.three, seen.app, seen.drawing], ['187', true, true]);
    // the engine these tests were asked to run on, where it is not the usual one (scripts/smoke-old-macos.js)
    if (process.env.SMOKE_ENGINE) assert.equal(await app.evaluate(() => process.versions.electron), process.env.SMOKE_ENGINE);
    // the trainer's devices: Web Bluetooth there on every system (on Linux behind Chromium's experimental switch)
    assert.equal(await page.evaluate(() => typeof (navigator.bluetooth && navigator.bluetooth.requestDevice)), 'function');
    assert.deepEqual(errors, []);
  });

  test('the page draws its words in the app\'s own fonts and asks no other host for anything', async () => {
    // each face loads from the app, Kazakh letters too
    const fonts = await page.evaluate(() => Promise.all(['400 16px "Golos Text"', '700 16px "Unbounded"']
      .map(face => document.fonts.load(face, 'Қазақша Latin').then(loaded => loaded.length > 0 && document.fonts.check(face, 'Қазақша Latin')))));
    assert.deepEqual(fonts, [true, true]);
    assert.deepEqual(away, []);
  });

  test('the page reaches the site through the app, and only its API', async () => {
    // nobody answers: said in the rider's own words
    assert.ok(await page.evaluate(() => Site.get('/me').then(() => false, error => error.message === t('rec.whyUnreachable'))));
    const refused = await page.evaluate(() => window.desktop.site({ method: 'GET', path: '/api/v1/accounts/' }));
    assert.equal(refused.status, 400);
  });

  test('a ride is saved to a file from the page, a guest\'s too, with no site', async () => {
    // (the maintainer, 2026-12-14) the page builds the file itself; saved where the test says, in place of the
    // system's own "save as" window
    const to = path.join(mkdtempSync(path.join(tmpdir(), 'virtual-ride-file-')), 'ride.fit');
    await app.evaluate(({ BrowserWindow }, target) => {
      BrowserWindow.getAllWindows()[0].webContents.session.once('will-download', (event, item) => {
        globalThis.rideFileName = item.getFilename(); item.setSavePath(target);
        item.once('done', (done, state) => { globalThis.rideFileState = state; });
      });
    }, to);
    await page.evaluate(() => {
      const point = n => [n, 43.24 + n * 1e-4, 76.92, 832, n * 8, 8, 200, 88, 140];
      rideFile = { points: [point(1), point(2), point(3)], end: Date.now(), maxSpeed: 30, route: 'sokol' };
      rideFileSave();
    });
    // read once the app says the whole of it is written, not as soon as the file is there
    let state;
    for (let i = 0; i < 100 && !state; i++) { await new Promise(done => setTimeout(done, 100)); state = await app.evaluate(() => globalThis.rideFileState); }
    assert.equal(state, 'completed');
    const file = readFileSync(to);
    assert.equal(file.toString('latin1', 8, 12), '.FIT');
    assert.equal(file.length, 14 + file.readUInt32LE(4) + 2); // whole: its header, what it says it holds, its checksum
    assert.match(await app.evaluate(() => globalThis.rideFileName), /^virtual-ride-sokol-\d{8}-\d{4}\.fit$/);
  });

  test('a link the page builds to the site is the site\'s, and a round trip ends at the cabinet\'s services card', async () => {
    const built = await page.evaluate(() => {
      Records.me = { page_url: '/ru/virtual-ride/' }; Records.accountUrl = '/ru/accounts/profile/';
      return { share: groupLink(7), back: topPath() };
    });
    assert.equal(built.share, 'http://127.0.0.1:9/' + (await page.evaluate(() => LANG)) + '/virtual-ride/?group=7');
    assert.equal(built.back, '/ru/accounts/profile/#services');
  });

  test('what the site does not offer the app yet is held back, and what it offers is not', async () => {
    const held = await page.evaluate(() => {
      const before = siteBehind('gather');
      Records.me = { features: ['gather'] };
      return [before, siteBehind('gather'), siteBehind('something-newer')];
    });
    assert.deepEqual(held, [true, false, true]);
  });

  test('in first person the bars are the bike\'s chosen, held by hands of their own, lifted and tipped into view', async () => {
    // (the maintainer, 2026-12-14) a mountain bike's flat bar, not the road bike's drops; the bar under the route's
    // profile and round gloves read as a drop bar's horns: on high, where each kind of bike is drawn
    await page.waitForFunction(() => appRiders.on(), null, { timeout: 120000 });
    await page.selectOption('#bikeType', 'mtb');
    await page.waitForFunction(() => appRiders.bars() === 'bike_mtb', null, { timeout: 120000 });
    // how high a thing of the deck reaches on the screen, in the page's pixels: its highest point in sight; and the
    // top of the route's profile at the screen's foot, the ride's HUD shown a moment to measure it
    await page.evaluate(() => {
      setView('fpv', true);
      window.reachOnScreen = name => {
        const thing = appRiders.deck().children.find(o => o.name === name), v = new THREE.Vector3();
        camera.updateMatrixWorld(); thing.updateMatrixWorld(true);
        let top = Infinity;
        thing.traverse(o => {
          if (!o.isMesh) return;
          const at = o.geometry.attributes.position;
          for (let i = 0; i < at.count; i++) {
            v.fromBufferAttribute(at, i).applyMatrix4(o.matrixWorld).project(camera);
            if (Math.abs(v.x) <= 1 && Math.abs(v.z) < 1) top = Math.min(top, (1 - v.y) / 2 * innerHeight);
          }
        });
        return top;
      };
      window.profileTop = () => {
        const hud = document.querySelector('#hud'), hidden = hud.classList.contains('hidden'); hud.classList.remove('hidden');
        const at = document.querySelector('#profile').getBoundingClientRect().top; if (hidden) hud.classList.add('hidden'); return at;
      };
    });
    const seen = await page.evaluate(async () => {
      await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))); // the page's own frames
      const deck = appRiders.deck(), named = name => deck.children.filter(o => o.name === name).length;
      let skin = 0; deck.traverse(o => { if (o.isMesh && o.name === 'skin') skin++; });
      return {
        deck: [named('own bar'), named('own hands'), named('mount')],
        page: bars.children.filter(o => ['bar', 'hand', 'computer', 'tyre'].includes(o.name)).every(o => !o.visible),
        computer: deck.children.filter(o => o.name === 'computer' && o.visible).length, skin,
        screen: deck.children.filter(o => o.name === 'computer' && o.material.map?.isCanvasTexture).length,
        shows: [appRiders.screen(), `${$('#vSpeed').textContent}|demo|${$('#vPower').textContent}`],
        barTop: reachOnScreen('own bar'), profileTop: profileTop(), height: innerHeight,
      };
    });
    assert.deepEqual(seen.deck, [1, 1, 1]); // the bar, the hands, the computer's mount
    assert.equal(seen.page, true); // the page's drop bar, round gloves, computer and tyre out of sight
    assert.ok(seen.computer >= 1 && seen.skin >= 2, JSON.stringify(seen)); // its computer on the bike's stem, both hands' bare fingers
    assert.equal(seen.screen, 1, JSON.stringify(seen)); // its screen showing the ride (computer.js): the HUD's speed and,
    assert.equal(seen.shows[0], seen.shows[1]); // with no devices, the demo's power
    assert.ok(seen.barTop < seen.profileTop, JSON.stringify(seen)); // the bar itself above the route's profile, in sight
    // lifted on top of the page's place, which the page sets at each resize, as far as the lens of the moment asks
    const before = await page.evaluate(async () => {
      const { liftFor } = await import('./../../app/riders.js');
      onResize(); const y = bars.position.y;
      await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
      return [y, bars.position.y, liftFor(camera.fov)];
    });
    assert.ok(Math.abs(before[1] - before[0] - before[2]) < 1e-9, JSON.stringify(before));
    // every seat's hands in sight above the route's profile: in the drops they once stood under it, a bare bar
    // seen (2026-12-15); the bike changed, one deck
    for (const [kind, file] of [['mtb', 'bike_mtb'], ['aero', 'bike_aero'], ['tt', 'bike_tt'], ['road', 'bike']]) {
      await page.selectOption('#bikeType', kind);
      await page.waitForFunction(f => appRiders.bars() === f, file, { timeout: 120000 });
      const sight = await page.evaluate(async () => {
        await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
        return { hands: reachOnScreen('own hands'), decks: bars.children.filter(o => o.name === 'own deck').length };
      });
      assert.ok(sight.hands < seen.profileTop - 0.045 * seen.height && sight.decks === 1, `${kind}: ${JSON.stringify(sight)}, ${JSON.stringify(seen)}`);
    }
  });

  test('the gloves take the colour chosen on the rider\'s model and on the hands before the eyes, and give it back (#803)', async () => {
    await page.waitForFunction(() => appRiders.on() && playerAvatar && playerAvatar.real, null, { timeout: 120000 });
    const chosen = colour => page.evaluate(async id => {
      setView('fpv', true); document.querySelector(`#glovesColourPick [data-colour="${id}"]`).click();
      for (let i = 0; i < 3; i++) await new Promise(done => requestAnimationFrame(done)); // the page's own frames make the hands anew
      const worn = thing => { let seen = false; thing.traverse(o => { if (o.isMesh && o.material.color.getHex() === RIDE_COLOURS.lime.c) seen = true; }); return seen; };
      const hands = appRiders.deck().children.find(o => o.name === 'own hands');
      return [...['gloveL', 'gloveR'].map(name => playerAvatar.real.figure.getObjectByName(name)), hands].map(worn);
    }, colour);
    assert.deepEqual(await chosen('lime'), [true, true, true]);
    assert.deepEqual(await chosen(''), [false, false, false]); // dark again
  });

  test('a race\'s number is on the rider\'s model through grey, a new number and a change of clothes (#845)', async () => {
    await page.waitForFunction(() => appRiders.on(), null, { timeout: 120000 });
    const seen = await page.evaluate(() => {
      const m = makeRider(CHARS[0]), out = { model: !!m.real }, worn = (model, bib) => model.real.number.visible && model.real.number.material === bib && !!bib;
      setBib(m, '100'); out.given = worn(m, m.bibPlate.material);
      awayModel(m, true); out.grey = worn(m, AWAY_GREY);
      setBib(m, '300'); awayModel(m, true); awayModel(m, false); out.back = worn(m, m.bibPlate.material); // given while its rider stood grey
      const rider = me; me = { bib: '300' };
      setPlayerChar(settings.char); out.dressed = worn(playerAvatar, playerAvatar.bibPlate && playerAvatar.bibPlate.material);
      me = rider; setPlayerChar(settings.char); freeRiderModel(m);
      return out;
    });
    assert.deepEqual(seen, { model: true, given: true, grey: true, back: true, dressed: true });
  });

  test('the kits\' list shows each kit on the model, as the turning figure over it does, and the models\' shapes stay', async () => {
    // (the maintainer, 2026-12-19) the list's pictures were the page's figures beside the model; a picture drawn and
    // given back gives back its model's own pictures alone: its shapes, every rider's, given back with it, the turning
    // figure loaded them anew
    await page.waitForFunction(() => appRiders.on() && prev && prev.model && prev.model.real, null, { timeout: 120000 });
    const seen = await page.evaluate(() => {
      // every shape of both figures' models, as the pictures draw them, watched for being given back
      let given = 0; const shapes = new Set(), count = () => { given++; };
      for (const female of [false, true]) {
        const m = makeRider(Object.assign(kitted(PLAYER_CH, ownKit()), { female, size: 1 }));
        m.real.g.traverse(o => { if (o.geometry) shapes.add(o.geometry); });
        dropKitRider(m);
      }
      shapes.forEach(shape => shape.addEventListener('dispose', count));
      const drawn = appRiders.pictures();
      document.querySelector('#kitBtn').click(); // the list opened and its pictures drawn in one go
      setPreview(settings.char); setPlayerChar(settings.char); // a kit chosen: the last figures given back
      shapes.forEach(shape => shape.removeEventListener('dispose', count));
      return { given, shapes: shapes.size, drawn: appRiders.pictures() - drawn, shown: document.querySelectorAll('#kitPick .kit img').length };
    });
    await page.click('#kitBtn');
    assert.ok(seen.shown > 0 && seen.drawn === seen.shown, JSON.stringify(seen));
    assert.ok(seen.shapes > 0 && seen.given === 0, JSON.stringify(seen));
  });

  test('the kits\' list follows the bike chosen: drawn again on it, the man\'s head in his picture however he sits', async () => {
    // (review, 2026-12-19) the pictures kept the bike they were first drawn on under a turning figure on another, and
    // one nearer view for every bike cut the upright riders' heads: a full-suspension bike's rider, the highest, chosen
    // with the list open before its files are here, and the road bike's, lower, back
    await page.click('#kitBtn');
    const seen = [];
    for (const [kind, look] of [['fs', 'bike_fs/flat-fs'], ['road', 'bike/drops-high']]) {
      const drawn = await page.evaluate(() => appRiders.pictures());
      await page.selectOption('#bikeType', kind);
      await page.waitForFunction(f => appRiders.pictured() === f, look, { timeout: 120000 });
      seen.push(await page.evaluate(async ([kind, drawn]) => {
        // the first man's picture: its highest drawn row, as a share of the picture's height
        const img = document.querySelector("#kitPick .kit[data-figure='male'] img");
        if (!img.complete) await new Promise(done => { img.onload = done; });
        const c = document.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight;
        const g = c.getContext('2d'); g.drawImage(img, 0, 0);
        const d = g.getImageData(0, 0, c.width, c.height).data;
        let top = -1;
        for (let y = 0; y < c.height && top < 0; y++) for (let x = 0; x < c.width; x++) if (d[(y * c.width + x) * 4 + 3] > 40) { top = y / c.height; break; }
        return { kind, drawn: appRiders.pictures() - drawn, shown: document.querySelectorAll('#kitPick .kit img').length, top };
      }, [kind, drawn]));
    }
    await page.click('#kitBtn');
    for (const one of seen) {
      assert.ok(one.shown > 0 && one.drawn === one.shown, JSON.stringify(one)); // all drawn again, on the new bike
      // his head in it, near its top as the page's figure's was (5 %): at the top row it was cut; the page's own view
      // left him 14 % down on the road bike
      assert.ok(one.top > 0 && one.top < 0.1, JSON.stringify(one));
    }
  });

  test('the view, the headlight and the graphics -- the lamps, how the app draws, the sky\'s date and time -- stand first in Appearance, the last section', async () => {
    // (the maintainer, 2026-12-14, 2027-01-02) they stood in the rider's section
    const seen = await page.evaluate(() => {
      const box = document.querySelector('#graphicsBox'), ids = el => [...el.querySelectorAll('select')].map(s => s.id).filter(Boolean);
      return {
        shown: !box.classList.contains('hidden'), last: !box.nextElementSibling, title: box.querySelector('h2').textContent.trim(), first: ids(box.querySelector('.cols')), under: box.querySelector('.cols') === box.querySelector('.fold-body').firstElementChild,
        app: !document.querySelector('#appLook').classList.contains('hidden'),
        rider: ids(document.querySelector('#fRider')), sky: [...document.querySelectorAll('#skyMode option')].map(o => o.textContent), words: [t('sec.graphics'), t('sky.now'), t('sky.at')],
      };
    });
    assert.deepEqual([seen.shown, seen.last, seen.title, seen.app, seen.under], [true, true, `6${seen.words[0]}`, true, true]);
    assert.deepEqual(seen.first, ['view', 'headlight', 'lamps', 'quality', 'skyMode']);
    assert.deepEqual(seen.rider.filter(id => seen.first.includes(id)), []);
    for (const id of seen.first) assert.equal(await page.isVisible(`#${id}`), true, id);
    assert.deepEqual(seen.sky, seen.words.slice(1));
    // it folds by its header as the others do, and the fold is kept
    await page.click('#hGraphics button');
    assert.deepEqual(await page.evaluate(() => [document.querySelector('#graphicsBox').classList.contains('folded'), settings.folded.includes('graphics')]), [true, true]);
    await page.click('#hGraphics button');
  });

  test('the setup page\'s last line names the app\'s version and what draws, in sight at the page\'s end', async () => {
    const seen = await page.evaluate(() => {
      const line = document.querySelector('#appVersion'), setup = document.querySelector('.setup');
      setup.scrollTop = setup.scrollHeight;
      const box = line && line.getBoundingClientRect(), bar = document.querySelector('.startbar').getBoundingClientRect();
      setup.scrollTop = 0;
      return line && { words: line.textContent.split(' · '), last: !line.nextElementSibling, shown: box.height > 0 && box.bottom <= bar.top, processor: t('app.byProcessor') };
    });
    const { version } = JSON.parse(readFileSync(path.resolve(here, '..', 'package.json'), 'utf8'));
    assert.deepEqual([seen.words.length, seen.words[0], seen.last, seen.shown], [2, `Virtual Ride ${version}`, true, true]);
    // and what draws (issue #864): the processor on a runner, a card where there is one
    if (process.platform === 'linux') assert.equal(seen.words[1], seen.processor); else assert.match(seen.words[1], /\w/);
  });

  test('at night only a light glows: a white surface, however lit, gives the bloom nothing; a lamp its own colour', async () => {
    // (the maintainer, 2026-12-14) white blots where the lamps and the headlight lit the road's lines: the frame's
    // eight bits hold them as white as a lamp, so the bloom takes what marks itself a light (glow.js), and nothing else
    const seen = await page.evaluate(async () => {
      const { GLOW_PASS, asAddedLight, asLight } = await import('./../../app/glow.js');
      const T = THREE, frame = new T.WebGLRenderTarget(64, 64), glow = new T.WebGLRenderTarget(64, 64), eye = new T.OrthographicCamera(-1, 1, 1, -1, 0, 10);
      const lit = new T.Scene(), side = (x, material) => { const m = new T.Mesh(new T.PlaneGeometry(2 / 3, 2), material); m.position.set(x, 0, -1); lit.add(m); };
      side(-2 / 3, new T.MeshBasicMaterial({ color: 0xffffff })); // a road's line, lit as white as can be drawn
      side(0, asLight(new T.MeshBasicMaterial({ color: 0xffd0a0 }), { value: 1 })); // a lamp
      side(2 / 3, asAddedLight(new T.MeshBasicMaterial({ color: 0x80c0ff }))); // the moon, added to the black sky
      const pass = new T.Scene(); pass.add(new T.Mesh(new T.PlaneGeometry(2, 2), new T.ShaderMaterial({ uniforms: { tDiffuse: { value: frame.texture } }, vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }', fragmentShader: GLOW_PASS })));
      const clear = renderer.getClearColor(new T.Color()), alpha = renderer.getClearAlpha(), was = renderer.getRenderTarget();
      renderer.setClearColor(0x000000, 1);
      renderer.setRenderTarget(frame); renderer.clear(); renderer.render(lit, eye);
      renderer.setRenderTarget(glow); renderer.clear(); renderer.render(pass, eye);
      const at = x => { const px = new Uint8Array(4); renderer.readRenderTargetPixels(glow, x, 32, 1, 1, px); return [...px.slice(0, 3)]; };
      const out = [at(10), at(32), at(53)];
      renderer.setRenderTarget(was); renderer.setClearColor(clear, alpha); frame.dispose(); glow.dispose();
      return out;
    });
    const near = (got, want) => got.every((v, k) => Math.abs(v - want[k]) < 3);
    assert.deepEqual(seen[0], [0, 0, 0]);
    assert.ok(near(seen[1], [255, 208, 160]) && near(seen[2], [128, 192, 255]), JSON.stringify(seen));
  });

  test('the sun low, the land past the shadows\' far end is as light as the land before it', async () => {
    const [near, far] = await page.evaluate(() => {
      const flat = new THREE.Scene(), low = sun.clone(), target = new THREE.WebGLRenderTarget(8, 8), px = new Uint8Array(4), up = Math.PI / 18;
      const land = new THREE.Mesh(new THREE.PlaneGeometry(200, 4000).rotateX(-Math.PI / 2), new THREE.MeshLambertMaterial({ color: 0xffffff }));
      land.receiveShadow = true; low.castShadow = true; low.color.set(0xffffff); low.intensity = Math.PI; low.shadow.mapSize.set(256, 256); low.shadow.autoUpdate = true;
      low.target.position.set(0, 0, 0); low.position.set(0, Math.sin(up), Math.cos(up)).multiplyScalar(low.shadow.camera.far / 2); flat.add(land, low, low.target);
      const seen = [0, -900].map(z => { // the shadows' middle, and 900 m on, away from the sun
        const eye = new THREE.OrthographicCamera(-4, 4, 4, -4, 1, 100); eye.position.set(0, 50, z); eye.up.set(0, 0, -1); eye.lookAt(0, 0, z);
        renderer.setRenderTarget(target); renderer.clear(); renderer.render(flat, eye); renderer.readRenderTargetPixels(target, 4, 4, 1, 1, px); return px[0];
      });
      renderer.setRenderTarget(null); target.dispose(); low.shadow.dispose(); land.geometry.dispose(); land.material.dispose(); return seen;
    });
    assert.ok(near > 20 && Math.abs(near - far) <= 2, `${near} ${far}`);
  });

  test('the app draws on high unless the computer chose otherwise, a choice is kept, and lamps are offered where they are drawn', async () => {
    // shortcut: an Intel Mac starts on low (lib/prefs.js) and fails here and wherever these tests look at what high alone
    // draws; choose high in its new folder before the app starts, once somebody has to run them on one
    // and the page is told how tall the models of plants stand that high alone draws (desktop/page/props.js)
    assert.deepEqual(await page.evaluate(() => [quality(), appHooks.taller.jungleleaf > 1]), ['high', true]);
    assert.equal(await page.isVisible('#qualityField'), true);
    for (const chosen of ['low', 'medium']) {
      await Promise.all([page.waitForEvent('load'), page.evaluate(q => window.desktop.setQuality(q), chosen)]);
      await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu' && window.appReady === true);
      assert.equal(await page.evaluate(() => [quality(), document.querySelector('#quality').value, 'jungleleaf' in appHooks.taller].join()), `${chosen},${chosen},false`);
      // no lamp stands along the route on low: nothing to switch there (audit, 2026-12-24)
      assert.equal(await page.isVisible('#lampsField'), chosen !== 'low');
    }
  });

  test('the app\'s sky follows the sun: the day the web\'s own light, the night darker, the moon in its phase', async () => {
    const lit = when => page.evaluate(iso => { appSky.clock.now = () => new Date(iso); appSky.apply(); const l = appSky.light(); return [l.day, l.sun, hemi.intensity / (.72 * Math.PI)]; }, when);
    const [day, sunUp, sky] = await lit('2026-06-21T06:00:00Z'); // Almaty's noon in June
    assert.deepEqual([day, sunUp, Math.round(sky * 100) / 100], [1, 1, 1]);
    const [night, sunDown, dark] = await lit('2026-06-21T19:00:00Z'); // its midnight
    assert.deepEqual([night, sunDown, Math.round(dark * 100) / 100], [0, 0, 0.2]);
  });

  test('a kids\' map is lit by a high sun no more than the web lights it, a real map as the sun stands', async () => {
    // (audit, 2026-12-24) from some 40 degrees up the pinks, creams and sands of their ground burnt to one white
    const seen = await page.evaluate(() => {
      const was = world, now = appSky.clock.now, ground = () => { appSky.apply(); return sun.intensity * sun.position.y / sun.position.length(); };
      appSky.clock.now = () => new Date('2026-07-15T07:00:00Z'); // about Almaty's noon
      const web = .95 * LEGACY_LIGHT * new THREE.Vector3(-.55, .48, .38).normalize().y; // js/render.js
      world = null; const real = ground() / web;
      world = { fair: true, T: { origin: { lat: 43.24, lon: 76.95 } } }; const kids = ground() / web;
      world = was; appSky.clock.now = now; appSky.apply();
      return { real, kids };
    });
    assert.ok(seen.real > 1.4, JSON.stringify(seen));
    assert.ok(Math.abs(seen.kids - 1) < 0.01, JSON.stringify(seen));
  });

  test('the sky shows now, or a date and time in the route\'s own local time, kept with the settings', async () => {
    await page.waitForFunction(() => !document.querySelector('#skyField').classList.contains('hidden'));
    const zone = await page.evaluate(() => window.tzlookup(...Object.values((({ lat, lon }) => ({ lat, lon }))(world && world.T ? world.T.origin : (ROUTES.find(r => r.id === routeSel).origin || mapOf(ROUTES.find(r => r.id === routeSel)).origin)))));
    assert.equal(await page.textContent('#skyZone'), zone.replace(/_/g, ' '));
    await page.selectOption('#skyMode', 'at');
    await page.fill('#skyDate', '2026-12-20'); await page.fill('#skyTime', '19:00'); await page.dispatchEvent('#skyTime', 'change');
    const chosen = await page.evaluate(() => [settings.sky.mode, settings.sky.local, appSky.clock.now().getTime()]);
    const expected = await page.evaluate(([local, z]) => {
      const p = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: z, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }).formatToParts(new Date(Date.UTC(2026, 11, 20, 12))).map(x => [x.type, x.value]));
      return Date.UTC(2026, 11, 20, 19) - (Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute) - Date.UTC(2026, 11, 20, 12));
    }, ['2026-12-20T19:00', zone]);
    assert.deepEqual(chosen.slice(0, 2), ['at', '2026-12-20T19:00']);
    assert.ok(Math.abs(chosen[2] - expected) < 5000, `${chosen[2]} ${expected}`);
    await page.selectOption('#skyMode', 'now');
    assert.ok(Math.abs(await page.evaluate(() => appSky.clock.now().getTime() - Date.now())) < 1000);
  });

  test('another copy of the settings -- an account\'s, arriving later -- shows its own lamps, headlight and sky in the app\'s fields', async () => {
    // (review, 2026-12-14) they kept the old copy's: the next touch of a sky field saved them back over the account's
    await page.waitForFunction(() => !document.querySelector('#skyField').classList.contains('hidden'));
    const seen = await page.evaluate(() => {
      replaceSettings({ ...settings, lamps: 'off', headlight: 'on', sky: { mode: 'at', local: '2026-06-21T22:30' } }, {});
      return [$('#lamps').value, $('#headlight').value, $('#skyMode').value, $('#skyDate').value, $('#skyTime').value, appSky.clock.now().getTime() !== Date.now()];
    });
    assert.deepEqual(seen, ['off', 'on', 'at', '2026-06-21', '22:30', true]);
    await page.evaluate(() => replaceSettings({ ...settings, lamps: 'auto', headlight: 'auto', sky: { mode: 'now' } }, {}));
    assert.deepEqual(await page.evaluate(() => [$('#lamps').value, $('#headlight').value, $('#skyMode').value]), ['auto', 'auto', 'now']);
  });

  test('the app rides together only with a site whose protocol overlaps its own, else names the side behind', async () => {
    const said = await page.evaluate(() => [
      protocolBehind({ oldest: PROTOCOL.oldest, current: PROTOCOL.current }),
      protocolBehind({ oldest: PROTOCOL.current + 1, current: PROTOCOL.current + 2 }),
      protocolBehind({ oldest: 0, current: PROTOCOL.oldest - 1 }),
      protocolBehind(undefined),
    ]);
    assert.deepEqual(said, [null, 'updateApp', 'siteBehind', null]);
  });

  test('the menu is in sight, and out of a full screen\'s way', { skip: process.platform === 'darwin' && 'the system\'s own, no window\'s' }, async () => {
    // (the maintainer, 2026-12-26: on Windows and Linux it was behind Alt, and nobody learnt of it) the window's own full
    // screen, twice: its events alone, stood in for, missed what Electron does after them (review)
    const seen = await app.evaluate(async ({ BrowserWindow }) => {
      const win = BrowserWindow.getAllWindows()[0], shown = [win.isMenuBarVisible()];
      for (const full of [true, false, true, false]) {
        win.setFullScreen(full);
        while (win.isFullScreen() !== full) await new Promise(done => setTimeout(done, 50));
        shown.push(win.isMenuBarVisible());
      }
      return shown;
    });
    assert.deepEqual(seen, [true, false, true, false, true]);
  });

  test('a double click where the page has no control turns the window full screen and back, as a video player\'s', async () => {
    // (the maintainer, 2026-12-16) the window's own full screen, the View menu's item's -- stood in for here: a Mac's
    // would take a space of its own
    await app.evaluate(({ BrowserWindow }) => {
      const win = BrowserWindow.getAllWindows()[0];
      let full = false;
      globalThis.fullScreens = [];
      win.isFullScreen = () => full;
      win.setFullScreen = on => { full = on; globalThis.fullScreens.push(on); };
    });
    // the app answers an asking after every word the page sent before it: what was sent has arrived
    const asked = async () => { await page.evaluate(() => window.desktop.stopSearch()); return app.evaluate(() => globalThis.fullScreens); };
    const section = page.locator('#menu section.box').first(), { height } = await section.boundingBox();
    await section.dblclick({ position: { x: 8, y: Math.round(height / 2) } }); // a section's own margin
    // a control whose first click uncovers what has none -- as Start shows the loading screen -- keeps the second (review)
    await page.evaluate(() => {
      const button = Object.assign(document.createElement('button'), { id: 'uncovers', type: 'button', textContent: 'Start', onclick: () => showLoading(true) });
      button.style.cssText = 'position:fixed;left:40px;top:40px;z-index:40;padding:20px';
      document.body.append(button);
    });
    await page.dblclick('#uncovers');
    await page.evaluate(() => { showLoading(false); document.getElementById('uncovers').remove(); });
    assert.deepEqual(await asked(), []);
    await page.dblclick('#menu .lead'); // the menu's words outside its sections
    assert.deepEqual(await asked(), [true]);
    await page.evaluate(() => { $('#menu').classList.add('hidden'); $('#gl').classList.remove('hidden'); });
    try {
      await page.dblclick('#gl'); // the scene
      assert.deepEqual(await asked(), [true, false]);
    } finally {
      await page.evaluate(() => { $('#menu').classList.remove('hidden'); $('#gl').classList.add('hidden'); });
    }
  });

  test('a snapshot is the window as it is, and all of a ride\'s go into the folder chosen, none over a file there', async () => {
    // (the maintainer, 2026-12-16) the app photographs its own window; the folder, the system's window's choice, is
    // stood in for
    assert.deepEqual(await page.evaluate(async () => [...new Uint8Array(await window.desktop.capture())].slice(0, 3)), [0xFF, 0xD8, 0xFF]);
    const folder = mkdtempSync(path.join(tmpdir(), 'virtual-ride-shots-')), first = 'virtual-ride-sokol-20261216-1430-01.jpg';
    writeFileSync(path.join(folder, first), 'kept');
    await app.evaluate(({ dialog }, dir) => { dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] }); }, folder);
    const saved = await page.evaluate(async name => {
      const jpeg = new Uint8Array(await window.desktop.capture());
      return window.desktop.saveShots([{ name, bytes: jpeg }, { name: name.replace('-01.', '-02.'), bytes: jpeg }]);
    }, first);
    assert.deepEqual(saved, { saved: 2 });
    assert.equal(readFileSync(path.join(folder, first), 'utf8'), 'kept');
    assert.deepEqual(readdirSync(folder).sort(), [first.replace('.jpg', '-2.jpg'), first, first.replace('-01.', '-02.')].sort());
    // a name of anyone else's making is refused, nothing asked
    assert.deepEqual(await page.evaluate(() => window.desktop.saveShots([{ name: '../../x.jpg', bytes: new Uint8Array([0xFF, 0xD8, 0xFF, 0]) }])), { saved: 0, error: 'refused' });
  });

  test('the window stays on the app\'s page and opens no other', async () => {
    const opened = await page.evaluate(() => window.open('https://evil.example/') === null);
    await page.evaluate(() => { location.href = 'https://evil.example/'; });
    await page.waitForTimeout(500);
    assert.equal(opened, true);
    assert.match(page.url(), /^app:\/\/trainer\/virtual-ride\.html/);
    assert.equal(app.windows().length, 1);
  });

  test('the menu\'s music plays by itself at the volume kept: as an account\'s settings arrive, and from the start', async () => {
    // (#823) it waited for the first press, as a browser makes a page do
    const heard = () => page.evaluate(() => { const m = document.querySelector('#music'); return [m.paused, m.volume]; });
    const arrives = musicVol => page.evaluate(volume => replaceSettings({ ...settings, musicVol: volume }, {}), musicVol);
    await arrives(0);
    assert.deepEqual(await heard(), [true, 0]);
    await arrives(10);
    assert.deepEqual(await heard(), [false, 0.05]);
    await page.reload(); // the app opened again, nothing pressed in it
    await page.waitForFunction(() => window.appReady === true, null, { timeout: 60000 });
    assert.deepEqual(await heard(), [false, 0.05]);
  });

  test('the menu\'s music plays by itself where the account\'s settings arrive before the app\'s part of the page has run', async () => {
    // (#823 review) the site may answer first: what would start the music as they arrive is not listening yet
    await page.evaluate(() => replaceSettings({ ...settings, musicVol: 0 }, {}));
    await page.addInitScript(() => document.addEventListener('DOMContentLoaded', () => replaceSettings({ ...settings, musicVol: 20 }, {}), { once: true }));
    await page.reload();
    await page.waitForFunction(() => window.appReady === true, null, { timeout: 60000 });
    assert.deepEqual(await page.evaluate(() => { const m = document.querySelector('#music'); return [m.paused, m.volume]; }), [false, 0.1]);
  });

  test('a page whose 3D is lost as it starts -- the card\'s process has failed -- starts whole all the same, its last line the version alone', async () => {
    // (issue #864) a context that is lost names nothing. The last test here: what it puts into the page stays in it
    await page.addInitScript(() => {
      const named = WebGL2RenderingContext.prototype.getExtension;
      WebGL2RenderingContext.prototype.getExtension = function (name) { return name === 'WEBGL_debug_renderer_info' ? null : named.call(this, name); };
    });
    await page.reload();
    await page.waitForFunction(() => window.appReady === true, null, { timeout: 60000 });
    assert.match(await page.textContent('#appVersion'), /^Virtual Ride \d+\.\d+\.\d+$/);
  });
});

describe('low on a card too weak for it', () => {
  let app, page;
  before(async () => {
    const data = mkdtempSync(path.join(tmpdir(), 'virtual-ride-'));
    writeFileSync(path.join(data, 'prefs.json'), JSON.stringify({ computer: { quality: 'low' } }));
    app = await electron.launch({
      args: [path.resolve(here, '..'), '--mute-audio', ...(process.platform === 'linux' ? ['--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'] : [])],
      env: { ...process.env, VIRTUAL_RIDE_SITE: 'http://127.0.0.1:9', VIRTUAL_RIDE_USER_DATA: data, VIRTUAL_RIDE_ANSWERS: '0' },
    });
    page = await app.firstWindow();
    await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu' && window.appReady === true, null, { timeout: 60000 });
  });
  after(async () => { await app.close(); });

  // a ride whose frames take as long as `takes` says of the picture's points and smoothing, in place of the card's own work
  const ride = takes => page.evaluate(async takes => {
    const wait = new Function('samples', 'size', `return ${takes}`), sharp = Math.min(window.devicePixelRatio || 1, 1.6);
    appHooks.render = () => { const end = performance.now() + wait(rt.samples, renderer.getPixelRatio() / sharp); while (performance.now() < end); };
    settings.mode = 'free'; settings.bots = 0; startRace();
  }, takes).then(() => page.waitForFunction(() => phase === 'countdown' && !!world, null, { timeout: 60000 }));
  const drawn = () => page.evaluate(() => [rt.samples, +(renderer.getPixelRatio() / Math.min(window.devicePixelRatio || 1, 1.6)).toFixed(2), rt.width === renderer.domElement.width]);

  test('a picture as smooth as the web\'s at first is made cheaper till the ride runs, and no further', async () => {
    // (issue #864) an old Mac's card, its frames as long as the points it draws
    assert.deepEqual(await drawn(), [4, 1, true]);
    await ride('samples ? 100 : 48 * size * size');
    await page.waitForFunction(() => window.appPace.step === 2, null, { timeout: 40000 });
    assert.deepEqual(await drawn(), [0, 0.8, true]);
    await page.waitForTimeout(4000); // one look more: it runs
    assert.deepEqual(await drawn(), [0, 0.8, true]);
  });
});

test('a Mac with no card whatever way it is asked for starts itself anew twice and stays, and the next start shows its list at once', { skip: process.platform !== 'darwin' && 'a Mac\'s alone' }, async () => {
  const data = mkdtempSync(path.join(tmpdir(), 'virtual-ride-')), mark = `smoke-of=${path.basename(data)}`, sleep = ms => new Promise(on => { setTimeout(on, ms); });
  const args = [path.resolve(here, '..'), '--mute-audio', '--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader', `--${mark}`];
  const env = { ...process.env, VIRTUAL_RIDE_SITE: 'http://127.0.0.1:9', VIRTUAL_RIDE_USER_DATA: data, VIRTUAL_RIDE_ANSWERS: '' };
  const way = () => existsSync(path.join(data, 'prefs.json')) && JSON.parse(readFileSync(path.join(data, 'prefs.json'), 'utf8')).computer.card.way;
  const running = () => spawnSync('pgrep', ['-f', mark]).stdout.toString().split('\n').filter(Boolean).map(Number); // each start is a process of its own
  try {
    spawn(ELECTRON, args, { env, stdio: 'ignore' });
    for (let i = 0; i < 200 && way() !== 2; i++) await sleep(100);
    assert.equal(way(), 2);
    await sleep(2500);
    const third = running();
    assert.equal(third.length, 1);
    await sleep(2500);
    assert.deepEqual([running(), way()], [third, 2]);
  } finally {
    for (let quiet = 0; quiet < 15; quiet++) { for (const pid of running()) { quiet = 0; process.kill(pid, 'SIGKILL'); } await sleep(100); }
  }
  const app = await electron.launch({ args, env });
  try {
    const list = await app.browserWindow(await app.firstWindow());
    for (let i = 0; i < 100 && !await list.evaluate(win => win.isVisible()); i++) await sleep(100);
    assert.deepEqual([await list.evaluate(win => win.isVisible()), way()], [true, 2]);
  } finally { await app.close(); }
});

test('a Mac\'s card whose process fails on and on is asked for the other way at the next start, and that way is kept', { skip: process.platform !== 'darwin' && 'a Mac\'s alone' }, async () => {
  const data = mkdtempSync(path.join(tmpdir(), 'virtual-ride-')), kept = () => JSON.parse(readFileSync(path.join(data, 'prefs.json'), 'utf8')).computer?.card?.way;
  writeFileSync(path.join(data, 'prefs.json'), '{}');
  const started = async check => {
    const app = await electron.launch({ args: [path.resolve(here, '..'), '--mute-audio'], env: { ...process.env, VIRTUAL_RIDE_SITE: 'http://127.0.0.1:9', VIRTUAL_RIDE_USER_DATA: data, VIRTUAL_RIDE_ANSWERS: '0' } });
    try { await (await app.firstWindow()).waitForFunction(() => window.appReady === true, null, { timeout: 60000 }); await check(app); } finally { await app.close(); }
  };
  // the process gone, and what the engine says it draws with from then on
  const gone = (app, drawn) => app.evaluate(({ app }, drawn) => { app.getGPUFeatureStatus = () => ({ gpu_compositing: drawn }); app.emit('child-process-gone', {}, { type: 'GPU', reason: 'crashed' }); }, drawn);
  await started(async app => {
    await gone(app, 'enabled'); // begun anew, the card draws on
    assert.equal(kept(), undefined);
    await gone(app, 'disabled_software');
    assert.equal(kept(), 1);
  });
  await started(async app => { await gone(app, 'disabled_software'); assert.equal(kept(), 1); });
});

describe('a ride under way and the menu', () => {
  let app, page;

  before(async () => {
    app = await electron.launch({
      args: [path.resolve(here, '..'), ...(process.platform === 'linux' ? ['--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'] : [])],
      // who rides, answered with its first row, Guest; the question a menu choice asks in a ride, with "keep riding"
      env: { ...process.env, VIRTUAL_RIDE_SITE: 'http://127.0.0.1:9', VIRTUAL_RIDE_USER_DATA: mkdtempSync(path.join(tmpdir(), 'virtual-ride-')), VIRTUAL_RIDE_ANSWERS: '0,1' },
    });
    page = await app.firstWindow();
    await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu' && window.appReady === true, null, { timeout: 60000 });
  });

  after(async () => { await app.close(); });

  test('another language chosen while riding asks first, and riding on keeps the ride where it was', async () => {
    await page.evaluate(() => { phase = 'race'; window.stillRiding = true; });
    await app.evaluate(({ Menu }) => {
      const languages = Menu.getApplicationMenu().items.find(item => item.submenu && item.submenu.items.some(i => i.label === 'English'));
      languages.submenu.items.find(i => !i.checked).click();
    });
    await page.waitForTimeout(2000);
    assert.deepEqual(await page.evaluate(() => [window.stillRiding, phase]), [true, 'race']);
  });
});

describe('a ride with the headlight', () => {
  let app, page;

  before(async () => {
    app = await electron.launch({
      args: [path.resolve(here, '..'), ...(process.platform === 'linux' ? ['--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'] : [])],
      env: { ...process.env, VIRTUAL_RIDE_SITE: 'http://127.0.0.1:9', VIRTUAL_RIDE_USER_DATA: mkdtempSync(path.join(tmpdir(), 'virtual-ride-')), VIRTUAL_RIDE_ANSWERS: '0' },
    });
    page = await app.firstWindow();
    await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu' && window.appReady === true, null, { timeout: 60000 });
    // a runner draws in software, and a frame longer than FROZEN_S (js/ride.js, 5 s) stands the ride still: on the city's
    // ring at night one took 6.7 s there, and its countdown never ended (2026-12-28). So a lit route that draws the least,
    // and half as fine
    await page.evaluate(() => { settings.mode = 'free'; settings.bots = 0; settings.headlight = 'auto'; renderer.setPixelRatio(0.5); onResize(); pickRoute('industrialka'); startRace(); });
    await page.waitForFunction(() => phase === 'countdown' && !!world, null, { timeout: 240000 });
  });

  after(async () => { await app.close(); });

  test('the rider\'s tyres roll as the bike chosen does, as fast as it rides, and stand still in a pause', async () => {
    // (the maintainer, 2026-12-21) a mountain bike's rustle and its knobs' buzz, at the speed ridden, looped between the
    // files' margins; a pause stands the bike still, its tyres too, and another bike is another voice (review). The pack
    // is not built here: each layer is given a buffer of noise of the files' length, and what its nodes play is read --
    // the gain and the pace on the nodes themselves, and the sound out of the tyres' filters (review: a test reading
    // only the targets the code wrote could not fail)
    await page.evaluate(() => { settings.musicVol = 50; settings.bikeType = 'mtb'; soundStart(); setDemo(200); });
    // under way: some 8 km/h and more (the demo's 200 W from standing)
    await page.waitForFunction(() => phase === 'race' && Sound.tyre && Sound.tyre.kind === 'mtb' && Sound.tyre.at.rate > 0.25, null, { timeout: 120000 });
    await page.waitForFunction(() => {
      const T = SOUND_TABLE.tyres, c = Sound.ctx;
      if (!window.noiseTyre) {
        const b = window.noiseTyre = c.createBuffer(2, c.sampleRate * (T.period + 2 * T.margin), c.sampleRate);
        for (let ch = 0; ch < 2; ch++) b.getChannelData(ch).forEach((_, i, d) => { d[i] = Math.random() * 2 - 1; });
        window.tyreOut = c.createAnalyser(); Sound.tyre.ear.connect(window.tyreOut);
      }
      Sound.tyre.layers.forEach(l => { if (!l.src) l.buf = window.noiseTyre; });
      return Sound.tyre.layers.every(l => l.src && l.gain > 0);
    }, null, { timeout: 60000 });
    await page.waitForFunction(() => Sound.tyre.layers.every(l => Math.abs(l.g.gain.value - l.gain) < 0.02 && Math.abs(l.src.playbackRate.value - Sound.tyre.at.rate) < 0.05), null, { timeout: 60000 });
    const rolling = await page.evaluate(() => {
      const T = SOUND_TABLE.tyres, at = Sound.tyre.at, out = new Float32Array(2048);
      window.tyreOut.getFloatTimeDomainData(out);
      return {
        layers: Sound.tyre.layers.map(l => [l.name, l.src.loop, l.src.loopStart === T.margin, l.src.loopEnd === T.margin + T.period]),
        rms: Math.sqrt(out.reduce((sum, x) => sum + x * x, 0) / out.length), rate: at.rate, kmh: me.v * 3.6,
      };
    });
    assert.deepEqual(rolling.layers, [['tyre-mtb', true, true, true], ['knobs-mtb', true, true, true]]);
    assert.ok(rolling.rms > 0.001, JSON.stringify(rolling)); // heard out of the tyres' filters
    assert.ok(Math.abs(rolling.rate - rolling.kmh / 30) < 0.1, JSON.stringify(rolling));
    await page.locator('#btnPause').click({ timeout: 120000 });
    await page.waitForFunction(() => paused && Sound.tyre.layers.every(l => l.g.gain.value < 0.001), null, { timeout: 60000 });
    await page.evaluate(() => { settings.bikeType = 'road'; });
    await page.waitForFunction(() => Sound.tyre.kind === 'road', null, { timeout: 60000 });
    assert.deepEqual(await page.evaluate(() => Sound.tyre.layers.map(l => l.name)), ['tyre-road']); // a slick's rustle alone
    await page.locator('#btnResume').click({ timeout: 120000 });
    await page.evaluate(() => { settings.musicVol = 0; });
  });

  test('its button beside the view\'s goes round by itself, on and off, and says which', async () => {
    const button = page.locator('#btnLight');
    const seen = [];
    for (let press = 0; press < 3; press++) {
      // a press is answered at the ride's next frame, and a runner draws a ride in software: its three presses take
      // 40 to 70 s there, and one of them passed the 30 s a press has by default on two runs of four (2026-12-13)
      await button.click({ timeout: 120000 });
      seen.push(await page.evaluate(() => [settings.headlight, document.querySelector('#btnLight').dataset.mode, document.querySelector('#btnLight').getAttribute('aria-label')]));
    }
    assert.deepEqual(seen.map(s => s.slice(0, 2)), [['on', 'on'], ['off', 'off'], ['auto', 'auto']]);
    assert.ok(seen.every(s => s[2] && s[2].length > 5), JSON.stringify(seen));
  });

  test('the bloom reads the lights\' own mark and nothing else, and the lamps along the route and the headlight make it', async () => {
    // (review, 2026-12-14) the mark's own test passed with the frame's bloom reading brightness again, or a lamp unmarked
    const seen = await page.evaluate(async () => {
      const { GLOW_PASS } = await import('./../../app/glow.js'), marked = m => !!m && m.customProgramCacheKey().startsWith('a light');
      const heads = []; scenery.traverse(o => { if (o.isInstancedMesh && o.parent && o.parent.name === 'lamps') heads.push(marked(o.material)); });
      const lamps = []; scene.traverse(o => { if (o.isMesh && o.geometry.type === 'SphereGeometry' && o.geometry.parameters.radius === 0.035) lamps.push(marked(o.material)); });
      return { pass: appPost.pass() === GLOW_PASS, heads, lamps };
    });
    assert.equal(seen.pass, true);
    assert.ok(seen.heads.includes(true), JSON.stringify(seen)); // a street lamp's head among the lamps' meshes
    assert.ok(seen.lamps.length && seen.lamps.every(Boolean), JSON.stringify(seen));
  });

  test('the wheels of a rider\'s model roll by the road under them, with the pedals still', async () => {
    // (#803) turned by the pedals, they stood still down every hill
    await page.waitForFunction(() => appRiders.on() && playerAvatar.real, null, { timeout: 120000 });
    const seen = await page.evaluate(() => {
      const wheels = playerAvatar.real.wheels, at = new THREE.Vector3(), turned = s => { poseRider(playerAvatar, 1, s); return wheels.map(w => w.rotation.x); };
      const from = turned(0), to = turned(10); // ten metres of road
      return wheels.map((w, i) => {
        let tyre = 0; // the wheel's own height, out from its axle
        w.traverse(o => { if (o.isMesh) for (let k = 0; k < o.geometry.attributes.position.count; k++) { at.fromBufferAttribute(o.geometry.attributes.position, k); tyre = Math.max(tyre, Math.hypot(at.y, at.z)); } });
        return (to[i] - from[i]) * tyre * playerAvatar.g.scale.x;
      });
    });
    assert.equal(seen.length, 2);
    for (const metres of seen) assert.ok(Math.abs(metres - 10) < 0.1, JSON.stringify(seen));
  });

  test('at speed the lamp rides on the handlebar, not a frame behind it in the rider\'s neck', async () => {
    await page.evaluate(() => { settings.headlight = 'on'; phase = 'race'; });
    // 108 km/h: a lamp set from where the bike stood the frame before trailed it by half a metre
    const off = await page.evaluate(() => new Promise(done => {
      let frames = 0, worst = 0;
      const bar = new THREE.Vector3();
      appHooks.placed.push(() => {
        me.v = 30;
        playerAvatar.g.updateMatrixWorld();
        worst = Math.max(worst, bar.set(0, 0.97, 0.6).applyMatrix4(playerAvatar.g.matrixWorld).distanceTo(appHeadlight.lamp()));
        if (++frames === 40) done(worst);
      });
    }));
    assert.ok(off < 0.02, `the lamp is ${off.toFixed(2)} m off the bar`);
  });

  test('a real map\'s night keeps its real sky: no deep space, the night\'s own dome', async () => {
    // (the maintainer, 2026-12-16) deep space is the kids' maps' alone
    const seen = await page.evaluate(async () => {
      const was = appSky.clock.now;
      appSky.clock.now = () => new Date('2026-12-09T18:30:00Z'); appSky.apply(); // half past eleven at night in Almaty
      await new Promise(done => setTimeout(done, 500)); // frames of it
      const out = { fair: !!world.fair, sun: appSky.seen().sun.alt, shown: appDeepSpace.shown(), drawn: scene.getObjectByName('deep space').visible, top: sky.material.uniforms.top.value.getHex() };
      appSky.clock.now = was; appSky.apply();
      return out;
    });
    assert.equal(seen.fair, false);
    assert.ok(seen.sun < -20, JSON.stringify(seen));
    assert.deepEqual([seen.shown, seen.drawn], [0, false]);
    assert.notEqual(seen.top, 0x040310); // the kids' night's violet black (sky.js PALETTES.deep)
  });

  test('a cloud leans with the world as the rider\'s eyes lean in a bend', async () => {
    // (#783) its puffs stood upright on the screen under a horizon that leant. The clouds seen upside down, that picture
    // turned back: the clouds as they are
    const seen = await page.evaluate(() => {
      const clouds = scene.getObjectByName('softClouds'), { centre, size } = clouds.geometry.attributes, N = 96, all = 4 * N * N;
      const target = new THREE.WebGLRenderTarget(N, N), eye = new THREE.PerspectiveCamera(40, 1, 1, 1e5), at = new THREE.Vector3().fromBufferAttribute(centre, 0);
      const shot = roll => {
        const pixels = new Uint8Array(all); eye.position.set(at.x, at.y, at.z + size.getX(0)); eye.lookAt(at); eye.rotateZ(roll);
        renderer.setRenderTarget(target); renderer.clear(); renderer.render(clouds, eye); renderer.readRenderTargetPixels(target, 0, 0, N, N, pixels); renderer.setRenderTarget(null);
        return pixels;
      };
      const turned = pixels => pixels.map((_, i) => pixels[all - 4 - (i - i % 4) + i % 4]), apart = (a, b) => a.reduce((sum, v, i) => sum + Math.abs(v - b[i]), 0) / all;
      const up = shot(0);
      return { drawn: apart(up, turned(up)), off: apart(up, turned(shot(Math.PI))) };
    });
    // against its own picture, which is not the same upside down: the day's sky picks the cloud, and by night most are too
    // dim for a measure of their own (CI, 2027-01-02)
    assert.ok(seen.off < seen.drawn / 100, JSON.stringify(seen));
  });

  test('the kids\' deep space and glowing portal draw, and a real map\'s arches are left as they were', async () => {
    // (review, 2026-12-16) no kids' map is built here: their shaders are drawn once, small, apart from the ride -- a fault
    // in them reached no test
    const seen = await page.evaluate(async () => {
      const { pictureShader } = await import('./../../app/deep-space.js'), { glowingPortal } = await import('./../../app/portal.js');
      const stage = new THREE.Scene(), eye = new THREE.PerspectiveCamera(90, 1, 0.1, 2000), target = new THREE.WebGLRenderTarget(8, 8), before = renderer.info.programs.length;
      stage.add(new THREE.Mesh(new THREE.SphereGeometry(1, 8, 6), new THREE.ShaderMaterial({ side: THREE.BackSide, depthTest: false,
        vertexShader: 'varying vec3 vDir; void main(){ vDir = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }', fragmentShader: pictureShader() })));
      const map = new THREE.DataTexture(new Uint8Array([140, 240, 220, 255]), 1, 1); map.needsUpdate = true;
      const amount = { glow: { value: 1 }, shine: { value: 1 } };
      [glowingPortal(new THREE.MeshBasicMaterial({ map }), true, amount), glowingPortal(new THREE.MeshLambertMaterial({ vertexColors: true }), false, amount)].forEach(m => {
        const box = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.5, 0.5), m); box.position.z = -2; stage.add(box);
      });
      // and deep space as the sky draws it, the picture's ball and its stars, their own materials
      ['deep space', 'deep space stars'].forEach(name => { const o = scene.getObjectByName(name).clone(); o.visible = true; stage.add(o); });
      renderer.setRenderTarget(target); renderer.render(stage, eye); renderer.setRenderTarget(null);
      const keys = []; Object.values(world.arches).flat().forEach(g => g && g.traverse(o => { if (o.isMesh) [].concat(o.material).forEach(m => keys.push(m.customProgramCacheKey())); }));
      return { broken: renderer.info.programs.filter(p => p.diagnostics && !p.diagnostics.runnable).map(p => p.name), portal: renderer.info.programs.filter(p => /portal (runes|stones)/.test(p.cacheKey || '')).length, made: renderer.info.programs.length - before, keys };
    });
    assert.deepEqual(seen.broken, []);
    assert.ok(seen.portal >= 2, JSON.stringify(seen)); // the runes' and the stones' drawn
    assert.ok(seen.made >= 5, JSON.stringify(seen)); // and the picture's, its ball's and its stars'
    assert.ok(seen.keys.length > 0);
    assert.equal(seen.keys.filter(k => k.includes('portal')).length, 0);
  });

  test('a chosen moment arriving with an account\'s settings in a ride leaves the ride\'s sky as it was, and is the menu\'s after it', async () => {
    // (review, 2026-12-14) a member's account refusing a save mid-ride sends its copy back: the sky jumped back to it
    const seen = await page.evaluate(async () => {
      phase = 'race';
      const before = appSky.clock.now().getTime();
      replaceSettings({ ...settings, sky: { mode: 'at', local: '2026-06-21T03:00' } }, {});
      const during = appSky.clock.now().getTime() - before;
      startMenu();
      await new Promise(done => setTimeout(done, 500)); // a frame or two of the menu
      return { during, after: $('#skyMode').value, date: $('#skyDate').value, jumped: Math.abs(appSky.clock.now().getTime() - before) > 3600000 };
    });
    assert.ok(seen.during >= 0 && seen.during < 5000, JSON.stringify(seen));
    assert.deepEqual([seen.after, seen.date, seen.jumped], ['at', '2026-06-21', true]);
  });

  test('the kits\' list left open is drawn again on a bike chosen mid-ride once back in the menu, and not in the ride', async () => {
    // (review, 2026-12-19) all its pictures drawn at once would stall the ride; and the menu's first frame never drew it:
    // poseRider's own phase, the pedals', hid the page's
    await page.evaluate(() => { if (phase !== 'menu') startMenu(); }); // the block's ride, where it is still on
    await page.waitForFunction(() => phase === 'menu' && appRiders.on(), null, { timeout: 120000 });
    await page.click('#kitBtn');
    await page.evaluate(() => startRace());
    await page.waitForFunction(() => phase === 'countdown' && !!world, null, { timeout: 240000 });
    const before = await page.evaluate(() => appRiders.pictures());
    // another bike, its files not yet here, as an account's settings arriving mid-ride would bring it
    await page.evaluate(() => { settings.bikeType = 'gravel'; setPreview(settings.char); });
    await page.waitForFunction(() => appRiders.pictured() === 'bike_gravel/drops-high', null, { timeout: 120000 });
    const inRide = await page.evaluate(() => appRiders.pictures());
    await page.evaluate(() => startMenu());
    await page.waitForFunction(was => appRiders.pictures() > was, inRide, { timeout: 60000 });
    const seen = await page.evaluate(was => ({ drawn: appRiders.pictures() - was, shown: document.querySelectorAll('#kitPick .kit img').length }), inRide);
    await page.click('#kitBtn');
    assert.equal(inRide, before); // none in the ride
    assert.ok(seen.shown > 0 && seen.drawn === seen.shown, JSON.stringify(seen)); // all at the menu's first frames
  });

  test('a river under the route\'s bridge runs down in its channel, not at its brim', async () => {
    // (audit, 2026-12-24) laid on the land, which is left out over a channel, Granfondo's rivers stood level with Al-Farabi
    await page.evaluate(() => { if (phase !== 'menu') startMenu(); pickRoute('granfondo'); startRace(); });
    await page.waitForFunction(() => phase === 'countdown' && !!world && world.route.id === 'granfondo' && !!scenery.getObjectByName('riverFlow'), null, { timeout: 240000 });
    const seen = await page.evaluate(() => {
      const T = world.T, over = [];
      scenery.traverse(o => {
        if (o.name !== 'riverFlow') return;
        const p = o.geometry.attributes.position;
        for (let i = 0; i < p.count; i++) {
          const n = routeNearest(T, p.getX(i), p.getZ(i));
          if (n.d < T.route.width / 2 && onBridge(T, n.s)) over.push(p.getY(i) - n.y);
        }
      });
      startMenu();
      return { points: over.length, highest: Math.max(...over) };
    });
    assert.ok(seen.points > 20 && seen.highest < -4, JSON.stringify(seen)); // js/world.js RIVER_UNDER_M, 4.5 m
  });

  test('the Sea of Monsters is drawn with no program of the card\'s broken', async () => {
    // (review, 2027-01-02) a light meant for a village's windows broke the material half of that map's things share: its
    // palms, gulls and lighthouse were gone, their shadows alone on the sand, and no test saw it
    await page.evaluate(() => { if (phase !== 'menu') startMenu(); pickRoute('sea-of-monsters'); startRace(); });
    await page.waitForFunction(() => phase === 'countdown' && !!world && world.route.id === 'sea-of-monsters', null, { timeout: 240000 });
    const seen = await page.evaluate(async () => {
      await new Promise(done => setTimeout(done, 1000)); // the app's own frame has gone over the new map's materials
      renderer.compile(scene, camera); // what is out of sight too
      const programs = renderer.info.programs;
      programs.forEach(p => p.getUniforms()); // a program is found whole or broken as it is first used
      const broken = programs.filter(p => p.diagnostics && !p.diagnostics.runnable).map(p => p.cacheKey.slice(0, 200));
      startMenu();
      return { high: quality() === 'high', many: programs.length > 20, broken };
    });
    assert.deepEqual(seen, { high: true, many: true, broken: [] });
  });
});

describe('the app with members kept on this computer', () => {
  test('starts on its own list of who rides -- the members as they were added, Guest, adding an account -- and rides as the one chosen', async () => {
    const data = mkdtempSync(path.join(tmpdir(), 'virtual-ride-')), site = 'http://127.0.0.1:9', signIn = path.join(data, 'sign-in.txt');
    const kept = (id, name) => ({ id, name, tokenId: id, site, token: null });
    writeFileSync(path.join(data, 'accounts.json'), JSON.stringify({ accounts: [kept(7, 'Parent'), kept(8, 'Child')], current: 8 }));
    const app = await electron.launch({
      args: [path.resolve(here, '..'), ...(process.platform === 'linux' ? ['--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'] : [])],
      // a sign-in, should one begin, writes its address to a file in place of opening a browser
      env: { ...process.env, VIRTUAL_RIDE_SITE: site, VIRTUAL_RIDE_USER_DATA: data, VIRTUAL_RIDE_ANSWERS: '', VIRTUAL_RIDE_OPEN_FILE: signIn },
    });
    try {
      const list = await app.firstWindow();
      await list.waitForSelector('#list button');
      const seen = await list.evaluate(() => ({
        title: document.title, rows: [...document.querySelectorAll('#list button:not(.remove)')].map(b => b.textContent),
        focused: document.activeElement.textContent, cancel: document.getElementById('cancel').hidden,
      }));
      assert.equal(seen.rows.length, 4);
      assert.deepEqual(seen.rows.slice(0, 2), ['Parent', 'Child']);
      assert.deepEqual([seen.focused, seen.cancel], ['Child', true]); // the one who rode last under the hand; no Cancel
      const opened = app.waitForEvent('window');
      await list.click('#list li:nth-child(3) button'); // Guest
      const page = await opened;
      await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu', null, { timeout: 60000 });
      assert.equal(app.windows().length, 1); // the list is gone, the rider's window stays
      // the row pressed rides: Guest, not Child who rode last and stands before it, nor the row after it, which adds an account
      assert.equal(JSON.parse(readFileSync(path.join(data, 'accounts.json'), 'utf8')).current, 'guest');
      assert.equal(existsSync(signIn), false);
    } finally { await app.close(); }
  });

  test('deletes an account by its basket with all the app keeps of it, once its member has said yes to what goes', async () => {
    // (the maintainer, 2026-12-25)
    const told = []; // what reaches the site
    const door = http.createServer((request, answer) => {
      if (request.method === 'GET') return answer.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify({ name: 'Parent' }));
      told.push(`${request.method} ${request.url} ${request.headers.authorization}`);
      return answer.writeHead(204).end();
    });
    await new Promise(open => { door.listen(0, '127.0.0.1', open).unref(); }); // an app that never starts fails the test, not hangs it
    const data = mkdtempSync(path.join(tmpdir(), 'virtual-ride-')), site = `http://127.0.0.1:${door.address().port}`, host = `127.0.0.1_${door.address().port}`;
    const write = (file, content) => { mkdirSync(path.dirname(path.join(data, file)), { recursive: true }); writeFileSync(path.join(data, file), JSON.stringify(content)); };
    write('accounts.json', { accounts: [[7, 'Parent'], [8, 'Child']].map(([id, name]) => ({ id, name, tokenId: id + 10, site, token: 'AAAA' })), current: 7 });
    write('prefs.json', { guest: { lang: 'en' }, 7: { lang: 'kk', devices: ['of Parent'] }, 8: { lang: 'en', devices: ['of Child'] } });
    for (const [id, name] of [[7, 'Parent'], [8, 'Child']]) {
      write(`rides/${host}/${id}/ride-0000${id}.json`, { client_id: `ride-0000${id}`, by: name });
      write(`rides/${host}/${id}/refused/ride-1000${id}.json`, { client_id: `ride-1000${id}`, by: name, refused: 'why' });
      write(`copies/${host}/${id}.json`, { '/api/v1/virtual-ride/me': { name } });
      write(`Partitions/account-${id}/Local Storage/kept.json`, { of: name });
    }
    const speaking = word => readdirSync(data, { recursive: true, withFileTypes: true }).filter(f => f.isFile() && readFileSync(path.join(f.parentPath, f.name)).includes(word)).map(f => f.name).sort();
    // Chromium renames its cache's files as it goes: one gone between the list and the reading, all is read again
    const speaks = (word, tries = 20) => { try { return speaking(word); } catch (error) { if (error.code !== 'ENOENT' || !tries) throw error; return speaks(word, tries - 1); } };
    const files = speaks('Parent');
    assert.equal(files.length, 6); // the list, the choices, two rides, the copies, the storage
    const app = await electron.launch({
      args: [path.resolve(here, '..'), ...(process.platform === 'linux' ? ['--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'] : [])],
      env: { ...process.env, VIRTUAL_RIDE_SITE: site, VIRTUAL_RIDE_USER_DATA: data, VIRTUAL_RIDE_ANSWERS: '' },
    });
    try {
      const list = await app.firstWindow(), words = TEXT.kk; // the language of the one who rode last
      await list.waitForSelector('#list button');
      // a basket beside each member, none beside Guest and adding an account
      const baskets = () => list.evaluate(() => [...document.querySelectorAll('#list li')].map(li => { const b = li.querySelector('.remove'); return b && b.getAttribute('aria-label'); }));
      assert.deepEqual(await baskets(), [...['Parent', 'Child'].map(name => words.removeAccount.replace('{name}', name)), null, null]);
      // where the app keeps an account's storage is where the deletion looks for it
      assert.equal(await app.evaluate(({ session }) => session.fromPartition('persist:account-9').getStoragePath()), path.join(data, 'Partitions', 'account-9'));
      // the token as the system would open it, or not; an uncaught error's window, which nobody here would close, thrown away
      const opens = token => app.evaluate(({ dialog, safeStorage }, kept) => { safeStorage.decryptString = () => { if (!kept) throw new Error('locked'); return kept; }; dialog.showErrorBox = () => {}; }, token);
      await opens(null);
      const answer = said => app.evaluate(({ dialog }, pressed) => { globalThis.asks = []; dialog.showMessageBoxSync = (_window, asked) => { globalThis.asks.push(asked); return pressed; }; }, said);
      const asks = () => app.evaluate(() => globalThis.asks);
      await answer(1); // Cancel, the one under the hand
      await list.click('#list li:first-child .remove');
      // an answer of the site's as an earlier version let the browser's cache keep it, written there a moment later
      await app.evaluate(async ({ net }, address) => (await net.fetch(address, { credentials: 'omit' })).text(), `${site}/api/v1/virtual-ride/me`);
      let everything = files;
      for (let i = 0; i < 100 && everything.length === files.length; i++) { await new Promise(on => { setTimeout(on, 50); }); everything = speaks('Parent'); }
      assert.ok(everything.length > files.length, 'the site\'s answer is in the cache');
      const [asked] = await asks();
      assert.deepEqual([asked.message, asked.buttons, asked.defaultId, asked.cancelId], [words.removeAsk.replace('{name}', 'Parent'), [words.remove, words.chooser.cancel], 1, 1]);
      assert.equal(asked.detail, [words.removeRides.replace('{n}', 2), words.removeWhat, words.removeSure].join('\n\n')); // nothing to tell the site with
      await opens('kept');
      assert.deepEqual(speaks('Parent'), everything);
      assert.equal(await list.evaluate(() => document.querySelectorAll('#list li').length), 4);
      await answer(0);
      // a file that cannot be deleted: said so, and the account kept in the list with its rides, to be deleted again
      const storage = path.join(data, 'Partitions', 'account-7', 'Local Storage');
      chmodSync(storage, 0o555);
      await list.click('#list li:first-child .remove');
      assert.deepEqual((await asks()).map(a => a.message), [words.removeAsk, words.removeFailed].map(text => text.replace('{name}', 'Parent')));
      assert.ok((await asks())[0].detail.includes(`\n\n${words.removeTold}\n\n`));
      assert.deepEqual(speaks('Parent'), everything);
      chmodSync(storage, 0o755);
      // nor its rides counted: said the same way, not in Electron's own window
      const trips = path.join(data, 'rides', host, '7');
      chmodSync(trips, 0o000);
      await answer(0);
      await list.click('#list li:first-child .remove');
      assert.deepEqual((await asks()).map(a => a.message), [words.removeFailed.replace('{name}', 'Parent')]);
      chmodSync(trips, 0o755);
      assert.deepEqual(speaks('Parent'), everything);
      await answer(0);
      const tall = await list.evaluate(() => innerHeight);
      // pressed twice at once: the second press is about the same account, gone by then, not about the next one
      await list.evaluate(() => { const basket = document.querySelector('#list li:first-child .remove'); basket.click(); basket.click(); });
      await list.waitForFunction(() => document.querySelectorAll('#list li').length === 3);
      await list.waitForFunction(was => innerHeight === was - 50, tall, { timeout: 5000 }); // a row shorter
      assert.equal((await asks()).length, 1);
      for (let i = 0; i < 100 && speaks('Parent').length; i++) await new Promise(on => { setTimeout(on, 50); }); // the cache cleared a moment later
      assert.deepEqual(speaks('Parent'), []);
      assert.equal(speaks('Child').length, 6);
      assert.equal(existsSync(path.join(data, 'Partitions', 'account-7')), false);
      // the site is told to revoke its token, and nothing of that waits here any more
      const waiting = () => JSON.parse(readFileSync(path.join(data, 'accounts.json'), 'utf8')).revoke.length;
      for (let i = 0; i < 100 && (!told.length || waiting()); i++) await new Promise(on => { setTimeout(on, 50); });
      assert.deepEqual([told, waiting()], [['DELETE /api/v1/virtual-ride/app/tokens/17 Bearer kept'], 0]);
      const seen = await list.evaluate(() => ({ rows: [...document.querySelectorAll('#list button:not(.remove)')].map(b => b.textContent), focused: document.activeElement.textContent }));
      assert.deepEqual(seen, { rows: ['Child', words.guest, words.addAccount], focused: words.guest }); // the one who rode last is gone
      await answer(1);
      await list.click('#list li:first-child .remove'); // the list stays in its language, and so does its question
      assert.equal((await asks())[0].message, words.removeAsk.replace('{name}', 'Child'));
    } finally { await app.close(); door.close(); }
  });
});

describe('the app on a computer where nobody has signed in', () => {
  test('starts on the same list, with Guest and adding an account alone, and adding one begins the sign-in', async () => {
    // (the maintainer, 2026-12-25) it opened as Guest at once: the list came only once a member had signed in elsewhere
    const data = mkdtempSync(path.join(tmpdir(), 'virtual-ride-')), signIn = path.join(data, 'sign-in.txt');
    const app = await electron.launch({
      args: [path.resolve(here, '..'), ...(process.platform === 'linux' ? ['--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'] : [])],
      env: { ...process.env, VIRTUAL_RIDE_SITE: 'http://127.0.0.1:9', VIRTUAL_RIDE_USER_DATA: data, VIRTUAL_RIDE_ANSWERS: '', VIRTUAL_RIDE_OPEN_FILE: signIn },
    });
    try {
      const list = await app.firstWindow();
      await list.waitForSelector('#list button');
      const seen = await list.evaluate(() => ({
        title: document.title, rows: [...document.querySelectorAll('#list button')].map(b => b.textContent), focused: document.activeElement.textContent,
      }));
      const words = Object.values(TEXT).find(said => said.whoRides === seen.title); // in the computer's language
      assert.deepEqual([seen.rows, seen.focused], [[words.guest, words.addAccount], words.guest]);
      // (#861 review) an answer that comes by a Mac's app's own address with no sign-in waiting for it, the app opened anew
      // meanwhile, brought up a Guest's app without a word
      const openedBy = address => app.evaluate(({ app: main, dialog }, url) => new Promise(said => {
        dialog.showMessageBox = async box => { said(box.message); return { response: 0 }; };
        main.emit('open-url', { preventDefault() {} }, url);
        setTimeout(said, 1000, 'nothing said');
      }), `${APP_SCHEME}:${address}`);
      assert.equal(await openedBy('/callback?code=late&state=gone'), words.failed.replace('{why}', words.whyNot.state));
      assert.equal(await openedBy('/elsewhere?code=late&state=gone'), 'nothing said'); // any website may open it so
      // has the browser been sent to the site before the trainer's window shows? Shown after it, that window hid its page
      await app.evaluate(({ app: main }, file) => {
        main.once('browser-window-created', (event, win) => win.once('ready-to-show', () => { globalThis.askedBefore = process.getBuiltinModule('node:fs').existsSync(file); }));
      }, signIn);
      const opened = app.waitForEvent('window');
      await list.click('#list li:nth-child(2) button'); // adding an account
      const page = await opened;
      await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu', null, { timeout: 60000 });
      // the trainer's window is up, and then the site's page to allow the app is asked for
      for (let i = 0; i < 100 && !existsSync(signIn); i++) await new Promise(done => setTimeout(done, 100));
      assert.match(readFileSync(signIn, 'utf8'), /\/virtual-ride\/app\/allow\/\?/);
      assert.equal(await app.evaluate(() => globalThis.askedBefore), false);
      assert.equal(await openedBy('/callback?code=theirs&state=another'), 'nothing said'); // one is waited for now
      // (the maintainer, 2027-01-02) signed in on the site alone, with "Allow" not pressed, its member found a Guest in the
      // app and no word of why: back from the browser they are told, and may have the page again
      const back = (waitMs = 10000) => app.evaluate(({ BrowserWindow, dialog }, ms) => new Promise(said => {
        dialog.showMessageBox = (window, box) => new Promise(press => { globalThis.press = response => press({ response }); said([box.message, ...box.buttons]); });
        const [win] = BrowserWindow.getAllWindows();
        win.isFocused = () => true; // a runner's display gives no window the focus
        win.emit('blur'); win.emit('focus');
        setTimeout(said, ms, ['nothing said']);
      }), waitMs);
      rmSync(signIn);
      assert.deepEqual(await back(), [words.waiting, words.openAgain, words.later]);
      await app.evaluate(() => globalThis.press(0));
      for (let i = 0; i < 100 && !existsSync(signIn); i++) await new Promise(done => setTimeout(done, 50));
      const door = new URL('/', new URL(readFileSync(signIn, 'utf8')).searchParams.get('redirect_uri'));
      const waits = () => fetch(door).then(() => true, () => false); // whether the app still listens for the answer
      assert.equal(await waits(), true);
      // (#861 review) "Later" closes the words alone, for a member gone back to press "Allow": it gave the sign-in up
      await back();
      await app.evaluate(() => globalThis.press(1));
      assert.deepEqual(await back(3000), ['nothing said']);
      assert.equal(await waits(), true);
      // (#861 review) signed in well, its member riding on as Guest: the site's button pressed again said "Could not sign in"
      await app.evaluate(({ BrowserWindow, dialog, net, safeStorage }) => {
        net.fetch = async () => Response.json({ id: 1, user_id: 9, name: 'Anna', token: 'for this run', language: '' });
        safeStorage.isEncryptionAvailable = () => false; // the computer's own keychain left alone
        BrowserWindow.getAllWindows()[0].webContents.executeJavaScript = async () => 'race';
        dialog.showMessageBoxSync = () => 1; // the ride under way ridden on
      });
      const asked = new URL(readFileSync(signIn, 'utf8')).searchParams, answer = `code=good&state=${asked.get('state')}`;
      await fetch(`${asked.get('redirect_uri')}?${answer}`);
      const kept = () => { const { accounts, current } = JSON.parse(readFileSync(path.join(data, 'accounts.json'), 'utf8')); return [accounts.map(a => a.name), current]; };
      for (let i = 0; i < 100 && (kept()[0].length !== 1 || kept()[1] !== 'guest'); i++) await new Promise(done => setTimeout(done, 50));
      assert.deepEqual(kept(), [['Anna'], 'guest']);
      assert.equal(await openedBy(`/callback?${answer}`), 'nothing said');
      assert.equal(await openedBy('/callback?code=late&state=gone'), words.failed.replace('{why}', words.whyNot.state));
    } finally { await app.close(); }
  });
});

// (the maintainer, 2026-12-26) every release had to be downloaded by hand. A shell script stands for the other version
describe('a newer version of the app', () => {
  const until = async (what, ms = 30000) => { for (const end = Date.now() + ms; !what() && Date.now() < end;) await new Promise(on => { setTimeout(on, 50); }); return what(); };
  // a version laid as the build lays it, its program a script
  const version = (at, script) => {
    const program = path.join(at, PROGRAM[process.platform]);
    mkdirSync(path.dirname(program), { recursive: true });
    writeFileSync(program, `#!/bin/sh\n${script}\n`); chmodSync(program, 0o755);
    if (process.platform === 'darwin') {
      writeFileSync(path.join(at, 'VirtualRide.app', 'Contents', 'Info.plist'), '<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict><key>CFBundleExecutable</key><string>VirtualRide</string><key>CFBundleIdentifier</key><string>test.virtual-ride.update</string><key>LSUIElement</key><true/></dict></plist>');
    }
    return program;
  };
  // its zip, and the hash a release would name for it
  const zipOf = at => {
    execFileSync('zip', ['-qry', `${at}.zip`, '.'], { cwd: at });
    const bytes = readFileSync(`${at}.zip`);
    return [bytes, createHash('sha256').update(bytes).digest('hex')];
  };
  const shown = win => win.evaluate(() => ({
    title: document.getElementById('title').textContent, text: document.getElementById('text').textContent,
    done: document.getElementById('bar').hidden ? undefined : document.getElementById('bar').getAttribute('value'),
    buttons: [...document.querySelectorAll('#buttons button')].map(b => b.textContent), focused: document.activeElement.textContent,
  }));
  // a press that closes the window it is made in: the window may be gone before Playwright hears that the click was made
  const pressAway = (win, closed = win.waitForEvent('close')) => Promise.all([win.click('#buttons button').catch(() => {}), closed]);
  const says = (win, title) => win.waitForFunction(words => document.getElementById('title').textContent === words, title, { timeout: 30000 });
  // what waits for `page`'s window to be gone for the app itself: Playwright hears of it as the page ends, a moment before,
  // and the app asked in between finds the window that is going still there (CI, Linux, 2026-12)
  const endOf = async (app, page) => {
    const end = await (await app.browserWindow(page)).evaluateHandle(win => ({ closed: new Promise(done => { win.once('closed', () => done()); }) }));
    return () => end.evaluate(({ closed }) => closed);
  };
  const LATEST = 'https://github.com/dchernykh1984/cycling-site/releases/latest'; // not the page of the one a window names: it may be deleted by then (issue #835)
  // the app as Guest, version 99.0.0 of it out, its zip `bytes` sent as far as `wait` lets it; `args` it is started with,
  // `before` what it noted then; it goes with its test `t`, whatever came of that
  async function start(t, bytes, sha256, { wait = Promise.resolve(), args = [], before: noted = {} } = {}) {
    const place = mkdtempSync(path.join(tmpdir(), 'virtual-ride-place-')), data = mkdtempSync(path.join(tmpdir(), 'virtual-ride-'));
    const name = `virtual-ride-99.0.0-${{ darwin: 'mac', linux: 'linux' }[process.platform]}-${process.arch}.zip`;
    const site = http.createServer(async (request, answer) => {
      if (request.url === '/a.zip') { answer.write(bytes.subarray(0, bytes.length / 2)); await wait; answer.end(bytes.subarray(bytes.length / 2)); return; }
      const assets = [{ name, size: bytes.length, digest: `sha256:${sha256}`, browser_download_url: `http://${request.headers.host}/a.zip` }];
      answer.end(JSON.stringify([{ tag_name: 'desktop-v99.0.0', draft: false, prerelease: false, assets }]));
    });
    site.listen(0, '127.0.0.1'); await once(site, 'listening');
    writeFileSync(path.join(data, 'prefs.json'), JSON.stringify({ computer: noted }));
    const app = await electron.launch({
      args: [path.resolve(here, '..'), ...(process.platform === 'linux' ? ['--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'] : []), ...args],
      env: {
        ...process.env, VIRTUAL_RIDE_SITE: 'http://127.0.0.1:9', VIRTUAL_RIDE_USER_DATA: data, VIRTUAL_RIDE_ANSWERS: '',
        VIRTUAL_RIDE_RELEASES: `http://127.0.0.1:${site.address().port}/`, VIRTUAL_RIDE_PROGRAM: version(place, 'true'),
      },
    });
    const running = app.process();
    t.after(() => { site.close(); running.kill('SIGKILL'); }); // not closed: a page left holding its ride would keep the app
    const list = await app.firstWindow();
    await list.click('#list li:first-child button');
    let ended;
    const window = async () => {
      let win; await until(() => (win = app.windows().find(page => /update\.html$/.test(page.url()))));
      ended = await endOf(app, win); await win.waitForFunction(() => document.getElementById('title').textContent); return win;
    };
    const win = await window();
    const { title } = await shown(win), words = Object.values(TEXT).find(said => [said.updateAsk.replace('{v}', '99.0.0'), said.updateFailed].includes(title)); // in the computer's language
    const asked = async () => { // by the menu, in one of its lists: a Mac's bar itself takes submenus alone
      await ended();
      await app.evaluate(({ Menu }, label) => { Menu.getApplicationMenu().items.flatMap(item => item.submenu ? item.submenu.items : []).find(item => item.label === label).click(); }, words.update.replace('{v}', '99.0.0'));
      return window();
    };
    return { app, running, win, asked, words, place, kept: () => JSON.parse(readFileSync(path.join(data, 'prefs.json'), 'utf8')).computer };
  }

  test('is brought at the member\'s word while the app runs, checked, and started to take its place once it says it runs here', async t => {
    const made = mkdtempSync(path.join(tmpdir(), 'virtual-ride-made-')), said = path.join(made, 'said.txt'), up = path.join(made, 'up');
    // what a newer version does first: it says it runs, by the file the older one waits for -- once the test lets it, a minute at most
    version(path.join(made, 'version'), `[ "$1" = --no-sandbox ] && shift; printf '%s\\n' "$@" >> '${said}'; n=0; until [ -e '${up}' ] || [ $((n += 1)) -gt 600 ]; do sleep 0.1; done; : > "$2/up"`);
    const starts = () => readFileSync(said, 'utf8').split('--finish-update\n').slice(1).map(one => one.split('\n'));
    writeFileSync(path.join(made, 'version', 'filler'), randomBytes(4 * 1024 * 1024));
    let go; const { app, running, win, asked, words, place, kept } = await start(t, ...zipOf(path.join(made, 'version')), { wait: new Promise(done => { go = done; }) });
    const gone = app.waitForEvent('close', { timeout: 120000 }); // from here to the test's end
    const ask = await shown(win);
    assert.deepEqual([ask.buttons, ask.focused, ask.done], [[words.updateGo, words.later], words.updateGo, undefined]);
    assert.match(ask.text, /4 /);
    assert.equal(kept().toldVersion, '99.0.0'); // told once, and only the menu names it from then on
    await win.dblclick('#buttons button'); // pressed twice as once: the second press never lands on Cancel
    const half = words.updateDone.replace('{done}', 2).replace('{all}', 4);
    await win.waitForFunction(text => document.getElementById('text').textContent === text, half, { timeout: 30000 });
    const loading = await shown(win);
    assert.deepEqual([loading.title, loading.buttons], [words.updateLoading.replace('{v}', '99.0.0'), [words.chooser.cancel]]);
    assert.ok(loading.done > 0.3 && loading.done < 0.6, loading.done);
    // the ride's window closed meanwhile and the app opened again: there is one to ride in, beside the update's
    const ridden = () => app.windows().find(one => /virtual-ride\.html/.test(one.url()));
    const rideEnded = await endOf(app, await until(ridden));
    await ridden().close(); await rideEnded(); assert.equal(ridden(), undefined);
    await app.evaluate(({ app: main }, event) => { main.emit(event); }, process.platform === 'darwin' ? 'activate' : 'second-instance');
    assert.ok(await until(ridden));
    go();
    await says(win, words.updateReady.replace('{v}', '99.0.0'));
    assert.deepEqual((await shown(win)).buttons, [words.restart, words.later]);
    assert.equal(existsSync(said), false); // not before the member's word
    const root = kept().updateLeft;
    assert.deepEqual([path.dirname(root), path.basename(root).startsWith(BROUGHT), kept().toldVersion], [placeOf(path.join(place, PROGRAM[process.platform])).beside, true, null]); // wanted, it is told of anew if this start does not see it through
    // the page holds a ride not yet kept, so the app stays. Its small window closed while the new version starts and
    // opened again from the menu, it shows that one going on: two of them would both take the place
    const page = ridden();
    await page.waitForFunction(() => typeof Records !== 'undefined', null, { timeout: 60000 });
    page.on('dialog', () => {}); // the app answers the page's own question itself: nothing here for Playwright to dismiss
    await page.evaluate(() => { Records.unkept.push({ client_id: 'a' }); });
    await win.click('#buttons button'); await until(() => existsSync(said));
    await win.close();
    const second = await asked(), closed = second.waitForEvent('close'), going = await shown(second);
    assert.deepEqual([going.text, going.done, going.buttons], [words.updateStarts, null, []]);
    writeFileSync(up, ''); await closed;
    assert.equal(starts().length, 1);
    const [held] = starts()[0];
    assert.ok(existsSync(path.join(held, 'up')) && existsSync(root));
    // the ride kept, the app may go: the version that waited in vain is called off, and a new one takes the place
    await page.evaluate(() => { Records.unkept = []; });
    const third = await asked();
    assert.equal((await shown(third)).title, words.updateReady.replace('{v}', '99.0.0')); // no second download
    await pressAway(third, gone);
    assert.deepEqual([starts().length, existsSync(path.join(held, 'up'))], [2, false]);
    const [profile, waited, app_, lang] = starts()[1];
    assert.notEqual(profile, held);
    assert.deepEqual([path.dirname(profile), Number(waited), app_], [root, running.pid, placeOf(path.join(place, PROGRAM[process.platform])).app]);
    assert.equal(TEXT[lang], words);
  });

  test('is not put in place when it is not the file the release names: the version there stays, and the page is offered', async t => {
    const { app, win, words, place, kept } = await start(t, randomBytes(4096), 'a'.repeat(64));
    await app.evaluate(({ shell }) => { shell.openExternal = async url => { globalThis.opened = url; }; });
    await win.click('#buttons button');
    await says(win, words.updateFailed);
    const failed = await shown(win);
    assert.equal(failed.text, words.updateByHand.replace('{why}', words.whyNot.file));
    assert.deepEqual([failed.buttons, failed.done], [[words.download, words.later], undefined]);
    await pressAway(win);
    assert.equal(await app.evaluate(() => globalThis.opened), LATEST);
    assert.ok(await until(() => !kept().updateLeft)); // what came of it is gone from beside the app
    assert.deepEqual(readdirSync(place), [PROGRAM[process.platform].split('/')[0]]);
  });

  test('with no file for this computer is named, and the page is offered', async t => {
    const { app, win, words } = await start(t, randomBytes(8), 'none');
    await app.evaluate(({ shell }) => { shell.openExternal = async url => { globalThis.opened = url; }; });
    assert.deepEqual((await shown(win)).buttons, [words.download, words.later]);
    await pressAway(win);
    assert.equal(await app.evaluate(() => globalThis.opened), LATEST);
  });

  test('that does not start on this computer is not put in place: the version there goes on, and the page is offered', async t => {
    const made = path.join(mkdtempSync(path.join(tmpdir(), 'virtual-ride-made-')), 'version'), program = version(made, 'exit 1');
    if (process.platform === 'darwin') rmSync(program); // a Mac's `open` says at once that a program is missing, never that one has gone
    const { running, win, words, place, kept } = await start(t, ...zipOf(made));
    await win.click('#buttons button');
    await says(win, words.updateReady.replace('{v}', '99.0.0'));
    await win.click('#buttons button');
    await says(win, words.updateFailed);
    const { text, buttons } = await shown(win);
    assert.deepEqual([text, buttons], [words.updateByHand.replace('{why}', words.whyNot.start), [words.download, words.later]]);
    assert.ok(await until(() => !kept().updateLeft));
    assert.deepEqual([running.exitCode, readdirSync(place)], [null, [PROGRAM[process.platform].split('/')[0]]]);
  });

  test('cancelled while what an earlier one left is still being dropped, and wanted again, is brought once', async t => {
    const made = path.join(mkdtempSync(path.join(tmpdir(), 'virtual-ride-made-')), 'version'); version(made, 'true');
    const left = mkdtempSync(path.join(tmpdir(), BROUGHT)); writeFileSync(path.join(left, 'held'), ''); chmodSync(left, 0o500); // held by another program for now
    const { win, asked, words, place, kept } = await start(t, ...zipOf(made), { before: { updateLeft: left } });
    await win.click('#buttons button'); await says(win, words.updateLoading.replace('{v}', '99.0.0'));
    await pressAway(win); // Cancel
    const again = await asked();
    await again.click('#buttons button'); await says(again, words.updateLoading.replace('{v}', '99.0.0'));
    chmodSync(left, 0o700);
    await says(again, words.updateReady.replace('{v}', '99.0.0'));
    const { app, beside } = placeOf(path.join(place, PROGRAM[process.platform])), root = kept().updateLeft;
    assert.deepEqual([existsSync(left), readdirSync(beside).filter(name => name.startsWith(BROUGHT)).map(name => path.join(beside, name)), existsSync(app)], [false, [root], true]);
  });

  test('that did not take the older one\'s place is explained once that one is up again, told of before or not', async t => {
    const why = 'EPERM: operation not permitted', { win, words } = await start(t, randomBytes(64), 'a'.repeat(64), { args: ['--update-failed', why], before: { toldVersion: '99.0.0' } });
    const { title, text, buttons } = await shown(win);
    assert.deepEqual([title, text, buttons], [words.updateFailed, words.updateByHand.replace('{why}', why), [words.download, words.later]]);
  });

  test('is left to it by the app its member opens meanwhile: that one goes at once, and drops nothing', async t => {
    const other = spawn('sleep', ['60']); t.after(() => other.kill());
    const older = version(mkdtempSync(path.join(tmpdir(), 'virtual-ride-place-')), 'true'), data = mkdtempSync(path.join(tmpdir(), 'virtual-ride-'));
    const root = mkdtempSync(path.join(placeOf(older).beside, BROUGHT)), up = path.join(root, 'profile-1', 'up');
    mkdirSync(path.dirname(up)); writeFileSync(up, String(other.pid));
    writeFileSync(path.join(data, 'prefs.json'), JSON.stringify({ computer: { updateLeft: root } }));
    // not by Playwright: it is gone before that has a word with it
    const app = spawn(ELECTRON, [...(process.platform === 'linux' ? ['--no-sandbox'] : []), path.resolve(here, '..')], { env: { ...process.env, VIRTUAL_RIDE_USER_DATA: data, VIRTUAL_RIDE_PROGRAM: older }, stdio: 'ignore' });
    t.after(() => app.kill('SIGKILL'));
    assert.ok(await until(() => app.exitCode !== null, 10000));
    assert.deepEqual([app.exitCode, existsSync(up)], [0, true]);
  });

  // the newer version's own part: this app started as an older one starts it, the program `older`; `ran` says which of the
  // two was started in the end
  async function starts(older) {
    const beside = mkdtempSync(path.join(tmpdir(), 'virtual-ride-place-')), place = placeOf(path.join(beside, PROGRAM[process.platform])).app, ran = path.join(tmpdir(), `${path.basename(beside)}.txt`);
    const tells = which => `printf '%s\\n' ${which} "$@" > '${ran}.part'; mv '${ran}.part' '${ran}'`;
    version(beside, tells('older'));
    const root = mkdtempSync(path.join(beside, BROUGHT)), profile = path.join(root, 'profile-1');
    mkdirSync(profile); version(path.join(root, 'new'), tells('newer'));
    assert.ok(existsSync(unpackedIn(root)));
    const app = await electron.launch({ args: [path.resolve(here, '..'), '--finish-update', profile, String(older.pid), place, 'kk'] });
    return { app, beside, ran, root, profile, running: app.process() };
  }

  test('that nobody waits for any more, the older one closed meanwhile, touches nothing', async () => {
    const older = spawn('true'); await once(older, 'exit');
    const { beside, ran, root, profile, running } = await starts(older);
    assert.ok(await until(() => running.exitCode !== null));
    assert.deepEqual([existsSync(path.join(profile, 'up')), readdirSync(root).sort(), existsSync(ran)], [false, ['new', 'profile-1'], false]);
    assert.match(readFileSync(path.join(beside, PROGRAM[process.platform]), 'utf8'), /older/);
  });

  // `refused` where it may not write
  for (const refused of [false, true]) {
    test(refused ? 'that may not take the older one\'s place puts all back, and opens that one with the reason' : 'waits for the older one to go, takes its place and opens there', async () => {
      const older = spawn('sleep', ['60']), { app, beside, ran, profile } = await starts(older), gone = app.waitForEvent('close');
      try {
        const win = await app.firstWindow();
        await says(win, TEXT.kk.updatePuts.replace('{v}', await app.evaluate(({ app: main }) => main.getVersion())));
        assert.ok(await until(() => existsSync(path.join(profile, 'up'))));
        assert.match(readFileSync(path.join(beside, PROGRAM[process.platform]), 'utf8'), /older/); // nothing is touched while the older one runs
        if (refused) chmodSync(beside, 0o500);
        older.kill();
        await gone;
        assert.ok(await until(() => existsSync(ran)));
        const [which, word, why] = readFileSync(ran, 'utf8').split('\n');
        assert.ok(!existsSync(path.join(profile, 'up'))); // its work done, the app it opens is not turned away
        if (refused) { assert.deepEqual([which, word], ['older', '--update-failed']); assert.match(why, /^E(ACCES|PERM): /); } else assert.deepEqual([which, word], ['newer', '']);
      } finally { chmodSync(beside, 0o700); older.kill(); await app.close().catch(() => {}); }
    });
  }
});

// Chromium's own stand-in for the computer's Bluetooth, told by the browser's DevTools session: no radio is asked. The
// engine for an old macOS has none
describe('a strap lost in the menu', { skip: !!process.env.SMOKE_ENGINE }, () => {
  const ADDRESS = '0A:00:00:00:00:01', HEART = '0000180d-0000-1000-8000-00805f9b34fb', NAME = 'HRM Pro';
  let app, page, tell;

  before(async () => {
    const free = http.createServer().listen(0, '127.0.0.1');
    await once(free, 'listening');
    const { port } = free.address();
    free.close();
    app = await electron.launch({
      args: [path.resolve(here, '..'), '--mute-audio', `--remote-debugging-port=${port}`, ...(process.platform === 'linux' ? ['--use-angle=swiftshader-webgl', '--enable-unsafe-swiftshader'] : [])],
      env: { ...process.env, VIRTUAL_RIDE_SITE: 'http://127.0.0.1:9', VIRTUAL_RIDE_USER_DATA: mkdtempSync(path.join(tmpdir(), 'virtual-ride-')) },
    });
    const list = await app.firstWindow(), opened = app.waitForEvent('window');
    const { webSocketDebuggerUrl } = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json();
    const devtools = new WebSocket(webSocketDebuggerUrl), answers = [];
    await once(devtools, 'open');
    tell = (method, params) => new Promise((done, fail) => {
      devtools.send(JSON.stringify({ id: answers.push([done, fail]), method: `BluetoothEmulation.${method}`, params }));
    });
    devtools.onmessage = async ({ data }) => {
      const { id, error, result, method, params } = JSON.parse(data);
      if (id) { const [done, fail] = answers[id - 1]; if (error) fail(new Error(error.message)); else done(result); return; }
      if (method === 'BluetoothEmulation.gattOperationReceived') {
        if (params.type === 'discovery') { // its services, which the stand-in forgets with each link lost
          const { serviceId } = await tell('addService', { address: ADDRESS, serviceUuid: HEART });
          const { characteristicId } = await tell('addCharacteristic', { serviceId, characteristicUuid: HEART.replace('180d', '2a37'), properties: { notify: true } });
          await tell('addDescriptor', { characteristicId, descriptorUuid: HEART.replace('180d', '2902') }); // where its readings are asked for
        }
        await tell('simulateGATTOperationResponse', { ...params, code: 0 });
      }
      if (method === 'BluetoothEmulation.characteristicOperationReceived') await tell('simulateCharacteristicOperationResponse', { characteristicId: params.characteristicId, type: params.type, code: 0 });
      if (method === 'BluetoothEmulation.descriptorOperationReceived') await tell('simulateDescriptorOperationResponse', { descriptorId: params.descriptorId, type: params.type, code: 0 });
    };
    await tell('enable', { state: 'powered-on', leSupported: true });
    await tell('simulatePreconnectedPeripheral', { address: ADDRESS, name: NAME, manufacturerData: [], knownServiceUuids: [HEART] });
    await list.click('#list li:first-child button');
    page = await opened;
    await page.waitForFunction(() => typeof phase !== 'undefined' && phase === 'menu' && window.appReady === true, null, { timeout: 60000 });
  });

  after(async () => { await app.close(); });

  // it is heard, again and again as a strap is, until the page has it in
  const heard = async () => {
    for (let i = 0; i < 40; i++) {
      await tell('simulateAdvertisement', { entry: { deviceAddress: ADDRESS, rssi: -40, scanRecord: { uuids: [HEART], appearance: 0, txPower: 0 } } });
      if (await page.evaluate(() => Sensors.devs.some(d => d.status === 'online'))) return true;
      await new Promise(done => setTimeout(done, 250));
    }
    return false;
  };

  test('the app finds it again by its name, with no window shown', async () => {
    // the stand-in gives a device no name: named as the app hears of it
    await app.evaluate(({ BrowserWindow }, name) => {
      const { webContents } = BrowserWindow.getAllWindows()[0], [own] = webContents.listeners('select-bluetooth-device');
      webContents.removeAllListeners('select-bluetooth-device');
      webContents.on('select-bluetooth-device', (event, list, answer) => own(event, list.map(d => ({ ...d, deviceName: name })), answer));
    }, NAME);
    await page.evaluate(name => { Sensors.remember({ dev: { id: 'kept', name } }); Sensors.auto = true; void Sensors.appSearch(); }, NAME);
    assert.ok(await heard(), 'it came in');
    // where it was connected nothing is answered any more, as after three minutes of a strap's silence on a Mac (#839)
    await page.evaluate(() => { window.first = Sensors.devs[0].dev; first.gatt.connect = () => new Promise(() => {}); });
    await tell('simulateGATTDisconnection', { address: ADDRESS });
    await page.waitForFunction(() => Sensors.devs[0].status === 'reconnecting');
    assert.ok(await heard(), 'it came back');
    assert.deepEqual(await page.evaluate(() => Sensors.devs.map(d => [d.name, [...d.roles], d.dev === first])), [[NAME, ['hr'], false]]);
    assert.equal(await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().length), 1);
  });

  test('a search the page never answers is let go of, and the next can start', async () => {
    await page.evaluate(() => { Sensors.searched = () => new Promise(() => {}); });
    assert.equal(await page.evaluate(() => window.desktop.searchDevices(['any'])), true);
  });
});
