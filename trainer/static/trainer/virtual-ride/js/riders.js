'use strict';
/* ---------------- Riders: the bots are original, with no logo, word or likeness of anyone; a team's kit carries its
   name and colours as its riders' photos show them, no sponsor's logo (data/riders.js, KITS) ---------------- */
const hexs = c => '#' + c.toString(16).padStart(6, '0');
// a team's word on its kit, in the colour set before, centred at (x, y) and turned by `turn`; outlined where asked,
// in the kits' display face unless another is given
const KIT_FONT = 'Unbounded, "Arial Black", sans-serif';
function paintWord(g, word, x, y, px, turn = 0, { outline = '', face = KIT_FONT, weight = 800 } = {}) {
  g.save(); g.translate(x, y); g.rotate(turn); g.font = weight + ' ' + px + 'px ' + face; g.textAlign = 'center'; g.textBaseline = 'middle';
  if (outline) { g.strokeStyle = outline; g.lineWidth = px * .18; g.lineJoin = 'round'; g.strokeText(word || '', 0, 0); }
  g.fillText(word || '', 0, 0); g.restore();
}
// Kazakhstan's flag on the back of UBT's kits, orange and white, its sky-blue field and its sun across the spine at x0:
// where a race's number hangs, the team's name above it, which the riders behind read (the maintainer, 2026-12-03:
// better the country's flag hidden in a race than the team's name; 2026-12-04: the white kit's where the orange's is)
function kzFlag(g, x0) {
  g.save(); g.fillStyle = '#00AFCA'; g.fillRect(x0 - 26, 112, 52, 32); g.fillStyle = '#FFD21F'; g.beginPath(); g.arc(x0, 128, 8, 0, 7); g.fill(); g.restore();
}
// Almaty's team's own (the maintainer, 2026-12-31), traced off the photos of its jersey. The word in the letters it has
// there, 400 across, its middle at 0, 0; and the right half of one heart of the ornament down its back, the strip 200
// across, from the line where two hearts meet, 0, to its foot, HEART_H, where the next heart begins upside down
const LETTERED = { Almaty: 'M-129-65c-4 5-4 5-1 10l2 4 2 16c1 9 2 27 3 39 2 25 4 30 9 36l3 3 3-4c4-5 4-6 2-11l-2-4-2-23c-5-58-5-58-11-66-4-6-3-6-8 0zM98-56l-4 4 2 3c1 3 1 5 1 9l0 6-4 1-5 0 0 4c-1 6 0 8 3 8 2 0 4 0 4 0l1 1-1 12c0 7-1 18-1 25l0 12 2 3c3 6 14 9 18 6l2-1-1-4-1-5-2 0c-2 0-4-1-4-3l-2-2 1-9c0-5 1-14 1-21l1-13 8 0 7 0 0-1c0-7-5-11-10-11l-3 0 0-8c0-7-1-11-5-17-3-3-4-3-8 1zM-194-45c-2 6-2 8 2 10 4 3 4-1-1 41-3 19-5 30-6 33l-1 2 1 5c1 3 1 6 2 6 1 1 5-9 7-16l2-7 3-1c1-1 28-6 31-6 1 0 3 3 5 6 5 7 12 15 13 15 1 0 4-7 4-10 0-1-1-3-3-5-2-2-4-6-5-8-4-8-33-53-38-59-3-4-11-11-13-11 0 0-2 2-3 5zM-176-14c11 15 16 24 16 25 0 0-6 2-12 3l-12 2 0-1c0 0 0-6 1-12 1-6 2-13 3-16 0-6 1-6 4-1zM37-34c-5 0-14 3-15 4l-1 1 2 5c3 6 2 6 9 4 2-1 6-2 9-2l4 0 2 2c1 1 2 3 2 5l0 3-3 3c-1 1-5 3-8 4-19 7-27 20-21 33 6 13 26 14 38 3 5-4 5-4 8 0 2 3 9 9 11 8 3-2 5-12 2-14-5-3-8-12-10-27-3-25-11-34-29-32zM54 7l1 7-2 4c-7 11-25 12-25 1 0-4 3-7 12-12 4-2 8-5 9-6 4-4 4-3 5 6zM-80-32c-13 2-14 2-11 9l1 4 3 0c3 0 3 0 4 19 1 22 1 25-1 28-2 4-2 5 2 9 5 6 6 5 9-2l3-6 0-9c0-5 0-16 0-25l0-16 5 0 6 0 3 1c2 1 4 3 5 5l2 3 0 18c1 19 2 25 6 31 3 5 5 5 9 1 4-5 4-5 1-9l-2-3 0-21-1-20 1-2c2-2 9-5 11-4l3 1 2 3 1 3 1 16c1 19 1 22 6 31 4 7 4 8 9 3l2-4-1-4-1-3 0-19c0-28-3-36-15-38l-5-2-5 2c-4 0-8 2-10 3-5 4-4 4-9 1-6-5-20-6-34-4zM138-28c-3 2-4 3-4 4 0 1 2 5 4 10 4 11 8 26 10 41 2 13 2 13 7 13 8 0 1 12-10 17l-4 2 0 4c-1 8-1 8 8 5l5-2 6-6c8-8 9-12 12-25l2-11 4-7c5-11 12-22 18-28 2-3 4-6 4-7 0-1-6-7-8-6-1 0-10 12-16 22l-5 7-5 15c-2 9-5 15-6 15 0 0-1-4-1-11-1-15-3-25-7-38-6-17-6-18-14-14z' };
const HEART_H = 283, HEART = 'M31 1c0 0-4 3-8 5-5 2-11 6-15 10-4 4-8 7-9 7-1-1-1 11-1 74 0 76 0 76 2 76 11 0 18-20 16-40-1-3 0-3 6-5 16-5 23-22 8-21-14 2-18-2-17-24 0-25-1-24 17-21 13 2 14 3 16 9 2 7 2 7 4 7 2 0 8-6 8-8 0-2 3-5 6-8 8-7 8-9 1-16-3-3-7-7-8-9-4-7-8-6-11 2-3 11-19 8-19-3 0-16 31-23 44-10 12 12 11 17-16 73-16 32-24 47-41 85-13 28-13 27-15 26-1 0-1 4-1 29 0 30 0 30 2 30 1 0 5 2 8 5 10 9 12 9 39 10 24 0 24 0 25-6 0-4 2-10 4-15 8-15 8-25 2-50-4-22-5-43-1-54 8-20 4-24-9-12-8 7-10 10-11 20-1 7-1 9-5 12-2 2-4 4-4 5 0 13-3 20-10 22-2 1-6 3-9 5-3 2-5 3-6 3-1-2 35-76 61-128 20-38 21-62 4-76-3-3-7-6-8-7-3-3-49-5-49-2zM54 225c9 8 6 35-4 35 0 0-2 1-4 3-15 12-36-11-30-33 1-5 3-4 3 3 0 11 6 19 15 21 2 0 6 1 8 3 5 3 5 3 10-6 5-8 5-9 1-15-6-10-5-9-10-5-4 5-7 6-9 3-4-10 12-17 20-9z';
// such a word, `wide` across, in the colour set before, centred at (x, y) and turned by `turn`
function paintLettered(g, word, x, y, wide, turn = 0) {
  g.save(); g.translate(x, y); g.rotate(turn); g.scale(wide / 400, wide / 400); g.fill(new Path2D(LETTERED[word])); g.restore();
}
// a strip of the ornament, `wide` across, from a heart's foot at (x, y) and `long` down, or up
function heartStrip(g, x, y, long, wide, up = false) {
  const s = wide / 200, half = new Path2D(HEART);
  g.save(); g.translate(x, y); g.scale(s, up ? -s : s); g.beginPath(); g.rect(-110, 0, 220, long / s); g.clip();
  for (let k = 0; k * HEART_H < long / s; k++) for (const side of [-1, 1]) {
    g.save(); g.translate(0, (k % 2 ? k : k + 1) * HEART_H); g.scale(side, k % 2 ? 1 : -1); g.fill(half); g.restore();
  }
  g.restore();
}
// Almaty's arms, r their radius: a snow leopard before the mountains, a red ring round them and a green one round that
function almatyArms(g, x, y, r) {
  const disc = (c, k) => { g.fillStyle = c; g.beginPath(); g.arc(0, 0, k, 0, 7); g.fill(); };
  g.save(); g.translate(x, y); g.scale(r / 100, r / 100);
  disc('#a9d8c6', 100); disc('#2f7f6c', 95); disc('#f6d978', 88); disc('#e8663c', 84); disc('#f6d978', 67); disc('#3a78c0', 64);
  g.fillStyle = '#ffffff';
  g.beginPath(); g.moveTo(-40, -40); g.lineTo(-10, -50); g.lineTo(1, -60); g.lineTo(12, -54); g.lineTo(38, -38); g.lineTo(20, -40); g.lineTo(2, -46); g.closePath(); g.fill();
  g.beginPath(); LEOPARD.forEach(([px, py]) => g.lineTo(px, py)); g.closePath(); g.fill();
  g.strokeStyle = '#ffffff'; g.lineWidth = 8; g.beginPath(); g.moveTo(46, 26); g.bezierCurveTo(66, 12, 62, -20, 42, -20); g.bezierCurveTo(26, -20, 26, 2, 40, 0); g.stroke();
  g.restore();
}
const LEOPARD = [[-23, -19], [-36, -30], [-52, -23], [-61, -5], [-60, 14], [-50, 31], [-72, 38], [-69, 47], [-54, 41], [-42, 47], [-28, 51], [-18, 70], [-22, 82], [-6, 84], [-5, 76], [-13, 51], [2, 50],
  [21, 42], [24, 54], [30, 64], [15, 86], [29, 88], [39, 68], [41, 53], [60, 54], [66, 71], [74, 69], [70, 50], [46, 42], [48, 26], [32, 19], [-8, 18], [-24, 13], [-33, 1], [-38, -8], [-27, -13]];
