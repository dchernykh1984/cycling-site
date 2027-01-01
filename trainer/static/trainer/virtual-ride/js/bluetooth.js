'use strict';
/* ---------------- Устройства Bluetooth: датчики CSC, пульсометры, измерители мощности, умные станки FTMS ---------------- */
// All of it in one block, so that the file's names stay its own: a browser that brings its own Bluetooth into a page, as
// Bluefy on an iPhone does, may have declared one of them already, and then none of the file was run -- "Can't find
// variable: AVG_CHOICES", no ride at all (a rider, 2026-12-26). What the page's other files use is handed out at its end
{
// The standard's services and their points, each by its name in full: a browser takes the number too, but Bluefy refuses
// it with a bare "2" and opens no list, so nothing could be connected on an iPhone (a rider, 2026-12-26)
const UUID = Object.fromEntries(Object.entries({ csc: 0x1816, hr: 0x180D, cp: 0x1818, ftms: 0x1826, cscMeas: 0x2A5B, cscFeat: 0x2A5C, hrMeas: 0x2A37, cpMeas: 0x2A63, ibd: 0x2AD2, ftmsCP: 0x2AD9, ftmsStatus: 0x2ADA, ftmsFeat: 0x2ACC, powerRange: 0x2AD8, cpPoint: 0x2A66 })
  .map(([name, n]) => [name, n.toString(16).padStart(8, '0') + '-0000-1000-8000-00805f9b34fb']));
// A power meter's zero (Bluetooth's Cycling Power Control Point): asked to set it -- op code 0x0C, Start Offset
// Compensation -- the meter measures itself with its cranks still and unloaded and answers 0x20, the op code and how
// it went (1: done, with the offset it found; 2: it knows no such command). ZERO_WAIT_MS: how long it may take.
const CP_ZERO = 0x0C, CP_ANSWER = 0x20, CP_DONE = 1, CP_UNKNOWN = 2, CP_NO_OFFSET = 0xFFFF, ZERO_WAIT_MS = 30000;
const fits = (dv, o, n) => o + n <= dv.byteLength;
// The window whose Bluetooth is asked. On an iPhone a browser that brings its own answers the page alone: in the site's
// page the ride stands in a frame, and there the press on "Connect over Bluetooth" came to nothing (a rider in Bluefy,
// 2026-12-26), so a frame asks through the site's page around it -- another site's lets no frame look (the catch)
const asked = () => { try { if (isIOS() && top.navigator.bluetooth) return top; } catch (e) {} return window; };
// Each device is asked for in an empty hidden frame of its own (rooms: a device's frame; room: the next one's). A browser
// gives a page one channel to all its Bluetooth, and on a Mac ends it for good when a device it was asked to connect has
// been silent for three minutes: of the sensors left alone for ten minutes none came back, the trainer took no grade
// and "Find sensors" did nothing until the page was opened anew (issue #839). A frame has a channel of its own, so there
// only the silent device's ends. It is made before it is needed: a press reaches the frames there are. A browser's own
// Bluetooth alone is asked so: one brought into the page, as Bluefy's, is the page's alone
const rooms = new WeakMap(), answers = new WeakMap(); // answers: what gatt.connect() last promised for a device
let room = null;
function nextRoom() {
  room = null;
  if (isIOS() || typeof Bluetooth === 'undefined' || !(navigator.bluetooth instanceof Bluetooth)) return;
  room = document.createElement('iframe'); room.hidden = true; document.body.append(room);
}
nextRoom();
// A device asked of the browser's Bluetooth by `how`, or null. A frame that gave none is the next one again, in place of
// the one made meanwhile: a press that asks twice -- for a remembered device, then in the browser's list -- reached it alone
async function askFor(how) {
  const own = room; let dev = null;
  if (own) nextRoom();
  try { dev = await how((own ? own.contentWindow : asked()).navigator.bluetooth); } finally { if (own && dev) rooms.set(dev, own); else if (own) { room.remove(); room = own; } }
  return dev;
}
// A device of no more use: its frame goes, once a connection still waited for in it is answered -- taken away before, it
// ends the next connection to the same device as that comes in -- or can be answered no more
async function leave(dev) {
  const own = rooms.get(dev); if (!own) return;
  try { await Promise.race([answers.get(dev), new Promise(r => setTimeout(r, LEFT_MS))]); } catch (e) {}
  own.remove();
}
const noAnswer = () => Object.assign(new Error(t('dev.noAnswer')), { silent: true });
const TRY_MS = 45000; // how long one try to connect may take, an iPhone's silences (within) among them
const LEFT_MS = 240000; // how long a frame left waits for an answer: a Mac's browser forgets a silent device in three minutes
const CONTROL_ANSWER_MS = 2000; // how long a trainer may take to answer a command
// On an iPhone what is asked of a device may never be answered: Bluefy so leaves a subscription whose readings come, and
// a write that asks for no answer (other sites' makers, on real iPhones and iPads, 2026-12-26); whether it answers of
// what the device lacks is not known. A device would stay "connecting" for ever, so there the page goes on after `ms`
const IOS_BEGUN_MS = 1000, IOS_WRITTEN_MS = 100, IOS_FOUND_MS = 6000;
const within = (ms, what) => isIOS() ? Promise.race([what, new Promise(goOn => setTimeout(goOn, ms))]) : what;
// A trainer may stop or pause its session by itself while the pedals stand -- down a long descent -- and then takes the
// next climb's grade and holds none of it until it is started again (FTMS Start or Resume, 0x07; a rider's complaint,
// 2026-12-25: the speed fell on the climb after a descent, the resistance stayed). Its Fitness Machine Status says so
// (FTMS_STOPPED); of one that does not say, pedals still for REST_MS are taken for it
const FTMS_START = 0x07, FTMS_STOPPED = 0x02, REST_MS = 5000;
// Trainers that know no FTMS take the road by their makers' own ways: the page took them for power meters, no climb
// came to the pedals and nothing was said (a rider's ThinkRider X5 Neo at 100 %, 2026-12-25). Tacx's -- NEO, NEO 2, NEO
// 2T, Flow, Vortex, Bushido, Genius by the maker's own table (developer.garmin.com/tacx-trainer) --, ThinkRider's and
// others made after them by ANT+'s pages for trainers (FE-C) over a service of Tacx's; Wahoo's before 2020 by a point
// of its own beside their power. Of each, the messages that tell the road (grade %, drag as trainerDrag gives it) or a
// power in watts, in their order: who rides and the air first -- unlike FTMS both are told the weight, else a trainer
// keeps the last one any app gave it --, the setting last. first: whose are driven so even with FTMS beside it: a
// ThinkRider X5's FTMS sends its power and does not change its resistance; every other with both goes by FTMS
const u16 = v => { const n = Math.round(v); return [n & 255, (n >> 8) & 255]; };
// a page of FE-C as a message of ANT's own: its start, its length, "broadcast" -- as Tacx's and ThinkRider's are both
// known to take it --, the channel, the page, all of it XORed
const fec = page => { const m = [0xA4, 9, 0x4E, 5, ...page]; return [...m, m.reduce((x, b) => x ^ b)]; };
const FEC_NONE = 0xFF, WHEEL_CM = 67, OWN_ERG_W = [0, 2000];
const OWN_WAYS = [{
  service: '6e40fec1-b5a3-f393-e0a9-e50e24dcca9e', point: '6e40fec3-b5a3-f393-e0a9-e50e24dcca9e', first: /^think/i,
  hears: '6e40fec2-b5a3-f393-e0a9-e50e24dcca9e', // its pages come here, unread; every program known to drive one listens first
  road: (grade, drag) => {
    const bike = Math.round(drag.bike / .05); // 12 bits, after the wheel's four: its millimetres over WHEEL_CM, none
    return [
      fec([0x37, ...u16(drag.kg * 100), FEC_NONE, (bike & 15) << 4, bike >> 4, WHEEL_CM, 0]),
      // the drag in 0.01 kg/m, the wind against the rider in km/h over 127, the whole of it: a wake is in the drag
      fec([0x32, ...Array(4).fill(FEC_NONE), Math.min(186, Math.round(drag.cw * 100)), Math.round(clamp(drag.wind * 3.6, -127, 127)) + 127, 100]),
      fec([0x33, ...Array(4).fill(FEC_NONE), ...u16((grade + 200) * 100), Math.min(254, Math.round(drag.crr / 5e-5))])];
  },
  power: w => [fec([0x31, ...Array(5).fill(FEC_NONE), ...u16(w * 4)])]
}, {
  service: UUID.cp, point: 'a026e005-0a7d-4ab3-97fa-f1500f9feb8b', wake: [0x20, 0xEE, 0xFC], // it takes nothing before that
  // the wind is not told: which way its sign goes no source says
  road: (grade, drag) => [[0x43, ...u16((drag.kg + drag.bike) * 100), ...u16(drag.crr * 1e4), ...u16(drag.cw * 1000)], [0x46, ...u16((grade / 100 + 1) * 32768)]],
  power: w => [[0x42, ...u16(w)]]
}];
const MISSED_SAY = 5; // settings in a row, a second apart, that did not reach the trainer: said as a refusal is
function parseCSC(dv) {
  let o = 0; const f = dv.getUint8(o); o += 1; const r = {};
  if ((f & 1) && fits(dv, o, 6)) { r.wr = dv.getUint32(o, true); r.wt = dv.getUint16(o + 4, true); o += 6; }
  if ((f & 2) && fits(dv, o, 4)) { r.cr = dv.getUint16(o, true); r.ct = dv.getUint16(o + 2, true); o += 4; }
  return r;
}
// A pulse a sensor gives, taken or not: one under LEAST_PULSE is no heart's -- a strap's dropout, something else read as
// a pulse (the maintainer's ride of 2026-12-12: 1-2 bpm for a second every two minutes, written into its track) -- and
// the pulse before it stands; 0 is a strap off the chest, its way of saying nothing
const LEAST_PULSE = 25;
const aPulse = v => v === 0 || v >= LEAST_PULSE;
// Watts a sensor gives, taken or not: more than MOST_WATTS, the most the site keeps, are no rider's but the meter's own
// error (the maintainer's ride of 2026-12-27: some 12 000 W at 7 rpm for a second and a half, a peak of 3434 W over 5 s
// and a top speed of 76 km/h kept as records), and the watts before them stand
const MOST_WATTS = 3000;
const aPower = w => w <= MOST_WATTS;
function parseHR(dv) { const f = dv.getUint8(0); return (f & 1) ? dv.getUint16(1, true) : dv.getUint8(1); }
// the RR intervals a heart rate measurement carries, ms: after the pulse (one byte or two) and the energy spent (two
// bytes, when there), each in 1/1024 s -- what "Record HRV" keeps
function parseRR(dv) {
  const f = dv.getUint8(0), rr = [];
  if (!(f & 16)) return rr;
  for (let o = 1 + ((f & 1) ? 2 : 1) + ((f & 8) ? 2 : 0); o + 1 < dv.byteLength; o += 2) rr.push(Math.round(dv.getUint16(o, true) * 1000 / 1024));
  return rr;
}
// a strap's RR intervals waiting to be taken by the ride, a few minutes' worth at most: none is taken in the menu
const RR_QUEUE = 1000;
// A strap that has sent its pulse this long without a single RR interval sends none (the maintainer's HRM-Pro Plus
// over Bluetooth, 2026-11-29): "Record HRV" would write nothing, and the page says so
const NO_RR_MS = 20000;
const NO_RR_SAY_S = 15; // in a ride, said once its start's own words are over
// FTMS Indoor Bike Data (0x2AD2)
function parseIBD(dv) {
  let o = 0; const f = dv.getUint16(o, true); o += 2; const r = {};
  if (!(f & 1)) { if (fits(dv, o, 2)) r.speed = dv.getUint16(o, true) / 100; o += 2; }
  if (f & 2) o += 2;
  if (f & 4) { if (fits(dv, o, 2)) r.cad = dv.getUint16(o, true) / 2; o += 2; }
  if (f & 8) o += 2;
  if (f & 16) o += 3;
  if (f & 32) o += 2;
  if (f & 64) { if (fits(dv, o, 2)) r.power = dv.getInt16(o, true); o += 2; }
  if (f & 128) o += 2;
  if (f & 256) o += 5;
  if (f & 512) { if (fits(dv, o, 1)) r.hr = dv.getUint8(o); o += 1; }
  return r;
}
// Cycling Power Measurement (0x2A63)
function parseCP(dv) {
  let o = 0; const f = dv.getUint16(o, true); o += 2; const r = { power: dv.getInt16(o, true) }; o += 2;
  if (f & 1) o += 1; if (f & 4) o += 2;
  if (f & 16) o += 6;
  if ((f & 32) && fits(dv, o, 4)) { r.cr = dv.getUint16(o, true); r.ct = dv.getUint16(o + 2, true); }
  return r;
}
const ROLE_NAMES = [['speed', t('role.speed')], ['cadence', t('role.cadence')], ['power', t('role.power')], ['hr', t('role.hr')], ['trainer', t('role.trainer')], ['gear', t('role.gear')]];
class BLEDev {
  constructor(dev) {
    this.dev = dev; this.name = dev.name || t('dev.unnamed'); this.roles = new Set(); this.status = 'connecting'; this.retries = 0; this.ls = new WeakSet();
    this.offSince = performance.now(); // since when it has not been online: the search for it is offered after FIND_AFTER_MS
    this.rrQ = []; this.wheelRpm = 0; this.crankRpm = 0; this.hrV = 0; this.powerV = 0; this.at = { w: 0, c: 0, h: 0, p: 0 };
    this.pw = null; this.pc = null; this.ctrl = false; this.busy = false; this.hasFtms = false; this.ergRange = null;
    // cpt: the FTMS control point, once a connection found one; a bike that only sends its data never has one, its
    // resistance set by hand (one found and missed on a later connection is still a trainer that can be driven)
    this.cpt = null;
    // refused: the trainer answered this connection's last grade with a refusal (FTMS: op code not supported, invalid
    // parameter, operation failed, control not permitted), so its resistance is not the route's -- until it takes a
    // grade, or holds a workout's power, which is riding as the rider asked; missed: settings in a row not delivered
    this.refused = false; this.missed = 0;
    // way: its maker's way it is commanded by (OWN_WAYS), null for one by FTMS; told: what it was told last, by each
    // message's place
    this.way = null; this.told = [];
    // halted: its session stopped, by its own word; turnedAt: when its data last showed the pedals turning; restart:
    // they turn again after either, so it is started again with its next setting (control)
    this.halted = false; this.turnedAt = Infinity; this.restart = false;
  }
  role(r) { if (!this.roles.has(r)) { this.roles.add(r); Sensors.changed(); } }
  // its name in the devices' list and where the readings come from, its protocol first, in a word every member reads:
  // a strap with ANT+ too is listed both ways (the maintainer, 2026-12-06: "Bluetooth: ..." and "ANT+: ...")
  label() { return 'Bluetooth: ' + this.name; }
  // What the device has -- a service, its point, a reading of it -- or nothing where an iPhone's browser stays silent:
  // after one silence the next are waited for two seconds each, or a strap was "connecting" for half a minute; in one, a
  // device slow to answer was not found at all (review)
  async has(what) { const it = await within(this.mute ? IOS_FOUND_MS / 3 : IOS_FOUND_MS, what); if (!it) this.mute = true; return it; }
  // a service the device lacks is null; the first refusal is kept, the reason a device with none of them did not connect
  async svc(server, u) { try { return await this.has(server.getPrimaryService(u)); } catch (e) { this.svcErr = this.svcErr || e; return null; } }
  // a service's point; one it lacks is an error, the browser's or, with no answer at all, the page's own
  async point(svc, uuid) { const ch = await this.has(svc.getCharacteristic(uuid)); if (!ch) throw noAnswer(); return ch; }
  async sub(svc, uuid, fn) {
    const ch = await this.point(svc, uuid);
    if (!this.ls.has(ch)) { this.ls.add(ch); ch.addEventListener('characteristicvaluechanged', e => { try { fn(e.target.value); } catch (err) {} }); }
    await within(IOS_BEGUN_MS, ch.startNotifications()); return ch;
  }
  // one try to connect, TRY_MS at most: of a device asleep a browser may never say a word (rooms)
  async connect() {
    let late; const limit = new Promise((yes, no) => { this.giveUp = () => { this.link++; no(noAnswer()); }; late = setTimeout(() => this.giveUp(), TRY_MS); });
    try { await Promise.race([this.reach(), limit]); } finally { clearTimeout(late); this.giveUp = null; }
  }
  async reach() {
    const { dev } = this, link = this.link = (this.link || 0) + 1; // each connection is told apart, so an answer from the last one is not taken for this one's
    const given = () => { if (link !== this.link) throw noAnswer(); }; // given up meanwhile
    this.refused = false; this.missed = 0; // nor a refusal: a trainer connected again has refused nothing yet
    this.halted = false; this.turnedAt = Infinity; this.restart = false; // nor a stop: it is started below
    this.svcErr = null; this.mute = false; answers.set(dev, dev.gatt.connect()); const server = await answers.get(dev); given();
    const ftms = await this.svc(server, UUID.ftms), cp = await this.svc(server, UUID.cp), csc = await this.svc(server, UUID.csc), hr = await this.svc(server, UUID.hr);
    if (ftms) {
      this.hasFtms = true;
      try { await this.sub(ftms, UUID.ibd, dv => this.onIBD(dv)); this.roles.add('trainer'); this.roles.add('power'); } catch (e) {}
      await this.readTargets(ftms);
    }
    given(); // a try given up while it read the services tells the trainer nothing: the next one asks for its control
    if (!await this.findOwnWay(server, !!ftms) && ftms) {
      try { await this.sub(ftms, UUID.ftmsStatus, dv => { if (dv.getUint8(0) === FTMS_STOPPED) this.halted = true; }); } catch (e) {}
      try {
        this.cpt = await this.point(ftms, UUID.ftmsCP);
        if (!this.ls.has(this.cpt)) { this.ls.add(this.cpt); this.cpt.addEventListener('characteristicvaluechanged', e => this.onCtrl(e.target.value)); }
        await within(IOS_BEGUN_MS, this.cpt.startNotifications());
        this.ctrl = await this.takeControl();
      } catch (e) { this.ctrl = false; }
    }
    if (cp && !ftms) { try { await this.sub(cp, UUID.cpMeas, dv => this.onCP(dv)); this.roles.add('power'); } catch (e) {} }
    // a power meter with a control point may be asked to set its zero (setZero); a trainer calibrates its own way
    this.zero = null;
    if (cp && !ftms && !this.way) { try { this.zero = await this.point(cp, UUID.cpPoint); } catch (e) {} }
    if (this.zero) this.zeroable = true; // its card's calibration line and box stay while it sleeps (renderDevs)
    if (csc) {
      try { const f = await this.point(csc, UUID.cscFeat); const b = (await this.has(f.readValue())).getUint16(0, true); if (b & 1) this.roles.add('speed'); if (b & 2) this.roles.add('cadence'); } catch (e) {}
      try { await this.sub(csc, UUID.cscMeas, dv => this.onCSC(dv)); } catch (e) {}
    }
    if (hr) { try { await this.sub(hr, UUID.hrMeas, dv => this.onHR(dv)); this.roles.add('hr'); } catch (e) {} }
    if (!ftms && !cp && !csc && !hr) throw this.svcErr || new Error('no supported services');
    given();
    if (this.heard !== dev) { this.heard = dev; dev.addEventListener('gattserverdisconnected', () => { if (dev === this.dev) this.onDisc(); }); }
    // in, and so searched for again should it go -- unless the member disconnected it while this try was under way
    this.status = 'online'; this.retries = 0; this.err = ''; this.offSince = null; if (!this.manual) { Sensors.left.delete(this.dev.id); if (this.dev.name) Sensors.left.delete(nameKey(this.dev.name)); } Sensors.changed();
    // another still away is searched for at once, not a whole wait later -- now alone: one that never connects would be
    // searched for without a pause
    Sensors.searchedAt = -Infinity;
    // its first link on this visit, the member's or the page's -- not its waking from sleep: a meter ticked so is
    // offered its calibration (Calib)
    if (!this.linkedOnce) { this.linkedOnce = true; Calib.linked(this); }
  }
  // the point its maker's own way commands it by, found, listened to and woken: true if it is commanded so.
  // unasked: a way could not be looked for -- a device the browser remembers opens to the services asked for when it was
  // chosen, a maker's not among them before the site drove one (review, 2026-12-26)
  async findOwnWay(server, ftms) {
    this.way = null; this.told = []; this.unasked = false;
    for (const way of OWN_WAYS.filter(w => !ftms || (w.first && w.first.test(this.dev.name)))) {
      let of = null; try { of = await this.has(server.getPrimaryService(way.service)); this.cpt = await this.point(of, way.point); } catch (e) { if (e && e.name === 'SecurityError') this.unasked = true; continue; }
      try { await within(IOS_BEGUN_MS, (way.hears ? await this.point(of, way.hears) : this.cpt).startNotifications()); } catch (e) {}
      this.way = way; this.roles.add('trainer'); this.ergRange = this.ergRange || OWN_ERG_W; this.ctrl = true;
      if (way.wake) this.ctrl = await this.tell([way.wake]);
      return true;
    }
    return false;
  }
  // its maker's messages in their order, the last every time, one before it only as it changes. Nothing answers for them:
  // true once they are written; one that did not reach the trainer leaves them all to be told again
  async tell(messages) {
    this.answer = undefined;
    if (!this.ctrl || this.busy) return false; this.busy = true; this.restart = false;
    const link = this.link;
    try {
      for (const [i, m] of messages.entries()) {
        if (i < messages.length - 1 && this.told[i] === String(m)) continue;
        await this.write(m); this.told[i] = String(m);
      }
      return link === this.link;
    } catch (e) { console.warn('[trainer] not told: ' + e.message); this.told = []; this.answer = -1; return false; } finally { this.busy = false; }
  }
  // Whether the trainer holds a power itself (ERG): the second field of its Fitness Machine Feature (0x2ACC)
  // has bit 3, Power Target Setting, and then it reports the watts it can hold (Supported Power Range, 0x2AD8)
  async readTargets(ftms) {
    this.ergRange = null;
    try {
      const f = await this.has((await this.point(ftms, UUID.ftmsFeat)).readValue());
      if (f.byteLength < 8 || !(f.getUint32(4, true) & 8)) return;
      this.ergRange = [0, 2000];
      const r = await this.has((await this.point(ftms, UUID.powerRange)).readValue());
      if (r.byteLength >= 4 && r.getInt16(2, true) > r.getInt16(0, true)) this.ergRange = [Math.max(0, r.getInt16(0, true)), r.getInt16(2, true)];
    } catch (e) {}
  }
  async write(bytes) {
    const data = new Uint8Array(bytes), point = this.cpt, takes = point.properties;
    if (takes && !takes.write && takes.writeWithoutResponse) await within(IOS_WRITTEN_MS, point.writeValueWithoutResponse(data)); // a maker's own may take it so alone
    else if (point.writeValueWithResponse) await point.writeValueWithResponse(data); else await point.writeValue(data);
  }
  // A command to the FTMS control point is answered by an indication [0x80, opcode, result]; until it is,
  // the trainer refuses the next command (Procedure Already In Progress), so each command waits for its
  // answer. Resolves to the result (1 = success, 5 = control not permitted, ...), null when no answer came
  // in time (some trainers never answer), -1 when the write itself failed.
  command(bytes) {
    return new Promise(resolve => {
      const done = r => { clearTimeout(timer); if (this.pending === wait) this.pending = null; resolve(r); };
      const wait = { op: bytes[0], done }, timer = setTimeout(() => done(null), CONTROL_ANSWER_MS);
      this.pending = wait;
      this.write(bytes).catch(e => { console.warn('[trainer] command ' + bytes[0] + ' failed: ' + e.message); done(-1); });
    });
  }
  onCtrl(dv) {
    if (dv.byteLength < 3 || dv.getUint8(0) !== 0x80) return;
    if (this.pending && this.pending.op === dv.getUint8(1)) this.pending.done(dv.getUint8(2));
  }
  // request control, then start; a trainer that never answers is tried all the same, as before
  async takeControl() {
    const r = await this.command([0x00]);
    if (r !== 1 && r !== null) { if (r > 1) toast(t('dev.noControl')); return false; }
    await this.command([FTMS_START]);
    return true;
  }
  // one setting for the trainer, as its controller: true once it took it (or never answers, as some do)
  async control(cmd) {
    this.answer = undefined; // what the trainer answered this command, for the caller to read
    if (!this.ctrl || this.busy) return false; this.busy = true;
    const link = this.link;
    try {
      let r = await this.command(cmd);
      if (r === 5) { // the trainer let go of control (a reset, another app): ask once more, and if it says no, stop asking
        if (await this.takeControl()) r = await this.command(cmd);
        else { this.ctrl = false; Sensors.changed(); return false; }
      }
      // stopped while the pedals stood, or the setting failed (4) for the first time: started again and told anew. One
      // that answers nothing is only told: two answers waited for in vain would keep the climb from it
      if (this.restart || (r === 4 && !this.refused)) {
        this.restart = false;
        if (r !== null) { await this.command([FTMS_START]); r = await this.command(cmd); }
      }
      this.answer = r;
      return link === this.link && (r === 1 || r === null);
    } finally { this.busy = false; }
  }
  setGrade(g, drag) {
    if (this.way) return this.tell(this.way.road(clamp(g, -10, 20), drag));
    const v = Math.round(clamp(g, -10, 20) * 100), w = Math.round(clamp(drag.wind || 0, -30, 30) * 1000);
    return this.control([0x11, w & 255, (w >> 8) & 255, v & 255, (v >> 8) & 255, Math.round(drag.crr * 1e4), Math.round(drag.cw * 100)]); // FTMS: wind speed in 0.001 m/s, grade in 0.01 %, Crr in 0.0001, Cw in 0.01 kg/m
  }
  // ERG: the trainer holds the power whatever the cadence (FTMS Set Target Power, watts within its range). One
  // that said it can and still refuses the command (Op Code Not Supported, Invalid Parameter) is ridden by the
  // grade from then on, rather than told the power every second and moved by nothing
  async setPower(w) {
    if (this.way) { this.told = []; return this.tell(this.way.power(clamp(w, this.ergRange[0], this.ergRange[1]))); } // the road told whole after it
    const v = Math.round(clamp(w, this.ergRange[0], this.ergRange[1])), ok = await this.control([0x05, v & 255, (v >> 8) & 255]);
    if (!ok && (this.answer === 2 || this.answer === 3)) { this.ergRange = null; this.answer = null; Sensors.changed(); } // no refusal to say: the grade is next
    return ok;
  }
  onIBD(dv) {
    const r = parseIBD(dv), now = performance.now();
    if (r.power > 0 || r.cad > 0) {
      if (this.halted || now - this.turnedAt > REST_MS) { this.halted = false; this.restart = true; }
      this.turnedAt = now;
    }
    if (r.power != null && aPower(r.power)) { this.powerV = Math.max(0, r.power); this.at.p = now; }
    if (r.cad != null) { this.crankRpm = r.cad; this.at.c = now; this.role('cadence'); }
    if (r.hr >= LEAST_PULSE) { this.hrV = r.hr; this.at.h = now; this.role('hr'); }
  }
  onCP(dv) {
    const r = parseCP(dv), now = performance.now();
    if (aPower(r.power)) { this.powerV = Math.max(0, r.power); this.at.p = now; }
    if (r.cr != null) { this.role('cadence'); this.crankFrom(r.cr, r.ct, now); }
  }
  crankFrom(cr, ct, now) {
    this.at.k = now; // a count of the crank's turns came, new or the same (Sensors.own)
    if (this.pc) { const dr = (cr - this.pc.r + 65536) % 65536, dt = ((ct - this.pc.t + 65536) % 65536) / 1024; if (dr > 0 && dr < 50 && dt > 0) { const rpm = clamp(dr / dt * 60, 0, 220); this.crankRpm = this.crankRpm ? lerp(this.crankRpm, rpm, .5) : rpm; this.at.c = now; } }
    this.pc = { r: cr, t: ct };
  }
  // a count of the wheel's turns and its time (1/1024 s): its turns a minute; `span`, where the count starts again --
  // a Bluetooth sensor's counts 32 bits, an ANT+ one's 16
  wheelFrom(wr, wt, now, span = 2 ** 32) {
    this.role('speed');
    if (this.pw) { const dr = ((wr - this.pw.r) % span + span) % span, dt = ((wt - this.pw.t + 65536) % 65536) / 1024; if (dr > 0 && dr < 500 && dt > 0) { const rpm = dr / dt * 60; this.wheelRpm = this.wheelRpm ? lerp(this.wheelRpm, rpm, .5) : rpm; this.at.w = now; } }
    this.pw = { r: wr, t: wt };
  }
  onCSC(dv) {
    const now = performance.now(), m = parseCSC(dv);
    if (m.wr != null) this.wheelFrom(m.wr, m.wt, now);
    if (m.cr != null) { this.role('cadence'); this.crankFrom(m.cr, m.ct, now); }
  }
  tick(now) {
    if (now - this.at.w > 2500) this.wheelRpm = 0;
    if (now - this.at.c > 3000) this.crankRpm = 0;
    if (now - this.at.h > 5000) { this.hrV = 0; this.hrFrom = null; } // its pulse begins anew when it comes back
    if (now - this.at.p > 3000) this.powerV = 0;
  }
  // a heart rate measurement: the pulse and the RR intervals it carries, and when the pulse began and the last RR came
  onHR(dv) {
    const now = performance.now(), rr = parseRR(dv), pulse = parseHR(dv);
    if (!aPulse(pulse)) return; // no heart's pulse: its RR intervals are not read either, as an ANT+ strap's are not
    this.hrV = pulse; this.at.h = now;
    if (this.hrV > 0 && this.hrFrom == null) this.hrFrom = now;
    if (!rr.length) return;
    this.rrAt = now; this.rrQ.push(...rr); if (this.rrQ.length > RR_QUEUE) this.rrQ.splice(0, this.rrQ.length - RR_QUEUE);
  }
  // Датчики засыпают и рвут связь, когда педали стоят. Переподключаемся без ограничения попыток,
  // пока пользователь сам не отключит устройство.
  // Sets the meter's zero, as a bike computer's Calibrate does (the maintainer, 2026-12-13): { offset } when done --
  // the offset the meter found, null where it names none -- else { why }: 'unknown' to this meter, 'failed' (the
  // cranks moved, or bore weight), 'silent', 'gone' (the link dropped, or the member disconnected it: the wait ends
  // with it), or the browser's own refusal with its words (msg)
  async setZero(wait = ZERO_WAIT_MS) {
    const point = this.zero; let heard;
    const gone = new Promise(resolve => { this.zeroEnds = () => resolve(undefined); });
    const answer = new Promise(resolve => { heard = e => { const v = e.target.value; if (v.byteLength >= 3 && v.getUint8(0) === CP_ANSWER && v.getUint8(1) === CP_ZERO) resolve(v); }; });
    point.addEventListener('characteristicvaluechanged', heard);
    let timer;
    try {
      await within(IOS_BEGUN_MS, point.startNotifications());
      const ask = new Uint8Array([CP_ZERO]);
      if (point.writeValueWithResponse) await point.writeValueWithResponse(ask); else await point.writeValue(ask);
      const v = await Promise.race([answer, gone, new Promise(resolve => { timer = setTimeout(() => resolve(null), wait); })]);
      if (!v) return { why: v === null ? 'silent' : 'gone' };
      const how = v.getUint8(2);
      // the offset it found, a signed 16-bit value; all its bits set stands for none to tell (CP_NO_OFFSET), and so does
      // a 0 (the maintainer's word, 2026-12-16: "zero offset 0" read as a number that meant something). Stages' users
      // report a 0 there over Bluetooth after every calibration, and the maintainer's Stages gave 0 here while their
      // Garmin, over ANT+, showed its value, 914 -- Stages puts it about 890 points
      const raw = v.byteLength >= 5 ? v.getUint16(3, true) : CP_NO_OFFSET, told = raw !== CP_NO_OFFSET && raw !== 0;
      return how === CP_DONE ? { offset: told ? v.getInt16(3, true) : null } : { why: how === CP_UNKNOWN ? 'unknown' : 'failed' };
    } catch (e) { return { why: 'refused', msg: e && e.message ? e.message : String(e) }; } finally { clearTimeout(timer); this.zeroEnds = null; point.removeEventListener('characteristicvaluechanged', heard); }
  }
  async onDisc() {
    if (this.zeroEnds) this.zeroEnds();
    this.zero = null; this.ctrl = false; this.wheelRpm = this.crankRpm = this.hrV = this.powerV = 0; this.pw = this.pc = null; this.hrFrom = null;
    if (this.manual || this.reconnecting) return;
    this.reconnecting = true; this.status = 'reconnecting'; if (this.offSince == null) this.offSince = performance.now(); Sensors.searchedAt = -Infinity; Sensors.changed();
    if (phase === 'race') { toast(t('dev.lost', { name: this.name }), 3.5); soundEvent('lost'); }
    while (!this.manual) {
      // the next try at once when the member has just searched (wakeUp): the browser reaches the device now
      if (!this.found) await new Promise(r => { this.wake = r; setTimeout(r, Math.min(1000 + this.retries * 1000, 5000)); });
      this.wake = null; this.found = false;
      if (this.manual) break;
      this.retries++;
      try { await this.connect(); this.pw = this.pc = null; Trainer.sent = Trainer.held = null; Sensors.cameIn(this, t('dev.back', { name: this.name })); if (phase === 'race') soundEvent('back'); break; } catch (e) {
        if (this.found) continue; // found anew, this try given up for it
        if (this.manual) break; // taken off by the member while this try was under way
        // the frame it was tried in may never answer again: asked for in another, where the browser lets a page do it
        if (e.silent) Sensors.again({ id: this.dev.id });
        // the browser says nothing of why a link dropped, only why a try to connect again failed: its words, for diagnosis
        this.err = errWords(e); Sensors.changed(); console.warn('[trainer] ' + this.name + ' did not connect again: ' + this.err);
        if (this.retries === 1 && phase === 'race') toast(window.desktop ? t('dev.lostWhyApp', { name: this.name, msg: this.err }) : t('dev.lostWhy', { name: this.name, msg: this.err }), 6);
      }
    }
    this.reconnecting = false;
  }
  // The next try at once. dev: the same device as a search has just found it, in a frame of its own: taken in place of the
  // one tried till now, whose frame may never answer again. Without frames it is the very one tried: that try goes on.
  // quiet: not the member's search but the page's or the app's own, which comes round all the ride: that the device does
  // not come in is said once, not after each
  wakeUp(dev = this.dev, quiet) {
    if (dev !== this.dev) { leave(this.dev); this.dev = dev; this.found = true; if (this.giveUp) this.giveUp(); }
    if (this.wake) { if (!quiet) this.retries = 0; this.wake(); }
  }
  disconnect() { this.manual = true; try { this.dev.gatt.disconnect(); } catch (e) {} leave(this.dev); }
}
const SERVICES = [...new Set([UUID.ftms, UUID.cp, UUID.csc, UUID.hr, ...OWN_WAYS.map(way => way.service)])];
// The readings a ride takes from its devices, each from the devices that send it (the maintainer, 2026-12-03: a power
// meter went unused once the trainer dropped out): in the member's order -- the first that sends it leads, the next
// takes over when it drops out -- or the average of all that send it, as the member chose (settings.sources). A device
// sends a reading while it is online and its last came within `stale` ms; a strap that reads 0 is not on a chest.
const METRICS = {
  power: { role: 'power', at: 'p', stale: 3000, of: d => d.powerV },
  // untouched by the member, the cadence leads from the first device that turns, as it always did
  cadence: { role: 'cadence', at: 'c', stale: 3000, of: d => d.crankRpm, turningFirst: true },
  hr: { role: 'hr', at: 'h', stale: 5000, of: d => d.hrV, zeroIsSilence: true },
  speed: { role: 'speed', at: 'w', stale: 2500, of: d => d.wheelRpm }
};
// What a reading's figures show (the maintainer, 2026-12-08): the reading as it is now, or its mean over the last 3, 10
// or 30 s -- chosen for each reading apart (settings.avg, seconds; 0 now), its devices' own figures under it alike. Only
// shown: the ride goes by the reading itself. The figures read in the last AVG_KEEP_MS are kept, AVG_EVERY_MS apart at
// most, each standing until the next in the mean -- read as they are shown, a figure shown more often counts no more.
const AVG_CHOICES = [0, 3, 10, 30], AVG_KEEP_MS = 30000, AVG_EVERY_MS = 100;
const Shown = {
  past: new Map(),
  // in force while a device in the list gives the reading, as "Readings" shows the choice: kept for its return, not
  // averaging the demo's power once the meter was gone, out of sight and out of reach (review, 2026-12-08)
  seconds(metric) { return Sensors.ranked(metric).length ? this.chosen(metric) : 0; },
  // the choice as the member made it, which Readings shows whether a device giving the reading is connected or away
  chosen(metric) { const s = +((settings.avg || {})[metric]); return AVG_CHOICES.includes(s) ? s : 0; },
  // the figure v of key -- a reading, or a device's own of it -- as its reading's choice shows it; null (silent) stays
  of(metric, key, v, now = performance.now()) {
    let past = this.past.get(key); if (!past) this.past.set(key, past = []);
    // a silent device's time kept as a gap: the last figure before it stood for the whole of a 20 s dropout (review)
    const last = past[past.length - 1];
    if (!last || now - last[0] >= AVG_EVERY_MS || (v == null) !== (last[1] == null)) past.push([now, v]);
    while (past.length && now - past[0][0] > AVG_KEEP_MS) past.shift();
    const sec = this.seconds(metric); if (v == null || !sec) return v;
    const from = now - sec * 1000; let sum = 0, span = 0;
    past.forEach(([t0, x], i) => {
      const a = Math.max(t0, from), b = i + 1 < past.length ? past[i + 1][0] : now;
      if (x != null && b > a) { sum += x * (b - a); span += b - a; }
    });
    return span > 0 ? sum / span : v;
  },
  // a device removed takes its figures with it: added again within 30 s, its own showed its last before for all the
  // time it was gone, then crept to the new (review, 2026-12-08)
  forget(key) { [...this.past.keys()].forEach(k => { if (k.endsWith('|' + key)) this.past.delete(k); }); }
};
// a device as the member's order names it: by its name, the same on every computer, else the id this browser gave it
const devKey = d => (d.dev && d.dev.name) || (d.dev && d.dev.id) || d.name;
// an error as the browser named it -- "NetworkError: Connection attempt failed." -- to show and to search for
const errWords = e => !e ? '' : (e.name && e.name !== 'Error' ? e.name + ': ' : '') + (e.message || String(e));
// how long a remembered device has to come in by itself before the page offers to search for it (Sensors.missing)
const FIND_AFTER_MS = 8000;
const ANY_SENSOR = { filters: SERVICES.map(u => ({ services: [u] })), optionalServices: SERVICES };
// Devices once connected are remembered by the id the browser gives them for this site and by their name.
// A page opens a remembered device without the chooser only where the browser lists the devices the site was
// given (navigator.bluetooth.getDevices) -- Chrome behind chrome://flags/#enable-web-bluetooth-new-permissions-backend;
// elsewhere Connect opens the chooser with that device alone in it.
// a device this browser knows from the account by its name alone: no id of the browser's own yet
// two names of one device: a name comes from a browser's or the app's own reading of it, a space or a letter's case apart
// what went wrong, in whose words: a browser's on the web, the system's in the desktop app, which is no browser to its rider
const whyWords = msg => (window.desktop ? t('bt.whyApp', { msg }) : t('bt.why', { msg }));
const plainName = name => name.trim().replace(/\s+/g, ' ').toLowerCase();
const sameName = (a, b) => !!a && !!b && plainName(a) === plainName(b);
const nameKey = name => 'name:' + plainName(name);
const SEARCH_EVERY_MS = 20000, WAKE_AFTER_MS = 2500; // the desktop app's own search for devices that are away; a held one woken so far into it
const ACCOUNT_DEV = 'account:';
const GIVES_KEPT = 32; // devices whose readings settings.gives keeps (Sensors.noteGives)
// settings.gives as the page keeps it: [key, roles] each; a copy of another shape -- an older page's, one written
// through the API -- counts as none, and is written anew with the next device's readings
// -- read once for each copy of it, its names as the saved list matches them, a space or a letter's case apart: the
// account's spelling and a browser's or the app's may differ (review); the ride asks it for each device every frame
let givesRead = { of: undefined, list: [], at: new Map() };
function givesOf() {
  const g = settings.gives;
  if (givesRead.of !== g) {
    const list = (Array.isArray(g) ? g : [])
      .filter(e => Array.isArray(e) && typeof e[0] === 'string' && Array.isArray(e[1]) && e[1].every(r => typeof r === 'string'));
    const at = new Map(); list.forEach((e, i) => { if (!at.has(plainName(e[0]))) at.set(plainName(e[0]), i); });
    givesRead = { of: g, list, at };
  }
  return givesRead.list;
}
// a device's place in it by its key, -1 for none; what it gave. A real device is always called something, a test's
// stand-in for one may have no key at all: no reason for every reading to break (CI)
const givesAt = key => { givesOf(); const i = key ? givesRead.at.get(plainName(key)) : undefined; return i === undefined ? -1 : i; };
const gaveOf = key => { const i = givesAt(key); return i < 0 ? [] : givesRead.list[i][1]; };
const sameKey = (a, b) => a === b || sameName(a, b);
const Sensors = {
  devs: [],
  saved: [], auto: false, rider: null,
  // Whether the site has said who rides (start). Until it has, what the member connects or ticks is kept in the page,
  // then with the rider it names: it went to the guest's before (review, 2026-12-05)
  known: false, autoEarly: undefined,
  // since when the page has known this rider's devices; the ids of those the member disconnected on this visit
  since: performance.now(), left: new Set(), chooseAgain: new Set(),
  aside: [], // names the app's searches have taken of late (appSearch)
  // Each rider's devices and auto-connect box apart in this browser: a member's by their id, a guest's by none -- another
  // member signing in here neither sees nor connects them (the maintainer, 2026-11-29)
  key(k) { return this.rider == null ? k : k + ':' + this.rider; },
  // what the page remembered for this rider, once the site says who it is (Records.known): then the devices connect
  start(rider) {
    this.rider = rider;
    // devices kept before they were each rider's own go with the member whose settings this browser kept
    if (rider != null && settings.owner === rider && store.get(this.key('devices'), null) === null && store.get('devices', null) !== null) {
      store.set(this.key('devices'), store.get('devices', [])); store.set(this.key('btAuto'), store.get('btAuto', false));
      store.set('devices', []); store.set('btAuto', false);
    }
    const kept = store.get(this.key('devices'), []), early = this.saved;
    this.saved = (Array.isArray(kept) ? kept : []).filter(s => s && typeof s.id === 'string').slice(0, 8);
    this.known = true;
    early.slice().reverse().forEach(entry => this.keep(entry));
    if (this.autoEarly !== undefined) store.set(this.key('btAuto'), this.autoEarly);
    this.autoEarly = undefined;
    this.auto = store.get(this.key('btAuto'), false) === true;
    this.since = performance.now(); this.left.clear(); Ant.start();
    this.fromAccount(); // the account's, as this browser's copy of its settings has them: the site's copy comes later
    // the menu's search with the devices as they are listed, named as the page tries them or not: with the box off it
    // came on the next second's look, moving what is below it (review, 2026-12-04)
    renderDevs(); this.autoConnect().then(() => renderFind());
    // the search is offered FIND_AFTER_MS after a device went: checked each second, not only when a device changes
    if (!this.ticker) this.ticker = setInterval(() => { renderFind(); if (window.desktop && performance.now() - (this.searchedAt ?? -Infinity) >= SEARCH_EVERY_MS) this.appSearch(); }, 1000);
  },
  // another rider on a page already open (Records.known): their own devices, and of those here the ones the page holds,
  // connected or being reached -- the others it remembers may be anyone's
  change(rider) {
    const here = s => this.devs.some(d => d.dev.id === s.id);
    this.saved = this.saved.filter(here); Ant.saved = Ant.saved.filter(here); this.start(rider);
  },
  // The member's devices go with their account (the maintainer, 2026-12-13: signed in to the desktop app, the settings
  // came from the account and the devices did not), kept with its settings (settings.devices): a Bluetooth device by
  // its name -- a browser's id for it is that browser's own, and a name is what another can search by --, an ANT+
  // sensor whole, its number being the sensor's own. One named there and not known here is listed as remembered, one
  // press from connected (reopen: by its name); connected or forgotten here, the account's list follows. A guest's,
  // and a browser whose settings are another member's, send nothing.
  mine() { return this.known && this.rider != null && settings.owner === this.rider; },
  toAccount() {
    if (!this.mine()) return;
    const now = { bt: [...new Set(this.saved.map(s => s.name).filter(Boolean))].slice(0, 8), ant: Ant.saved.map(s => ({ ...s })) };
    if (JSON.stringify(settings.devices || null) === JSON.stringify(now)) return;
    settings.devices = now; saveSettings();
  },
  fromAccount() {
    if (!this.mine()) return;
    const kept = settings.devices;
    // an account that keeps none yet takes the ones kept here
    if (!kept || typeof kept !== 'object') { if (this.saved.some(s => s.name) || Ant.saved.length) this.toAccount(); return; }
    const names = (Array.isArray(kept.bt) ? kept.bt : []).filter(n => typeof n === 'string' && n).slice(0, 8);
    // gone from the account -- forgotten in another browser -- what this one knew by its name alone goes too
    const was = JSON.stringify(this.saved), stays = this.saved.filter(s => !s.id.startsWith(ACCOUNT_DEV) || names.some(n => sameName(n, s.name)));
    this.saved = [...stays, ...names.filter(n => !stays.some(s => sameName(s.name, n))).map(n => ({ id: ACCOUNT_DEV + n, name: n }))].slice(0, 8);
    const more = Ant.fromAccount(Array.isArray(kept.ant) ? kept.ant : []);
    if (JSON.stringify(this.saved) !== was) store.set(this.key('devices'), this.saved);
    if (more || JSON.stringify(this.saved) !== was) this.changed();
  },
  supported() { const bt = asked().navigator.bluetooth; return !!(bt && bt.requestDevice); },
  // Bluefy on an iPhone lists the site's devices and still refuses one not chosen on this visit, as another site's maker
  // met it: there a remembered device is chosen in the list again, by its name
  canReopen() { return !isIOS() && !!(navigator.bluetooth && navigator.bluetooth.getDevices); },
  async add() {
    if (!this.supported()) { btHint(isIOS() ? t('bt.iosAdd') : t('bt.noneAdd'), true); return; }
    await this.pick(ANY_SENSOR);
  },
  async pick(options) {
    let dev;
    // the member's own search ends the app's quiet one, and holds the next off
    this.picking = true;
    try {
      if (this.searching && window.desktop && window.desktop.stopSearch) await window.desktop.stopSearch().catch(() => {});
      dev = await askFor(bt => bt.requestDevice(options));
    } catch (e) {
      if (e && e.name === 'NotFoundError') return; // окно выбора закрыто
      // Bluefy refuses with a bare number, the same for a list the rider closed as for one it did not open: a rider read
      // "Could not open the device picker: undefined" (2026-12-26)
      if (!e || !(e.name || e.message)) { btSay(t('bt.notChosen'), false, 8); return; }
      btSay(e.name === 'SecurityError' ? (window.desktop ? t('bt.blockedApp') : t('bt.blocked')) : t('bt.pickFailed', { msg: e.message }), true); return;
    } finally { this.picking = false; }
    this.chooseAgain.delete(dev.id);
    await this.open(dev);
  },
  // quiet: opened with the page, so a device still asleep is tried again until it wakes, not given up on
  async open(dev, quiet) {
    const known = this.devs.find(d => d.dev.id === dev.id);
    // chosen in the browser's list by "Add a device", one that came in before its maker's way could be asked for is opened anew
    if (known && !quiet && known.status === 'online' && known.unasked && !known.way) this.remove(known);
    else if (known) {
      if (known.reconnecting) known.wakeUp(dev, quiet); else { if (known.dev !== dev) leave(dev); if (known.status === 'online' && !quiet) btSay(t('bt.already')); }
      return;
    }
    const d = new BLEDev(dev); this.devs.push(d); this.changed();
    try {
      await d.connect(); this.remember(d);
      this.cameIn(d, d.roles.has('trainer') ? (d.ctrl ? t('bt.trainerCtrl') : t('bt.trainerNoCtrl')) : d.roles.has('hr') && d.roles.size === 1 ? t('bt.hrOk') : t('bt.connected', { name: d.name }));
    } catch (e) {
      if (d.manual) return; // taken off by the member meanwhile: nothing is said of it any more
      console.warn('[trainer] ' + d.name + ' did not connect: ' + errWords(e));
      if (quiet) { d.err = errWords(e); d.onDisc(); return; }
      this.devs = this.devs.filter(x => x !== d); this.changed(); d.disconnect(); // reached later, it would stay connected, unseen
      btSay(t('bt.failed') + ' ' + whyWords(errWords(e)), true);
    }
  },
  // said of a device that has come in: words, or once a visit, on whichever try it came in, that it is to be chosen again in
  // the browser's list -- it sends power, by FTMS too, and may be a trainer whose way the site was never let look for
  cameIn(d, words) {
    const again = d.unasked && !d.way && d.roles.has('power') && !this.chooseAgain.has(d.dev.id);
    if (again) this.chooseAgain.add(d.dev.id);
    // the menu's one line goes on saying it as the strap or a meter comes in after, of those still left: it was wiped off at
    // once, then told a rider who had chosen the trainer again to do it once more (review, 2026-12-26)
    const left = this.devs.filter(x => x.status === 'online' && this.chooseAgain.has(x.dev.id)).map(x => x.name);
    if (!again && left.length && phase === 'menu') return btHint(t('bt.chooseAgain', { name: left.join(', ') }), true);
    btSay(again ? t('bt.chooseAgain', { name: left.join(', ') }) : words, again);
  },
  // the newest first; one entry a device, matched by its id or, where the browser gave it a new id, its name
  remember(d) { this.keep({ id: d.dev.id, name: d.dev.name || '' }); },
  // an entry kept: in the browser once the site has said who rides, for that rider (known)
  keep(entry) {
    this.saved = [entry, ...this.saved.filter(s => s.id !== entry.id && !sameName(s.name, entry.name))].slice(0, 8);
    if (this.known) store.set(this.key('devices'), this.saved);
    this.changed(); this.toAccount();
  },
  async permitted(entry) {
    if (!this.canReopen()) return null;
    try { return await askFor(async bt => (await bt.getDevices()).find(x => x.id === entry.id) || null); } catch (e) { return null; }
  },
  async reopen(entry) {
    if (!this.supported()) { btHint(isIOS() ? t('bt.iosAdd') : t('bt.noneAdd'), true); return; }
    // wanted again: searched for again too, should it not come in now (a Mac's browser that has not searched since)
    this.left.delete(entry.id); if (entry.name) this.left.delete(nameKey(entry.name));
    const dev = this.chooseAgain.has(entry.id) ? null : await this.permitted(entry);
    if (dev) await this.open(dev);
    else {
      // the desktop app takes it at once when it is the one found by that name (its chooser, desktop/lib/devices.js)
      if (window.desktop && entry.name) window.desktop.expectDevice(entry.name);
      await this.pick(entry.name ? { filters: [{ name: entry.name }], optionalServices: SERVICES } : ANY_SENSOR);
    }
  },
  forget(entry) {
    this.saved = this.saved.filter(s => s.id !== entry.id); if (this.known) store.set(this.key('devices'), this.saved);
    this.forgetGives(entry.name || entry.id); this.changed(); this.toAccount();
    this.permitted(entry).then(async dev => { if (!dev) return; if (dev.forget) await dev.forget().catch(() => {}); leave(dev); });
  },
  setAuto(on) {
    this.auto = on;
    // ticked before the site has said who rides: kept for that rider, whose devices connect, Bluetooth's warning said
    // or not, once the lists are read (start) -- judged by lists not read yet, an ANT+ member got it (review, 2026-12-06)
    if (!this.known) { this.autoEarly = on; return; }
    store.set(this.key('btAuto'), on);
    // Bluetooth's warning, unless the member has ANT+ sensors and no Bluetooth device: those connect by themselves
    // anyway, and the warning read as if nothing would (review, 2026-12-05)
    const btOnly = this.saved.length > 0 || !Ant.saved.length;
    if (on && this.supported() && !this.canReopen() && !window.desktop) { if (btOnly) this.saysWhy(); } else if (on) this.autoConnect();
    if (on) Ant.autoConnect();
  },
  // no device opens by itself here: which flag lets it, or on an iPhone, where none does, how it is connected
  saysWhy() { btHint(isIOS() ? t('bt.autoIos') : t('bt.autoBlocked'), true); },
  // with the page: every remembered device the browser still lets the site open, each one tried until it wakes
  async autoConnect() {
    if (!this.auto || !this.saved.length || !this.supported()) return;
    // the desktop app has no browser's list of devices a site may open: it searches for them itself (appSearch)
    if (window.desktop) return this.appSearch();
    if (!this.canReopen()) { this.saysWhy(); return; }
    for (const entry of [...this.saved]) await this.again(entry);
  },
  // a remembered device opened by itself where the browser lets it
  async again(entry) {
    const dev = await this.permitted(entry);
    if (!dev) return;
    if (dev.watchAdvertisements) dev.watchAdvertisements().catch(() => {}); // so the browser looks for it while it sleeps
    this.open(dev, true);
  },
  // In the desktop app (the maintainer, 2026-12-13: ANT+ came in by itself and Bluetooth did not, under words about a
  // browser's flag): the app searches for the remembered devices that are not connected, by their names, with no
  // window -- at the start and again every SEARCH_EVERY_MS while one is away, so a meter that fell asleep comes back
  // when its pedals turn. The app answers the search itself (desktop/main.js: a device of a name asked for is taken),
  // and gives the page the gesture a search needs (searched).
  // one the member took off on this visit is not searched for, by its id or -- kept under another id, the account's
  // name for it -- by its name (review, 2026-12-13: taken off while it was still trying, it came back by itself)
  wanted() { return this.saved.filter(s => s.name && !this.left.has(s.id) && !this.left.has(nameKey(s.name)) && !this.devs.some(d => d.status === 'online' && (d.dev.id === s.id || sameName(d.dev.name, s.name)))); },
  // Those the app searches for: with "Connect automatically" off, the ones connected on this visit and lost alone -- a meter
  // that fell asleep before the start comes back as its pedals turn (issue #839)
  sought() { return this.wanted().filter(s => this.auto || this.devs.some(d => d.dev.id === s.id || sameName(d.dev.name, s.name))); },
  async appSearch() {
    if (!window.desktop || !window.desktop.searchDevices || !this.supported() || this.searching || this.picking) return;
    // What is asked of the search: the devices away, by their names, one of which is taken -- one the page holds and keeps
    // trying too: its own frame may never answer again (rooms), and the one found is taken in its place. Those the last
    // searches took and that have not come in stand aside until the others have had their search: found first and taken
    // each time, one kept the others from ever being found (review, 2026-12-13). A Mac reaches a sleeping device only while
    // it searches, so those the page tries are woken a little into the search.
    const away = this.sought().map(s => s.name), fresh = away.filter(name => !this.aside.some(x => sameName(x, name))), names = fresh.length ? fresh : away;
    const waking = this.devs.filter(d => d.status !== 'online' && !(d instanceof AntDev) && !this.left.has(d.dev.id));
    this.aside = []; this.searchedAt = performance.now();
    if (!names.length && !waking.length) return;
    this.searching = true;
    if (waking.length) setTimeout(() => waking.forEach(d => { if (d.status !== 'online' && this.devs.includes(d)) d.wakeUp(d.dev, true); }), WAKE_AFTER_MS);
    try { await window.desktop.searchDevices(names); } catch (e) { console.warn('[trainer] the search for devices: ' + errWords(e)); } finally { this.searching = false; }
  },
  // the search itself, called by the app with a gesture: the device found comes in as one opened with the page
  async searched(names) {
    let dev = null;
    // every device in reach, the app choosing among them by name -- a browser's own filter takes a name letter for
    // letter, and the account's spelling of one may be a space or a letter's case apart (sameName)
    try { dev = await askFor(bt => bt.requestDevice({ acceptAllDevices: true, optionalServices: SERVICES })); } catch (e) { return; }
    // no longer wanted when it is found -- taken off or forgotten by the member while the search for it was under way,
    // or "Connect automatically" unticked: left be (review, 2026-12-13: forgotten, it came back and went to the account)
    if (!this.sought().some(s => s.id === dev.id || sameName(s.name, dev.name))) { leave(dev); return; }
    // not waited for: a meter found as it fell asleep again never finishes connecting, and the search for the others
    // must go on (review, 2026-12-13) -- as one opened with the page is tried until it wakes
    this.aside = [...this.sought().map(s => s.name).filter(name => !names.some(x => sameName(x, name))), dev.name];
    this.open(dev, true);
  },
  // The remembered devices not connected for FIND_AFTER_MS and more -- the ones the page keeps trying and cannot reach,
  // and the ones it waits for -- but none the member disconnected on this visit, nor any where the browser has no
  // Bluetooth for sites: the ones to search for. `tried`: only the ones the page keeps trying -- "Connect automatically"
  // on, or lost on this visit --, as a ride and its pause offer them; one not tried today, a second bike's meter with the
  // box off, only in the menu (the maintainer, 2026-12-04)
  missing(now = performance.now(), tried = false) {
    if (!this.supported()) return [];
    return this.saved.filter(s => {
      if (this.left.has(s.id)) return false;
      const d = this.devs.find(x => x.dev.id === s.id || sameName(x.dev.name, s.name));
      if (d ? d.status === 'online' : tried) return false;
      return now - (d ? d.offSince : this.since) >= FIND_AFTER_MS;
    });
  },
  // The member's search for them (the maintainer, 2026-12-04): Chrome on a Mac reaches a device only while it searches,
  // and a page searches only through the chooser -- the trainer awake as the page opened came in, the strap put on and
  // the pedals turned afterwards never did. The chooser lists those devices alone: the ones the page keeps trying come in
  // by themselves as the browser finds them, the chooser then closed; another is chosen in it. Then each one still
  // trying tries at once, the browser having just searched
  async find(tried) {
    if (!this.supported()) { btHint(isIOS() ? t('bt.iosAdd') : t('bt.noneAdd'), true); return; }
    const sought = this.missing(Infinity, tried), names = sought.map(s => s.name).filter(Boolean);
    await this.pick(sought.length && names.length === sought.length ? { filters: names.map(name => ({ name })), optionalServices: SERVICES } : ANY_SENSOR);
    this.devs.forEach(d => { if (d.status !== 'online') d.wakeUp(); });
  },
  // what it gave noted before it goes: it stays in Readings, a remembered device (review)
  remove(d) { if (Calib.d === d) Calib.close(); d.disconnect(); this.left.add(d.dev.id); if (d.dev.name) this.left.add(nameKey(d.dev.name)); this.noteGives(); this.devs = this.devs.filter(x => x !== d); Shown.forget(devKey(d)); this.changed(); },
  tick(now) { this.devs.forEach(d => d.tick(now)); },
  // устройство, которое переподключается, остаётся источником данных (с нулями), чтобы заезд не переключался в демо-режим
  live(role) { return this.devs.filter(d => d.roles.has(role)); },
  trainer() { return this.live('trainer')[0] || null; },
  // how a reading is taken: { mode: 'order' | 'mean', order: [devKey, ...] }, the member's (settings.sources)
  // untouched by the member, a reading is taken as Readings lists its devices (place; the maintainer, 2026-12-23):
  // the power from a smart trainer first; set, it is taken as set
  source(metric) {
    const s = (settings.sources || {})[metric];
    if (!s) return { mode: 'order', order: [], set: false };
    // its names alone: a copy written through the API may hold anything, and a number in it broke every reading (review)
    return { mode: s.mode === 'mean' ? 'mean' : 'order', order: Array.isArray(s.order) ? s.order.filter(k => typeof k === 'string' && k) : [], set: true };
  },
  setSource(metric, change) {
    const { mode, order } = this.source(metric);
    settings.sources = { ...(settings.sources || {}), [metric]: { mode, order, ...change } };
    saveSettings(); renderDevs();
  },
  // the devices that give a reading, as Readings lists them (place): the ride goes by that list (the maintainer,
  // 2026-12-23; by who came in first until then)
  ranked(metric) {
    // a trainer by what it gave too, as Readings has it: one whose FTMS is not found this time stays one (review)
    const devs = this.live(METRICS[metric].role).map((d, i) => [d, this.place(metric, devKey(d), [...d.roles, ...gaveOf(devKey(d))], i)]);
    return devs.sort((a, b) => a[1][0] - b[1][0] || a[1][1] - b[1][1]).map(x => x[0]);
  },
  // a device's place among a reading's: in the member's order; those it names not after them, a trainer first for the
  // power, then in the order they first gave anything (settings.gives), one new to them after those in the order it came
  place(metric, key, roles, i) {
    // the member's order matched as the saved list matches a name: ordered under one spelling, a device that comes in
    // under another keeps its place (review)
    const { order } = this.source(metric), o = order.findIndex(k => sameKey(k, key)), first = givesAt(key);
    return o >= 0 ? [o, 0] : [order.length + (metric === 'power' && !roles.includes('trainer') ? 1 : 0), first >= 0 ? first : givesOf().length + i];
  },
  sending(metric, d, now = performance.now()) {
    const m = METRICS[metric];
    // a device with no reading's time yet (a stand-in for one, too) sends nothing
    return d.status === 'online' && !!d.at && now - d.at[m.at] <= m.stale && !(m.zeroIsSilence && !(m.of(d) > 0));
  },
  // a device's own reading, as its rows show it -- in the devices' list, the readings' block and a ride's plates: its
  // value while it sends it, null once it has fallen silent; pedals or a crank's sensor that stop turning send no new
  // turn while they go on sending their power or the same count of turns, and read 0, not as fallen silent (review,
  // 2026-12-05)
  own(metric, d, now = performance.now()) {
    if (this.sending(metric, d, now)) return METRICS[metric].of(d);
    const turns = d.status === 'online' && !!d.at && now - d.at.k <= METRICS.cadence.stale;
    return metric === 'cadence' && (turns || (d.roles.has('power') && this.sending('power', d, now))) ? 0 : null;
  },
  // a reading: null with no device to give it -- the ride's mode goes by that --, 0 while none of them sends it
  reading(metric) {
    const all = this.ranked(metric);
    if (!all.length) return null;
    const m = METRICS[metric], now = performance.now(), on = all.filter(d => this.sending(metric, d, now));
    if (!on.length) return 0;
    const src = this.source(metric);
    if (src.mode === 'mean') return on.reduce((sum, d) => sum + m.of(d), 0) / on.length;
    return m.of((!src.set && m.turningFirst && on.find(d => m.of(d) > 0)) || on[0]);
  },
  power() { return this.reading('power'); },
  wheel() { return this.reading('speed'); },
  crank() { return this.reading('cadence'); },
  hr() { const v = this.reading('hr'); return v ? Math.round(v) : null; },
  // the strap the pulse leads from, which the RR intervals come from too: they are a strap's own, never an average
  leadHR() { return this.ranked('hr').find(d => this.sending('hr', d)) || null; },
  // the RR intervals the strap sent since the last call, ms: one strap's, the one the pulse is read from
  takeRR() { const d = this.leadHR() || this.live('hr')[0]; if (!d) return []; const rr = d.rrQ; d.rrQ = []; return rr; },
  // the strap the pulse is read from has sent it NO_RR_MS and more without an RR interval in the last NO_RR_MS
  rrMissing() {
    const d = this.leadHR(), now = performance.now();
    return !!d && d.hrFrom != null && now - d.hrFrom >= NO_RR_MS && !(d.rrAt != null && now - d.rrAt < NO_RR_MS);
  },
  mode() { if (this.power() != null) return 'power'; if (this.wheel() != null) return 'speed'; if (this.crank() != null) return 'cadence'; return 'demo'; },
  changed() { this.noteGives(); renderDevs(); renderFind(); updateModeUI(); renderPauseZero(); Calib.render(); },
  // What each device has given -- its readings, and whether it is a trainer --, kept with the settings as a list of
  // [its key in the member's order (devKey), what it gave], in the order the devices first gave anything: "Readings"
  // lists a remembered device by it while the device is away, in that order where the member set none (the
  // maintainer, 2026-12-23: settings.gives). A list, for the account keeps a list's order and not an object's keys'
  // (review: jsonb sorts them by length)
  noteGives() {
    // never into another member's settings: a browser whose settings are another's takes none of them (review), as
    // their account takes none of the devices (mine); a copy no one owns yet -- a guest's, a new member's before its
    // first save -- takes them, as it becomes the member's when it is saved (review)
    const owner = settings.owner ?? null;
    if (owner !== null && owner !== this.rider) return;
    const was = givesOf(), now = was.map(([k, r]) => [k, [...r]]);
    this.devs.forEach(d => {
      const key = devKey(d), e = now.find(x => sameKey(x[0], key)), more = [...d.roles].filter(r => !(e ? e[1] : []).includes(r));
      if (!more.length) return;
      if (e) e[1].push(...more); else now.push([key, more]);
    });
    if (now.length > GIVES_KEPT && this.known) {
      // past GIVES_KEPT, those of devices no longer kept go, the first seen first: never a device still kept (review)
      const kept = [...this.saved.map(s => s.name || s.id), ...Ant.saved.map(s => s.id), ...this.devs.map(devKey)];
      for (let i = 0; i < now.length && now.length > GIVES_KEPT;) { if (kept.some(k => sameKey(k, now[i][0]))) i++; else now.splice(i, 1); }
    }
    if (JSON.stringify(now) !== JSON.stringify(was)) { settings.gives = now; saveSettings(); }
  },
  // a device forgotten takes what it gave with it
  forgetGives(key) {
    const was = givesOf(), now = was.filter(e => !sameKey(e[0], key));
    if (now.length !== was.length) { settings.gives = now; saveSettings(); }
  },
  // "Readings" counts every device the member keeps as connected (the maintainer, 2026-12-23: a device coming or going
  // in Devices must not change Appearance): those connected now and the remembered ones away -- a Bluetooth device by
  // what it has given, an ANT+ sensor by its kind and what it gave --, in the member's order, the rest after them as a
  // ride takes them untouched, a trainer first for the power, then in the order they first gave anything: never by who
  // came in first
  listed(metric) {
    const role = METRICS[metric].role;
    const away = s => !this.devs.some(d => d.dev.id === s.id || sameName(d.dev.name, s.name));
    const all = [
      // here now -- connected, or coming in and yet to give anything this visit (review) --: by what it gives and has
      // given, an ANT+ sensor by its kind too
      ...this.devs.map(d => ({ key: devKey(d), label: d.label(),
        roles: [...new Set([...d.roles, ...gaveOf(devKey(d)), ...(d instanceof AntDev ? ANT_KINDS[d.type].roles : [])])] })),
      ...this.saved.filter(away).map(s => ({ key: s.name || s.id, label: 'Bluetooth: ' + (s.name || t('dev.unnamed')),
        roles: gaveOf(s.name || s.id) })),
      // an ANT+ sensor by its kind and what it gave: a power meter's cadence too (review)
      ...Ant.saved.filter(away).map(s => ({ key: s.id, label: antName(s.number, s.maker), roles: [...new Set([...ANT_KINDS[s.type].roles, ...gaveOf(s.id)])] }))
    ].filter((x, i, xs) => x.roles.includes(role) && xs.findIndex(y => y.key === x.key) === i);
    return all.map((x, i) => [x, this.place(metric, x.key, x.roles, i)]).sort((a, b) => a[1][0] - b[1][0] || a[1][1] - b[1][1]).map(([{ key, label }]) => ({ key, label }));
  }
};
// Управление сопротивлением: шлём уклон маршрута не чаще раза в секунду и только при изменении (и раз в 5 с без него);
// сопротивление самого гонщика уходит вместе с каждым уклоном. Power to hold (watts, a workout's step with ERG
// on) goes instead of the grade on a trainer that holds it: sent (the grade) and held (the power) say which is on it.
// A change of the rider's wind resistance (a wake ahead, the air higher up) or of the wind against them (the road
// turning) is sent as a change of the grade is; cw and wind are the last ones sent, in the 0.01 kg/m and 0.5 m/s steps
const Trainer = {
  last: -10, sent: null, held: null, cw: null, wind: null,
  update(t, grade, rider, watts) {
    // one still coming in is told nothing: a phone does one thing with a device at a time, and a setting written
    // meanwhile cost it the readings being asked for (review)
    const d = Sensors.trainer(); if (!d || !d.ctrl || d.status !== 'online') return;
    if (t - this.last < 1) return;
    // taken, or not: refused, or not reached time after time (trouble)
    const told = (ok, then) => { if (ok) { then(); d.refused = false; d.missed = 0; } else if (d.answer > 1 || (d.answer === -1 && ++d.missed >= MISSED_SAY)) d.refused = true; };
    if (watts != null && d.ergRange) {
      if (this.held !== null && Math.abs(watts - this.held) < 1 && t - this.last < 5 && !d.restart) return;
      this.last = t; this.sent = null; d.setPower(watts).then(ok => told(ok, () => { this.held = watts; })); return;
    }
    const target = trainerGrade(grade, difficultyOf(settings)), drag = trainerDrag(rider), cw = Math.round(drag.cw * 100), wind = Math.round(drag.wind * 2);
    if (this.held === null && this.sent !== null && Math.abs(target - this.sent) < .2 && cw === this.cw && wind === this.wind && t - this.last < 5 && !d.restart) return;
    this.last = t; d.setGrade(target, drag).then(ok => told(ok, () => { this.sent = target; this.cw = cw; this.wind = wind; this.held = null; }));
  },
  info() { const d = Sensors.trainer(); return d && d.ctrl && this.sent != null ? this.sent : null; },
  // why a trainer that is connected does not ride the route: 'control' when it gave no control (another app or a
  // bike computer has it), 'refused' when it refuses the grade or a workout's power, or is not reached by them; null
  // while it rides it, reconnects, is not there, or has no control point to give (a bike that only sends its data, its
  // resistance set by hand)
  trouble() { const d = Sensors.trainer(); if (!d || d.status !== 'online' || !d.cpt) return null; return !d.ctrl ? 'control' : d.refused ? 'refused' : null; },
  canErg() { const d = Sensors.trainer(); return !!(d && d.ctrl && d.ergRange); }
};
// ERG by the ride's power (settings.ergBy 'lead'; the maintainer, 2026-12-03): a trainer holds a power by its own
// measure, so it is told the target scaled by how its measure stands to the ride's -- a power meter's, as the member chose
// the power (Sensors.reading) -- and the ride's power holds the target instead. Both averaged over ERG_MATCH_S, a crank
// meter's jumps are smoothed out (the maintainer saw a Stages crank jump a lot); only while both read ERG_MATCH_FLOOR_W
// and more, the rider pedalling; the scale kept within ERG_MATCH_MIN..MAX against a meter gone wrong. The trainer's own
// the leading power, the scale is 1: ERG as before.
const ERG_MATCH_S = 10, ERG_MATCH_FLOOR_W = 50, ERG_MATCH_MIN = 0.7, ERG_MATCH_MAX = 1.3;
const ErgMatch = {
  samples: [], k: 1,
  reset() { this.samples = []; this.k = 1; },
  // this frame's two powers at t seconds, while the ride is under way
  update(t) {
    const d = Sensors.trainer(), lead = Sensors.power();
    if (!d || lead == null || !Sensors.sending('power', d) || d.powerV < ERG_MATCH_FLOOR_W || lead < ERG_MATCH_FLOOR_W) return;
    this.samples.push([t, d.powerV, lead]);
    while (t - this.samples[0][0] > ERG_MATCH_S) this.samples.shift();
    const own = this.samples.reduce((sum, x) => sum + x[1], 0), led = this.samples.reduce((sum, x) => sum + x[2], 0);
    this.k = clamp(own / led, ERG_MATCH_MIN, ERG_MATCH_MAX);
  },
  // the power the trainer is told for a target: the target itself, or scaled to the ride's power
  told(w) { return settings.ergBy === 'lead' ? Math.round(w * this.k) : w; }
};
function isIOS() { return /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1); }
// "Record HRV" on and the strap sends no RR intervals: said under the box while it lasts, and once in a ride
function showNoRR() {
  const el = $('#hrvWarn'), missing = !!settings.hrv && Sensors.rrMissing();
  if (el.classList.contains('hidden') === missing) el.classList.toggle('hidden', !missing);
  if (missing && phase === 'race' && me && !me.noRRSaid && raceT >= NO_RR_SAY_S) { me.noRRSaid = true; toast(t('bt.noRRRide'), 6); }
}
function btHint(t, warn) { const h = $('#btHint'); h.textContent = t; h.classList.toggle('warn', !!warn); }
// the hint as the page opens with it
function btFirstHint() { if (Sensors.supported()) btHint(t('bt.default')); else btHint(isIOS() ? t('bt.iosBoot') : t('bt.noneBoot'), true); }
// a device's news where the member is: the devices' hint in the menu, and in a ride -- its search from the ride's
// button or the pause -- said on the screen too, the menu hidden then: on the pause in its card, which covers the
// ride's own words (review, 2026-12-04) -- red there for a warning only; on the screen, a failure and why for as long
// as it takes to read them
function btSay(words, warn, seconds = warn ? 8 : 4) {
  btHint(words, warn);
  const pause = $('#pauseM'), said = $('#pauseFindWhat');
  if (pause && said && !pause.classList.contains('hidden')) {
    said.textContent = words; said.classList.toggle('warn', !!warn); pauseNewsUntil = performance.now() + PAUSE_NEWS_MS;
  } else if (phase === 'race' || phase === 'countdown') toast(words, seconds);
}
// a device's news on the pause, read before the names of the devices still out take its place again
let pauseNewsUntil = 0;
const PAUSE_NEWS_MS = 6000;
// a reading's word and unit, as the page writes them
const READING_WORD = { power: () => t('role.power'), cadence: () => t('role.cadence'), hr: () => t('role.hr'), speed: () => t('role.speed') };
const READING_UNIT = { power: () => t('u.w'), cadence: () => t('u.rpm'), hr: () => t('u.bpm'), speed: () => t('u.kmh') };
// a reading with its unit: the wheel's turns as the speed they make on the member's wheel
function readingText(metric, v) {
  return (metric === 'speed' ? fmt1(v * settings.circ / 1000 * 60 / 1000) : Math.round(v)) + ' ' + READING_UNIT[metric]();
}
// Each device's own readings as it sends them, under its name and in the readings' block: how far apart they are
function showReadings() {
  const now = performance.now(), find = key => Sensors.devs.find(d => devKey(d) === key);
  document.querySelectorAll('#devList .dev-vals').forEach(el => {
    const d = find(el.dataset.key);
    const vals = d ? [...Object.keys(METRICS).filter(m => d.roles.has(METRICS[m].role)).map(m => [m, Sensors.own(m, d, now)]).filter(([, v]) => v != null).map(([m, v]) => readingText(m, v)),
      ...(d.roles.has('gear') ? [gearText(d.gear)] : [])] : [];
    if (el.textContent !== vals.join(' · ')) el.innerHTML = vals.map(v => '<span>' + escapeHTML(v) + '</span>').join(' · ');
  });
  document.querySelectorAll('#srcList .src-val').forEach(el => {
    const d = find(el.dataset.key), m = el.dataset.metric, v = Shown.of(m, m + '|' + el.dataset.key, d ? Sensors.own(m, d, now) : null, now);
    const said = v != null ? readingText(m, v) : '—';
    if (el.textContent !== said) el.textContent = said;
  });
}
// "Readings", in Appearance: each reading a device the member keeps gives -- one device's too (the maintainer,
// 2026-12-08), every remembered device counted as connected, by the readings it has given (2026-12-23) --: taken in
// order or as their average, in order which device leads, and what its figures show. Drawn again only when what it
// says changes: a device coming or going changes its figures alone, and a dropdown open in it stays open
// A device's name on a line of its own over its figure and buttons where its row would cut it, measured at the block's
// width (review: a breakpoint at 420 px left the larger phones' names cut), each figure held as wide as the widest it
// shows -- a dash, then watts -- so that a device coming or going moves no line; again as the block's width changes and
// once the page's font has come
const SRC_WIDEST = { power: 8888, cadence: 888, hr: 888, speed: 88.8 }, srcRoom = {};
function fitSources() {
  const list = $('#srcList'); if (!list || !list.offsetWidth) return;
  list.querySelectorAll('.src-val').forEach(v => {
    const m = v.dataset.metric;
    // as wide as the widest of its figures: the font's kerning sets "888" a little narrower than "140" (review), so
    // the digits each figure is made of are tried, the widest kept -- once a reading, the page's font come (review: ten
    // layouts a figure on every fit)
    if (srcRoom[m] == null) {
      const was = v.textContent, base = m === 'speed' ? fmt1(SRC_WIDEST[m]) : String(SRC_WIDEST[m]);
      v.style.minWidth = '';
      srcRoom[m] = Math.ceil(Math.max(...'0123456789'.split('').map(d => {
        v.textContent = base.replace(/8/g, d) + ' ' + READING_UNIT[m]();
        return v.getBoundingClientRect().width;
      })));
      v.textContent = was;
    }
    v.style.minWidth = srcRoom[m] + 'px';
  });
  list.classList.remove('src-wrap');
  list.classList.toggle('src-wrap', [...list.querySelectorAll('.src-name')].some(n => n.scrollWidth > n.clientWidth + 1));
}
// what the block says, which it is drawn again for
const sourcesSaid = () => JSON.stringify(Object.keys(METRICS).filter(m => Sensors.listed(m).length)
  .map(m => [m, Sensors.source(m), Shown.chosen(m), Sensors.listed(m)]));
