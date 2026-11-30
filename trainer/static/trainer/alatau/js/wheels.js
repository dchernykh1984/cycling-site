'use strict';
/* ---------------- The wheel: a tyre from the list, a tyre of the rider's own, or its circumference ----------------
   (the maintainer, 2026-11-29) The list holds the common road tyres and the mountain and children's ones, 2.1 and 2.25
   inches on 29, 27.5, 26, 24 and 20 inch rims; three more choices take a 700C tyre's width, a tyre in inches, or the
   circumference itself. A circumference is the bike computers' chart where it has the tyre (Garmin's, Edge 830 manual,
   "Wheel Size and Circumference"); between two of its rows, the line between them; past its last row, that row plus
   what the tyre's own height adds round the wheel, 2 pi a millimetre; a rim the chart has no row for, pi times the rim's
   bead seat diameter (ETRTO) plus twice the tyre's height, the tyre taken as round. */
const INCH_MM = 25.4;
// a 700C tyre's width, mm, and its circumference, mm
const ROAD_CHART = [[18, 2070], [19, 2080], [20, 2086], [23, 2096], [25, 2105], [28, 2136], [30, 2146], [32, 2155], [35, 2168],
  [38, 2180], [40, 2200], [44, 2235], [45, 2242], [47, 2268]];