// a member's team on the back of a bot's kit, in the site's narrower text face, as large as it fits across the back --
// 180 px of the 512 round the torso, the part seen from behind -- down to 24 px, the smallest still read from the
// saddle behind; a name too long even then loses its last words, or a single word its last letters, with no mark of it
// on the kit: the hint under the kit says it was cut (the maintainer, 2026-11-30)
const TEAM_FACE = '"Golos Text", sans-serif', TEAM_WEIGHT = 600, TEAM_PX = { most: 40, least: 24 }, TEAM_WIDTH = 180;
function fitTeam(g, name) {
  const wide = (s, px) => { g.font = TEAM_WEIGHT + ' ' + px + 'px ' + TEAM_FACE; return g.measureText(s).width; };
  let px = TEAM_PX.most; while (px > TEAM_PX.least && wide(name, px) > TEAM_WIDTH) px -= 2;
  if (wide(name, px) <= TEAM_WIDTH) return [name, px];
  const all = Array.from(name), letters = all.slice();
  while (letters.length > 1 && wide(letters.join(''), px) > TEAM_WIDTH) letters.pop();
  const kept = letters.join('');
  // a word cut in two goes, where a word before it stays
  const words = all[letters.length] !== ' ' && kept.trimEnd().includes(' ') ? kept.slice(0, kept.lastIndexOf(' ')) : kept;
  return [words.trimEnd(), px];
}
let teamRuler = null;
// whether a team goes on the back whole
const teamFits = name => { teamRuler = teamRuler || document.createElement('canvas').getContext('2d'); return fitTeam(teamRuler, name)[0] === name; };
// how light a colour is, 0 to 1: the team's letters go dark on a light jersey and light on a dark one
const lightness = c => (.299 * (c >> 16 & 255) + .587 * (c >> 8 & 255) + .114 * (c & 255)) / 255;
// a lace of flowers and curls in `col` over a w x h canvas, the same each time for a seed (Almaty BroTeam's kit, red
// on red); `from`..`to` across, where it is drawn
function lace(g, w, h, col, seed, from = 0, to = w) {
  const r = rng(seed), n = Math.round((to - from) * h / 900);
  g.fillStyle = g.strokeStyle = col; g.lineWidth = 2;
  for (let i = 0; i < n; i++) {
    const x = from + r() * (to - from), y = r() * h, s = 4 + r() * 6, a0 = r() * 6.283;
    for (let k = 0; k < 5; k++) { const a = a0 + k * 1.2566; g.beginPath(); g.ellipse(x + Math.cos(a) * s, y + Math.sin(a) * s, s * .7, s * .32, a, 0, 7); g.fill(); }
    g.beginPath(); g.arc(x + s * 2.2, y - s, s * 1.1, a0, a0 + 3.6); g.stroke();
  }
}
function jerseyTex(ch) {
  const t = canvasTex(512, 256, (g, w, h) => {
    const cx = w / 2; // центр холста = грудь (смещение текстуры ниже)
    g.fillStyle = hexs(ch.a); g.fillRect(0, 0, w, h); g.fillStyle = hexs(ch.b);
    switch (ch.pat) {
      case 'wing': { // золотой шеврон из крыльев беркута
        const y0 = h * .34;
        for (const s of [-1, 1]) {
          for (let k = 0; k < 5; k++) {
            g.beginPath(); const x = cx + s * (14 + k * 30), yy = y0 + k * 9;
            g.moveTo(cx, y0 + 46); g.lineTo(x, yy); g.lineTo(x + s * 30, yy + 4); g.lineTo(x + s * 22, yy + 26); g.lineTo(cx, y0 + 80); g.closePath(); g.fill();
          }
        }
        g.fillStyle = hexs(ch.a); g.beginPath(); g.moveTo(cx, y0 + 58); g.lineTo(cx - 12, y0 + 82); g.lineTo(cx + 12, y0 + 82); g.closePath(); g.fill();
        g.fillStyle = hexs(ch.b); g.fillRect(0, h - 14, w, 6); break;
      }
      case 'leopard': { // мягкие пятна ирбиса
        const r = rng(42);
        for (let i = 0; i < 70; i++) {
          const x = r() * w, y = r() * h, s = 7 + r() * 9;
          for (let k = 0; k < 5; k++) { const a = k / 5 * 6.283 + r() * .5; g.fillStyle = 'rgba(70,74,80,.55)'; g.beginPath(); g.ellipse(x + Math.cos(a) * s, y + Math.sin(a) * s * .8, 3.6, 2.6, a, 0, 7); g.fill(); }
          g.fillStyle = 'rgba(150,156,162,.35)'; g.beginPath(); g.arc(x, y, s * .55, 0, 7); g.fill();
        }
        break;
      }
      case 'apple': { // круглая эмблема с яблоком
        const ey = h * .46, R = 46;
        g.fillStyle = hexs(ch.b); g.beginPath(); g.arc(cx, ey, R, 0, 7); g.fill();
        g.fillStyle = hexs(ch.a); g.beginPath(); g.arc(cx - 12, ey + 4, 21, 0, 7); g.arc(cx + 12, ey + 4, 21, 0, 7); g.fill();
        g.beginPath(); g.moveTo(cx - 28, ey + 10); g.quadraticCurveTo(cx, ey + 44, cx + 28, ey + 10); g.fill();
        g.strokeStyle = '#6b4a2b'; g.lineWidth = 4; g.beginPath(); g.moveTo(cx, ey - 12); g.quadraticCurveTo(cx + 2, ey - 24, cx + 6, ey - 30); g.stroke();
        g.fillStyle = hexs(ch.leaf || 0x3f9a46); g.beginPath(); g.ellipse(cx + 18, ey - 26, 13, 6, -.5, 0, 7); g.fill();
        g.fillStyle = hexs(ch.b); g.fillRect(0, h - 14, w, 6); break;
      }
      case 'ornament': { // оранжевая форма: полосы на груди, молния, надпись, флаг и горы на спине
        g.fillStyle = '#3a3a3a'; g.fillRect(cx - 2, 0, 4, h);
        g.fillStyle = hexs(ch.b);
        for (let k = 0; k < 3; k++) { const y = h * .4 + k * 17;
          g.beginPath(); g.moveTo(cx - 150, y + 4); g.lineTo(cx - 40, y); g.lineTo(cx - 40, y + 9); g.lineTo(cx - 150, y + 13); g.closePath(); g.fill();
          g.beginPath(); g.moveTo(cx + 150, y + 4); g.lineTo(cx + 40, y); g.lineTo(cx + 40, y + 9); g.lineTo(cx + 150, y + 13); g.closePath(); g.fill(); }
        for (const x0 of [0, w]) { // спина — края холста
          kzFlag(g, x0);
          g.fillStyle = hexs(ch.b); g.beginPath(); g.moveTo(x0 - 90, h - 26); g.lineTo(x0 - 50, h - 70); g.lineTo(x0 - 30, h - 50); g.lineTo(x0, h - 92); g.lineTo(x0 + 34, h - 48); g.lineTo(x0 + 52, h - 64); g.lineTo(x0 + 90, h - 26); g.closePath(); g.fill();
          g.fillStyle = hexs(ch.a); g.beginPath(); g.moveTo(x0 - 8, h - 80); g.lineTo(x0, h - 92); g.lineTo(x0 + 9, h - 79); g.lineTo(x0 + 2, h - 84); g.closePath(); g.fill();
          if (ch.backText) { // надпись на спине (шов холста проходит по центру спины), над номером гонки
            g.save(); g.translate(x0, 50); g.fillStyle = hexs(ch.b); g.font = '700 54px Unbounded, "Arial Black", sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(ch.backText, 0, 0); g.restore();
          }
        }
        break;
      }
      // the teams' kits (data/riders.js, KITS); the canvas wraps the torso: its middle the chest, its edges the spine, its
      // top the collar, the rider's left to the right of the middle. A word on the back stays above its upper third,
      // where a race's number hangs (setBib)
      case 'word': // a word across the chest and the ram's horns on the left of it, and the word on the back where the
        // camera behind sees it, in the second colour, the country's flag under it where the orange kit has it (UBT's
        // white kit)
        paintWord(g, ch.chestText, cx, h * .5, 60); ramHorn(g, cx + 96, h * .25, .6, hexs(ch.b));
        for (const x0 of [0, w]) { paintWord(g, ch.backText, x0, h * .2, 46); kzFlag(g, x0); }
        break;
      case 'panels': { // a front of fine stripes; the sides and the back in the second colour from below the collar,
        // two stripes of the accent across the back and the team's name on either side; a sun on the right of the chest
        g.fillStyle = 'rgba(30,50,70,.09)'; for (let x = cx - 132; x <= cx + 132; x += 9) g.fillRect(x, 0, 2, h);
        g.fillStyle = hexs(ch.b);
        for (const s of [-1, 1]) {
          const back = s < 0 ? 0 : w, edge = cx + s * 132;
          g.beginPath(); g.moveTo(back, h * .12); g.lineTo(edge, h * .12); g.quadraticCurveTo(edge + s * 4, h * .75, cx + s * 90, h); g.lineTo(back, h); g.closePath(); g.fill();
        }
        g.fillStyle = hexs(ch.accent);
        for (const x0 of [0, w]) { g.save(); g.translate(x0, h * .68); g.rotate(-.3); g.fillRect(-170, -20, 340, 13); g.fillRect(-170, 2, 340, 7); g.restore(); }
        g.fillStyle = hexs(ch.ink);
        for (const x of [cx - 190, cx + 190]) { paintWord(g, ch.sideText[0], x, h * .21, 26); paintWord(g, ch.sideText[1], x, h * .21 + 20, 11); }
        g.fillStyle = hexs(ch.accent2); g.beginPath(); g.arc(cx - 100, h * .52, 15, Math.PI, 0); g.fill();
        break;
      }
      case 'gradient': { // the colours of `stops` from the collar down, front and back, the sides in the first colour,
        // a fine grid of dots over it all; the team's name high on the back
        const grad = g.createLinearGradient(0, 0, 0, h); ch.stops.forEach(([at, c]) => grad.addColorStop(at, hexs(c)));
        g.fillStyle = grad; g.fillRect(0, 0, w, h);
        g.fillStyle = hexs(ch.a); g.fillRect(cx - 172, h * .1, 88, h); g.fillRect(cx + 84, h * .1, 88, h);
        g.fillStyle = 'rgba(255,255,255,.16)'; for (let y = 4; y < h; y += 8) for (let x = (y / 8 % 2) * 4; x < w; x += 8) g.fillRect(x, y, 3, 3);
        g.fillStyle = hexs(ch.ink); for (const x0 of [0, w]) paintWord(g, ch.backText, x0, h * .24, 30);
        break;
      }
      case 'band': { // the first colour, its sides in the second from under the arms, and round it all a band of the
        // accent with the team's name: low across the chest, high across the back and rising to its right; a second
        // word down each side
        g.fillRect(cx - 188, h * .14, 120, h); g.fillRect(cx + 68, h * .14, 120, h);
        const yc = x => { const th = 2 * Math.PI * (x - cx) / w; return h * .36 + 34 * Math.cos(th) + 16 * Math.sin(th); };
        g.fillStyle = hexs(ch.accent); g.beginPath();
        for (let x = 0; x <= w; x += 8) g.lineTo(x, yc(x) - 17);
        for (let x = w; x >= 0; x -= 8) g.lineTo(x, yc(x) + 17);
        g.closePath(); g.fill();
        g.fillStyle = hexs(ch.ink);
        for (const x of [cx, 0, w]) paintWord(g, ch.bandText, x, yc(x), 24, Math.atan((yc(x + 1) - yc(x - 1)) / 2));
        for (const s of [-1, 1]) paintWord(g, ch.sideText[0], cx + s * 128, h * .76, 13, s * 1.2);
        break;
      }
      case 'fade': // the second colour over the shoulders fading into the first in ever finer stripes; the team's
        // name high on the back
        g.fillRect(0, 0, w, h * .16);
        for (let y = h * .16; y < h * .62; y += 7) g.fillRect(0, y, w, 7 * (1 - (y - h * .16) / (h * .46)));
        g.fillStyle = hexs(ch.ink); for (const x0 of [0, w]) paintWord(g, ch.backText, x0, h * .22, 34);
        break;
      case 'lace': { // a lace of the second colour all over the first; down the front a dark panel, its own lace in grey,
        // and the team's name on it in two lines (Almaty BroTeam's: "Almaty" over "BroTeam"); the name again high on
        // the back, above a race's number, where the riders behind see it (the maintainer, 2026-12-03)
        lace(g, w, h, hexs(ch.b), 7);
        g.fillStyle = hexs(ch.panel); g.beginPath(); g.moveTo(cx - 62, 0); g.lineTo(cx + 62, 0);
        g.quadraticCurveTo(cx + 70, h * .5, cx + 84, h); g.lineTo(cx - 84, h); g.quadraticCurveTo(cx - 70, h * .5, cx - 62, 0); g.fill();
        g.save(); g.clip(); lace(g, w, h, 'rgba(255,255,255,.07)', 11, cx - 90, cx + 90); g.restore();
        g.fillStyle = hexs(ch.ink); ch.nameLines.forEach((word, k) => paintWord(g, word, cx, h * (.48 + k * .14), 24));
        for (const x0 of [0, w]) ch.nameLines.forEach((word, k) => paintWord(g, word, x0, h * (.12 + k * .14), 24));
        break;
      }
      case 'city': // the team's word in its own letters across the chest, the city's arms on the left of it; down the
        // back, from the collar to the pockets, a strip of ornament in the second colour, the word over it above a
        // race's number (Almaty's team)
        g.fillStyle = 'rgba(0,0,0,.35)'; g.fillRect(cx - 1, 0, 2, h); // the zip
        g.fillStyle = hexs(ch.ink); paintLettered(g, ch.word, cx, h * .39, 124); almatyArms(g, cx + 64, h * .155, 15);
        for (const x0 of [0, w]) {
          g.fillStyle = hexs(ch.b); heartStrip(g, x0, 50, 50, 36, true); heartStrip(g, x0, 76, 115, 36);
          g.fillStyle = hexs(ch.ink); paintLettered(g, ch.word, x0, 62, 96);
        }
        break;
      case 'stripes': for (let i = 0; i < 4; i++) g.fillRect(0, 32 + i * 56, w, 18); break;
      case 'hoops': g.fillRect(0, h * .4, w, h * .22); break;
      case 'split': g.fillRect(0, 0, w / 2, h); break;
      case 'chevron': for (let x = 0; x < w; x += 64) { g.beginPath(); g.moveTo(x, h * .3); g.lineTo(x + 32, h * .52); g.lineTo(x + 64, h * .3); g.lineTo(x + 64, h * .46); g.lineTo(x + 32, h * .68); g.lineTo(x, h * .46); g.closePath(); g.fill(); } break;
      case 'sash': g.save(); g.translate(w / 2, h / 2); g.rotate(-.55); g.fillRect(-w, -26, w * 2, 52); g.restore(); break;
      case 'peaks': g.beginPath(); g.moveTo(0, h); for (let x = 0; x <= w; x += 64) { g.lineTo(x + 32, h * .38); g.lineTo(x + 64, h * .72); } g.lineTo(w, h); g.closePath(); g.fill(); break;
      case 'bands': g.fillRect(0, 0, w, h * .24); g.fillRect(0, h * .76, w, h * .24); break;
      case 'sun': for (let k = 0; k < 16; k++) { g.save(); g.translate(w * .5, h * 1.1); g.rotate(-Math.PI / 2 + (k - 7.5) * .19); g.fillRect(-6, 0, 12, -h * 1.2); g.restore(); } break;
      case 'pin': for (let x = 8; x < w; x += 28) g.fillRect(x, 0, 6, h); break;
      case 'diag': for (let x = -h; x < w + h; x += 80) { g.beginPath(); g.moveTo(x, h); g.lineTo(x + h, 0); g.lineTo(x + h + 30, 0); g.lineTo(x + 30, h); g.closePath(); g.fill(); } break;
      case 'dots': for (let y = 20; y < h; y += 44) for (let x = (y / 44 % 2) * 22 + 12; x < w; x += 44) { g.beginPath(); g.arc(x, y, 10, 0, 7); g.fill(); } break;
      case 'wave': g.beginPath(); g.moveTo(0, h); for (let x = 0; x <= w; x += 4) g.lineTo(x, h * .55 + Math.sin(x / 40) * 20); g.lineTo(w, h); g.closePath(); g.fill(); break;
    }
    if (ch.teamName) { // high on the back, above a race's number, outlined to read over any pattern
      const [word, px] = fitTeam(g, ch.teamName), light = lightness(ch.a) > .55;
      g.fillStyle = light ? '#16191d' : '#ffffff';
      for (const x0 of [0, w]) paintWord(g, word, x0, h * .2, px, 0, { outline: light ? '#ffffff' : '#16191d', face: TEAM_FACE, weight: TEAM_WEIGHT });
    }
    g.fillStyle = hexs(ch.trim || ch.b); g.fillRect(0, 0, w, 10);
  });
  t.wrapS = THREE.RepeatWrapping; t.offset.x = .5;
  return t;
}
// казахский орнамент «қошқар мүйіз» (бараньи рога) — традиционный мотив
function ramHorn(g, x, y, s, col) {
  g.save(); g.translate(x, y); g.scale(s, s); g.strokeStyle = col; g.fillStyle = col; g.lineWidth = 7; g.lineCap = 'round';
  for (const k of [-1, 1]) {
    g.beginPath(); g.moveTo(0, 14); g.bezierCurveTo(k * 6, -4, k * 30, -6, k * 32, -24); g.bezierCurveTo(k * 34, -42, k * 15, -46, k * 12, -33); g.bezierCurveTo(k * 10, -25, k * 18, -21, k * 22, -28); g.stroke();
    g.beginPath(); g.moveTo(0, 14); g.bezierCurveTo(k * 8, 26, k * 28, 28, k * 30, 44); g.bezierCurveTo(k * 31, 58, k * 17, 60, k * 15, 51); g.stroke();
  }
  g.beginPath(); g.moveTo(0, -46); g.lineTo(-8, -30); g.lineTo(0, -18); g.lineTo(8, -30); g.closePath(); g.fill();
  g.beginPath(); g.moveTo(0, -18); g.lineTo(0, 58); g.stroke();
  g.restore();
}
function sleeveTex(ch, right = false) {
  return canvasTex(128, 128, (g, w, h) => {
    g.fillStyle = hexs(ch.sleeve || ch.a);
    if (ch.sleeveFade) { // from its own colour to the jersey's at the shoulder: the app's figures part the two in saw teeth
      g.fillStyle = g.createLinearGradient(0, h * .48, 0, h * .75); g.fillStyle.addColorStop(0, hexs(ch.sleeve)); g.fillStyle.addColorStop(1, hexs(ch.a));
    }
    g.fillRect(0, 0, w, h);
    if (ch.lace) lace(g, w, h, hexs(ch.b), 3);
    g.fillStyle = hexs(ch.cuff); g.fillRect(0, 0, w, h * .26);
    if (ch.orn) { ramHorn(g, w * .25, h * .62, .55, hexs(ch.orn)); ramHorn(g, w * .75, h * .62, .55, hexs(ch.orn)); }
    if (ch.sleeveFlag) { // the country's flag on the arm's outside alone, over the cuff: the elbow is at the top, so upside down
      g.save(); g.translate(w * (right ? .75 : .25), h * .43); g.rotate(Math.PI); g.scale(.8, .8); g.translate(0, -128); kzFlag(g, 0);
      g.fillStyle = '#FFD21F'; g.fillRect(-23, 114, 4, 28); g.restore(); // the ornament by its staff
    }
  });
}
// the shorts' legs, the knee at the top: a band at the hem, two stripes across, a word down the outside of either leg
// or, in the team's own letters, of the right one alone, or a lace all over
function legTex(ch, right = false) {
  return canvasTex(128, 128, (g, w, h) => {
    g.fillStyle = hexs(ch.bib); g.fillRect(0, 0, w, h);
    if (ch.lace) lace(g, w, h, hexs(ch.b), 5);
    if (ch.legStripe) { g.fillStyle = hexs(ch.legStripe); g.save(); g.translate(w / 2, h * .42); g.rotate(-.5); g.fillRect(-w, -9, 2 * w, 7); g.fillRect(-w, 4, 2 * w, 4); g.restore(); }
    if (ch.legBand) { g.fillStyle = hexs(ch.legBand); g.fillRect(0, 0, w, h * .2); }
    if (ch.legText) for (const x of [w * .25, w * .75]) {
      g.fillStyle = hexs(ch.ink); paintWord(g, ch.legText, x, h * .52, 12, -Math.PI / 2);
      g.strokeStyle = hexs(ch.ink); g.lineWidth = 2; g.strokeRect(x - 10, h * .1, 20, h * .84);
    }
    if (ch.rightLegWord && right) { g.fillStyle = hexs(ch.ink); paintLettered(g, ch.rightLegWord, w * .75, h * .465, 58, -Math.PI / 2); }
  });
}
// a shin with its sock up from the shoe (the foot at the top)
function shinTex(ch) {
  return canvasTex(8, 64, (g, w, h) => { g.fillStyle = hexs(ch.skin); g.fillRect(0, 0, w, h); g.fillStyle = hexs(ch.sock); g.fillRect(0, 0, w, h * .42); });
}
const UPV = new THREE.Vector3(0, 1, 0), _sv = new THREE.Vector3();
function placeSeg(m, a, b) { _sv.subVectors(b, a); const L = _sv.length() || 1e-4; m.position.copy(a).addScaledVector(_sv, .5); m.quaternion.setFromUnitVectors(UPV, _sv.multiplyScalar(1 / L)); m.scale.y = L; }
// a tube of a figure, 1 long, its top the end placeSeg puts at b -- a limb's the farther from the body and the thinner:
// each end takes the colour its picture has at that edge. three.js squeezes the whole picture onto an end, and a
// sleeve's cuff and flag showed on the shoulder, a jersey's word along the collar. `round`: bent out behind (-z) by so
// much in its middle, its ends where they were
function tubeShape(top, bottom, sides, round = 0) {
  const shape = new THREE.CylinderGeometry(top, bottom, 1, sides, round ? 8 : 1), { position, normal, uv } = shape.attributes;
  for (let i = 0; i < normal.count; i++) {
    const y = position.getY(i), end = Math.abs(normal.getY(i)) === 1;
    if (end) uv.setXY(i, 0, y > 0 ? 1 : 0);
    else { position.setZ(i, position.getZ(i) - round * (1 - 4 * y * y)); normal.setY(i, normal.getY(i) - 8 * round * y * normal.getZ(i)); }
  }
  return shape;
}
// how far a rider's back is rounded out of the straight line from the hips to the shoulders, metres: a little, as a
// rider's is (the maintainer, 2026-12-30); as straight as a board, it looked hollow over the seat
const BACK_ROUND_M = .035;
// a bike's wheel, tyre and all, metres: every kind of bike stands as high, a fat tyre on a smaller rim
const WHEEL_M = .34;
// where the page's bike has its axles, metres ahead of the rider's place on the road and behind it: the fork goes on
// straight from the head tube and the down tube passes the front tyre (8 mm)
const FRONT_AXLE_M = .585, REAR_AXLE_M = -.415;
// a rider's figure: the hips' and the shoulders' width, the torso's width and its top radius, the arms' and legs'
// thickness -- a man's as the model always had them, a woman's narrower above and wider below
const MALE_FIGURE = { hips: 1.15, shoulders: 1.45, torso: 1.25, chest: .135, limbs: 1 };
const FEMALE_FIGURE = { hips: 1.3, shoulders: 1.22, torso: 1.12, chest: .118, limbs: .88 };
function makeRider(ch) {
  const g = new THREE.Group(); g.rotation.order = 'YXZ';
  // how finely round shapes are cut: the web's 1; the desktop app's higher presets twice (appHooks.detail)
  const cut = n => Math.round(n * Math.min(appHooks.detail || 1, 2));
  const L = c => new THREE.MeshLambertMaterial({ color: c });
  const mFrame = L(ch.bike), mDark = L(0x1c1f23), mTire = L(0x151618), mRim = L(ch.rim || 0xb9bec4), mSkin = L(ch.skin), mBib = L(ch.bib || 0x16191d), mHelm = L(ch.helmet), mShoe = L(ch.shoe), mSleeve = ch.sleeveTex ? new THREE.MeshLambertMaterial({ map: sleeveTex(ch) }) : L(ch.sleeve || ch.a), mBody = L(ch.a), mBust = ch.bust ? L(ch.bust) : mBody;
  // a long sleeve down to the glove, the shorts' legs and the socks where the kit has them
  const mForearm = ch.longSleeve ? L(ch.sleeve || ch.a) : mSkin, mShin = ch.sock ? new THREE.MeshLambertMaterial({ map: shinTex(ch) }) : mSkin;
  const mThigh = ch.legBand || ch.legStripe || ch.legText || ch.lace ? new THREE.MeshLambertMaterial({ map: legTex(ch) }) : mBib;
  // the right arm's and the right leg's own where the kit has them apart: a flag on each outside, a word on that leg alone
  const mRightSleeve = ch.sleeveFlag ? new THREE.MeshLambertMaterial({ map: sleeveTex(ch, true) }) : mSleeve;
  const mRightThigh = ch.rightLegWord ? new THREE.MeshLambertMaterial({ map: legTex(ch, true) }) : mThigh;
  const mGlass = new THREE.MeshStandardMaterial({ color: ch.glass || 0x0d0f12, metalness: ch.mirror ? .9 : .2, roughness: ch.mirror ? .15 : .4, emissive: ch.mirror ? ch.glass : 0, emissiveIntensity: ch.mirror ? .25 : 0 });
  const mJersey = new THREE.MeshLambertMaterial({ map: jerseyTex(ch) }), mGlove = ch.glove ? L(ch.glove) : mDark;
  const V = (x, y, z) => new THREE.Vector3(x, y, z);
  const tube = (a, b, r, m, r2 = r, round = 0) => { const t = new THREE.Mesh(tubeShape(r, r2, cut(12), round), m); placeSeg(t, a, b); g.add(t); return t; };
  const ball = (p, r, m) => { const s = new THREE.Mesh(new THREE.SphereGeometry(r, cut(16), cut(12)), m); s.position.copy(p); g.add(s); return s; };
  // велосипед; each wheel a group of its own about its axle, turned by the road under it (poseRider)
  const tire = ch.tire || .021, wide = tire + .02; // the fork and the stays pass the tyre this far from the middle, the hubs' ends between them
  const wheels = [FRONT_AXLE_M, REAR_AXLE_M].map(z => {
    const w = new THREE.Group(); w.position.set(0, WHEEL_M, z); g.add(w);
    const add = (shape, m) => { const o = new THREE.Mesh(shape, m); w.add(o); return o; };
    add(new THREE.TorusGeometry(WHEEL_M - tire, tire, cut(8), cut(30)), mTire).rotation.y = Math.PI / 2;
    add(new THREE.TorusGeometry(WHEEL_M - 2 * tire, ch.deep ? .03 : .014, cut(6), cut(30)), mRim).rotation.y = Math.PI / 2;
    add(new THREE.CylinderGeometry(.025, .025, 2 * wide + .02, cut(8)), mDark).rotation.z = Math.PI / 2;
    for (let k = 0; k < 3; k++) add(new THREE.CylinderGeometry(.004, .004, 2 * (WHEEL_M - 2 * tire), cut(6)), mRim).rotation.x = k / 3 * Math.PI; // a spoke and the one across from it
    return w;
  });
  // the saddle under the rider's seat, its top 3 cm into the seat's lowest point and the rest of it below, seen under
  // the rider: set at the hips' height, its tail stuck out of the rider's bottom (the maintainer, 2026-12-06); the seat
  // cluster lower, as a compact frame's, so that its post still shows
  const BB = V(0, .3, .03), S = V(0, .78, -.16), H = V(0, .86, .41), Hb = V(0, .74, .45), R = V(0, WHEEL_M, REAR_AXLE_M), F = V(0, WHEEL_M, FRONT_AXLE_M);
  tube(BB, S, .022, mFrame); tube(S, H, .02, mFrame); tube(BB, Hb, .026, mFrame); tube(Hb, H, .028, mFrame);
  // the stays and the fork's blades, a pair either side of the wheel, each pair joined over the tyre and at the cranks
  const by = (p, s, x = wide) => V(s * x, p.y, p.z), pair = (a, b, r, x) => [-1, 1].forEach(s => tube(by(a, s, x), by(b, s), r, mFrame));
  pair(BB, R, .011, tire + .014); pair(S, R, .01); pair(Hb, F, .012);
  tube(by(BB, -1, .045), by(BB, 1, .045), .027, mFrame); tube(by(S, -1), by(S, 1), .01, mFrame); tube(by(Hb, -1), by(Hb, 1), .014, mFrame);
  // its tail within the seat's outline at its top, its nose out between the thighs: 26 cm long, 3.5 cm thick and 5 cm
  // further back, its tail and edge showed under the shorts, a black stripe; and hidden in the seat whole, the rider sat
  // on no saddle at all, the post running into the seat -- seen sitting on it was much the better (the maintainer,
  // 2026-12-06)
  tube(S, V(0, .882, -.185), .013, mDark);
  const saddle = new THREE.Mesh(new THREE.BoxGeometry(.11, .025, .22), mDark); saddle.position.set(0, .894, -.14); saddle.name = 'saddle'; g.add(saddle);
  tube(H, V(0, .93, .49), .016, mDark); tube(V(-.21, .94, .5), V(.21, .94, .5), .013, mDark);
  [-1, 1].forEach(s => { tube(V(s * .21, .94, .5), V(s * .21, .86, .56), .012, mDark); tube(V(s * .21, .86, .56), V(s * .21, .82, .48), .012, mDark); });
  // the chainring on the rider's right, clear of the stay, the chain from it to a cog between the tyre and the stay
  const ringX = -Math.max(.07, tire + .035), ring = new THREE.Mesh(new THREE.TorusGeometry(.1, .008, cut(6), cut(24)), mRim); ring.rotation.y = Math.PI / 2; ring.position.set(ringX, .3, .03); ring.name = 'chainring'; g.add(ring);
  tube(V(-tire - .003, R.y, R.z), V(-tire - .011, R.y, R.z), .035, mRim);
  [-1, 1].forEach(up => tube(V(ringX, .3 + up * .1, .03), V(-tire - .007, R.y + up * .035, R.z), .004, mDark));
  // гонщик: мультяшные пропорции, голова чуть крупнее; a woman's figure (ch.female) narrower in the shoulders and
  // wider in the hips, slimmer in the arms and legs, with a bust and a long ponytail from under the helmet
  const she = !!ch.female, fig = she ? FEMALE_FIGURE : MALE_FIGURE;
  const bw = ch.build || 1, hip = V(0, 1.0, -.17), sh = V(0, 1.36, .23);
  const seat = ball(hip, .14, mBib); seat.scale.set(fig.hips * bw, .9, 1.1); seat.name = 'seat';
  const deep = .85 * bw, torso = tube(hip, sh, .155, mJersey, fig.chest, BACK_ROUND_M / deep); torso.scale.x = fig.torso * bw; torso.scale.z = deep; torso.name = 'torso';
  ball(sh, .135, mBody).scale.set(fig.shoulders * bw, .8, .9);
  if (she) { // the bust, on the front of the torso as it leans over the bars, in the jersey's colour there
    const up = V(0, sh.y - hip.y, sh.z - hip.z).normalize(), front = V(0, -up.z, up.y), at = hip.clone().lerp(sh, .8);
    [-1, 1].forEach(s => { const b = ball(at.clone().addScaledVector(front, .065).add(V(s * .055, 0, 0)), .05, mBust); b.scale.set(1, .85, .9); });
  }
  tube(sh, V(0, 1.47, .34), .05, mSkin);
  const hc = V(0, 1.53, .39), hr = .128; ball(hc, hr, mSkin).scale.set(1, 1.04, 1);
  const helm = new THREE.Mesh(new THREE.SphereGeometry(hr * 1.2, cut(20), cut(12), 0, Math.PI * 2, 0, Math.PI * .56), mHelm); helm.position.set(0, 1.585, .37); helm.scale.set(1, .85, 1.2); helm.rotation.x = .12; g.add(helm);
  if (ch.helmetType === 'aero') { // каплевидный хвост и полоса
    const tail = new THREE.Mesh(new THREE.SphereGeometry(.1, cut(14), cut(10)), mHelm); tail.position.set(0, 1.6, .22); tail.scale.set(1.0, .7, 2.0); tail.rotation.x = -.28; g.add(tail);
    const stripe = new THREE.Mesh(new THREE.BoxGeometry(.045, .02, .22), L(ch.stripe)); stripe.position.set(0, 1.705, .37); stripe.rotation.x = .05; g.add(stripe);
  }
  if (ch.helmetType === 'cat') { // два вентиляционных «ушка»
    [-1, 1].forEach(s => { const e = new THREE.Mesh(new THREE.ConeGeometry(.035, .07, 4), mHelm); e.position.set(s * .075, 1.73, .37); e.rotation.z = -s * .35; e.rotation.x = .2; g.add(e); const inner = new THREE.Mesh(new THREE.ConeGeometry(.018, .045, 4), mDark); inner.position.set(s * .075, 1.725, .385); inner.rotation.copy(e.rotation); g.add(inner); });
  }
  const glasses = new THREE.Mesh(new THREE.BoxGeometry(.24, .05, .035), mGlass); glasses.position.set(0, 1.525, .515); g.add(glasses);
  [-1, 1].forEach(s => { const arm = new THREE.Mesh(new THREE.BoxGeometry(.012, .012, .13), mDark); arm.position.set(s * .125, 1.53, .45); g.add(arm); });
  const mouth = new THREE.Mesh(new THREE.TorusGeometry(.032, .007, cut(6), cut(12), Math.PI), L(she ? 0x9a3b45 : 0x5a2a22)); mouth.rotation.z = Math.PI; mouth.position.set(0, 1.47, .508); mouth.rotation.x = -.2; g.add(mouth);
  if (ch.hair === 'pony' && !she) { const p = ball(V(0, 1.49, .22), .05, L(ch.hairC)); p.scale.set(.8, 1.6, .8); }
  if (she) { // a long ponytail out of the back of the helmet, down to between the shoulder blades
    const mh = L(ch.hairC || 0x3a2416), tail = [V(0, 1.55, .27), V(0, 1.49, .2), V(0, 1.42, .14), V(0, 1.34, .1)], r = [.05, .042, .033, .022];
    ball(V(0, 1.5, .31), .07, mh).scale.set(1.5, .85, .75); // the hair at the nape, under the helmet's rim
    ball(tail[0], .035, L(ch.tie || 0x17181a)); // its band
    for (let k = 0; k < 3; k++) { tube(tail[k], tail[k + 1], r[k + 1], mh, r[k]); ball(tail[k + 1], r[k + 1], mh); }
  }
  if (ch.hair === 'beard') { const b = new THREE.Mesh(new THREE.SphereGeometry(.1, cut(12), cut(8), 0, Math.PI * 2, Math.PI * .5, Math.PI * .5), L(ch.hairC)); b.position.set(0, 1.49, .41); g.add(b); }
  if (ch.hair === 'braids') { // две короткие косички
    const mh = L(ch.hairC);
    [-1, 1].forEach(s => { for (let k = 0; k < 3; k++) ball(V(s * (.1 + k * .008), 1.47 - k * .045, .3 - k * .02), .033 - k * .004, mh); ball(V(s * .118, 1.345, .255), .018, L(ch.tie || 0xf3e3c3)); });
  }
  [-1, 1].forEach(s => {
    const so = V(s * .2 * bw, 1.33, .23), el = V(s * .21, 1.12, .34), ha = V(s * .21, .97, .5);
    tube(so, el, .048 * fig.limbs * bw, s < 0 ? mRightSleeve : mSleeve, .055 * fig.limbs * bw); ball(el, .045 * fig.limbs, mForearm); tube(el, ha, .036 * fig.limbs, mForearm, .042 * fig.limbs * bw); ball(ha, .045, mGlove).name = 'hand';
  });
  const legs = [-1, 1].map(s => {
    const thigh = new THREE.Mesh(tubeShape(.07 * fig.limbs, .08 * fig.limbs * bw, cut(10)), s < 0 ? mRightThigh : mThigh), shin = new THREE.Mesh(tubeShape(.038 * fig.limbs, .05 * fig.limbs * bw, cut(10)), mShin);
    const knee = new THREE.Mesh(new THREE.SphereGeometry(.052 * fig.limbs, cut(10), cut(8)), mSkin), shoe = new THREE.Mesh(new THREE.BoxGeometry(.085, .065, .25), mShoe), crank = new THREE.Mesh(new THREE.CylinderGeometry(.012, .012, 1, cut(6)), mDark);
    [thigh, shin, knee, shoe, crank].forEach(m => g.add(m));
    // as far out as the thigh's end stays hidden in the hips, whose half width is .14 * fig.hips * bw
    return { s, thigh, shin, knee, shoe, crank, hip: V(s * Math.min(.1, (.14 * fig.hips - .08 * fig.limbs) * bw), .99, -.17) };
  });
  g.scale.setScalar(ch.size || 1);
  return { g, legs, wheels, ch };
}
// How far round a rider's wheels are: by the metres of road under them (s) -- turned by the pedals they stood still down
// every hill (#803) --, in a picture, where nobody rides, by the pedals in a gear of PICTURE_GEAR
const PICTURE_GEAR = 2.7;
const wheelTurn = (R, phase, s, radius = WHEEL_M) => s == null ? phase * PICTURE_GEAR : s / (radius * (R.ch.size || 1));
const _k = new THREE.Vector3(), _f = new THREE.Vector3(), _bb = new THREE.Vector3(), _fc = new THREE.Vector3();
function poseRider(R, phase, s) {
  const l1 = .45, l2 = .45, rolled = wheelTurn(R, phase, s);
  R.wheels.forEach(w => { w.rotation.x = rolled; });
  R.legs.forEach((lg, i) => {
    const th = phase + i * Math.PI;
    _f.set(lg.s * .12, .3 + Math.cos(th) * .17, .03 + Math.sin(th) * .17); // вперёд: верх → перед → низ → зад
    const dy = _f.y - lg.hip.y, dz = _f.z - lg.hip.z; let d = Math.hypot(dy, dz); d = Math.min(d, l1 + l2 - .005);
    const a = d / 2, hgt = Math.sqrt(Math.max(0, l1 * l1 - a * a)), uy = dy / d, uz = dz / d;
    _k.set(lg.s * .11, lg.hip.y + uy * a + uz * hgt, lg.hip.z + uz * a - uy * hgt);
    placeSeg(lg.thigh, lg.hip, _k); placeSeg(lg.shin, _k, _f); lg.knee.position.copy(_k);
    lg.shoe.position.set(_f.x, _f.y + .01, _f.z + .03); lg.shoe.rotation.x = -.15 + Math.sin(th) * .1;
    placeSeg(lg.crank, _bb.set(lg.s * .08, .3, .03), _fc.set(lg.s * .08, _f.y, _f.z));
  });
}
// the riders' 3D models, kept apart from the riders the ride steps
const riderModels = new WeakMap();
function addRiderModel(b, ch) { const m = makeRider(ch); riderModels.set(b, m); scene.add(m.g); if (b.bib) setBib(m, b.bib); }
// a race number on the rider's back (specs/495-virtual-race): white, the bib in black, facing up and back from the
// torso as the model draws it; none for an empty bib
function setBib(model, bib) {
  if (!model) return;
  if (model.bibPlate) {
    const own = model.bibPlate.userData.own || model.bibPlate.material; // under the grey of one whose page went off (group-ride.js awayModel)
    model.g.remove(model.bibPlate); own.map.dispose(); own.dispose(); model.bibPlate = null;
  }
  if (!bib) return;
  const tex = canvasTex(256, 192, (c, w, h) => {
    c.fillStyle = '#fbfbf7'; c.fillRect(0, 0, w, h); c.strokeStyle = '#16191d'; c.lineWidth = 6; c.strokeRect(5, 5, w - 10, h - 10);
    c.fillStyle = '#16191d'; c.font = '700 ' + (String(bib).length > 3 ? 84 : 116) + 'px Unbounded, "Arial Black", sans-serif';
    c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(String(bib), w / 2, h / 2 + 6, w - 28); // three digits run past the plate: squeezed into it
  });
  const plate = new THREE.Mesh(new THREE.PlaneGeometry(.24, .18), new THREE.MeshLambertMaterial({ map: tex, side: THREE.DoubleSide }));
  const hip = new THREE.Vector3(0, 1.0, -.17), sh = new THREE.Vector3(0, 1.36, .23), d = sh.clone().sub(hip).normalize(), out = new THREE.Vector3(0, d.z, -d.y);
  plate.position.copy(hip).add(sh).multiplyScalar(.5).addScaledVector(out, .14 * (model.ch.build || 1) + BACK_ROUND_M);
  plate.lookAt(plate.position.clone().add(out)); plate.name = 'bib';
  model.g.add(plate); model.bibPlate = plate;
}
// What a rider's model took of the graphics card is given back when the rider goes: its shapes, its colours and its kit's
// pictures are made for it alone (makeRider, a ghost's: group-ride.js ghostModel) -- every race's bots stayed there for
// good. The grey of one whose page went off is every such rider's, kept (group-ride.js awayModel)
function freeRiderModel(m) {
  m.g.traverse(o => {
    if (!o.isMesh) return;
    o.geometry.dispose();
    [].concat(o.userData.own || o.material).forEach(x => { if (x.map) x.map.dispose(); x.dispose(); });
  });
}
function removeRiderModel(b) { const m = riderModels.get(b); if (m) { scene.remove(m.g); riderModels.delete(b); freeRiderModel(m); } }
