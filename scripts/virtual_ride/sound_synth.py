"""The virtual ride's sounds it makes itself (tmp/tasks.txt task 25): what is noise in nature -- wind, leaves, fizz,
drips, a dragon's wings and fire, a volcano's rumble, a windmill's sails, ice cracking, a sea monster's splash, a land
one's landing -- and a kids' map's chimes, made from seeded noise so that every build gives the same file. The site's
own work (CC0).

Each maker returns float32 samples at RATE, shaped (n, 2) for a bed heard all round, (n,) for a thing heard where it
stands (the page pans it). scripts/virtual_ride/sounds.py writes them out with the recordings.
"""

import numpy as np
from scipy import signal

RATE = 44100


def _rng(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


def _noise(rng: np.random.Generator, n: int, colour: str = "white") -> np.ndarray:
    """Noise of n samples, unit spread: white, pink (1/f) or brown (1/f^2)."""
    white = rng.standard_normal(n)
    if colour == "white":
        return white
    f = np.fft.rfftfreq(n, 1 / RATE)
    f[0] = f[1]
    spec = np.fft.rfft(white) / (np.sqrt(f) if colour == "pink" else f)
    out = np.fft.irfft(spec, n)
    return out / (np.std(out) or 1)


def _band(x: np.ndarray, lo: float | None, hi: float | None, order: int = 2) -> np.ndarray:
    if lo and hi:
        sos = signal.butter(order, [lo, hi], "bandpass", fs=RATE, output="sos")
    elif lo:
        sos = signal.butter(order, lo, "highpass", fs=RATE, output="sos")
    else:
        sos = signal.butter(order, hi, "lowpass", fs=RATE, output="sos")
    return signal.sosfilt(sos, x, axis=0)


def _envelope(rng: np.random.Generator, n: int, every_s: float, lo: float, hi: float) -> np.ndarray:
    """A slow random envelope: a value between lo and hi every every_s seconds, smoothly joined."""
    k = int(n / (every_s * RATE)) + 4
    pts = rng.uniform(lo, hi, k)
    x = np.arange(n) / (every_s * RATE)
    i = np.floor(x).astype(int)
    t = x - i
    t = t * t * (3 - 2 * t)
    return pts[i] * (1 - t) + pts[i + 1] * t


def _gusts(rng: np.random.Generator, n: int, lo: float) -> np.ndarray:
    """Gusts at no one pace: noise smoothed into swells of eight seconds and more with quicker ones over them, between
    lo and 1 -- an envelope of a value every so many seconds swells at that pace, and a wind's did as surf does."""
    k = int(n / RATE * 20) + 8  # twenty values a second, smoothed and then spread over the samples
    slow = signal.sosfiltfilt(signal.butter(2, 0.12, "low", fs=20, output="sos"), rng.standard_normal(k))
    quick = signal.sosfiltfilt(signal.butter(2, 0.45, "low", fs=20, output="sos"), rng.standard_normal(k))
    g = slow / (np.std(slow) or 1) + 0.5 * quick / (np.std(quick) or 1)
    g = (g - g.min()) / ((g.max() - g.min()) or 1)
    return lo + (1 - lo) * np.interp(np.arange(n) / RATE * 20, np.arange(k), g)


def _pan(mono: np.ndarray, pan: float) -> np.ndarray:
    """Equal-power: -1 left, 1 right."""
    a = (pan + 1) * np.pi / 4
    return np.stack([mono * np.cos(a), mono * np.sin(a)], axis=1)


def _add(out: np.ndarray, at: int, sound: np.ndarray) -> None:
    end = min(len(out), at + len(sound))
    if at < end:
        out[at:end] += sound[: end - at]


def _reverb(x: np.ndarray, rng: np.random.Generator, seconds: float, wet: float, lowpass: float = 6000) -> np.ndarray:
    """A plain room: each channel convolved with its own decaying noise."""
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    out = np.empty_like(x)
    for ch in range(x.shape[1]):
        ir = _band(rng.standard_normal(n), None, lowpass) * np.exp(-6.9 * t / seconds)
        ir /= np.sqrt(np.sum(ir**2)) or 1
        out[:, ch] = x[:, ch] * (1 - wet) + signal.fftconvolve(x[:, ch], ir)[: len(x)] * wet
    return out


def _grains(rng: np.random.Generator, n: int, rate: np.ndarray, lengths_ms: tuple, lo: float, hi: float) -> np.ndarray:
    """Many tiny bursts of noise -- a leaf's tick, a bubble's pop -- as dense as rate (per second) says, sample by
    sample: impulses of random size convolved with a few short decaying kernels."""
    p = np.clip(rate / RATE, 0, 1)
    hits = rng.random(n) < p
    amps = np.where(hits, rng.lognormal(0, 0.6, n), 0.0)
    out = np.zeros(n)
    kernels = 6
    which = rng.integers(0, kernels, n)
    for k in range(kernels):
        length = int(rng.uniform(*lengths_ms) / 1000 * RATE) + 8
        t = np.arange(length) / length
        kern = _band(rng.standard_normal(length), lo, hi) * np.exp(-5 * t)
        out += signal.fftconvolve(np.where(which == k, amps, 0.0), kern)[:n]
    return out


def _norm(x: np.ndarray, peak: float = 0.9) -> np.ndarray:
    return (x / (np.max(np.abs(x)) or 1) * peak).astype(np.float32)


def wind(seed: int, seconds: float = 40, strength: float = 1.0, whistle: float = 0.0, sand: float = 0.0) -> np.ndarray:
    """Wind in the open, gusting: a low roar and a hiss that rise with each gust, the two ears a little apart; a cold
    wind's whistle round edges, a desert's sand grains. Its gusts keep no pace (_gusts) and never fall near
    silence: swelling every 4.5 s from almost nothing, 18 dB up and down where the sea's own surf moves 6, the wind
    was heard as surf (the maintainer, 2026-12-19)."""
    rng = _rng(seed)
    n = int(seconds * RATE)
    gust = _gusts(rng, n, 0.35)
    out = np.zeros((n, 2))
    for ch in range(2):
        g = gust * _envelope(rng, n, 1.7, 0.9, 1.1)
        roar = _band(_noise(rng, n, "brown"), 50, 380)
        hiss = _band(_noise(rng, n, "pink"), 380, 2600)
        out[:, ch] = roar * (0.5 + 0.5 * g) + hiss * g * 0.55 * strength
        if whistle:
            # a narrow band drifting with the gusts, done a block at a time
            pink = _noise(rng, n, "pink")
            block, y, zi = 4096, np.zeros(n), None
            centre = 700 + 600 * _envelope(rng, n, 6, 0, 1)
            for a in range(0, n, block):
                c = float(centre[a])
                sos = signal.butter(2, [c * 0.94, c * 1.06], "bandpass", fs=RATE, output="sos")
                if zi is None:
                    zi = signal.sosfilt_zi(sos) * 0
                y[a : a + block], zi = signal.sosfilt(sos, pink[a : a + block], zi=zi)
            out[:, ch] += y / (np.std(y) or 1) * g**2 * 0.35 * whistle
        if sand:
            out[:, ch] += _grains(rng, n, 900 * g**2 * sand, (1, 4), 3000, 12000) * 0.08
    return _norm(out, 0.8)


def leaves(seed: int, seconds: float = 30, density: float = 1.0, dry: float = 0.0) -> np.ndarray:
    """Leaves in the wind: a rustle of countless small ticks, thicker with each gust, over a soft hiss; dry, a
    bamboo's or a reed's: fewer and sharper. Its gusts keep no pace and never fall near silence, as the wind's
    (_gusts): swelling every 3 s from almost nothing, 18 dB up and down, the trees by the road were heard as surf
    (the maintainer, 2026-12-21)."""
    rng = _rng(seed)
    n = int(seconds * RATE)
    gust = _gusts(rng, n, 0.55)
    out = np.zeros((n, 2))
    for ch in range(2):
        g = gust * _envelope(rng, n, 1.1, 0.9, 1.1)
        ticks = _grains(rng, n, 320 * density * g**2, (2, 14 if not dry else 6), 1500, 9000)
        hiss = _band(_noise(rng, n, "pink"), 1800, 8000) * g * 0.25
        out[:, ch] = ticks + hiss
    return _norm(out, 0.8)


def fizz(seed: int, seconds: float = 25) -> np.ndarray:
    """A pond of lemonade: bubbles rising and popping, a fine crackle and now and then a bigger pop."""
    rng = _rng(seed)
    n = int(seconds * RATE)
    out = np.zeros((n, 2))
    for ch in range(2):
        swell = _envelope(rng, n, 2.0, 0.6, 1.0)
        out[:, ch] = _grains(rng, n, 1400 * swell, (0.6, 3), 3500, 14000)
    t = np.arange(int(0.02 * RATE)) / RATE
    for _ in range(int(seconds * 5)):
        f0 = rng.uniform(1200, 2600)
        pop = np.sin(2 * np.pi * f0 * (1 + 8 * t) * t) * np.exp(-t / 0.004) * rng.uniform(0.2, 0.6)
        _add(out, int(rng.uniform(0, n)), _pan(pop, rng.uniform(-0.8, 0.8)))
    return _norm(_band(out, 1500, 15000), 0.8)


def drips(seed: int, seconds: float = 40) -> np.ndarray:
    """A cave: water dripping here and there, each drop's plink rising as it falls into a pool, in a long echo, over
    the cave's low breath."""
    rng = _rng(seed)
    n = int(seconds * RATE)
    out = np.zeros((n, 2))
    t = np.arange(int(0.12 * RATE)) / RATE
    at = 0.0
    while at < seconds:
        at += rng.exponential(0.9)
        f0 = rng.uniform(650, 1700)
        phase = 2 * np.pi * np.cumsum(f0 * (1 + 1.4 * np.minimum(t / 0.015, 1))) / RATE
        drop = np.sin(phase) * np.exp(-t / 0.03) * rng.uniform(0.2, 1.0)
        _add(out, int(at * RATE), _pan(drop, rng.uniform(-0.9, 0.9)))
    out = _reverb(out, rng, 2.2, 0.55, 5000)
    for ch in range(2):
        out[:, ch] += _band(_noise(rng, n, "brown"), 30, 160) * 0.05
    return _norm(out, 0.8)


def chimes(seed: int, seconds: float = 30) -> np.ndarray:
    """A kids' sweet land's sparkle: small bells of a five-note scale, now one, now a few, left and right."""
    rng = _rng(seed)
    n = int(seconds * RATE)
    out = np.zeros((n, 2))
    scale = [0, 2, 4, 7, 9, 12, 14, 16, 19, 21]
    t = np.arange(int(3.5 * RATE)) / RATE
    at = 0.0
    while at < seconds:
        at += rng.exponential(0.9)
        f0 = 1046.5 * 2 ** (scale[rng.integers(len(scale))] / 12) * rng.uniform(0.998, 1.002)
        bell = sum(
            a * np.sin(2 * np.pi * f0 * r * t) * np.exp(-t / d)
            for r, a, d in ((1, 1, 1.6), (2.756, 0.45, 0.8), (5.404, 0.22, 0.4), (8.933, 0.1, 0.2))
        )
        bell *= np.minimum(t / 0.002, 1) * rng.uniform(0.15, 0.5)
        _add(out, int(at * RATE), _pan(bell, rng.uniform(-0.85, 0.85)))
    return _norm(_reverb(out, rng, 1.6, 0.35, 9000), 0.7)


def flap(
    seed: int,
    seconds: float = 0.7,
    low: float = 70,
    high: float = 420,
    attack: float = 0.07,
    thump: float = 0.0,
    flutter_hz: float = 26,
) -> np.ndarray:
    """A wing's downstroke: a deep whoosh with the flutter of its skin, its loudest `attack` seconds in; mono, played
    for that loudest to come mid-way down a wing drawn (desktop/page/sounds.js beatsDue), never as a loop of a beat of
    its own -- a dragon's loop of wings beat out of step with the wings drawn (the maintainer, 2026-12-19). A quick
    wing's is quick to rise: a butterfly's, played at half pace on Thumbelina's, came at the bottom of its stroke. A
    great wing's (thump) pushes the air down with a deep thud under it, its skin fluttering slower: a dragon's was
    "a little more than an eagle's" (the maintainer, 2026-12-19)."""
    rng = _rng(seed)
    m = int(seconds * RATE)
    t = np.arange(m) / RATE
    a = attack
    shape = (t / a) * np.exp(1 - t / a)
    body = _band(rng.standard_normal(m), low, high) * shape
    skin = 0.5 + 0.5 * np.sign(np.sin(2 * np.pi * flutter_hz * t))
    flutter = _band(rng.standard_normal(m), 300, 1400) * shape * skin * 0.25
    out = body + flutter
    if thump:
        # the thud gliding down from 55 to 35 Hz, swelling with the stroke a little after the whoosh and dying away
        hz = 55 - 20 * np.minimum(1, t / 0.4)
        k = t / (attack * 1.2)
        out = out + thump * np.max(np.abs(out)) * np.sin(2 * np.pi * np.cumsum(hz) / RATE) * k * np.exp(1 - k)
    return _norm(out, 0.85)


def fire(seed: int, seconds: float = 2.9) -> np.ndarray:
    """A dragon's fire: a roar rising over a third of a second, its flame's turbulence and crackle, falling away over
    as long at its end (js/fairy.js FAIRY_FIRE_ON_S); mono."""
    rng = _rng(seed)
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    env = np.minimum(1, np.minimum(t / 0.3, (seconds - t) / 0.35)).clip(0, 1)
    flutter = 1 + 0.35 * _band(rng.standard_normal(n), None, 18) / 0.08
    roar = _band(_noise(rng, n, "pink"), 120, 2200) * flutter.clip(0.3, 2)
    low = _band(_noise(rng, n, "brown"), 30, 160) * 0.8
    crackle = _grains(rng, n, np.full(n, 45.0), (1, 6), 1200, 7000) * 0.6
    return _norm((roar + low + crackle) * env, 0.9)


def rumble(seed: int, seconds: float = 40) -> np.ndarray:
    """A volcano: a deep rumble swelling and settling, and now and then a boom from inside; mono."""
    rng = _rng(seed)
    n = int(seconds * RATE)
    out = _band(_noise(rng, n, "brown"), 18, 110) * _envelope(rng, n, 6, 0.35, 1.0)
    t = np.arange(int(2 * RATE)) / RATE
    at = rng.uniform(2, 8)
    while at < seconds:
        f0 = rng.uniform(32, 55)
        boom = (
            (np.sin(2 * np.pi * f0 * t) + 0.6 * _band(rng.standard_normal(len(t)), None, 220))
            * np.exp(-t / 0.6)
            * rng.uniform(1.2, 2.2)
        )
        _add(out, int(at * RATE), boom)
        at += rng.uniform(6, 15)
    return _norm(out, 0.9)


def _boom(t: np.ndarray, rng: np.random.Generator, high: float, low: float, decay: float) -> np.ndarray:
    """A great weight coming down: a tone gliding from high to low Hz and dying away over decay seconds, rough with a
    low noise; its first overtones with it, for a phone's speaker that has nothing under 200 Hz."""
    phase = 2 * np.pi * np.cumsum(low + (high - low) * np.exp(-t / 0.18)) / RATE
    tone = np.sin(phase) + 0.45 * np.sin(2 * phase) + 0.3 * np.sin(4 * phase)
    rough = _band(rng.standard_normal(len(t)), 30, 260)
    return (tone + 0.8 * rough / (np.std(rough) or 1)) * np.exp(-t / decay) * np.minimum(1, t / 0.012)


def splash(seed: int, seconds: float = 5, boom: float = 1.0, swell: float = 0.0) -> np.ndarray:
    """A body as large as a house falling into the sea, or, with a swell (seconds of water heaving before it breaks),
    bursting out of it: the blow, the water thrown up and falling back, its drops raining for seconds after; mono."""
    rng = _rng(seed)
    n = int(seconds * RATE)
    t = np.arange(n) / RATE - swell
    after = np.maximum(t, 0)
    turbulent = _envelope(rng, n, 0.09, 0.55, 1.0) * _envelope(rng, n, 0.4, 0.7, 1.0)
    crown = np.where(
        t < 0, np.exp(3.2 * t / (swell or 1)), np.exp(-after / 1.1) + 0.5 * np.exp(-(((t - 1.7) / 0.8) ** 2))
    )
    water = _band(_noise(rng, n, "pink"), 180, 5500) * crown * turbulent
    heave = _band(_noise(rng, n, "brown"), 45, 320) * np.where(t < 0, crown, np.exp(-after / 0.9))
    rain = _grains(rng, n, 1500 * np.exp(-(((t - 2.0) / 1.3) ** 2)) * (t > 0.3), (2, 9), 900, 8000)
    out = water + 0.6 * heave + 0.16 * rain / (np.std(rain) or 1) * np.exp(-(((t - 2.0) / 1.6) ** 2))
    at = int(swell * RATE)
    out[at:] += boom * 1.4 * _boom(t[at:], rng, 85, 34, 0.55)
    return _norm(out * np.minimum(1, (seconds - swell - t) / 0.8), 0.9)


def thud(seed: int, seconds: float = 1.6, stones: float = 0.5) -> np.ndarray:
    """A beast of many tons landing on dry ground: the blow and the earth's shake after it, stones and clods rattling
    down for a while; mono."""
    rng = _rng(seed)
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    earth = _band(_noise(rng, n, "brown"), 40, 420) * np.exp(-t / 0.35) * np.minimum(1, t / 0.02)
    fall = np.exp(-(((t - 0.35 * seconds) / (0.3 * seconds)) ** 2))
    clods = _grains(rng, n, 130 * fall, (4, 26), 220, 2600)
    out = _boom(t, rng, 78, 30, 0.42) + 0.9 * earth + 0.35 * stones * clods / (np.std(clods) or 1) * np.sqrt(fall)
    return _norm(out * np.minimum(1, (seconds - t) / 0.3), 0.9)


def blow(seed: int, seconds: float = 1.7) -> np.ndarray:
    """A whale's breath as it comes up: a burst of air and water out of a hollow body, falling away; mono."""
    rng = _rng(seed)
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    air = _band(_noise(rng, n, "pink"), 350, 6000)
    hollow = _band(_noise(rng, n), 190, 420, 4)
    out = (air / np.std(air) + 0.7 * hollow / np.std(hollow)) * np.minimum(1, t / 0.07) * np.exp(-t / 0.4)
    return _norm(out * np.minimum(1, (seconds - t) / 0.4), 0.9)


def sail(seed: int, seconds: float = 0.9) -> np.ndarray:
    """A windmill's sail sweeping past: a soft whoosh, its loudest halfway; mono, played as a sail drawn passes the
    bottom of its turn (desktop/page/sounds.js), each windmill turning at its own pace."""
    rng = _rng(seed)
    m = int(seconds * RATE)
    return _norm(_band(rng.standard_normal(m), 140, 900) * np.hanning(m), 0.8)


def creak(seed: int, seconds: float = 0.5) -> np.ndarray:
    """A windmill's wood creaking once a turn: stick and slip, a train of ticks some 40 a second, uneven, through the
    wood's ring; mono."""
    rng = _rng(seed)
    k = int(seconds * RATE)
    ticks = np.zeros(k)
    pos = np.cumsum(rng.uniform(RATE / 52, RATE / 36, 40)).astype(int)
    ticks[pos[pos < k]] = rng.uniform(0.5, 1, np.sum(pos < k))
    return _norm(_band(ticks, 350, 1600, 4) * np.hanning(k), 0.8)


def ice(seed: int) -> np.ndarray:
    """Ice cracking: a snap and the cold whistle that runs along a sheet of it, falling in pitch; mono."""
    rng = _rng(seed)
    n = int(1.2 * RATE)
    t = np.arange(n) / RATE
    out = _band(rng.standard_normal(n), 2000, None) * np.exp(-t / 0.004) * 0.8
    for _ in range(int(rng.integers(2, 4))):
        f0, f1, d = rng.uniform(2500, 4200), rng.uniform(300, 600), rng.uniform(0.18, 0.4)
        f = f1 + (f0 - f1) * np.exp(-t / (d / 3))
        pew = np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t / d) * rng.uniform(0.3, 0.7)
        _add(out, int(rng.uniform(0, 0.05) * RATE), pew)
    out += np.sin(2 * np.pi * 90 * t) * np.exp(-t / 0.12) * 0.3
    return _norm(_reverb(out[:, None], rng, 0.8, 0.3, 8000)[:, 0], 0.9)