// a rim in inches: its bead seat diameter, mm, and the chart's tyres on it, width in inches and circumference, mm (27.5 x 2.1
// as the page had it before)
const RIMS = {
  29: { bsd: 622, rows: [[2.1, 2288], [2.2, 2298], [2.3, 2326]] },
  28: { bsd: 622, rows: [] },
  27.5: { bsd: 584, rows: [[2.1, 2148]] },
  26: { bsd: 559, rows: [[1.25, 1953], [1.4, 2005], [1.5, 2010], [1.75, 2023], [1.95, 2050], [2, 2055], [2.1, 2068], [2.125, 2070], [2.35, 2083], [3, 2170]] },
  24: { bsd: 507, rows: [[1.75, 1890], [2, 1925], [2.125, 1965]] },
  20: { bsd: 406, rows: [[1.75, 1515]] },
  18: { bsd: 355, rows: [] },
  16: { bsd: 305, rows: [] },
  14: { bsd: 254, rows: [] },
  12: { bsd: 203, rows: [] }
};
const ROAD_BSD = 622;
// the circumference, mm, of a tyre `w` mm wide on a rim of bead seat diameter `bsd`, by the chart's rows [w mm, mm]
function circOf(bsd, w, rows) {
  if (!rows.length) return Math.round(Math.PI * (bsd + 2 * w));
  const first = rows[0], last = rows[rows.length - 1];
  if (w <= first[0]) return Math.round(first[1] - 2 * Math.PI * (first[0] - w));
  if (w >= last[0]) return Math.round(last[1] + 2 * Math.PI * (w - last[0]));
  const i = rows.findIndex(r => r[0] >= w), a = rows[i - 1], b = rows[i];
  return Math.round(a[1] + (b[1] - a[1]) * (w - a[0]) / (b[0] - a[0]));
}
const roadCirc = widthMm => circOf(ROAD_BSD, widthMm, ROAD_CHART);
const inchCirc = (rim, widthIn) => circOf(RIMS[rim].bsd, widthIn * INCH_MM, RIMS[rim].rows.map(([w, mm]) => [w * INCH_MM, mm]));
// the list: a tyre as its sidewall names it, and its circumference
const WHEEL_ROAD = [23, 25, 28, 30, 32, 40].map(w => ({ tyre: '700×' + w + 'C', mm: roadCirc(w) }));
const WHEEL_INCH = [29, 27.5, 26, 24, 20].flatMap(rim => [2.1, 2.25].map(w => ({ tyre: rim + '×' + w, mm: inchCirc(rim, w) })));
const WHEEL_LIST = [...WHEEL_ROAD, ...WHEEL_INCH];
// how the wheel is given: a tyre from the list, a 700C tyre's width, a tyre in inches, its circumference
const WHEEL_BY = { LIST: 'list', ROAD: 'road', INCH: 'inch', MM: 'mm' };
// the wheel as the settings keep it; settings kept before it are read from their circumference alone
function wheelChoice() {
  const w = Object.assign({ road: 25, rim: 29, inch: 2.4, mm: settings.circ || 2105 }, settings.wheel);
  if (!Object.values(WHEEL_BY).includes(w.by)) {
    const listed = WHEEL_LIST.find(x => x.mm === settings.circ);
    Object.assign(w, listed || !settings.circ ? { by: WHEEL_BY.LIST, tyre: (listed || WHEEL_ROAD[1]).tyre } : { by: WHEEL_BY.MM, mm: settings.circ });
  }
  return w;
}
// the circumference the choice gives, mm
function wheelCirc(w) {
  if (w.by === WHEEL_BY.ROAD) return roadCirc(w.road);
  if (w.by === WHEEL_BY.INCH) return inchCirc(w.rim, w.inch);
  if (w.by === WHEEL_BY.MM) return Math.round(w.mm);
  return (WHEEL_LIST.find(x => x.tyre === w.tyre) || WHEEL_ROAD[1]).mm;
}
// the menu, built once: the road tyres, the mountain and children's, then the three of the rider's own
function buildWheelMenu() {
  const sel = $('#circ'); if (sel.options.length) return;
  const group = (label, items) => {
    const g = document.createElement('optgroup'); g.label = label;
    items.forEach(([value, text]) => { const o = document.createElement('option'); o.value = value; o.textContent = text; g.appendChild(o); });
    sel.appendChild(g);
  };
  // a tyre as its sidewall names it: its circumference is the line under the menu, which a phone's narrow menu could not hold
  const listed = x => [x.tyre, x.tyre];
  group(t('wheel.road'), WHEEL_ROAD.map(listed));
  group(t('wheel.inch'), WHEEL_INCH.map(listed));
  group(t('wheel.own'), [[WHEEL_BY.ROAD, t('wheel.byRoad')], [WHEEL_BY.INCH, t('wheel.byInch')], [WHEEL_BY.MM, t('wheel.byMm')]]);
  const rims = $('#wheelRim'); Object.keys(RIMS).map(Number).sort((a, b) => b - a).forEach(r => { const o = document.createElement('option'); o.value = r; o.textContent = r; rims.appendChild(o); });
}
// the menu and the fields of the choice; the circumference under them, but where it is the number typed
function renderWheel() {
  buildWheelMenu();
  const w = wheelChoice(), own = w.by !== WHEEL_BY.LIST;
  $('#circ').value = own ? w.by : w.tyre;
  $('#wheelRoadF').classList.toggle('hidden', w.by !== WHEEL_BY.ROAD);
  $('#wheelInchF').classList.toggle('hidden', w.by !== WHEEL_BY.INCH);
  $('#wheelMmF').classList.toggle('hidden', w.by !== WHEEL_BY.MM);
  // a number being typed is the rider's: it stays as typed until it is one
  const put = (id, v) => { if (document.activeElement !== $(id)) $(id).value = v; };
  put('#wheelRoad', w.road); $('#wheelRim').value = w.rim; put('#wheelInch', w.inch); put('#wheelMm', w.mm);
  $('#wheelHint').classList.toggle('hidden', w.by === WHEEL_BY.MM);
  $('#wheelHint').textContent = t('wheel.got', { mm: wheelCirc(w) });
}
// the choice read from the menu and its fields, each number held to its field's min and max; the circumference with it
function readWheel() {
  const pick = $('#circ').value, own = Object.values(WHEEL_BY).includes(pick) && pick !== WHEEL_BY.LIST;
  const num = (id, fallback) => { const v = parseFloat(String($(id).value).replace(',', '.')); return isFinite(v) ? inRange(id, v) : fallback; };
  const was = wheelChoice();
  const w = { by: own ? pick : WHEEL_BY.LIST, tyre: own ? was.tyre : pick, road: Math.round(num('#wheelRoad', was.road)), rim: RIMS[$('#wheelRim').value] ? +$('#wheelRim').value : was.rim, inch: Math.round(num('#wheelInch', was.inch) * 100) / 100, mm: Math.round(num('#wheelMm', was.mm)) };
  // the circumference chosen just now starts from the one the wheel had
  if (w.by === WHEEL_BY.MM && was.by !== WHEEL_BY.MM) w.mm = settings.circ || w.mm;
  settings.wheel = w; settings.circ = wheelCirc(w);
}
// a bike type's own wheel, from the list
function wheelOfBike(mm) {
  const listed = WHEEL_LIST.find(x => x.mm === mm) || WHEEL_ROAD[1];
  settings.wheel = Object.assign(wheelChoice(), { by: WHEEL_BY.LIST, tyre: listed.tyre }); settings.circ = listed.mm;
}
