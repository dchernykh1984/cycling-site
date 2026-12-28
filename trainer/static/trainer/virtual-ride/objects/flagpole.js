'use strict';
/* A mast lm.tall metres high, and on it Kazakhstan's flag, lm.cloth metres long and deep: where the app draws more than the web
   does it flies, slow and heavy, in long folds that grow toward its free end, falling away from the mast and lifted again by
   the gusts; on low and on the web it is a plain rectangle (the maintainer, 2026-12-28) */
const FLAGPOLE = { mast: '#b9bdc0', foot: '#a9a59c', cabinet: '#e2e2dc', sky: '#00afca', gold: '#fec50c', px: 512, across: 28, down: 8, near: 3000 };
function flagpoleCloth(g, w, h) {
  g.fillStyle = FLAGPOLE.sky; g.fillRect(0, 0, w, h);
  for (let i = 0; i < 5; i++) ramHorn(g, w * .065, h * (.09 + .2 * i), h / 580, FLAGPOLE.gold); // the ornament along the hoist
  g.fillStyle = FLAGPOLE.gold; g.translate(w / 2, 0); g.scale(h, h);
  g.beginPath(); g.arc(0, .41, .118, 0, Math.PI * 2); g.fill();
  for (let i = 0; i < 32; i++) { g.save(); g.translate(0, .41); g.rotate(i * Math.PI / 16); g.beginPath(); g.ellipse(0, -.17, .0085, .032, 0, 0, Math.PI * 2); g.fill(); g.restore(); }
  for (const k of [-1, 1]) { // the eagle under the sun, a wing either side
    g.beginPath(); g.moveTo(0, .665); g.bezierCurveTo(k * .1, .71, k * .22, .67, k * .29, .53);
    [[.275, .625], [.243, .612], [.228, .685], [.193, .668], [.172, .73], [.135, .708], [.105, .757], [0, .74]].forEach(([x, y]) => g.lineTo(k * x, y)); g.fill();
  }
  g.beginPath(); [[-.03, .72], [.03, .72], [.055, .805], [0, .785], [-.055, .805]].forEach(q => g.lineTo(...q)); g.fill(); g.beginPath(); g.arc(-.006, .65, .021, 0, Math.PI * 2); g.fill();
}
addObject('flagpole', (G, lm, T, { figure, sink }) => {
  const C = FLAGPOLE, [w, h] = lm.cloth, n = C.across, r = .13;
  figure(k => {
    k.cyl(.75, .7, .3 + sink, C.foot, 0, -sink, 0, 12); k.cyl(.36, r, lm.tall, C.mast, 0, .25, 0, 12);
    k.lathe([[0, 0], [.22, .1], [.28, .28], [.2, .46], [0, .54]], C.mast, 0, lm.tall + .2, 0, 10); k.box(.8, 1.2 + sink, .5, C.cabinet, 2.4, -sink, -1.6);
  });
  const cloth = new THREE.PlaneGeometry(w, h, n, C.down).translate(w / 2, -h / 2, 0), p = cloth.attributes.position, flat = p.array.slice();
  const m = new THREE.Mesh(cloth, new THREE.MeshLambertMaterial({ map: canvasTex(C.px * w / h, C.px, flagpoleCloth), side: THREE.DoubleSide }));
  m.name = 'flag'; m.position.set(r + .15, lm.tall - .5, 0); G.add(m);
  cloth.boundingSphere = new THREE.Sphere(new THREE.Vector3(w / 2, -h / 2, 0), w); // wherever the wind has it
  let flying = true;
  G.userData.tick = t => {
    const flies = quality() !== 'low'; if (!flies && !flying) return; // plain already
    flying = flies;
    if (!flies) { p.array.set(flat); } else {
      const gust = .5 + .32 * Math.sin(.43 * t) + .18 * Math.sin(1.07 * t + 2); // nought to one
      for (let i = 0, x = 0, y = 0; i <= n; i++) {
        const u = i / n, fall = lerp(.7, .22, gust) * (.3 + .7 * u), deep = w * .058 * Math.pow(u, .8) * (.75 + .45 * gust);
        for (let j = 0; j <= C.down; j++) {
          const v = j / C.down, folds = Math.sin(14.5 * u - 3.3 * t + 1.5 * v) + .35 * Math.sin(26 * u - 5.4 * t + 2.8 * v + 1);
          p.setXYZ(j * (n + 1) + i, x, y - h * v, deep * folds);
        }
        x += w / n * Math.cos(fall) * (1 - .14 * u); y -= w / n * Math.sin(fall);
      }
    }
    p.needsUpdate = true; cloth.computeVertexNormals();
  };
  G.userData.tick.near = C.near; G.userData.tick(0);
});