def knocks(seed: int, seconds: float = 30) -> np.ndarray:
    """Bamboo in the wind: hollow stems knocking together now and then, left and right, over their leaves."""
    rng = _rng(seed)
    out = leaves(seed + 1, seconds, density=0.45, dry=1.0) * 0.6
    t = np.arange(int(0.15 * RATE)) / RATE
    at = 0.0
    while at < seconds:
        at += rng.exponential(1.4)
        f0 = rng.uniform(380, 900)
        knock = (
            (np.sin(2 * np.pi * f0 * t) + 0.5 * np.sin(2 * np.pi * f0 * 2.3 * t))
            * np.exp(-t / 0.035)
            * rng.uniform(0.3, 0.8)
        )
        pan = rng.uniform(-0.9, 0.9)
        _add(out, int(at * RATE), _pan(knock, pan))
        if rng.random() < 0.5:  # its neighbour knocks back
            _add(out, int((at + rng.uniform(0.08, 0.2)) * RATE), _pan(knock * 0.7, pan))
    return _norm(out, 0.8)


# ---- a ride's moments (the maintainer, 2026-12-19): quiet, short, soft at both ends, nothing shrill ----
def _bell(
    f0: float, seconds: float, decay: float, partials: tuple = ((1, 1.0), (2.0, 0.25), (3.0, 0.08))
) -> np.ndarray:
    t = np.arange(int(seconds * RATE)) / RATE
    tone = sum(a * np.sin(2 * np.pi * f0 * r * t) * np.exp(-t * r / decay) for r, a in partials)
    return tone * np.minimum(1, t / 0.006)  # no click as it starts