function renderSources() {
  const box = $('#srcBox'), list = $('#srcList');
  if (!box || !list) return;
  const shown = Object.keys(METRICS).filter(m => Sensors.listed(m).length), said = sourcesSaid();
  if (said === renderSources.said) { showReadings(); return; }
  renderSources.said = said;
  if (!renderSources.watched && typeof ResizeObserver === 'function') {
    // fitted again as its width changes -- shown, unfolded, turned --, never for the height its own lines give it
    let width = -1; renderSources.watched = true;
    // fitted just after the watcher's report, not inside it: a name's line given or taken back changes the block's
    // height, which inside its own report the browser calls a loop (review)
    new ResizeObserver(([e]) => { const w = Math.round(e.contentRect.width); if (w !== width) { width = w; setTimeout(fitSources); } }).observe(list);
    if (document.fonts) document.fonts.ready.then(() => { Object.keys(srcRoom).forEach(m => { delete srcRoom[m]; }); fitSources(); });
  }
  box.classList.toggle('hidden', !shown.length); list.innerHTML = '';
  shown.forEach(metric => {
    const src = Sensors.source(metric), devs = Sensors.listed(metric), word = READING_WORD[metric]();
    const row = document.createElement('div'); row.className = 'src';
    // the way it is taken and what its figures show, fields as the setup page's others, their dropdowns drawn as theirs
    // (the maintainer, 2026-12-03); the second's name its words, then its reading's for a screen reader: "Shown: power"
    row.innerHTML = '<div class="field src-head"><label></label><select></select></div>'
      + '<div class="field src-shown"><label></label><select></select></div><ol class="src-devs"></ol>';
    const [label, shownLabel] = row.querySelectorAll('label'), [sel, shownSel] = row.querySelectorAll('select'), ol = row.querySelector('ol');
    sel.id = 'src-' + metric; label.htmlFor = sel.id; label.textContent = word[0].toUpperCase() + word.slice(1);
    [['order', t('src.order')], ['mean', t('src.mean')]].forEach(([value, text]) => {
      const o = document.createElement('option'); o.value = value; o.textContent = text; sel.appendChild(o);
    });
    // the block drawn again with the choice: the focus put back on it, not dropped to the page's body
    sel.value = src.mode; sel.onchange = () => { Sensors.setSource(metric, { mode: sel.value }); const again = $('#src-' + metric); if (again) again.focus(); };
    shownSel.id = sel.id + '-shown'; shownLabel.htmlFor = shownSel.id; shownLabel.textContent = t('src.shown');
    shownSel.setAttribute('aria-label', t('src.shown') + ': ' + word);
    AVG_CHOICES.forEach(sec => {
      const o = document.createElement('option'); o.value = sec; o.textContent = sec ? t('src.avg', { s: sec }) : t('src.now'); shownSel.appendChild(o);
    });
    shownSel.value = Shown.chosen(metric);
    // the block as it is, the choice in it: noted as what it says, the next device event does not draw it again (review)
    shownSel.onchange = () => { settings.avg = { ...(settings.avg || {}), [metric]: +shownSel.value }; saveSettings(); renderSources.said = sourcesSaid(); showReadings(); };
    devs.forEach(({ key, label: name }, i) => {
      const li = document.createElement('li');
      li.innerHTML = '<span class="src-name"></span><span class="src-val"></span>';
      li.querySelector('.src-name').textContent = name;
      Object.assign(li.querySelector('.src-val').dataset, { metric, key });
      if (src.mode === 'order') [['up', t('src.up'), '↑', i - 1], ['down', t('src.down'), '↓', i + 1]].forEach(([dir, words, arrow, to]) => {
        const b = document.createElement('button'); b.type = 'button'; b.className = 'btn src-move'; b.textContent = arrow;
        b.setAttribute('aria-label', words + ': ' + name); b.disabled = to < 0 || to >= devs.length; b.dataset.move = metric + ':' + key + ':' + dir;
        b.onclick = () => {
          const keys = devs.map(x => x.key); [keys[i], keys[to]] = [keys[to], keys[i]];
          // devices not here now keep their places after these
          Sensors.setSource(metric, { order: [...keys, ...src.order.filter(k => !keys.includes(k))] });
          const again = document.querySelector('[data-move="' + b.dataset.move + '"]');
          if (again) (again.disabled ? again.parentElement.querySelector('.src-move:not([disabled])') || again : again).focus();
        };
        li.appendChild(b);
      });
      ol.appendChild(li);
    });
    list.appendChild(row);
  });
  showReadings(); fitSources();
}
// In a ride, on a reading's plate: each device's own where two or more give it, [name, value], in the member's order
// (Sensors.ranked) -- a device fallen silent or reconnecting keeps its place with a dash, so that the order never
// changes under the eye; it used to leave the line, the others moving up (the maintainer, 2026-12-05)
function sourcesOf(metric, now = performance.now()) {
  const devs = Sensors.ranked(metric);
  if (devs.length < 2) return [];
  const names = shortNames(devs.map(d => d.name));
  return devs.map((d, i) => { const v = Shown.of(metric, metric + '|' + devKey(d), Sensors.own(metric, d, now), now); return [names[i], v != null ? Math.round(v) : '—']; });
}
// devices' names as short as a plate needs: each its first words, as many as tell it from the others -- "KICKR" and
// "Assioma" for "KICKR CORE 5D9A" and "Assioma Duo 23456", "Polar H10" and "Polar Verity" for two of one maker; a
// serial number after a colon ("HRM-Pro:123456") is a word of its own. Two of one model, told apart by their serials
// alone, keep their maker and what follows the words they share -- "Polar 8A1B2C3D" and "Polar 9C2D3E4F": whole, both
// read "Polar H..." where a phone's plate cuts them short (review, 2026-12-05)
function shortNames(names) {
  const words = names.map(n => String(n).split(/[\s:]+/).filter(Boolean));
  return words.map((w, i) => {
    if (!w.length) return t('dev.unnamed'); // a name of blanks or colons alone: its row named, not empty
    for (let k = 1; k < w.length; k++) {
      const head = w.slice(0, k).join(' ');
      if (words.every((o, j) => j === i || o.slice(0, k).join(' ') !== head)) return head;
    }
    const shared = Math.max(0, ...words.map((o, j) => { let c = 0; while (j !== i && c < w.length && o[c] === w[c]) c++; return c; }));
    return shared > 1 && shared < w.length ? [w[0], ...w.slice(shared)].join(' ') : w.join(' ');
  });
}
// The search for the remembered devices not connected (Sensors.missing), wherever the member is: the menu, the pause
// and under the ride's figures -- the menu and the pause say which devices and how the search finds them: the ones the
// page keeps trying come in by themselves while the chooser searches, the others are chosen in it (auto-connect off,
// or a browser that lists no devices for the site)
function findWords(away) {
  const names = away.map(s => s.name || t('dev.unnamed')).join(', ');
  if (window.desktop) return t('dev.findApp', { names }); // the app searches by itself: no word of a browser there
  return away.every(s => Sensors.devs.some(d => d.dev.id === s.id)) ? t('dev.findWhat', { names }) : t('dev.findPick', { names });
}
function showFind(box, what, away) {
  $(box).classList.toggle('hidden', !away.length); $(box).style.visibility = '';
  const words = away.length ? findWords(away) : '';
  if (away.length && $(what).textContent !== words) $(what).textContent = words; // each second: written only as it changes
}
function renderFind() {
  if (!$('#hudFind')) return; // a page without the trainer's own (the tests' blank one)
  const away = Sensors.missing(performance.now(), true); // the ones the page keeps trying: a ride's and its pause's
  // the menu's box, every remembered device not connected, from the moment the devices are listed, not 8 s later under
  // the member's finger -- a tap meant for the box below it opened the chooser (review, 2026-12-04); its words turn red
  // once one the page keeps trying has had those 8 s
  showFind('#findBox', '#findWhat', Sensors.missing(Infinity));
  $('#findWhat').classList.toggle('warn', away.length > 0);
  $('#hudFind').classList.toggle('hidden', !away.length);
  // the pause's box, under its buttons, in the room it took as the pause opened (pauseFind): the card stands in the
  // screen's middle, and a box coming or going, or its words growing, moved its buttons -- 49 px, a second tap on the
  // search landing on Resume or Leave without saving (review, 2026-12-04). In it, each second, the devices still out --
  // a device's news first (btSay) --, and the search gone once none is
  if ($('#pauseM').classList.contains('hidden')) { showFind('#pauseFind', '#pauseFindWhat', away); return; }
  if ($('#pauseFind').classList.contains('hidden')) return;
  const out = Sensors.missing(Infinity, true), said = $('#pauseFindWhat');
  $('#btnFindPause').style.visibility = out.length ? '' : 'hidden';
  if (!out.length || performance.now() < pauseNewsUntil) return;
  const words = findWords(out);
  if (said.textContent !== words) said.textContent = words;
  said.classList.add('warn');
}
// the pause as it opens, shown: every device the page keeps trying and has not connected now, its 8 s over or not --
// the member stopped to look --, its words a warning again, and the box's room kept until the pause closes
function pauseFind() {
  const box = $('#pauseFind'), said = $('#pauseFindWhat'); if (!said) return;
  box.style.height = ''; $('#btnFindPause').style.visibility = ''; said.classList.add('warn'); pauseNewsUntil = 0;
  showFind('#pauseFind', '#pauseFindWhat', Sensors.missing(Infinity, true));
  if (!box.classList.contains('hidden')) box.style.height = box.offsetHeight + 'px';
}
// A power meter's calibration from a window of its own (the maintainer, 2026-12-16: pressed, it said how it went in the
// devices' hint, out of sight under the list, and nothing seemed to happen): what to do, Start, how it goes, how it
// went -- the result kept on the meter's card too. The window opens from the card's Calibrate, and by itself for a meter
// ticked so (settings.zeroOnConnect, its devKey, kept with the account) each time it connects: a connection the member
// or the page made, not its waking from sleep -- a meter sleeps when its cranks stop. In a ride it does not open, the
// rider pedalling and a zero set then wrong: said on the screen, it waits on the pause. A ride started with the window
// open closes it; a calibration under way goes on, and how it went is said on the screen.
const Calib = {
  // last: each meter's last calibration on the visit, by its devKey -- connected anew, a meter is a new device, and its
  // card lost the line (review, 2026-12-16)
  d: null, got: null, back: null, unsaid: [], sayT: 0, last: {},
  // the member in the menu or on a ride's results, the window free to open there by itself -- a meter that connected
  // on the results was offered nowhere --, or a ride being built from either, the phase kept until its countdown:
  // Again builds the next ride from the results (review, 2026-12-16)
  stopped() { return (phase === 'menu' || phase === 'done') && $('#loading').classList.contains('hidden'); },
  building() { return (phase === 'menu' || phase === 'done') && !$('#loading').classList.contains('hidden'); },
  inRide() { return phase === 'race' || phase === 'countdown'; },
  // said on the screen in a ride, once the countdown's digits are gone, kept to be read whole (js/hud.js toast): said as
  // the countdown began, a race's own words (its bib) took their place a moment after, and on a phone held upright
  // they ran over the digits (review, 2026-12-16). News that comes while a ride is built waits for it; back in the
  // menu, the meter's card says it
  say(words, warn) { if (this.inRide() || this.building()) { this.unsaid.push([words, warn]); this.sayNext(); } },
  sayNext() {
    clearTimeout(this.sayT);
    if (!this.unsaid.length) return;
    if (!this.inRide() && !this.building()) { this.unsaid = []; return; }
    if (!this.inRide() || $('#hud').classList.contains('counting')) { this.sayT = setTimeout(() => this.sayNext(), 500); return; }
    toast(this.unsaid.map(([words]) => words).join(' '), this.unsaid.some(([, warn]) => warn) ? 8 : 6, true); this.unsaid = [];
  },
  // the names ticked, as a list of names whatever the account's copy holds: the settings come back as any JSON, and
  // anything else broke the devices' list (review, 2026-12-16)
  names() { return Array.isArray(settings.zeroOnConnect) ? settings.zeroOnConnect.filter(n => typeof n === 'string') : []; },
  wanted(d) { return this.names().some(n => sameName(n, devKey(d))); },
  want(d, on) {
    const others = this.names().filter(n => !sameName(n, devKey(d)));
    settings.zeroOnConnect = on ? [...others, devKey(d)] : others; saveSettings();
    if (on) d.zeroAsked = true; // ticked by the member here: this connection is not offered as well
    else { d.zeroAsk = false; renderPauseZero(); } // unticked: offered no more, on the pause neither (review, 2026-12-16)
  },
  // a meter's first connection on this visit, offered once (zeroAsked)
  linked(d) {
    if (d.zeroAsked || !d.zero || !this.wanted(d)) return;
    d.zeroAsked = true; d.zeroAsk = true; renderPauseZero();
    if (this.stopped()) { if (!this.d) this.open(d); } else this.say(t('zero.later', { name: d.name }), false);
  },
  // the account's copy of the settings come: a meter that connected before it, ticked there, offered now (review,
  // 2026-12-16: ticked in the app, it was not offered on the web, whose own copy was older)
  recheck() { Sensors.devs.forEach(d => { if (d.linkedOnce && d.status === 'online') this.linked(d); }); },
  // from: the button that opened it, where the focus goes back as it closes
  open(d, from) {
    this.d = d; this.got = null; this.back = from ? { key: devKey(d), list: from.closest('#devList, #pauseZero') } : null; d.zeroShown = true;
    this.was = document.activeElement; // where the focus was, for a window that opened by itself
    $('#zeroWhat').textContent = ''; // its words said anew, the same ones too, as it opens again
    $('#zeroM').classList.remove('hidden'); this.render(); $('#btnZeroGo').focus();
  },
  // the window as its meter stands: ready, measuring, how this window's calibration went, or the meter not connected
  render() {
    const d = this.d; if (!d) return;
    const online = !!d.zero && d.status === 'online';
    const [words, warn] = d.zeroing ? [t('zero.doing', { name: d.name }), false] : this.got ? zeroWords(d, this.got) : online ? [t('zero.ready'), false] : [t('zero.offline', { name: d.name }), true];
    $('#zeroTitle').textContent = t('zero.title', { name: d.name });
    const said = $('#zeroWhat'); if (said.textContent !== words) said.textContent = words; said.classList.toggle('warn', warn);
    const go = $('#btnZeroGo'); go.textContent = this.got ? t('zero.again') : t('zero.start'); go.disabled = !!d.zeroing || !online;
  },
  async run() {
    const d = this.d; if (!d || d.zeroing || !d.zero) return;
    // the focus on Close while Start is dead, and back on it -- Calibrate again -- with the result: Start took it to the
    // page as it went dead, out of the window (review, 2026-12-16)
    const held = document.activeElement === $('#btnZeroGo');
    if (held) $('#btnZeroClose').focus();
    this.got = null; d.zeroing = true; renderDevs(); this.render();
    const got = await d.setZero();
    d.zeroing = false; soundEvent(got.why ? 'zeroFailed' : 'zeroDone');
    this.keep(d, got);
    if (this.d === d) {
      this.got = got; this.render();
      if (held && [$('#btnZeroClose'), document.body].includes(document.activeElement) && !$('#btnZeroGo').disabled) $('#btnZeroGo').focus();
      return;
    }
    // the window closed meanwhile -- a ride started --: how it went said on the screen
    if (got.why !== 'gone') this.say(...zeroWords(d, got));
  },
  // how a calibration went, kept on the meter's card; one done is offered on the pause no more
  keep(d, got) {
    if (got.why !== 'gone') {
      d.zeroed = { ...got, at: Date.now() }; if (!got.why) d.zeroAsk = false;
      this.last[nameKey(devKey(d))] = d.zeroed;
    }
    renderDevs(); renderPauseZero();
  },
  // next: another meter waiting opens its window as this one closes -- not as a ride starts, when it opened over the
  // ride (review, 2026-12-16)
  close(next = true) {
    const back = this.back, key = this.d && devKey(this.d), was = this.was;
    $('#zeroM').classList.add('hidden'); this.d = null; this.got = null; this.back = null; this.was = null;
    // the focus back on the button that opened it, drawn anew meanwhile; else where it was before a window that opened
    // by itself, or on the pause's Resume -- its offer gone once calibrated, the focus fell to the page (review,
    // 2026-12-16)
    const again = back && back.list && [...back.list.querySelectorAll('[data-zero]')].find(b => b.dataset.zero === key);
    if (again) again.focus();
    else if (was && was.isConnected && was.offsetParent !== null && !$('#zeroM').contains(was)) was.focus();
    else if (!$('#pauseM').classList.contains('hidden')) $('#btnResume').focus();
    // another meter ticked so that connected while this window was open: its own window next -- it was offered on the
    // pause alone (review, 2026-12-16)
    const waiting = next && this.stopped() && Sensors.devs.find(x => x.zeroAsk && !x.zeroShown && x.zero && x.status === 'online');
    if (waiting) this.open(waiting);
  },
};
// how a calibration went, in words and whether they warn
const zeroWords = (d, got) => got.why === 'gone' ? [t('zero.gone', { name: d.name }), true]
  : got.why === 'unknown' ? [t('zero.unknown', { name: d.name }), true]
  : got.why === 'failed' ? [t('zero.failed', { name: d.name }), true]
  : got.why === 'silent' ? [t('zero.silent', { name: d.name }), true]
  : got.why ? [t('zero.refused', { name: d.name }) + ' ' + whyWords(got.msg), true]
  : [got.offset == null ? t('zero.done', { name: d.name }) : t('zero.doneAt', { name: d.name, v: got.offset }), false];
