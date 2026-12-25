"""The place told after the line of a race together (specs/495-virtual-race FR-010): every way the others may come home
and their pages or the site fall silent, ridden on the page itself, what it tells held against what was so."""

import itertools

import pytest
from playwright.sync_api import Page

from tests.e2e.test_virtual_ride import _trainer_in_its_menu
from tests.e2e.test_virtual_ride_cooldown import _riding

# Rides each race on the page, whose clocks, timers and site are this script's; its rider comes to the line at second 0,
# a thousand from their start. Another of it: `home`, the second they cross the line, `v`, their speed to it; `lost`,
# from when their page is silent, `back`, till when; `saves`, when they save their ride and leave the road; `off`, when
# they set off in a time trial, `waits`, on its line till then; `other`, of another category. `site`: from when till
# when the site is silent for the rider's own page. Gives the races it told something wrong of, or kept a place to
# itself with nobody left to wait for: [the race, the second, what is wrong, the title, the place, the list]
_RIDDEN = r"""async ({ races, trial }) => {
    const T = 1000, V = 12, GONE = 120, FASTER_THAN_ANY = 30, wrong = [];
    const asked = [.4, 1.4, 2.6, 4.7, 6.8, 8.9, 12.9, 19, 25, 30.5, 45, 61.5, 90, 118.5, 125.5, 200.5];
    const real = [performance.now, Date.now, window.setTimeout, Site.get], from = performance.now(), date = Date.now();
    let at = 0, timers = [];
    performance.now = () => from + at * 1000; Date.now = () => date + at * 1000;
    window.setTimeout = (f, ms) => { timers.push([at + ms / 1000 - .001, f]); return 0; };
    const settled = async () => { for (let i = 0; i < 8; i++) await null; }; // the promises of what was just called
    const placeIn = el => {
        const m = new RegExp(t('res.place', { p: '(\\d+)', n: '(\\d+)' })).exec(el.textContent);
        return m && [+m[1], +m[2]];
    };
    for (const { others, site = [0, 0] } of races) {
        const race = JSON.stringify([others, site]), toast = $('#toast');
        for (const b of bots.splice(0)) removeRiderModel(b);
        ['#resTitle', '#resSub', '#resList', '#toast'].forEach(id => { $(id).textContent = ''; });
        others.forEach((o, i) => Object.assign(o, { id: 2 + i, off: o.off ?? -T, told: false, heard: -Infinity }));
        others.forEach(o => { o.took = kept10(o.home - o.off); });
        const lastOff = Math.max(...others.map(o => o.off)), mute = () => at >= site[0] && at < site[1];
        const silent = (o, s) => s >= (o.lost ?? Infinity) && s < (o.back ?? Infinity);
        const saved = o => o.saves != null && at >= o.saves && !(silent(o, o.saves) && silent(o, at));
        // the last their page has told the site of: a state a second, .3 s on its way
        const word = o => { const s = Math.floor(at - .3); return silent(o, s) ? Math.ceil(o.lost) - 1 : s; };
        Site.get = async () => {
            if (mute()) throw new Error('no site');
            const home = others.filter(saved); home.forEach(o => { o.told = true; });
            return { group: { start_at: new Date(date - T * 1000).toISOString(), members: [1, ...others.map(o => o.id)],
                    itt_interval_s: trial ? (lastOff + T) / others.length : 0 },
                finished: home.map(o => ({ user_id: o.id, name: 'Rider ' + o.id, duration_s: o.took, female: false,
                    group: o.other ? 'F' : 'M' })) };
        };
        const tell = async () => { // the site's answer to the page: who is on the road
            me.s = world.FIN + V * at; if (mute()) return;
            MP.offset = 0; MP.recv = MP.serverNow = Date.now(); MP.status = 'on';
            MP.riders = others.filter(o => !saved(o) && (o.waits || word(o) >= o.off)).map(o => {
                const s = o.heard = word(o), stands = s < o.off || at - s > 15;
                if (trial !== 'alone') o.told ||= s >= o.home;
                return { user_id: o.id, name: 'Rider ' + o.id, route: world.route.id, group_id: 9, lane_m: 2,
                    group: o.other ? 'F' : 'M', distance_m: s < o.off ? world.S0 : world.FIN + o.v * (s - o.home),
                    speed_ms: stands ? 0 : o.v, age_s: at - s, away: at - s > 15,
                    finished_s: s >= o.home ? o.took : null };
            });
            mpSyncRemotes(); await settled();
        };
        Object.assign(groupRide, { startAt: date - T * 1000, race: { mode: trial ? 'itt' : 'group',
            ghosts: trial === 'ghosts', draftBetween: true, me: { group: 'M' } } }); timers = [];
        MP.resultsFor = world.result = null; MP.recv = MP.since = 0;
        Object.assign(me, { finishT: null, crossedT: null, cooling: false, v: V }); phase = 'race';
        // the seconds before the line, and those just before and into a silence
        const heard = [-3.6, -2.6, -1.6, -.6, site[0] - .6, ...others.flatMap(o => [o.lost - .4, o.lost + .4])];
        for (at of heard.filter(x => x < 0).sort((a, b) => a - b)) await tell();
        at = 0; raceT = T - .02; me.s = world.FIN - .2; stepRide(.02, { P: 200, cad: 90, mode: 'trainer' }, clockT);
        for (at of asked) {
            const due = timers.filter(x => x[0] <= at); timers = timers.filter(x => x[0] > at); raceT = T + at;
            const poll = async () => { for (const [, f] of due.splice(0)) { f(); await settled(); } };
            if (at > RACE_OVER_S) toast.classList.remove('show');
            // the site back after a silence that ends at an odd second gives the results before its word of the road
            if (site[1] % 2 && at >= site[1] && site[1] > asked[asked.indexOf(at) - 1]) await poll();
            await tell(); bots.forEach(b => mpStepRemote(b, .05)); await poll();
            if (at < 2) continue;
            const rows = [...$('#resList').children], mine = rows.findIndex(li => li.className === 'me');
            const no = rows.length ? +rows[mine].children[0].textContent : 0, title = $('#resTitle').textContent;
            const won = title === t('res.winGroup'), lead = title === t('res.lead');
            const sub = placeIn($('#resSub')), line = at < RACE_OVER_S && placeIn(toast), bad = [];
            const same = others.filter(o => !o.other), answers = at < site[0] || at > site[1] + 7;
            if (trial) { // the best of those home leads, and has won once all who set off are home, the last start past
                const home = same.filter(o => o.told), place = 1 + home.filter(o => o.took < T).length;
                const came = same.filter(o => o.told || o.heard > -Infinity), solo = at > lastOff && !came.length;
                const all = trial === 'ghosts' && home.length === came.length && at > lastOff;
                if ([sub, line].some(p => p && (p[0] !== place || p[1] !== 1 + home.length))) bad.push('false place');
                if (no && no !== place) bad.push('false number');
                if (won && !(all && place === 1) || lead && place !== 1) bad.push('false title');
                const said = (all ? won : lead) === (place === 1) && no && (!all || sub);
                const atLine = !lead || at > 3 || toast.textContent.includes(title); // the lead, told there too
                if (answers && !solo && !(said && atLine)) bad.push('kept back');
            } else { // who came home first, but for those gone for good before they told it
                const gone = o => !o.told && at - o.heard >= GONE;
                const place = 1 + same.filter(o => o.took < T && !gone(o)).length;
                const far = o => o.v * (o.home - o.heard) > FASTER_THAN_ANY * -o.heard; // off the line when last heard
                const clear = o => o.told || gone(o) || o.heard > 0 || far(o);
                if ([won && 1, sub && sub[0], line && line[0], no].some(p => p && p !== place)) bad.push('false place');
                const said = won === (place === 1) && sub && sub[1] === 1 + same.length && no;
                if (answers && same.every(clear) && !(said && (line || at > RACE_OVER_S))) bad.push('kept back');
            }
            // riders of one time share the place, the next comes after them all: 1, 1, 3
            const times = [T, ...same.map(o => o.took)].sort((a, b) => a - b);
            const places = times.map(x => 1 + times.indexOf(x)).join();
            const list = rows.map(li => li.children[0].textContent).filter(Boolean).join();
            if (no && same.every(o => o.told) && list !== places) bad.push('false numbers');
            if (bad.length) wrong.push([race, at, bad.join(), title, sub, rows.map(li => li.innerText).join(' | ')]);
            if (bad.length) break;
        }
    }
    [performance.now, Date.now, window.setTimeout, Site.get] = real;
    return wrong;
}"""