def _notes(notes: list[tuple[float, float, float, float]], seconds: float) -> np.ndarray:
    """Notes [(start s, Hz, decay s, gain)], one after another or together, in one mono sound."""
    out = np.zeros(int(seconds * RATE))
    for at, f0, decay, gain in notes:
        _add(out, int(at * RATE), _bell(f0, seconds - at, decay) * gain)
    return out


def moment(name: str) -> np.ndarray:
    """A ride's moment's sound, by its name in the page's table (audio/zones.js "events")."""
    c5, e5, g5, a5, b5, c6, e6, g6 = 523.25, 659.25, 783.99, 880.0, 987.77, 1046.5, 1318.5, 1568.0
    makers = {
        "beep": lambda: _notes([(0, a5, 0.06, 1)], 0.25),  # a countdown's second
        "go": lambda: _notes([(0, e6, 0.25, 1), (0, a5 * 2, 0.2, 0.4)], 0.7),  # the start: higher and longer
        "lap": lambda: _notes([(0, g5, 0.35, 1)], 0.9),  # a lap, a segment ridden
        "record": lambda: _notes(
            [(0, e5, 0.3, 0.8), (0.09, b5, 0.3, 0.8), (0.18, e6, 0.6, 1)], 1.4
        ),  # faster than ever
        "checkpoint": lambda: _notes([(0, a5, 0.25, 1)], 0.7),
        "finish": lambda: _notes(
            [(0, c5, 0.4, 0.8), (0.12, e5, 0.4, 0.8), (0.24, g5, 0.45, 0.8), (0.36, c6, 0.9, 1)], 2.2
        ),
        "step": lambda: _notes([(0, e5, 0.08, 1), (0.14, e5, 0.08, 1)], 0.45),  # a workout's next step
        "soon": lambda: _notes([(0, b5, 0.05, 0.7)], 0.2),  # its next step in ten seconds
        "star": lambda: _notes([(0, c6 * 2, 0.08, 0.6), (0.04, e6 * 2, 0.08, 0.6), (0.08, g6 * 2, 0.12, 0.7)], 0.45),
        "lost": lambda: _notes([(0, e5, 0.18, 1), (0.22, c5, 0.3, 1)], 0.8),  # a device away: falling
        "back": lambda: _notes([(0, c5, 0.18, 1), (0.22, g5, 0.3, 1)], 0.8),  # and back: rising
        "done": lambda: _notes([(0, g5, 0.25, 0.9), (0.12, c6, 0.45, 1)], 0.9),  # a calibration done
        "warn": lambda: _notes(
            [(0, 392.0, 0.25, 1), (0.24, 349.23, 0.35, 1)], 0.9
        ),  # and one that failed: low, falling
    }
    if name == "shutter":  # a snapshot: a camera's shutter, two small clicks and the thump between
        rng = _rng(31)
        out = np.zeros(int(0.18 * RATE))
        for at in (0.0, 0.07):
            k = int(0.012 * RATE)
            click = _band(rng.standard_normal(k), 1800, 6500) * np.exp(-np.arange(k) / (0.0025 * RATE))
            _add(out, int(at * RATE), click)
        t = np.arange(len(out)) / RATE
        out += np.sin(2 * np.pi * 140 * t) * np.exp(-t / 0.02) * 0.25
        return _norm(out, 0.8)
    return _norm(_band(makers[name](), None, 6000), 0.8)


