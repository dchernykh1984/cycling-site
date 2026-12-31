'use strict';
/* ---------------- The rider's kit: a team's or a bot's, on a woman's or a man's figure ----------------
   (the maintainer, 2026-11-29) A member whose profile says a woman picks among the kits on a woman's figure, one whose
   profile says a man among them on a man's; one whose profile says neither -- a guest too -- among both lists, and the
   figure is theirs to choose with the kit. A team's kit is named by the team, a bot's by its pattern, every one of
   them different, and its picture is drawn once, the first time the list opens. */
const KIT_THUMB_PX = 144;
// the picture's view: three quarters from the front, close enough for the jersey's pattern to tell the kits apart
const KIT_THUMB_VIEW = { turn: .4, fov: 19, from: [3.1, 1.7, 3.45], at: [0, 1.02, 0] };
const kitWords = () => ({ peaks: t('kit.peaks'), split: t('kit.split'), sash: t('kit.sash'), hoops: t('kit.hoops'),
  stripes: t('kit.stripes'), chevron: t('kit.chevron'), bands: t('kit.bands'), sun: t('kit.sun'), pin: t('kit.pin'),
  diag: t('kit.diag'), dots: t('kit.dots'), wave: t('kit.wave') });
const kitName = id => (teamKit(id) ? teamKit(id).name : kitWords()[kitOver(id).pat]);
// the figures the list offers: the profile's, else both
const kitFigures = () => { const g = profileGender(); return g === 'F' ? [FIGURE.FEMALE] : g === 'M' ? [FIGURE.MALE] : [FIGURE.FEMALE, FIGURE.MALE]; };
const kitThumbs = new Map();
let kitThumbGL = null;
// a kit's picture on a figure: the menu's preview scene, drawn square apart from it; none where the browser draws no 3D
function kitThumb(kit, female) {
  const key = kit + ':' + female;
  if (kitThumbs.has(key)) return kitThumbs.get(key);
  let url = '';
  if (prev && prev.model) {
    try {
      if (!kitThumbGL) {
        const r = newRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true }), v = KIT_THUMB_VIEW;
        const c = new THREE.PerspectiveCamera(v.fov, 1, .1, 50); c.position.set(...v.from); c.lookAt(...v.at);
        r.setPixelRatio(1); r.setSize(KIT_THUMB_PX, KIT_THUMB_PX, false);
        kitThumbGL = { r, c };
      }
      const m = makeRider(Object.assign(kitted(PLAYER_CH, kit), { female, size: 1 }));
      m.g.rotation.y = KIT_THUMB_VIEW.turn; poseRider(m, 0);
      prev.model.g.visible = false; prev.sc.add(m.g);
      kitThumbGL.r.render(prev.sc, kitThumbGL.c); url = kitThumbGL.r.domElement.toDataURL('image/png');
      prev.sc.remove(m.g); prev.model.g.visible = true;
      dropKitRider(m);
    } catch (e) { url = ''; if (prev.model) prev.model.g.visible = true; }
  }
  kitThumbs.set(key, url);
  return url;
}
// what a kit's picture drew, given back once drawn (the app counts them: desktop/page/riders.js)
function dropKitRider(m) { freeRiderModel(m); }
// the kit worn, in words under the button, and the list when it is open
function renderKits() {
  const mine = ownKit(), she = riderIsFemale(), figs = kitFigures(), box = $('#kitPick');
  $('#kitNow').textContent = t('kit.now', { name: kitName(mine) });
  // a bot's kit carries the member's team on its back: one whose profile names none, or one too long to go on whole,
  // is told where to write it
  const hint = $('#kitTeamHint'), me = Records.me, team = ownTeam();
  const words = !(me && me.authenticated) || teamKit(mine) ? '' : !team ? t('kit.teamHint') : teamFits(team) ? '' : t('kit.teamCut');
  hint.hidden = !words;
  if (words) { const a = $('#kitTeamLink'); a.textContent = words; a.href = langPath(me.profile_edit_url || ''); }
  renderRiderWords(); renderColours();
  if (box.classList.contains('hidden')) return;
  box.innerHTML = '';
  figs.forEach(fig => {
    const female = fig === FIGURE.FEMALE, grid = document.createElement('div');
    grid.className = 'kitGrid'; grid.setAttribute('role', 'group');
    if (figs.length > 1) {
      const head = document.createElement('h3'); head.className = 'kitHead'; head.id = 'kitHead-' + fig;
      head.textContent = female ? t('kit.women') : t('kit.men'); box.appendChild(head);
      grid.setAttribute('aria-labelledby', head.id);
    } else grid.setAttribute('aria-labelledby', 'kitBtn');
    RIDER_KITS.forEach(id => {
      const b = document.createElement('button'), o = kitOver(id), url = kitThumb(id, female);
      b.type = 'button'; b.className = 'kit'; b.dataset.kit = id; b.dataset.figure = fig;
      b.setAttribute('aria-label', kitName(id)); b.setAttribute('aria-pressed', String(id === mine && female === she));
      // the kit's two colours stand for its picture where the browser draws no 3D
      if (url) { const img = new Image(); img.alt = ''; img.src = url; b.appendChild(img); }
      else b.style.background = 'linear-gradient(135deg, ' + hexs(o.a) + ' 55%, ' + hexs(o.b) + ' 55%)';
      b.onclick = () => pickKit(id, fig);
      grid.appendChild(b);
    });
    box.appendChild(grid);
  });
  // the pictures kept, the context that drew them let go: a browser allows a page few, and the scene needs its own
  if (kitThumbGL) { kitThumbGL.r.dispose(); kitThumbGL.r.forceContextLoss(); kitThumbGL = null; }
}
// The bike's, the helmet's, the glasses' (the maintainer, 2026-12-25) and the gloves' colour (#803), the setting that keeps each: a button
// opens its colours as the kits' does theirs -- its own first, in words, then a swatch a colour, named for who cannot see it.
const COLOUR_PARTS = ['bikeColour', 'helmetColour', 'glassesColour', 'glovesColour'];
// what each is in until a colour is chosen: the kit's, but the glasses and the gloves, dark with every kit
const ownWords = part => (['glassesColour', 'glovesColour'].includes(part) ? t('colour.dark') : t('colour.kit'));
function renderColours() {
  COLOUR_PARTS.forEach(part => {
    const mine = rideColour(settings[part]), box = $('#' + part + 'Pick');
    $('#' + part + 'Now').textContent = mine ? RIDE_COLOURS[mine].name : ownWords(part);
    if (!box.children.length) ['', ...Object.keys(RIDE_COLOURS)].forEach(id => {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'swatch'; b.dataset.colour = id;
      if (id) { b.style.background = hexs(RIDE_COLOURS[id].c); b.setAttribute('aria-label', RIDE_COLOURS[id].name); }
      else b.textContent = ownWords(part);
      b.onclick = () => { settings[part] = id; saveSettings(); setPreview(settings.char); setPlayerChar(settings.char); renderColours(); };
      box.appendChild(b);
    });
    [...box.children].forEach(b => b.setAttribute('aria-pressed', String(b.dataset.colour === mine)));
  });
}
function toggleColours(part) {
  const open = $('#' + part + 'Pick').classList.toggle('hidden');
  $('#' + part + 'Btn').setAttribute('aria-expanded', String(!open));
}
// a kit picked: worn at once, in the preview and on the road, and kept with the settings; the figure too where the
// profile leaves it to the member
function pickKit(id, fig) {
  settings.kit = id;
  if (kitFigures().length > 1) settings.figure = fig;
  saveSettings(); setPreview(settings.char); setPlayerChar(settings.char); renderKits();
}
// back from the profile the hint opened in another tab: the team written there goes on the back at once
document.addEventListener('visibilitychange', async () => {
  if (document.hidden || $('#kitTeamHint').hidden || phase !== 'menu') return;
  try {
    const me = await Site.get('/me');
    if (me.authenticated && Records.me && (me.team || '') !== (Records.me.team || '')) { Records.me.team = me.team; renderKits(); setPreview(settings.char); setPlayerChar(settings.char); }
  } catch (e) { /* the hint stays until the page is opened again */ }
});
function toggleKits(open) {
  const box = $('#kitPick'), on = open === undefined ? box.classList.contains('hidden') : open;
  box.classList.toggle('hidden', !on); $('#kitBtn').setAttribute('aria-expanded', String(on)); renderKits();
}