_HEARD = (None, None)


def _rider(home, v=12, silence=_HEARD, saves=None, **more):
    lost, back = silence
    return {"home": home, "v": v, "lost": lost, "back": back, "saves": None if saves is None else home + saves, **more}


def _from_one_start():
    """A race from one start: another rider home before this one or after, ahead of them till then or coming from
    behind, silent from before the line or from after it, for good or for a while; two of them; one of another category;
    and the site silent for this rider's page."""
    silences = [_HEARD, *itertools.product([-45, -3, -0.7, 1.2], [None, 4, 40])]
    for way in itertools.product([-40, -0.5, 0.5, 40], [12, 20], silences, [None, 1]):
        yield {"others": [_rider(*way)]}
    ways = list(itertools.product([-6, 0.5], [12, 20], [_HEARD, (-45, None), (-3, 40), (-3, None)], [None, 1]))
    for a, b in itertools.combinations_with_replacement(ways, 2):
        yield {"others": [_rider(*a), _rider(*b)]}
    for a, b in itertools.product([-0.04, 0, 0.04], [-6, -0.04, 0.04, 0.5]):  # one time as kept, to the tenth
        for saves in itertools.product([None, 1, 30], repeat=2):
            yield {"others": [_rider(a, saves=saves[0]), _rider(b, saves=saves[1])]}
    for a, b in itertools.product(ways[::2], ways[::5]):
        yield {"others": [_rider(*a), _rider(*b, other=True)]}
    for site in [(-60, 5), (-13, 3), (-5, 20), (-2, 2), (3, 40), (-160, 60), (-160, 61)]:
        for way in itertools.product([-40, -0.5, 0.5, 6], [12], [_HEARD, (-45, None)], [None, 1]):
            yield {"others": [_rider(*way)], "site": site}