def squelch(seed: int, seconds: float = 12) -> np.ndarray:
    """A snail crawling as a rider of a thumb's height hears it: slow wet squelches and the small pops of its slime;
    mono."""
    rng = _rng(seed)
    n = int(seconds * RATE)
    out = np.zeros(n)
    at = 0.0
    while at < seconds:
        m = int(rng.uniform(0.08, 0.22) * RATE)
        t = np.arange(m) / m
        blob = _band(rng.standard_normal(m), 140, 700) * np.sin(np.pi * t) ** 2 * rng.uniform(0.4, 1)
        _add(out, int(at * RATE), blob)
        k = int(0.03 * RATE)
        tk = np.arange(k) / RATE
        pop = np.sin(2 * np.pi * rng.uniform(280, 620) * tk) * np.exp(-tk / 0.008) * rng.uniform(0.2, 0.5)
        _add(out, int((at + m / RATE * rng.uniform(0.3, 0.9)) * RATE), pop)
        at += rng.uniform(0.4, 1.2)
    return _norm(out, 0.8)


# ---- a rider's own tyres (the maintainer, 2026-12-21) ----
# Each bike's tyre is a loop at the table's speed ("at"), which the desktop app plays faster or slower with the speed
# -- the road's grain and the knobs' beat come as much faster -- and louder (desktop/page/sounds.js tyreAt); its knobs'
# buzz is a loop of its own, falling faster than the rustle below that speed. Listened to in a table of speeds before it
# went in: a swell once a wheel's turn chuffed like a locomotive, a ringing slap each knob in a strong pattern hummed
# like a motor, puffs of noise at random crunched like snow -- none of them is here.
# circ: the wheel's round, m; hiss: the band of the road's grain under the tyre, Hz; rumble, grit: dB to the hiss;
# knobs: their pitch along the round, m, and either an even "hum" -- the air each squeezes out, its band in Hz, how
# sharp each pulse -- or a puff each ("slap" Hz, "ring" ms, the rows' heights); a knobs' "db" is the buzz's to the
# hiss, a bike's its loudness to a road bike's (TYRE_LUFS through its body and the ear's filters at the table's speed)
TYRE_LUFS = -30.0
TYRES: dict[str, dict] = {
    "road": {"circ": 2.105, "hiss": (600, 3500), "rumble": -18, "grit": -17, "db": 0},
    "aero": {"circ": 2.105, "hiss": (600, 3500), "rumble": -18, "grit": -17, "db": 1},
    "tt": {"circ": 2.096, "hiss": (600, 3500), "rumble": -17, "grit": -17, "db": 1.5},
    "gravel": {
        "circ": 2.215,
        "hiss": (500, 3000),
        "rumble": -14,
        "grit": -12,
        "db": 1,
        "knobs": {"pitch": 0.011, "slap": 1900, "ring": 0.5, "rows": [1.0, 0.8, 0.9], "db": -6},
    },
    "hybrid": {
        "circ": 2.18,
        "hiss": (450, 2700),
        "rumble": -13,
        "grit": -13,
        "db": 2,
        "knobs": {"pitch": 0.024, "slap": 1200, "ring": 0.8, "rows": [1.0, 0.75], "db": -4},
    },
    "mtb": {
        "circ": 2.288,
        "hiss": (400, 2400),
        "rumble": -12,
        "grit": -12,
        "db": 5,
        "knobs": {"pitch": 0.042, "hum": (700, 3500), "sharp": 4, "db": -3},
    },
    "fs": {
        "circ": 2.32,
        "hiss": (380, 2200),
        "rumble": -12,
        "grit": -13,
        "db": 6,
        "knobs": {"pitch": 0.055, "hum": (550, 3000), "sharp": 4, "db": -2},
    },
}


