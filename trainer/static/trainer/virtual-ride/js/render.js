'use strict';
/* ---------------- Рендер ---------------- */
let renderer, scene, camera, rt, postScene, postCam, postMat, sky, sun, hemi, bars, playerAvatar;
const LOOKS = {
  bodycam: { fov: 98, dist: .62, ca: .012, grain: .085, vig: .75, exp: 1.06, sat: .74, con: 1.2, tint: [.95, 1.02, 1.0], mono: 0, blur: 1, sway: 1, h: 1.36 },
  clean: { fov: 72, dist: 0, ca: 0, grain: 0, vig: .2, exp: 1.0, sat: 1.06, con: 1.03, tint: [1, 1, 1], mono: 0, blur: .25, sway: .35, h: 1.62 }
};
const look = Object.assign({}, LOOKS.bodycam);

function initGL() {
  const canvas = $('#gl');
  // the depth reversed, in floating point (rt below), where the browser has EXT_clip_control; the logarithmic one, as fine far
  // off, where it has not. That one every pixel's shader writes, so the card drew whole what something nearer hides: a frame
  // of the Cosmostation on a 5K screen took it 91 ms, and takes 28 (M1 Pro, the app on high, 2027-01-02)
  renderer = newRenderer({ canvas, antialias: false, reversedDepthBuffer: true, logarithmicDepthBuffer: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.6));
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(90, 1, .15, 120000);
  scene.add(camera);
  const sunDir = new THREE.Vector3(-.55, .48, .38).normalize();
  sun = new THREE.DirectionalLight(0xfff0d8, .95 * LEGACY_LIGHT); sun.position.copy(sunDir); scene.add(sun);
  hemi = new THREE.HemisphereLight(0xd6e6ff, 0x5b5242, .72 * LEGACY_LIGHT); scene.add(hemi);
  scene.fog = new THREE.FogExp2(0xbfd2e3, .000042);
  sky = new THREE.Mesh(new THREE.SphereGeometry(1000, 32, 16), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, depthTest: false, fog: false,
    uniforms: { top: { value: new THREE.Color(0x3f78b8) }, hor: { value: new THREE.Color(0xc6d8e8) }, bot: { value: new THREE.Color(0x8f9aa0) }, sunDir: { value: sunDir }, glow: { value: 1 } },
    vertexShader: 'varying vec3 vD; void main(){ vD=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); gl_Position.z=gl_Position.w*0.9999; }',
    fragmentShader: 'uniform vec3 top,hor,bot,sunDir; uniform float glow; varying vec3 vD; void main(){ vec3 d=normalize(vD); float h=d.y; vec3 c=mix(hor,top,pow(clamp(h,0.,1.),.55)); c=mix(c,bot,clamp(-h*5.,0.,1.)); float s=max(dot(d,normalize(sunDir)),0.); c+=vec3(1.,.86,.62)*(pow(s,900.)*3.5+pow(s,10.)*.22)*glow; gl_FragColor=vec4(c,1.); }'
  }));
  sky.renderOrder = -10; sky.frustumCulled = false; scene.add(sky);

  // Руль и руки в кадре (камера на груди, как у бодикамеры)
  bars = makeBars(); camera.add(bars);
  setPlayerChar(settings.char);

  postScene = new THREE.Scene(); postCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  postMat = new THREE.ShaderMaterial({
    uniforms: { tD: { value: null }, uRes: { value: new THREE.Vector2(1, 1) }, uTime: { value: 0 }, uDist: { value: 0 }, uCA: { value: 0 }, uGrain: { value: 0 }, uVig: { value: 0 }, uBlur: { value: 0 }, uExp: { value: 1 }, uSat: { value: 1 }, uCon: { value: 1 }, uTint: { value: new THREE.Vector3(1, 1, 1) }, uMono: { value: 0 } },
    vertexShader: 'varying vec2 vUv; void main(){ vUv=uv; gl_Position=vec4(position.xy,0.,1.); }',
    fragmentShader: [
      'precision highp float;',
      'uniform sampler2D tD; uniform vec2 uRes; uniform float uTime,uDist,uCA,uGrain,uVig,uBlur,uExp,uSat,uCon,uMono; uniform vec3 uTint; varying vec2 vUv;',
      'float hash(vec2 p){ p=fract(p*vec2(123.34,456.21)); p+=dot(p,p+45.32); return fract(p.x*p.y); }',
      'vec2 warp(vec2 uv){ float a=uRes.x/uRes.y; vec2 c=uv-.5; c.x*=a; float r2=dot(c,c); float rm=.25*(a*a+1.); c*=(1.+uDist*r2)/(1.+uDist*rm); c.x/=a; return c+.5; }',
      'vec3 samp(vec2 uv){ vec2 c=uv-.5; return vec3(texture2D(tD,uv+c*uCA).r, texture2D(tD,uv).g, texture2D(tD,uv-c*uCA).b); }',
      'void main(){ vec2 uv=warp(vUv); vec2 c=uv-.5; vec3 col=samp(uv);',
      ' if(uBlur>0.0005){ vec3 acc=col; for(int i=1;i<8;i++){ float t=float(i)/8.; acc+=samp(uv-c*uBlur*t); } col=acc/8.; }',
      ' col*=uExp; float l=dot(col,vec3(.2126,.7152,.0722)); col=mix(vec3(l),col,uSat); col=(col-.5)*uCon+.5; col*=uTint;',
      ' col=mix(col,vec3(dot(col,vec3(.299,.587,.114))),uMono);',
      ' float v=smoothstep(.9,.22,length(vUv-.5)*1.3); col*=mix(1.,v,uVig);',
      ' col+= (hash(vUv*uRes+fract(uTime*7.13)*97.)-.5)*uGrain;',
      ' gl_FragColor=vec4(clamp(col,0.,1.),1.); }'
    ].join('\n'), depthTest: false, depthWrite: false
  });
  postScene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), postMat));
  onResize(); window.addEventListener('resize', onResize);
}
function onResize() {
  const w = window.innerWidth, h = window.innerHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / h; camera.updateProjectionMatrix();
  const v = new THREE.Vector2(); renderer.getDrawingBufferSize(v);
  if (rt) rt.dispose();
  const opts = { minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter };
  // multisampled, as r128's WebGLMultisampleRenderTarget; its depth is nobody's once the frame is drawn, so it is not kept
  const depth = { depthTexture: new THREE.DepthTexture(v.x, v.y, THREE.FloatType), resolveDepthBuffer: false, storeMultisampledDepthBuffer: false };
  rt = new THREE.WebGLRenderTarget(v.x, v.y, Object.assign({ samples: appHooks.samples }, depth, opts));
  postMat.uniforms.uRes.value.set(v.x, v.y);
  bars.position.set(0, -.36 - (w < h ? .04 : 0), -.5);
  drawProfileBase();
}

