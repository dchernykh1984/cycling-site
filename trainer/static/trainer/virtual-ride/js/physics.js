'use strict';
/* ---------------- Физика ---------------- */
// The ride's physics in one place: numbers and formulas only, nothing that reads the page or draws.
const TRAINERS = { // мощность по скорости колеса на станке, км/ч → Вт
  fluid: v => 3.0 * v + 0.0045 * v * v * v,
  mag: v => 7.5 * v + 0.0012 * v * v * v,
  rollers: v => 4.0 * v + 0.0006 * v * v * v
};
const PHYS = { g: 9.81, CdA: .32, Crr: .005, bike: 8.5 };
// The fastest a rider goes, a safety net far above any ride: the air's drag holds a rider's speed by itself, and the
// ride's steps hold steady far past it. Cut at 108 km/h since the trainer's first version, made for fun on a home
// trainer, 5000 W in a tailwind of 30 m/s rode as fast as without it, where the drag gives 190 km/h; on a descent or
// behind a lorry riders pass 108 km/h too (the maintainer, 2026-12-04)
const MAX_SPEED_KMH = 500, MAX_SPEED_MS = MAX_SPEED_KMH / 3.6; // the site takes a ride's speeds up to it (api)
// The air's density at a height in metres above the sea, kg/m3, by the International Standard Atmosphere (ISO 2533):
// 1.225 at the sea at 15 C, the air cooling 6.5 C a kilometre up to 11 km
function airDensity(h) { return 1.225 * Math.pow(1 - .0065 * clamp(h || 0, -500, 11000) / 288.15, 4.25588); }
// Drafting: the share of a rider's air drag saved in another rider's wake, by the gap between their wheels and the
// sideways offset between them, in metres. From on-site measurements of riders pedalling at 45 km/h (Spoelstra,
// Mahalingesh, Sciacchitano 2020, "Drafting Effect in Cycling: On-Site Aerodynamic Investigation by the 'Ring of
// Fire'", Proceedings 49(1):113, doi:10.3390/proceedings2020049113): 45 % saved in line 0.7 m back, 1.3 points more
// for each 10 cm closer, 3.9 points less for each 10 cm aside. They rode 0.35-0.85 m back and up to 0.2 m aside.
// Further out the same slopes are assumed, which no open measurement checks: the saving is gone 4.2 m back, or
// 1.2-1.4 m aside by the gap.
const DRAFT = { share: .45, at: .7, back: .13, side: .39 };
function draftShare(gap, side) { return gap < 0 ? 0 : clamp(DRAFT.share - DRAFT.back * (gap - DRAFT.at) - DRAFT.side * Math.abs(side), 0, 1); }
// Whom a rider hides behind: a bigger drag area ahead shelters more. The same measurements found the trailing rider's
// saving grows with the leading rider's drag area but give no slope, and a velodrome study found no effect of the
// riders' relative size (Gardner et al. 2009): the saving is scaled by the square root of the drag areas ahead and
// behind, within 0.8 to 1.2 -- a model, not a measurement. A small rider on a TT bike (0.22 m2) saves the rider of
// 0.32 m2 behind them 37 % instead of 45; a big one on an MTB (0.45 m2) 53 %.
const DRAFT_SIZE = { lo: .8, hi: 1.2 };
function draftScale(ahead, behind) { return clamp(Math.sqrt((ahead || PHYS.CdA) / (behind || PHYS.CdA)), DRAFT_SIZE.lo, DRAFT_SIZE.hi); }
// The wind, { ms, from }: its speed and the bearing it blows from, degrees (0 north, 90 east). What a rider feels of
// it is its share along their way (tx, tz: east and south on the scene), m/s, + behind them; the side wind is left out
function tailwind(wind, tx, tz) { if (!wind || !wind.ms) return 0; const a = wind.from * Math.PI / 180; return wind.ms * (Math.cos(a) * tz - Math.sin(a) * tx); }
// a rider's step: r.rho is the air they are in, r.draft the share of their drag a wake ahead takes, r.tail the wind behind
// them; the air drags by the speed through it, and a wind faster than the rider pushes
function stepRider(r, P, grade, dt) {
  const m = r.mass + (r.bike || PHYS.bike), th = Math.atan(grade);
  const v = Math.max(r.v, .5), va = r.v - (r.tail || 0);
  const F = P / v - .5 * r.rho * r.CdA * (1 - r.draft) * va * Math.abs(va) - (r.Crr || PHYS.Crr) * m * PHYS.g * Math.cos(th) - m * PHYS.g * Math.sin(th);
  r.v = Math.max(0, r.v + F / (m * 1.04) * dt);
  if (r.v > MAX_SPEED_MS) r.v = MAX_SPEED_MS;
  return r.v * dt;
}
// riding by the gear rather than the power: the speed eases towards the one the gear and cadence give
function directStep(r, kmh, dt) { const t = (kmh || 0) / 3.6; r.v += (t - r.v) * (1 - Math.exp(-dt * 3)); if (t === 0 && r.v < .05) r.v = 0; return r.v * dt; }
// Аэродинамика по росту и весу: лобовая площадь гонщика с велосипедом (формула Бассетта и соавт., 1999)
// A = 0,0293 · рост(м)^0,725 · вес(кг)^0,425 + 0,0604; CdA = 0,88 · A (посадка с руками на тормозных ручках)
function riderAero(hcm, kg) { const A = 0.0293 * Math.pow((hcm || 178) / 100, .725) * Math.pow(kg || 75, .425) + .0604; return { A, CdA: A * .88 }; }
// the bots: power by level (W/kg), surges, and each one's way of racing
const LEVELS = { easy: [1.8, 2.4], mid: [2.5, 3.2], hard: [3.3, 4.2] };
function styleMult(b, grade, toFinish, t) {
  switch (b.ch.style) {
    case 'climber': return grade > .03 ? 1.13 : .96;
    case 'sprinter': return toFinish < 450 ? 1.32 : .97;
    case 'rouleur': return Math.abs(grade) < .02 ? 1.06 : .97;
    case 'attacker': return ((t + b.seed * 9) % 90) < 16 ? 1.27 : .95;
    default: return 1;
  }
}
function botPower(b, grade, toFinish, t) {
  const surge = 1 + .08 * Math.sin(t * .21 + b.seed) + .05 * Math.sin(t * .9 + b.seed * 2) + (grade > .03 ? .08 : 0);
  return b.finishT != null ? 70 : b.wkg * b.mass * surge * styleMult(b, grade, toFinish, t);
}
function botCadence(b, grade, t) {
  return b.v > .5 ? clamp((b.finishT != null ? 62 : (b.ch.style === 'sprinter' ? 94 : b.ch.style === 'climber' ? 86 : 90)) + Math.sin(t * .37 + b.seed) * 4 - Math.max(0, grade) * 120, 58, 115) : 0;
}
// the difficulty the rider set, by 5 % (the maintainer, 2026-12-29). A page or an app from before then has a menu of 0, 25,
// 50, 75 and 100 and writes 0 over any other number as a ride begins, in the account too: so `difficulty` keeps the
// nearest of those (quarter), and the number itself stands beside it until another is picked there
const quarter = pct => Math.round(pct / 25) * 25;
const difficultyOf = s => quarter(s.difficultyExact) === s.difficulty ? s.difficultyExact : s.difficulty;
// a smart trainer (FTMS) is set to the route's grade scaled by the difficulty, to the wind against the rider
// (a headwind above zero, as ANT+ FE-C has it) and to the
// rider's own drag as the ride counts it: rolling resistance Crr and wind resistance Cw = CdA·ρ in kg/m
// (as ANT+ FE-C defines it: frontal area × drag coefficient × air density; the air drag is ½·Cw·v²), less
// the share a wake ahead takes; who rides, for the trainers that are told (js/bluetooth.js OWN_WAYS): kg, the bike's too
function trainerGrade(gradePct, difficulty) { return Math.round(gradePct * difficulty / 100 * 10) / 10; }
function trainerDrag(r) { return { crr: r.Crr || PHYS.Crr, cw: r.CdA * (1 - r.draft) * r.rho, wind: -(r.tail || 0), kg: r.mass, bike: r.bike || PHYS.bike }; }
