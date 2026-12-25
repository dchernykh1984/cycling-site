'use strict';
/* A building as OpenStreetMap outlines it (lm.outline, [[latitude, longitude], ...]), lm.h metres tall, its facade
   lm.c ("#rrggbb") with the windows every building of the scene has, a flat roof, and its name lit on the roof
   (lm.sign), turned to the route. lm.blind, walls without windows, a mall's; lm.cap, [metres, colour], a band round their
   top; lm.letters, a name standing on the roof in letters of its own: { text, at: its middle, faces: the bearing it is read
   from, w: metres long, c: its colour }. Or one of parts, as OpenStreetMap's building:part draws it (lm.parts, [{outline, h,
   c, roof, gable}]): each its own outline, height, walls' and roof's colours -- the Almaty Museum of Arts' limestone and
   aluminium blocks, 3 to 12 m, and its glass roof --, its roof a pitched one of that colour where gable is true, and a
   part with `from` begins that high over the ground: a band round a floor. */
addObject('building', (G, lm, T, { sink }) => {
  const pos = [], col = [], tiles = { P: [], N: [], C: [] }, c = new THREE.Color(), base = -2 - sink;
  const push = (x, y, z) => { pos.push(x, y, z); col.push(c.r, c.g, c.b); };
  const block = ({ outline, h: top, c: walls, roof, gable, from: foot = base }) => {
    let ring = outline.map(p => { const q = proj(p[0], p[1], T.origin); return [q.x - lm.x, q.z - lm.z]; });
    if (ring.length > 2 && ring[0][0] === ring[ring.length - 1][0] && ring[0][1] === ring[ring.length - 1][1]) ring.pop();
    let area = 0; ring.forEach((p, i) => { const q = ring[(i + 1) % ring.length]; area += p[0] * q[1] - q[0] * p[1]; });
    if (area > 0) ring = ring.reverse(); // the way round that turns the walls' faces outwards, as js/osm.js draws them
    c.set(walls);
    const [band, dark] = lm.cap || [0], walled = (low, high) => ring.forEach((p, i) => {
      const q = ring[(i + 1) % ring.length];
      push(p[0], low, p[1]); push(q[0], low, q[1]); push(q[0], high, q[1]);
      push(p[0], low, p[1]); push(q[0], high, q[1]); push(p[0], high, p[1]);
    });
    walled(foot, top - band); if (band) { c.set(dark); walled(top - band, top); }
    c.set(roof || walls);
    THREE.ShapeUtils.triangulateShape(ring.map(p => new THREE.Vector2(p[0], p[1])), []).forEach(t => t.slice().reverse().forEach(k => push(ring[k][0], top, ring[k][1])));
    if (gable) pitchedRoof(ring, Math.abs(area) / 2, top, (p, n) => { c.set(gableWall(n) ? walls : roof); tiles.P.push(...p); tiles.N.push(...n); tiles.C.push(c.r, c.g, c.b); });
    return ring;
  };
  const ring = lm.parts ? lm.parts.map(block).flat() : block({ outline: lm.outline, h: lm.h, c: lm.c || '#d9d4c8' });
  const top = lm.parts ? Math.max(...lm.parts.map(p => p.h)) : lm.h;
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3)); g.computeVertexNormals();
  G.add(new THREE.Mesh(g, lm.blind ? new THREE.MeshLambertMaterial({ vertexColors: true }) : osmMat));
  if (lm.letters) {
    const { text, at, faces, w, c: ink } = lm.letters, q = proj(at[0], at[1], T.origin), h = w / 8;
    const face = canvasTex(1024, 128, (x, cw, ch) => { x.fillStyle = ink; x.textAlign = 'center'; x.textBaseline = 'middle'; let size = ch; const type = () => { x.font = '700 ' + size + 'px Golos Text, sans-serif'; }; type(); size *= Math.min(1, cw * .98 / x.measureText(text).width); type(); x.fillText(text, cw / 2, ch / 2); });
    const name = new THREE.Mesh(new THREE.PlaneGeometry(w, h), printed(new THREE.MeshBasicMaterial({ map: face, alphaTest: .4, side: THREE.DoubleSide })));
    name.position.set(q.x - lm.x, top + h / 2, q.z - lm.z); name.rotation.y = Math.PI - faces * Math.PI / 180; G.add(name);
  }
  if (tiles.P.length) {
    const r = new THREE.BufferGeometry(); r.setAttribute('position', new THREE.Float32BufferAttribute(tiles.P, 3)); r.setAttribute('normal', new THREE.Float32BufferAttribute(tiles.N, 3)); r.setAttribute('color', new THREE.Float32BufferAttribute(tiles.C, 3));
    G.add(new THREE.Mesh(r, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }))); // no windows in it: not the walls' material
  }
  if (!lm.sign) return;
  // the name, white on a dark board on the roof, turned to the nearest of the route
  const cv = document.createElement('canvas'), x2 = cv.getContext('2d'); cv.width = 1024; cv.height = 192;
  x2.fillStyle = '#1d2329'; x2.fillRect(0, 0, cv.width, cv.height);
  x2.fillStyle = '#fff'; x2.font = '600 120px Golos Text, sans-serif'; x2.textAlign = 'center'; x2.textBaseline = 'middle'; x2.fillText(written(lm.sign), cv.width / 2, cv.height / 2 + 6);
  const tex = new THREE.CanvasTexture(cv), board = new THREE.Mesh(new THREE.BoxGeometry(32, 6, .6), [0, 1, 2, 3].map(() => new THREE.MeshLambertMaterial({ color: 0x1d2329 })).concat([new THREE.MeshBasicMaterial({ map: tex }), new THREE.MeshBasicMaterial({ map: tex })]));
  // over the outline's corner nearest the route, eight metres in from it
  const o = sampleAt(T, routeNearest(T, lm.x, lm.z).s, {}), rx = o.x - lm.x, rz = o.z - lm.z;
  const [ex, ez] = ring.reduce((a, p) => Math.hypot(p[0] - rx, p[1] - rz) < Math.hypot(a[0] - rx, a[1] - rz) ? p : a), l = Math.hypot(ex, ez) || 1;
  board.position.set(ex - ex / l * 8, top + 4, ez - ez / l * 8); board.rotation.y = Math.atan2(rx - board.position.x, rz - board.position.z); G.add(board);
});
