'use strict';
/* ---------------- Рекорды с сайта: подписи, пики мощности и сводка личного кабинета ---------------- */
const RECORD_LABELS = { route_first: t('rec.firstLabel'), route_best: t('rec.bestLabel'), ...Object.fromEntries(PEAKS.map(([, sec, label]) => [peakField(sec), t('rec.peakLabel', { d: label })])), max_speed_kmh: t('rec.maxSpeedLabel') };
function bestPeaks(powerLog) {
  const out = {};
  PEAKS.forEach(([k, sec]) => {
    if (powerLog.length < sec) return;
    let sum = 0, best = 0; for (let i = 0; i < powerLog.length; i++) { sum += powerLog[i]; if (i >= sec) sum -= powerLog[i - sec]; if (i >= sec - 1) best = Math.max(best, sum / sec); }
    out[k] = Math.round(best);
  });
  return out;
}
// Ответ сервера о рекордах заменяет местный: он сравнивает со всеми заездами в личном кабинете
function showServerRecords(keys, ride, peaks) {
  const W = ' ' + t('u.w'), val = { route_first: fmtTime(ride.routeTime ?? ride.time), route_best: fmtTime(ride.routeTime ?? ride.time), ...Object.fromEntries(PEAKS.map(([k, sec]) => [peakField(sec), peaks[k] + W])), max_speed_kmh: fmt1(ride.maxSpeed) + ' ' + t('u.kmh') };
  const items = (keys || []).filter(k => RECORD_LABELS[k]).map(k => RECORD_LABELS[k] + ': ' + val[k]);
  const box = $('#resRec');
  box.innerHTML = items.length ? '<b>' + t('rec.newInProfile') + '</b><ul>' + items.map(t => '<li>' + t + '</li>').join('') + '</ul>' : '';
  box.classList.toggle('hidden', !items.length);
}
// what an FTP test ridden came to (Training, FR-712-031): the FTP proposed, the same one, or why none -- under the records
function showFtpTest(test) {
  if (!test) return;
  const said = test.watts != null ? (test.proposed ? t('res.ftpProposed', { w: test.watts }) : t('res.ftpSame', { w: test.watts }))
    : test.why === 'demo' ? t('res.ftpDemo') : test.why === 'estimated' ? t('res.ftpEstimated') : t('res.ftpNoResult');
  const box = $('#resRec'), line = document.createElement('p');
  line.className = 'ftp-test'; line.textContent = said; box.appendChild(line); box.classList.remove('hidden');
}
// one ride of the history from the site's fields: the site's own rides, and the desktop app's still on its computer
// (their client id for an id)
const historyEntry = h => ({ id: h.id != null ? 's' + h.id : 'c' + h.client_id, date: Date.parse(h.finished_at), kind: h.kind === 'race' ? undefined : h.kind, held: heldOf(h.group_kind, h.group_mode), route: h.route, time: h.duration_s, avgSpeed: h.avg_speed_kmh, avgPower: h.avg_power_w || 0, place: h.place || 1, of: h.field_size || 1, demo: h.power_source === 'demo', wind: h.wind_ms ? { ms: h.wind_ms, from: h.wind_from_deg } : null, startM: h.start_m || 0, finishM: h.finish_m ?? null, cool: { time: h.cooldown_s || 0, m: h.cooldown_m || 0, gain: h.cooldown_climb_m || 0 } });
// Сводка с сервера в том же виде, в каком «Мои рекорды» хранят её в браузере
function recordsFromServer(sum, rides, plan) {
  const routes = {};
  (sum.routes || []).forEach(r => { routes[r.route] = { time: r.duration_s, date: Date.parse(r.finished_at), attempts: r.attempts, avgPower: r.best_avg_power_w }; });
  const keyOf = Object.fromEntries(PEAKS.map(([k, sec]) => [peakField(sec), k])), peaks = {};
  Object.keys(keyOf).forEach(k => { if (sum.peaks && sum.peaks[k]) peaks[keyOf[k]] = { w: sum.peaks[k] }; });
  return {
    v: 1, routes, peaks, plan,
    maxSpeed: sum.max_speed_kmh ? { v: sum.max_speed_kmh } : null,
    totals: { rides: sum.rides, dist: sum.distance_km, gain: sum.elevation_m, time: sum.time_s },
    history: (rides || []).map(historyEntry)
  };
}