def _hp(f: np.ndarray, fc: float, order: int = 2) -> np.ndarray:
    x = (f / fc) ** order
    return x / np.sqrt(1 + x * x)


def _lp(f: np.ndarray, fc: float, order: int = 2) -> np.ndarray:
    return 1 / np.sqrt(1 + (f / fc) ** (2 * order))


def _periodic(rng: np.random.Generator, n: int, shape) -> np.ndarray:
    """Noise exactly n samples round -- it loops with no seam --, its spectrum shaped as shape(f) says; unit spread."""
    f = np.fft.rfftfreq(n, 1 / RATE)
    spec = shape(f) * np.exp(1j * rng.uniform(0, 2 * np.pi, len(f)))
    spec[0] = 0
    x = np.fft.irfft(spec, n)
    return x / (np.std(x) or 1)


def _circular(sos: np.ndarray, x: np.ndarray) -> np.ndarray:
    """A filter on a loop: run twice round and the second kept, so that the loop's end meets its start."""
    return signal.sosfilt(sos, np.concatenate([x, x]), axis=0)[len(x) :]


def _puff(rng: np.random.Generator, slap: float, ring_ms: float) -> np.ndarray:
    """One small knob on the road: a puff of noise as it squashes and snaps out -- a ringing tone under it hummed like
    a motor."""
    n = int(RATE * ring_ms / 1000 * 7)
    t = np.arange(n) / RATE
    x = rng.standard_normal(n) * np.exp(-t / (ring_ms / 1000)) * (1 - np.exp(-t / 0.00015))  # met, not struck
    x = signal.sosfilt(signal.butter(2, [slap / 2.5, min(slap * 2.5, 15000)], "bandpass", fs=RATE, output="sos"), x)
    return x / (np.max(np.abs(x)) or 1)