function canvasTex(w, h, draw) { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h); const t = new THREE.CanvasTexture(c); t.anisotropy = renderer.capabilities.getMaxAnisotropy(); return t; }
// asphalt and its grain: a new road's near black, or an old one's own paler colour
function asphalt(g, w, h, road) {
  g.fillStyle = road || '#3a3c3f'; g.fillRect(0, 0, w, h);
  const pale = road ? new THREE.Color(road).g * 255 - 60 : 0, r = rng(7);
  for (let i = 0; i < 2600; i++) { const c = pale + 40 + r() * 40 | 0; g.fillStyle = 'rgba(' + c + ',' + c + ',' + (c + 3) + ',.55)'; g.fillRect(r() * w, r() * h, 1 + r() * 2, 1 + r() * 2); }
}
// a racetrack's asphalt ("smooth" in its marks, js/roadside.js): even, its grain faint and of its own hue, long faint streaks along
// it, no wheel tracks, and a thin line at its very edges
function smoothAsphalt(g, w, h, road) {
  const c = new THREE.Color(road), r = rng(7), own = (k, a) => `rgba(${[c.r, c.g, c.b].map(v => Math.min(255, 255 * v * k) | 0)},${a})`;
  g.fillStyle = road; g.fillRect(0, 0, w, h);
  for (let i = 0; i < 2600; i++) { g.fillStyle = own(.86 + .28 * r(), .4); g.fillRect(r() * w, r() * h, 1 + r() * 2, 1 + r() * 2); }
  for (let i = 0; i < 9; i++) { g.fillStyle = own(r() < .5 ? .94 : 1.05, .35); g.fillRect(r() * w, 0, 2 + r() * 12, h); }
  g.fillStyle = '#dcd8cf'; g.fillRect(0, 0, 3, h); g.fillRect(w - 3, 0, 3, h);
}
// a road's surface and markings across its width: edge lines, and between its lanes a two-way road's centre line and
// dashes; a one-way carriageway's lanes parted by dashes alone. A kids' map's route may have a path of its own look
// ({ road: colour, lines: false }, js/maps.js): its colour, grained, and no lines where it says so
function roadTexture(lanes, oneway, look, marks = {}) {
  if (marks.smooth) return canvasTex(256, 256, (g, w, h) => smoothAsphalt(g, w, h, marks.road));
  if (look && look.road) return canvasTex(256, 256, (g, w, h) => {
    g.fillStyle = look.road; g.fillRect(0, 0, w, h);
    const r = rng(7); for (let i = 0; i < 2600; i++) { g.fillStyle = r() < .5 ? 'rgba(255,255,255,.12)' : 'rgba(0,0,0,.12)'; g.fillRect(r() * w, r() * h, 1 + r() * 3, 1 + r() * 3); }
    if (look.lines !== false) { g.fillStyle = 'rgba(255,255,255,.85)'; g.fillRect(4, 0, 4, h); g.fillRect(w - 8, 0, 4, h); }
  });
  return canvasTex(256, 256, (g, w, h) => {
    asphalt(g, w, h, marks.road);
    g.fillStyle = marks.road ? 'rgba(0,0,0,.05)' : 'rgba(0,0,0,.18)'; g.fillRect(w * .18, 0, w * .1, h); g.fillRect(w * .72, 0, w * .1, h);
    // a stretch's own marks (js/roadside.js): its edge lines' colour or none, its centre line
    const right = w * (1 - (marks.strip || 0)); // its lanes end there
    const edges = [].concat(marks.edge, marks.edge); // both of one colour, or the left one's and the right one's
    [4, right - (marks.strip ? 2 : 8)].forEach((x, i) => { if (edges[i] !== null) { g.fillStyle = edges[i] || '#e9e9e2'; g.fillRect(x, 0, 4, h); } });
    g.fillStyle = '#e9e9e2';
    if (marks.centre !== undefined && !oneway) { centreLine(g, w, h, marks.centre); if (lanes < 4) return; }
    else if (oneway) { for (let k = 1; k < lanes; k++) g.fillRect(right * k / lanes - 2, 0, 4, h * .4); return; }
    else if (lanes >= 4) { g.fillRect(w / 2 - 5, 0, 3, h); g.fillRect(w / 2 + 2, 0, 3, h); } else if (lanes > 1) { g.fillRect(w / 2 - 2, 0, 4, h * .45); } // one lane, a racetrack's: no centre line
    const per = lanes / 2;
    for (let k = 1; k < per; k++) { const x1 = w / 2 * k / per, x2 = w - x1; g.fillRect(x1 - 2, 0, 4, h * .4); g.fillRect(x2 - 2, 0, 4, h * .4); }
  });
}
function centreLine(g, w, h, how) {
  if (how === 'double') { g.fillRect(w / 2 - 5, 0, 3, h); g.fillRect(w / 2 + 2, 0, 3, h); }
  else if (how) g.fillRect(w / 2 - 2, 0, 4, how === 'dash' ? h * .45 : h);
}
// a lane split off onto its own carriageway: the right half of the two-way road it leaves, its wheel band and edge line
// where that half has them -- a one-lane road's stood elsewhere, and the markings broke off and stepped at each of
// Medeu's ten lane ends (review, 2026-12-04) --, and on its left the same edge line in place of the centre line's half;
// marks: a stretch's own (js/roadside.js), its asphalt's colour and its lines'
function laneTexture(marks = {}) {
  const road = roadTexture(2, false, null, marks).image, line = [].concat(marks.edge)[0];
  return canvasTex(road.width / 2, road.height, (g, w, h) => {
    g.drawImage(road, w, 0, w, h, 0, 0, w, h);
    g.fillStyle = marks.road || '#3a3c3f'; g.fillRect(0, 0, 4, h);
    if (line !== null) { g.fillStyle = line || '#e9e9e2'; g.fillRect(4, 0, 4, h); }
  });
}
let buildingMat, treeMat, osmMat;
function makeMaterials() {
  buildingMat = new THREE.MeshLambertMaterial({ color: 0xffffff });
  const winShader = sh => {
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vWP; varying vec3 vWN;')
      .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\n#ifdef USE_INSTANCING\n mat4 wm=modelMatrix*instanceMatrix;\n#else\n mat4 wm=modelMatrix;\n#endif\n vWP=(wm*vec4(transformed,1.0)).xyz; vWN=normalize(mat3(wm)*objectNormal);');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vWP; varying vec3 vWN;')
      .replace('#include <color_fragment>', '#include <color_fragment>\n if(abs(vWN.y)<0.5){ vec2 t=normalize(vec2(-vWN.z,vWN.x)); float u=dot(vWP.xz,t); float fl=fract(vWP.y/3.0); float cl=fract(u/3.3); float win=step(.2,fl)*step(fl,.7)*step(.18,cl)*step(cl,.74); float lit=step(.86,fract(sin(dot(floor(vec2(u/3.3,vWP.y/3.0)),vec2(12.9898,78.233)))*43758.5453)); vec3 glass=mix(vec3(.15,.19,.24),vec3(.62,.66,.66),lit*.6); diffuseColor.rgb=mix(diffuseColor.rgb,glass,win*.88); } else { diffuseColor.rgb*=.7; }');
  };
  buildingMat.onBeforeCompile = winShader;
  osmMat = new THREE.MeshLambertMaterial({ vertexColors: true }); osmMat.onBeforeCompile = winShader;
  treeMat = new THREE.MeshLambertMaterial({ color: 0xffffff });
}
// the gloves before the eyes until the rider chooses a colour
const BARS_GLOVE = 0x3a3f46;
function makeBars() {
  const g = new THREE.Group();
  const dark = new THREE.MeshStandardMaterial({ color: 0x1b1d20, roughness: .55, metalness: .3 });
  const tape = new THREE.MeshStandardMaterial({ color: 0x2a2c30, roughness: .9 });
  const glove = new THREE.MeshStandardMaterial({ color: BARS_GLOVE, roughness: .85 }); // both hands', in the colour chosen (js/race.js setPlayerChar)
  // named, so the desktop app can put its own bike's bars and hands in their place (desktop/page/riders.js)
  const top = new THREE.Mesh(new THREE.CylinderGeometry(.013, .013, .42, 10), tape); top.rotation.z = Math.PI / 2; top.name = 'bar'; g.add(top);
  [-1, 1].forEach(s => {
    const drop = new THREE.Mesh(new THREE.TorusGeometry(.07, .012, 8, 16, Math.PI * 1.15), tape);
    drop.rotation.y = Math.PI / 2; drop.rotation.z = -Math.PI / 2; drop.position.set(s * .21, -.07, -.03); drop.name = 'bar'; g.add(drop);
    const hood = new THREE.Mesh(new THREE.BoxGeometry(.03, .045, .07), dark); hood.position.set(s * .21, .005, -.075); hood.rotation.x = -.35; hood.name = 'bar'; g.add(hood);
    const hand = new THREE.Mesh(new THREE.SphereGeometry(.045, 12, 10), glove); hand.scale.set(1, .8, 1.35); hand.position.set(s * .2, .015, -.04); hand.name = 'hand'; g.add(hand);
  });
  const stem = new THREE.Mesh(new THREE.BoxGeometry(.035, .035, .12), dark); stem.position.set(0, -.012, .05); stem.rotation.x = -.15; stem.name = 'bar'; g.add(stem);
  const unit = new THREE.Mesh(new THREE.BoxGeometry(.055, .012, .085), dark); unit.position.set(0, .02, -.06); unit.name = 'computer'; g.add(unit);
  const scr = new THREE.Mesh(new THREE.PlaneGeometry(.045, .07), new THREE.MeshBasicMaterial({ color: 0x9fb8a8 })); scr.rotation.x = -Math.PI / 2; scr.position.set(0, .027, -.06); scr.name = 'computer'; g.add(scr);
  const tire = new THREE.Mesh(new THREE.TorusGeometry(.34, .016, 8, 40, Math.PI * .5), new THREE.MeshStandardMaterial({ color: 0x151515, roughness: .9 }));
  tire.rotation.y = Math.PI / 2; tire.rotation.z = Math.PI * .25; tire.position.set(0, -.52, -.42); tire.name = 'tyre'; g.add(tire);
  g.traverse(o => { o.renderOrder = 5; });
  return g;
}