// a meter's last calibration on this visit, on its card: when, and its offset or that it failed -- the 24-hour clock
const zeroAt = at => new Date(at).toLocaleTimeString(LANG, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
function zeroCard(d) {
  if (d.zeroing) return [t('zero.cardDoing'), false];
  const z = d.zeroed || Calib.last[nameKey(devKey(d))]; if (!z) return null;
  if (z.why) return [t('zero.cardFailed', { time: zeroAt(z.at) }), true];
  return [z.offset == null ? t('zero.cardDone', { time: zeroAt(z.at) }) : t('zero.cardDoneAt', { time: zeroAt(z.at), v: z.offset }), false];
}
// the pause's offer: each meter ticked to be calibrated as it connects that is not calibrated since it did
function renderPauseZero() {
  const box = $('#pauseZero'); if (!box) return;
  const due = Sensors.devs.filter(d => d.zeroAsk && d.zero && d.status === 'online');
  box.replaceChildren(...due.map(d => {
    const b = document.createElement('button'); b.className = 'btn'; b.type = 'button'; b.textContent = t('zero.pause', { name: d.name });
    b.dataset.zero = devKey(d); b.onclick = () => Calib.open(d, b); return b;
  }));
  box.classList.toggle('hidden', !due.length);
}
function renderDevs() {
  const ul = $('#devList'); if (!ul) return; ul.innerHTML = '';
  Sensors.devs.forEach(d => {
    const li = document.createElement('li'); li.className = 'dev';
    const tags = ROLE_NAMES.filter(r => d.roles.has(r[0])).map(r => '<span class="tag on">' + r[1] + '</span>').join('') + (d.ergRange ? '<span class="tag on">ERG</span>' : '') + (d.roles.has('trainer') && !d.ctrl && d.status === 'online' ? '<span class="tag">' + t('dev.noCtrlTag') + '</span>' : '') || '<span class="tag">' + t('dev.detecting') + '</span>';
    li.innerHTML = '<div><b></b><br><small></small><span class="dev-vals"></span><div class="tags">' + tags + '</div></div>';
    li.querySelector('.dev-vals').dataset.key = devKey(d);
    li.querySelector('b').textContent = d.label(); li.querySelector('small').textContent = d.status === 'online' ? t('dev.online') : d.status === 'reconnecting' ? (d.err ? (window.desktop ? t('dev.reconnectingWhyApp', { msg: d.err }) : t('dev.reconnectingWhy', { msg: d.err })) : t('dev.reconnecting')) : t('dev.connecting');
    const btn = document.createElement('button'); btn.className = 'btn'; btn.type = 'button'; btn.textContent = t('dev.disconnect'); btn.onclick = () => Sensors.remove(d);
    btn.setAttribute('aria-label', t('dev.disconnect') + ': ' + d.label()); // which device, for a screen reader: the words first
    // a power meter that sets its zero when asked: Calibrate beside Disconnect, as a remembered device's two buttons are
    if (d.zero && d.status === 'online') {
      const both = document.createElement('div'), zero = document.createElement('button'); both.className = 'devBtns stack';
      zero.className = 'btn'; zero.type = 'button'; zero.textContent = t('dev.zero'); zero.disabled = !!d.zeroing; zero.onclick = () => Calib.open(d, zero);
      zero.setAttribute('aria-label', t('dev.zero') + ': ' + d.label()); zero.dataset.zero = devKey(d);
      both.append(zero, btn); li.appendChild(both);
    } else li.appendChild(btn);
    // a meter that sets its zero: its last calibration under its tags, and across the card the box that offers one
    // each time it connects -- kept while it sleeps, its cranks still, so nothing under them moves (review, 2026-12-16)
    if (d.zeroable) {
      const said = zeroCard(d);
      if (said) { const line = document.createElement('small'); line.className = 'zero-said' + (said[1] ? ' warn' : ''); line.textContent = said[0]; li.firstElementChild.appendChild(line); }
      const ask = document.createElement('label'), box = document.createElement('input'), words = document.createElement('span');
      ask.className = 'chk zero-ask'; box.type = 'checkbox'; box.checked = Calib.wanted(d); box.onchange = () => Calib.want(d, box.checked);
      box.setAttribute('aria-label', t('zero.ask') + ': ' + d.label()); words.textContent = t('zero.ask');
      ask.append(box, words); li.appendChild(ask);
    }
    ul.appendChild(li);
  });
  // remembered devices not connected now: one press connects one, Forget drops it -- an ANT+ sensor under the name it
  // connects by, its kind told by the tags of its readings, as a connected device's are, unlit (review, 2026-12-05)
  const saved = (name, connect, forget, roles = []) => {
    const li = document.createElement('li'); li.className = 'dev saved';
    const tags = ROLE_NAMES.filter(r => roles.includes(r[0])).map(r => '<span class="tag">' + r[1] + '</span>').join('');
    li.innerHTML = '<div><b></b><br><small></small>' + (tags && '<div class="tags">' + tags + '</div>') + '</div><div class="devBtns stack"></div>';
    li.querySelector('b').textContent = name; li.querySelector('small').textContent = t('dev.notConnected');
    [[t('dev.connectSaved'), connect], [t('dev.forget'), forget]].forEach(([label, act]) => {
      const btn = document.createElement('button'); btn.className = 'btn'; btn.type = 'button'; btn.textContent = label; btn.onclick = act;
      btn.setAttribute('aria-label', label + ': ' + name);
      li.querySelector('.devBtns').appendChild(btn);
    });
    ul.appendChild(li);
  };
  const off = s => !Sensors.devs.some(d => d.dev.id === s.id || sameName(d.dev.name, s.name));
  Sensors.saved.filter(off).forEach(s => saved('Bluetooth: ' + (s.name || t('dev.unnamed')), () => Sensors.reopen(s), () => Sensors.forget(s)));
  Ant.saved.filter(off).forEach(s => saved(antName(s.number, s.maker), () => Ant.reopen(s), () => Ant.forget(s), ANT_KINDS[s.type].roles));
  renderSources();
  // a browser without Bluetooth or USB for sites has nothing to connect, by hand or on its own: no box to tick
  const auto = $('#btAuto'); if (auto) { auto.checked = Sensors.auto; auto.closest('label').classList.toggle('hidden', !Sensors.supported() && !Ant.supported()); }
}
// set, not declared: a name the browser has taken is no error so
Object.assign(window, {
  AVG_CHOICES, BLEDev, Calib, ErgMatch, METRICS, READING_UNIT, RR_QUEUE, Sensors, Shown, Trainer, ZERO_WAIT_MS, aPower, aPulse, btFirstHint,
  btHint, btSay, errWords, isIOS, pauseFind, readingText, renderDevs, renderPauseZero, renderSources, showNoRR, showReadings, sourcesOf, whyWords
});
}