def _puffs(rng: np.random.Generator, n: int, rev: float, circ: float, p: dict) -> np.ndarray:
    """A wheel's small knobs (a gravel or a city tyre's), each of its own height, each pass a little apart."""
    knobs = max(1, round(circ / p["pitch"]))
    revs = max(1, round(n / rev))
    gap = n / (revs * knobs)  # whole turns in the loop: it joins
    size = np.array([p["rows"][k % len(p["rows"])] for k in range(knobs)]) * (1 + 0.1 * rng.standard_normal(knobs))
    kinds = [_puff(rng, p["slap"] * rng.uniform(0.9, 1.1), p["ring"]) for _ in range(8)]
    out = np.zeros(n)
    for i in range(revs * knobs):
        at = round(i * gap + 0.03 * gap * rng.standard_normal()) % n
        b = kinds[rng.integers(len(kinds))] * size[i % knobs] * max(0.2, 1 + 0.2 * rng.standard_normal())
        end = at + len(b)
        if end <= n:
            out[at:end] += b
        else:
            out[at:] += b[: n - at]
            out[: end - n] += b[n - at :]
    return out / (np.std(out) or 1)


def _hum(rng: np.random.Generator, n: int, rev: float, circ: float, p: dict) -> np.ndarray:
    """A knobby tyre's buzz on asphalt, slight under the rustle: the knobs meet the road evenly, speed / pitch a
    second, each squeezing the air out from under it -- a hiss pulsing at that rate, with a little of its tone. Each
    wheel's pace wavers on its own by a per cent or so; the tone is the back wheel's alone: two wheels' tones beat, and
    a beat pulses -- a locomotive again. Stereo."""
    pulses = max(1, round(n / rev)) * max(1, round(circ / p["pitch"]))  # whole pulses in the loop: it joins
    lo, hi = p["hum"]
    out = np.zeros((n, 2))
    for side, loud in ((0.2, 1.0), (-0.2, 0.85)):  # the back wheel, carrying more, and the front
        wobble = _periodic(rng, n, lambda f: _lp(f, 2.0))
        phase = np.cumsum(pulses / n * (1 + 0.015 * wobble / (np.max(np.abs(wobble)) or 1)))
        phase = 2 * np.pi * phase * pulses / phase[-1]
        pulse = ((1 + np.cos(phase)) / 2) ** p["sharp"]
        air = _periodic(rng, n, lambda f: _hp(f, lo) * _lp(f, hi)) * (0.3 + pulse)
        voice = air / (np.std(air) or 1)
        if side > 0:
            tone = pulse - pulse.mean()
            voice = voice + 0.3 * tone / (np.std(tone) or 1)
        out += _pan(voice * loud, side)
    return out / (np.std(out) or 1)


