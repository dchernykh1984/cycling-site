'use strict';
/* ---------------- Запуск ---------------- */
// three.js draws with WebGL2 only (it dropped WebGL 1 after r128): a browser without it is told so, not shown an error
function webgl2() { try { return !!document.createElement('canvas').getContext('webgl2'); } catch (e) { return false; } }
// three.js 0.187 is code a browser reads from 2023 on (Safari 16.4, whose import maps came in the same release): an
// older one cannot even read it, and is told so -- not to check its internet, which only one that could is told
const tooOld = () => !(window.HTMLScriptElement && HTMLScriptElement.supports && HTMLScriptElement.supports('importmap'));
(function boot() {
  if (!window.THREE) { $('#loading').textContent = tooOld() ? t('boot.oldBrowser') : webgl2() ? t('boot.noThree') : t('boot.noWebGL2'); return; }
  try {
    setDemo(demoPos(demoP));
    Records.load(); initGL(); makeMaterials(); fillSettings(); renderMenu(); initPreview(); renderChars(); setPreview(settings.char); renderPlanEditor();
    btFirstHint();
    $('#iosHint').classList.toggle('hidden', Sensors.supported() || !isIOS());
    $('#iosOpen').href = 'bluefy://open?url=' + encodeURIComponent(location.origin + topPath()); // Bluefy's own scheme
    renderDevs(); // the devices come once the site says whose they are (Records.known)
    // the city file the page once took (its loader long gone) was kept in a database under the page's old name: gone
    try { indexedDB.deleteDatabase('alatau'); } catch (e) {}
    startMenu(); showLoading(false); Guest.takeBack(); Records.connect().then(mpInit); requestAnimationFrame(t => { last = t; frame(t); });
    if (window.desktop) window.desktop.onFocus(() => Records.refreshMe());
    else {
      document.addEventListener('visibilitychange', () => {
        if (document.hidden) { Guest.changed(); return; } // the tab's copy as the ride stands: a phone may put the page away
        if ($('#resConnect').offsetParent) Records.refreshMe(); Guest.look();
      });
      addEventListener('focus', () => Guest.look()); // back from another window beside this one, which was never out of sight
    }
  } catch (e) {
    console.error(e);
    const first = window.scriptFailed; // what broke before this, and so broke it (js/failed.js)
    $('#loading').textContent = !webgl2() ? t('boot.noWebGL2') : first && !first.said ? t('boot.noFile', { file: first.file })
      : t('boot.failed', { msg: (first ? first.said + '; ' : '') + e.message });
  }
})();
