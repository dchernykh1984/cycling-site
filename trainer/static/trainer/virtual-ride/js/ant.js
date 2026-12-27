'use strict';
/* ---------------- ANT+ sensors through a USB stick (WebUSB): heart rate, power, speed, cadence and gears, listened to; a power meter asked for its zero ---------------- */
// The sticks Garmin's Dynastream makes, USB2 and USB-m, and the clones that call themselves theirs -- the maintainer's
// Magene stick does (2026-12-05). The oldest stick, a serial chip inside, is no device a page may open.
const ANT_STICKS = [{ vendorId: 0x0fcf, productId: 0x1008 }, { vendorId: 0x0fcf, productId: 0x1009 }];
// every ANT+ sensor's network key, and its radio's 2457 MHz
const ANT_NETWORK_KEY = [0xB9, 0xA5, 0x21, 0xFB, 0xBD, 0x72, 0xC3, 0x45];
const ANT_RF = 57;
const ANT_ANSWER_MS = 1000; // how long the stick may take to answer a command
// a sensor not heard this long is out of reach: asleep, off the chest, the stick pulled out
const ANT_SILENT_MS = 5000;
// a power meter's same page over and over for so long: its pedals stand still
const ANT_STILL_MS = 3000;
const ANT_LONGEST = 40; // bytes in the longest message a stick sends: a longer length is no message's
// Reads kept waiting on the stick, each answered with one message. With one alone a ride drawn slowly took one message a
// frame, 15 a second where its sensors sent 32: they queued, and a shift showed seconds late (the maintainer, 2026-12-24)
const ANT_READS = 16;
const ANT_REMEMBERED = 8; // sensors remembered for a rider, as their Bluetooth devices are
const ANT_COUNT_SPAN = 65536; // where an ANT+ sensor's 16-bit counts of turns start again
// A power meter's zero over ANT+ (the Bicycle Power profile, rev. 5.1, 14): its calibration page, the request, and the
// two answers. ANT_ZERO_AGAIN_MS: how long a meter that heard the request may say nothing before it is asked again, and
// how long the stick may wait for the meter to speak, to send it the request
const ANT_ZERO_PAGE = 0x01, ANT_ZERO_ASK = 0xAA, ANT_ZERO_DONE = 0xAC, ANT_ZERO_FAILED = 0xAF, ANT_ZERO_AGAIN_MS = 10000;
// how the zero went: the offset the meter found, a signed 16-bit value; a 0 names none, as over Bluetooth
const antZero = b => b[1] === ANT_ZERO_DONE ? { offset: (antWord(b, 6) << 16 >> 16) || null } : { why: 'failed' };
// The stick's message to one sensor, the sensor's id in it, on channel 1: in the scan channel 0 only listens. How it
// went comes as the channel's event, not as an answer to the command: heard by the sensor, or not
const ANT_TELL = 0x5E, ANT_TELL_CHANNEL = 1, ANT_EVENT = 1, ANT_HEARD = 5, ANT_UNHEARD = 6;
// a 16-bit value of a sensor's page, low byte first
const antWord = (b, i) => b[i] | b[i + 1] << 8;
// The makers of sensors by the id their pages carry (the FIT SDK's manufacturer ids): a sensor is named by its maker
// once it says it; one not here keeps its number alone
const ANT_MAKERS = {
  1: 'Garmin', 6: 'SRM', 7: 'Quarq', 9: 'Saris', 23: 'Suunto', 32: 'Wahoo', 41: 'Shimano', 48: 'Pioneer', 51: '4iiii',
  60: 'Rotor', 69: 'Stages', 70: 'Sigma', 86: 'Elite', 89: 'Tacx', 95: 'Stryd', 107: 'Magene', 123: 'Polar', 263: 'Favero'
};
// a maker's id on a strap's or a speed or cadence sensor's page 2, and on the common page 80 every power meter sends
const antMakerOnPage2 = b => (b[0] & 0x7F) === 2 ? b[1] : null;
const antMakerOnPage80 = b => b[0] === 0x50 ? antWord(b, 4) : null;
// The kinds of sensor the page reads, by their ANT+ device type: the word for one, the readings it gives once heard (a
// power meter's cadence once it sends one), the lines of readings its row in the chooser keeps -- a meter's cadence a
// dash until it comes, the row never growing a line (review, 2026-12-05) --, how a sensor of it reads its bytes,
// where it says its maker (none on the combined sensor's page), and whether it sets its zero when asked
const ANT_KINDS = {
  120: { word: () => t('ant.kindHR'), roles: ['hr'], shows: ['hr'], read: (d, b, now) => d.beatFrom(b, now), maker: antMakerOnPage2 },
  11: { word: () => t('ant.kindPower'), roles: ['power'], shows: ['power', 'cadence'], read: (d, b, now) => d.powerFrom(b, now), maker: antMakerOnPage80, zeroes: true },
  // the combined sensor's page has no page number: the crank's time and count, then the wheel's
  121: {
    word: () => t('ant.kindSC'), roles: ['speed', 'cadence'], shows: ['speed', 'cadence'], maker: () => null,
    read: (d, b, now) => { d.crankFrom(antWord(b, 2), antWord(b, 0), now); d.wheelFrom(antWord(b, 6), antWord(b, 4), now, ANT_COUNT_SPAN); }
  },
  123: { word: () => t('ant.kindSpeed'), roles: ['speed'], shows: ['speed'], read: (d, b, now) => d.wheelFrom(antWord(b, 6), antWord(b, 4), now, ANT_COUNT_SPAN), maker: antMakerOnPage2 },
  122: { word: () => t('ant.kindCadence'), roles: ['cadence'], shows: ['cadence'], read: (d, b, now) => d.crankFrom(antWord(b, 6), antWord(b, 4), now), maker: antMakerOnPage2 },
  // An electronic groupset's shifter, the ANT+ Shifting profile's (the maintainer's LTWOO ER9, 2026-12-11; SRAM's,
  // Campagnolo's and Wheeltop's too -- Shimano's Di2 keeps a network of its own, not read): the gear it is in, said in
  // place of readings. Asleep between shifts it falls silent and keeps its gear (`quiet`); it names no maker of its own --
  // the ER9 says Garmin's -- and goes by its number
  34: { word: () => t('ant.kindShift'), roles: ['gear'], shows: [], read: (d, b) => d.gearFrom(b), maker: () => null, quiet: true, says: d => gearText(d.gear) }
};
// A sensor's name in the devices' list, its protocol first as a Bluetooth device's is (the maintainer, 2026-12-05:
// "Bluetooth: ..." and "ANT+: ..."), then its maker where it said it and the number every stick hears it by -- the same in
// every language
const antName = (number, maker) => 'ANT+: ' + (ANT_MAKERS[maker] ? ANT_MAKERS[maker] + ' ' : '') + number;
const isAntStick = dev => ANT_STICKS.some(s => s.vendorId === dev.vendorId && s.productId === dev.productId);
// a message to the stick: its sync byte, length, id and bytes, then the XOR of them all
function antMessage(id, bytes) {
  const m = [0xA4, bytes.length, id, ...bytes];
  return new Uint8Array([...m, m.reduce((x, b) => x ^ b, 0)]);
}
// The whole messages in what the stick sent, [id, bytes], and what is left of one not whole yet, for the next read;
// bytes that make no message are passed over to the next sync byte
function antMessages(buf) {
  const found = []; let i = 0;
  while (i < buf.length) {
    if (buf[i] !== 0xA4 || (i + 1 < buf.length && buf[i + 1] > ANT_LONGEST)) { i++; continue; }
    if (i + 1 >= buf.length || i + 4 + buf[i + 1] > buf.length) break;
    const end = i + 4 + buf[i + 1];
    if (buf.slice(i, end).reduce((x, b) => x ^ b, 0) !== 0) { i++; continue; } // its XOR with its own makes 0
    found.push([buf[i + 2], buf.slice(i + 3, end - 1)]);
    i = end;
  }
  return { found, rest: buf.slice(i) };
}
// An ANT+ sensor as a ride takes its readings: shaped as a Bluetooth device (BLEDev), its id the kind and the number
// every stick hears it by -- the same in every browser, the key its place in the member's order goes by (devKey).
// Its name is that number; a strap with Bluetooth too is listed in both choosers, each way the member's to connect
// (the maintainer, 2026-12-05)
class AntDev extends BLEDev {
  constructor(type, number, maker) {
    super({ id: 'ant:' + type + ':' + number });
    this.type = type; this.number = number; this.maker = maker; this.name = antName(number, maker);
  }
  label() { return this.name; } // its protocol in its name already
  // a power meter sets its zero when asked (setZero), as a Bluetooth one with a control point does, while it is heard
  get zeroable() { return !!ANT_KINDS[this.type].zeroes; }
  get zero() { return this.zeroable && this.status === 'online' && !!Ant.usb; }
  // Heard and in the devices' list for the first time since the member or the page connected it, not as it wakes: a
  // meter ticked so is offered its calibration (BLEDev.connect)
  linked() { if (this.status === 'online' && !this.linkedOnce) { this.linkedOnce = true; Calib.linked(this); } }
  // its eight bytes, heard now
  hear(b, now) {
    this.heardAt = now;
    if (this.status !== 'online') {
      // its kind's readings once it is heard, as a Bluetooth device's once it connects: a remembered meter not there
      // made the ride one on power at 0 W, its other sensors unused (review, 2026-12-05)
      ANT_KINDS[this.type].roles.forEach(r => this.roles.add(r));
      const back = this.status === 'reconnecting'; this.status = 'online'; this.offSince = null;
      if (Sensors.devs.includes(this)) {
        if (back) { btSay(t('dev.back', { name: this.name })); if (phase === 'race') soundEvent('back'); } // heard too (audio/sound.js)
        Sensors.changed(); this.linked();
      }
    }
    ANT_KINDS[this.type].read(this, b, now);
    const maker = ANT_KINDS[this.type].maker(b);
    if (ANT_MAKERS[maker] && maker !== this.maker) { this.maker = maker; this.name = antName(this.number, maker); Ant.named(this); }
  }
  // A strap's page: the pulse it counts, and its beats' count and time (1/1024 s). A new beat gives the RR interval
  // before it: from the time of the one before it that page 4 carries, else from the last page when it was the beat
  // just before -- a beat the stick missed leaves no interval rather than a wrong one
  beatFrom(b, now) {
    if (!aPulse(b[7])) return; // no heart's pulse: a page that is not the pulse's, its beats not read either
    const count = b[6], time = antWord(b, 4);
    this.hrV = b[7]; this.at.h = now;
    if (this.hrV > 0 && this.hrFrom == null) this.hrFrom = now;
    if (this.beat && count !== this.beat.count) {
      const before = (b[0] & 0x7F) === 4 ? antWord(b, 2) : ((count - this.beat.count) & 0xFF) === 1 ? this.beat.time : null;
      if (before != null) {
        this.rrAt = now; this.rrQ.push(Math.round(((time - before) & 0xFFFF) * 1000 / 1024));
        if (this.rrQ.length > RR_QUEUE) this.rrQ.splice(0, this.rrQ.length - RR_QUEUE);
      }
    }
    this.beat = { count, time };
  }
  // the standard power-only page (0x10), which every power meter sends: the power, and the cadence where it counts one
  // (0xFF where it does not); its calibration page, how a zero asked for went; its other pages carry torque
  powerFrom(b, now) {
    if (b[0] === ANT_ZERO_PAGE && (b[1] === ANT_ZERO_DONE || b[1] === ANT_ZERO_FAILED)) this.zeroHeard(b, now);
    if (b[0] !== 0x10 || !aPower(antWord(b, 6))) return; // no rider's watts: the cadence beside them is not read either
    // Its pedals still, a meter goes on sending its last page whole, the count of its readings (byte 1) with it: the last
    // watts of a rider off the bike were shown and ridden on (the maintainer, 2026-12-27)
    const page = b.join(); if (page !== this.powerPage) { this.powerPage = page; this.powerNewAt = now; }
    const still = now - this.powerNewAt > ANT_STILL_MS;
    this.powerV = still ? 0 : antWord(b, 6); this.at.p = now;
    if (b[3] !== 0xFF) { this.role('cadence'); this.crankRpm = still ? 0 : b[3]; this.at.c = now; }
  }
  // The meter's word of a zero: the one asked for here, or one asked of it by a bike computer or by its own pedals, which
  // every display near hears -- on the meter's card too (the maintainer, 2026-12-24). A meter says it over and over for
  // some seconds, few of them heard: the same word within ANT_ZERO_AGAIN_MS of the last is that one still
  zeroHeard(b, now) {
    const word = b[1] + ':' + antWord(b, 6), again = this.zeroWord && this.zeroWord.word === word && now - this.zeroWord.at < ANT_ZERO_AGAIN_MS;
    this.zeroWord = { word, at: now };
    if (this.zeroEnds) this.zeroSaid(b);
    else if (!again && Sensors.devs.includes(this)) Calib.keep(this, antZero(b));
  }
  // A shifter's page 1, as the maintainer's ER9 sends it (captured 2026-12-11) and the ANT+ Shifting profile gives it to
  // Garmin's Connect IQ: byte 3 the gear it is in -- the front's index in its top three bits (7 unknown), the rear's in
  // its low five (31 unknown) --, byte 4 how many there are, the same way. An index counts from 0, from the smallest
  // chainring and the largest sprocket, as the trainer's gears do from 1; a gear new to a connected shifter is ridden
  gearFrom(b) {
    if ((b[0] & 0x7F) !== 1) return;
    const f = b[3] >> 5, r = b[3] & 0x1F, nf = b[4] >> 5, nr = b[4] & 0x1F;
    this.gear = { f: f === 7 ? null : f + 1, r: r === 31 ? null : r + 1, nf: nf || null, nr: nr || null };
    this.tellGear();
  }
  // its gear ridden once it is connected and the gear is new to it: as it connects, and as it shifts
  tellGear() {
    const key = this.gear && [this.gear.f, this.gear.r, this.gear.nf, this.gear.nr].join();
    if (key && Sensors.devs.includes(this) && key !== this.applied) { this.applied = key; rideGear(this.gear); }
  }
  // Silent for ANT_SILENT_MS: out of reach, said in a ride as a Bluetooth device's lost link is. Its last counts and
  // beat let go too, as a Bluetooth device's are as its link drops: their times are 16-bit, 64 s round, and a page after
  // a longer silence read against them made a wheel turn at 400 km/h (review, 2026-12-05)
  hush(now) {
    this.status = 'reconnecting'; this.offSince = now; this.pw = this.pc = this.beat = null;
    if (Sensors.devs.includes(this)) { if (phase === 'race') { toast(t('dev.lost', { name: this.name }), 3.5); soundEvent('lost'); } Sensors.changed(); }
  }
  // The meter's zero set, with BLEDev.setZero's answers. The request is sent again each second until the meter has heard
  // it, and after ANT_ZERO_AGAIN_MS without an answer: the profile asks a display for that, and a meter to take the
  // same request twice. A stick that would not send it is a refusal, in its words, not a silent meter
  async setZero(wait = ZERO_WAIT_MS) {
    // the meter's page, null as its link goes, false once the wait is over
    const answer = new Promise(resolve => { this.zeroSaid = resolve; }), timer = setTimeout(() => this.zeroSaid(false), wait);
    this.zeroEnds = () => this.zeroSaid(null);
    let said, reached = false, refused = null;
    while (said === undefined) {
      let heard = false;
      const sent = Ant.tell(this, [ANT_ZERO_PAGE, ANT_ZERO_ASK, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
        .then(got => { heard = got; reached = reached || got; refused = null; }, e => { if (!reached) refused = e; });
      said = await Promise.race([answer, sent]);
      if (said === undefined) said = await Promise.race([answer, new Promise(resolve => { setTimeout(resolve, heard ? ANT_ZERO_AGAIN_MS : ANT_ANSWER_MS); })]);
    }
    clearTimeout(timer); this.zeroEnds = null;
    if (!said) return said === null ? { why: 'gone' } : refused ? { why: 'refused', msg: errWords(refused) } : { why: 'silent' };
    return antZero(said);
  }
  // disconnected by the member: the stick let go once nothing needs it, after the list has let the sensor go
  disconnect() { this.manual = true; if (this.zeroEnds) this.zeroEnds(); queueMicrotask(() => Ant.release()); }
  wakeUp() {}
  // no link to lose and connect again, as the page coming back looks for on every device: a sensor gone quiet is hushed
  onDisc() {}
}
// The stick: opened by the member's tap, or with the page where the browser lets the site open it already; it then
// listens all the time (ANT's receive scan mode) to every sensor near, the member's and others', and each sensor heard
// is listed in the page's window, the member's ones passed to the ride
const Ant = {
  usb: null, opening: null, buf: new Uint8Array(0), waits: [],
  heard: new Map(), // every sensor heard while the stick was open, by its id: what the window lists
  saved: [], // the member's sensors once connected, { id, type, number, maker }, the newest first, at most eight
  note: null, // why the stick is not listening, said in the window: it would not open, or it was pulled out
  supported() { return !!(navigator.usb && navigator.usb.requestDevice); },
  // the rider's sensors, once the site says who rides (Sensors.start): each rider's apart, as their Bluetooth devices
  start() {
    const kept = store.get(Sensors.key('antDevices'), []), early = this.saved;
    this.saved = (Array.isArray(kept) ? kept : []).filter(s => s && ANT_KINDS[s.type] && Number.isInteger(s.number) && s.id === 'ant:' + s.type + ':' + s.number).slice(0, ANT_REMEMBERED);
    this.saved.forEach(s => { if (!ANT_MAKERS[s.maker]) delete s.maker; });
    early.slice().reverse().forEach(s => this.keep(s)); // connected before the site said who rides: this rider's
    this.autoConnect();
  },
  // a sensor kept, the newest first: in the browser once the site has said who rides, for that rider (Sensors.known)
  keep(s) {
    this.saved = [s, ...this.saved.filter(x => x.id !== s.id)].slice(0, ANT_REMEMBERED);
    if (Sensors.known) store.set(Sensors.key('antDevices'), this.saved);
    Sensors.toAccount();
  },
  // the account's sensors this browser does not know yet, remembered after its own (Sensors.fromAccount): whether any came
  fromAccount(kept) {
    const fresh = kept.filter(s => s && ANT_KINDS[s.type] && Number.isInteger(s.number) && s.id === 'ant:' + s.type + ':' + s.number && !this.saved.some(x => x.id === s.id));
    if (!fresh.length) return false;
    this.saved = [...this.saved, ...fresh.map(({ id, type, number, maker }) => (ANT_MAKERS[maker] ? { id, type, number, maker } : { id, type, number }))].slice(0, ANT_REMEMBERED);
    store.set(Sensors.key('antDevices'), this.saved);
    return true;
  },
  // "Connect automatically" on: the remembered sensors, through a stick the browser lets the site open without asking
  async autoConnect() {
    if (!Sensors.auto || !this.saved.length || !this.supported()) return;
    if (await this.open(false)) this.saved.forEach(s => this.want(s));
  },
  // "Connect via ANT+" (the maintainer, 2026-12-06: a button of its own beside Bluetooth's): the stick -- through the
  // browser's chooser of sticks the first time, at once after that --, then the sensors it hears, in the chooser
  async choose() {
    if (!(await this.open(true))) return;
    $('#antM').classList.remove('hidden'); renderAnt();
  },
  closeChooser() { $('#antM').classList.add('hidden'); this.release(); },
  // a sensor that said its maker: named by it, in the list and among the remembered ones
  named(d) {
    const s = this.saved.find(x => x.id === d.dev.id);
    if (s) { s.maker = d.maker; if (Sensors.known) store.set(Sensors.key('antDevices'), this.saved); Sensors.toAccount(); }
    if (Sensors.devs.includes(d)) Sensors.changed();
  },
  // a sensor put in the devices, by the member or the page: what its last connection there left is let go
  join(d) {
    d.manual = false; d.rrQ = []; d.applied = null; d.linkedOnce = d.zeroAsked = d.zeroAsk = d.zeroShown = false;
    Sensors.devs.push(d); Sensors.left.delete(d.dev.id);
  },
  // a sensor the member chose in the chooser: in the devices, remembered
  connect(d) {
    this.join(d);
    const s = { id: d.dev.id, type: d.type, number: d.number }; if (d.maker) s.maker = d.maker;
    this.keep(s); Sensors.changed(); d.tellGear(); d.linked();
  },
  // a remembered sensor, in the devices: connecting until the stick hears it
  want(s) {
    if (Sensors.devs.some(d => d.dev.id === s.id)) return;
    // the one heard already, else a new one: in the chooser once it is heard, as every sensor is (review, 2026-12-05)
    const d = this.heard.get(s.id) || new AntDev(s.type, s.number, s.maker);
    this.join(d); Sensors.changed(); d.tellGear(); d.linked();
  },
  // a remembered sensor's Connect, in the devices' list
  async reopen(s) { if (await this.open(true)) this.want(s); },
  forget(s) { this.saved = this.saved.filter(x => x.id !== s.id); if (Sensors.known) store.set(Sensors.key('antDevices'), this.saved); Sensors.forgetGives(s.id); Sensors.changed(); Sensors.toAccount(); },
  // The stick open and listening: true once it is. `ask`: a tap's, which may open the browser's chooser of sticks the
  // first time; with the page, only a stick the site was given before
  open(ask) {
    if (this.usb) return Promise.resolve(true);
    if (!this.opening) this.opening = this.find(ask).finally(() => { this.opening = null; });
    return this.opening;
  },
  async find(ask) {
    await this.closing; // a stick let go a moment ago: the browser refuses to open it until it has closed
    let dev = null;
    try { dev = (await navigator.usb.getDevices()).find(isAntStick) || null; } catch (e) {}
    if (!dev && ask) {
      try { dev = await navigator.usb.requestDevice({ filters: ANT_STICKS }); } catch (e) {
        // the chooser closed with no stick chosen, empty where there is none: what it takes is said then (the maintainer,
        // 2026-12-26: a phone may have ANT+ of its own, which no page reaches)
        if (e.name === 'NotFoundError') btSay(window.desktop ? t('ant.notChosenApp') : t('ant.notChosen'), false, 8);
        else this.failed(e);
        return false;
      }
    }
    if (!dev) return false;
    try {
      await this.listen(dev);
      // a stick chosen after all: the words on none chosen are over (review)
      if ([t('ant.notChosen'), t('ant.notChosenApp')].includes($('#btHint').textContent)) btFirstHint();
      return true;
    } catch (e) {
      this.usb = null; this.waits.forEach(w => w.done(e)); try { await dev.close(); } catch (x) {}
      this.failed(e); return false;
    }
  },
  failed(e) {
    console.warn('[trainer] the ANT+ stick did not open: ' + errWords(e));
    this.note = t('ant.stickFailed') + ' ' + whyWords(errWords(e)); btSay(this.note, true);
    if (!$('#antM').classList.contains('hidden')) renderAnt(); // said in the window too, which covers the menu's words
  },
  // the stick reset and told to listen on channel 0 to any device on the ANT+ network, each message with the device
  // it came from (extended messages: the command the stick knows for them, else the newer one)
  async listen(dev) {
    await dev.open();
    if (dev.configuration === null) await dev.selectConfiguration(1);
    await dev.claimInterface(0);
    const eps = dev.configuration.interfaces[0].alternate.endpoints;
    this.epIn = eps.find(e => e.direction === 'in').endpointNumber; this.epOut = eps.find(e => e.direction === 'out').endpointNumber;
    this.usb = dev; this.buf = new Uint8Array(0);
    for (let i = 0; i < ANT_READS; i++) this.read(dev); // answered in the order they were asked, as USB does
    await this.command(0x4A, [0x00], 0x6F).catch(() => {}); // a reset, answered by its start-up message; some never answer
    await this.command(0x46, [0x00, ...ANT_NETWORK_KEY]);
    await this.command(0x42, [0x00, 0x00, 0x00]); // channel 0, receiving, on network 0
    await this.command(0x51, [0x00, 0, 0, 0, 0]); // any device number, type and transmission type
    await this.command(0x45, [0x00, ANT_RF]);
    try { await this.command(0x66, [0x00, 0x01]); } catch (e) { await this.command(0x6E, [0x00, 0x80]); }
    await this.command(0x5B, [0x00]); // the receive scan mode: listening all the time
    this.note = null;
    if (!this.ticker) this.ticker = setInterval(() => this.check(performance.now()), 1000);
  },
  // A command, done once the stick answers it: its response (0x40) with code 0, or the message `answer`
  command(id, bytes, answer = 0x40, ms = ANT_ANSWER_MS) {
    return new Promise((resolve, reject) => {
      const late = Object.assign(new Error('the ANT+ stick did not answer 0x' + id.toString(16)), { late: true });
      const wait = { id, answer }, timer = setTimeout(() => wait.done(late), ms);
      wait.done = (err, how) => { clearTimeout(timer); this.waits = this.waits.filter(w => w !== wait); if (err) reject(err); else resolve(how); };
      this.waits.push(wait);
      this.usb.transferOut(this.epOut, antMessage(id, bytes)).catch(e => wait.done(e));
    });
  },
  // Eight bytes sent to one sensor, acknowledged, the stick listening on: true once the sensor has heard them, false when
  // it has not. The stick sends them as the sensor next speaks, which may be seconds on: one that said nothing
  // meanwhile has not heard them, no fault of the stick's
  async tell(d, bytes) {
    const from = performance.now();
    try {
      return await this.command(ANT_TELL, [ANT_TELL_CHANNEL, ...d.channelId, ...bytes], 0x40, ANT_ZERO_AGAIN_MS);
    } catch (e) { if (e.late && d.heardAt < from) return false; throw e; }
  },
  async read(dev) {
    while (this.usb === dev) {
      let r;
      try { r = await dev.transferIn(this.epIn, 64); } catch (e) { if (this.usb === dev) this.lost(e); return; }
      if (r.status === 'stall') { try { await dev.clearHalt('in', this.epIn); } catch (e) {} continue; }
      if (!r.data || !r.data.byteLength) continue;
      const got = new Uint8Array(r.data.buffer, r.data.byteOffset, r.data.byteLength), buf = new Uint8Array(this.buf.length + got.length);
      buf.set(this.buf); buf.set(got, this.buf.length);
      const { found, rest } = antMessages(buf); this.buf = rest;
      found.forEach(([id, p]) => this.onMessage(id, p));
    }
  },
  onMessage(id, p) {
    if (id === 0x4E || id === 0x4F) { this.onData(p); return; } // a broadcast, or one sent acknowledged
    if (id === 0x40 && p[1] === ANT_EVENT && (p[2] === ANT_HEARD || p[2] === ANT_UNHEARD)) this.waits.filter(w => w.id === ANT_TELL).forEach(w => w.done(null, p[2] === ANT_HEARD));
    this.waits.filter(w => w.answer === id && (id !== 0x40 || p[1] === w.id))
      .forEach(w => w.done(id === 0x40 && p[2] !== 0 ? new Error('the ANT+ stick answered 0x' + w.id.toString(16) + ' with 0x' + p[2].toString(16)) : null));
  },
  // a sensor's eight bytes, the device it came from after them (flag 0x80): its number, the top four bits of which
  // are in the transmission type, its kind and that type
  onData(p) {
    if (p.length < 14 || !(p[9] & 0x80)) return;
    const type = p[12] & 0x7F;
    if (!ANT_KINDS[type]) return;
    const number = (p[13] & 0xF0) << 12 | p[11] << 8 | p[10], id = 'ant:' + type + ':' + number;
    // the sensor heard before, one of the ride's waiting to be heard (want), or a new one
    const d = this.heard.get(id) || Sensors.devs.find(x => x instanceof AntDev && x.dev.id === id) || new AntDev(type, number);
    if (!this.heard.has(id)) this.heard.set(id, d);
    d.channelId = p.slice(10, 14); // as the stick is to send to it (tell)
    d.hear(p.slice(1, 9), performance.now());
  },
  // each second: a sensor silent ANT_SILENT_MS is out of reach -- a shifter asleep only once the stick is gone, its
  // silence between shifts being its way (2026-12-11: the ER9 slept 30 s), a meter setting its zero only once that is
  // over, for it may send nothing meanwhile; the chooser's readings
  check(now) {
    this.heard.forEach(d => { if (d.status === 'online' && !d.zeroing && !(ANT_KINDS[d.type].quiet && this.usb) && now - d.heardAt > ANT_SILENT_MS) d.hush(now); });
    if (!$('#antM').classList.contains('hidden')) renderAnt();
  },
  // the stick pulled out, or taken from the page: its sensors fall silent, and come back as it is plugged in again
  lost(e) {
    console.warn('[trainer] the ANT+ stick went: ' + errWords(e));
    this.usb = null; this.waits.forEach(w => w.done(e)); this.note = t('ant.stickGone');
    this.heard.forEach(d => { if (d.zeroEnds) d.zeroEnds(); });
    if (Sensors.devs.some(d => d instanceof AntDev)) btSay(this.note, true);
    if (!$('#antM').classList.contains('hidden')) renderAnt(); // said in the chooser too, which covers the menu's words
  },
  // a sensor of the ride's on the stick, or the chooser open: the stick kept, and listened to again as it is plugged in
  needed() { return Sensors.devs.some(d => d instanceof AntDev) || !$('#antM').classList.contains('hidden'); },
  // the stick let go once nothing needs it, for another program to use
  release() {
    if (!this.usb || this.needed()) return;
    const dev = this.usb, out = this.epOut; this.usb = null; this.heard.clear(); $('#antList').innerHTML = '';
    this.closing = dev.transferOut(out, antMessage(0x4A, [0x00])).catch(() => {}).then(() => dev.releaseInterface(0)).catch(() => {}).then(() => dev.close()).catch(() => {});
  }
};
// A stick plugged in: listened to again while the ride has sensors on it or the chooser is open, no tap needed; else,
// with "Connect automatically" on, the remembered sensors connect through it, as through a stick in as the page opened
// (review, 2026-12-05)
if (navigator.usb && navigator.usb.addEventListener) navigator.usb.addEventListener('connect', e => {
  if (!isAntStick(e.device)) return;
  if (Ant.needed()) Ant.open(false); else Ant.autoConnect();
});
// The chooser's list: every sensor the stick has heard, in the order heard -- a row never moves as more come --, each
// with its kind, its name and its readings, and Connect, or Disconnect once connected. Above the rows, in the list's
// own room: listening while no sensor is heard, and why the stick does not listen while it does not
function renderAnt() {
  const ul = $('#antList'), now = performance.now(), wait = $('#antWait'), words = Ant.usb ? t('ant.listening') : Ant.note || '';
  if (wait.textContent !== words) wait.textContent = words;
  wait.classList.toggle('warn', !Ant.usb); wait.classList.toggle('hidden', !words || (Ant.heard.size > 0 && !!Ant.usb));
  Ant.heard.forEach((d, id) => {
    let li = ul.querySelector('[data-id="' + id + '"]');
    if (!li) {
      li = document.createElement('li'); li.className = 'dev'; li.dataset.id = id;
      li.innerHTML = '<div><b></b><br><small></small><span class="dev-vals"></span></div><button class="btn" type="button"></button>';
      li.querySelector('b').textContent = ANT_KINDS[d.type].word();
      li.querySelector('button').onclick = () => { if (Sensors.devs.includes(d)) Sensors.remove(d); else Ant.connect(d); renderAnt(); };
      ul.appendChild(li);
    }
    const small = li.querySelector('small'), btn = li.querySelector('button'), label = Sensors.devs.includes(d) ? t('dev.disconnect') : t('dev.connectSaved');
    if (small.textContent !== d.name) small.textContent = d.name; // its maker's name once it says it
    if (btn.getAttribute('aria-label') !== label + ': ' + d.name) { btn.textContent = label; btn.setAttribute('aria-label', label + ': ' + d.name); }
    // its readings a line each, a dash while it is silent: a row keeps its lines as readings come and go (review,
    // 2026-12-05: a row under one that fell silent moved up)
    const kind = ANT_KINDS[d.type], vals = li.querySelector('.dev-vals'), said = kind.says ? kind.says(d) : Object.keys(METRICS).filter(m => kind.shows.includes(m))
      .map(m => { const v = Sensors.own(m, d, now); return v != null ? readingText(m, v) : '— ' + READING_UNIT[m](); }).join('\n');
    if (vals.textContent !== said) vals.textContent = said;
  });
}