def tyre_loops(kind: str, seconds: float, kmh: float, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """A bike's tyre at kmh: its rustle and its knobs' buzz (silence for a slick), each a stereo loop seconds long."""
    b = TYRES[kind]
    rng = _rng(seed)
    n = round(seconds * RATE)
    rev = b["circ"] / (kmh / 3.6) * RATE  # samples a turn of the wheel
    lo, hi = b["hiss"]

    def grain(f: np.ndarray) -> np.ndarray:
        return _hp(f, lo) * _lp(f, hi) * _lp(f, 9000, 4)

    common = _periodic(rng, n, grain)
    hiss = np.stack([0.8 * common + 0.6 * _periodic(rng, n, grain) for _ in range(2)], axis=1)
    rumble = _periodic(rng, n, lambda f: _hp(f, 30) * _lp(f, 220))
    grit = np.zeros(n)  # the road's small stones under the tyre, now and then
    for _ in range(int(25 * n / RATE)):
        at = int(rng.integers(n))
        k = min(int(RATE * 0.0015), n - at)
        grit[at : at + k] += (
            min(3.0, rng.exponential(1)) * rng.standard_normal(k) * np.exp(-np.arange(k) / (RATE * 0.0004))
        )
    grit = _circular(signal.butter(2, [2000, 9000], "bandpass", fs=RATE, output="sos"), grit)
    grit = grit / (np.std(grit) or 1)
    rustle = hiss + _pan(rumble, 0) * 10 ** (b["rumble"] / 20) + _pan(grit, 0) * 10 ** (b["grit"] / 20)
    buzz = np.zeros_like(rustle)
    knobs = b.get("knobs")
    if knobs:
        if "hum" in knobs:
            buzz = _hum(rng, n, rev, b["circ"], knobs)
        else:
            buzz = _pan(_puffs(rng, n, rev, b["circ"], knobs), 0.2) + 0.8 * _pan(
                _puffs(rng, n, rev, b["circ"], knobs), -0.2
            )
        buzz = buzz * 10 ** (knobs["db"] / 20)
    # the road's patches, a little rougher and smoother -- and no swell once a turn: a tyre's rustle is even
    patches = np.exp(0.06 * _periodic(rng, n, lambda f: _lp(f, 1.2)))[:, None]
    return rustle * patches, buzz * patches


def _peaking(f0: float, q: float, gain_db: float) -> np.ndarray:
    """Web Audio's 'peaking' BiquadFilterNode (the RBJ cookbook's), as second-order sections."""
    a, w = 10 ** (gain_db / 40), 2 * np.pi * f0 / RATE
    al = np.sin(w) / (2 * q)
    b0, b1, b2, a0, a1, a2 = 1 + al * a, -2 * np.cos(w), 1 - al * a, 1 + al / a, -2 * np.cos(w), 1 - al / a
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1, a1 / a0, a2 / a0]])


def tyre(kind: str, layer: str, table: dict, seed: int) -> np.ndarray:
    """A tyre's file, "rustle" or "buzz": its loop, table["period"] seconds, with table["margin"] of it again on either
    side -- the app loops between them, whatever the MP3 adds at its ends --, as loud as TYRE_LUFS and the bike's db
    say through the bike's body and the ear's filters (the app's: audio/zones.js "tyres") at the table's speed, the
    rustle and the buzz together; its two layers made from one seed. Stereo."""
    import pyloudnorm  # scripts/virtual_ride/sounds.py's, which runs this

    rustle, buzz = tyre_loops(kind, table["period"], table["at"], seed)
    heard = rustle + buzz
    for sos in (_peaking(*table["bikes"][kind]["body"]), signal.butter(2, table["ear"], "low", fs=RATE, output="sos")):
        heard = _circular(sos, heard)
    lufs = pyloudnorm.Meter(RATE).integrated_loudness(heard)
    x = (rustle if layer == "rustle" else buzz) * 10 ** ((TYRE_LUFS + TYRES[kind]["db"] - lufs) / 20)
    m = round(table["margin"] * RATE)
    return np.concatenate([x[-m:], x, x[:m]])
