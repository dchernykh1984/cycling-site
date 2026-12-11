'use strict';
/* ---------------- Запуск ---------------- */
// three.js draws with WebGL2 only (it dropped WebGL 1 after r128): a browser without it is told so, not shown an error
function webgl2() { try { return !!document.createElement('canvas').getContext('webgl2'); } catch (e) { return false; } }
(function boot() {
  if (!window.THREE) { $('#loading').textContent = t('boot.noThree'); return; }
  try {
    setDemo(demoPos(demoP));
    Records.load(); initGL(); makeMaterials(); fillSettings(); renderMenu(); initPreview(); renderChars(); setPreview(settings.char); renderPlanEditor();
    if (!Sensors.supported()) btHint(isIOS() ? t('bt.iosBoot') : t('bt.noneBoot'), true);
    renderDevs(); // the devices come once the site says whose they are (Records.known)
    applyOSM(null); try { IDB.del('osm').catch(() => {}); } catch (e) {} // загрузка карты города отключена
    startMenu(); showLoading(false); Records.connect().then(mpInit); requestAnimationFrame(t => { last = t; frame(t); });
    if (window.desktop) window.desktop.onFocus(() => Records.refreshMe());
  } catch (e) { console.error(e); $('#loading').textContent = webgl2() ? t('boot.failed', { msg: e.message }) : t('boot.noWebGL2'); }
})();