def _one_by_one():
    """A time trial: another rider off before this one or after, or only once they are home; faster or slower; silent;
    two of them; and the site silent."""

    def off(start, took, silence=_HEARD, saves=None, waits=False):
        return _rider(start - 1000 + took, 12, silence, saves, off=start - 1000, waits=waits)

    silences = [_HEARD, *itertools.product([-45, -3, 1.2], [None, 40])]
    for way in itertools.product([-30, 30, 1010], [960, 999.5, 1000.5, 60], silences, [None, 1], [False, True]):
        start, _took, (lost, _back), _saves, waits = way
        if waits or lost is None or lost > start - 1000:  # on the road, the page has told the site of it at least once
            yield {"others": [off(*way)]}
    ways = list(itertools.product([-60, 1020], [980, 1000.04, 1020, 80], [_HEARD], [None, 2]))
    for a, b in itertools.combinations_with_replacement(ways, 2):
        yield {"others": [off(*a), off(*b)]}
    for site in [(-60, 5), (-5, 20), (-2, 2), (3, 40), (-160, 60), (-160, 61)]:
        for way in ways:
            yield {"others": [off(*way)], "site": site}


@pytest.mark.django_db(transaction=True)
def test_a_place_told_after_the_line_is_the_one_ridden_and_is_told_once_it_is_certain(page: Page, live_server):
    """(review, 2026-12-25) Cycle after cycle brought one more way to be told a place not ridden -- the winner's page
    silent, the site silent, one coming from behind --, so all of them are ridden here."""
    _trainer_in_its_menu(page, live_server)
    _riding(page, "race", "center")
    for races, trial in ((_from_one_start(), None), (_one_by_one(), "ghosts"), (_one_by_one(), "alone")):
        wrong = page.evaluate(_RIDDEN, {"races": list(races), "trial": trial})
        assert not wrong, (trial, len(wrong), wrong[:5])
