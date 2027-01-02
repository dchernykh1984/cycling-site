'use strict';
/* ---------------- Maps: a city or a region each, in a folder of its own (maps/<id>/map.js) ---------------- */
// A map's file calls addMap with its data, and the page loads that file: virtual-ride.html lists the maps in the
// order the menu shows them. The data is JSON -- keys in double quotes, no trailing commas, no comments inside --
// which the site's tests read too. Names are { ru, kk, en }, points [latitude, longitude, height in metres]; the scene
// is laid out in metres east and south of the map's origin, a point among its routes. A map with mountains
// ({ south: metres }) has a range rising to the south, its foot that far south of the origin or further.
// A route far from the map's others -- a region's lie tens of kilometres apart -- carries its own origin, a point
// among its own points, and its own mountains: the map's are then for its other routes. Every route is a loop,
// "loop": true -- ridden round, or out and back along its road, turned round at both ends: no route from one place to
// another (the maintainer, 2026-12-05).
// A rider keeps along the edge of the carriageway (js/track.js keptLine). A route's point where they do not carries a fourth
// value, how much of that way out from the road's middle they ride there: 1 as anywhere, 0 the middle, -1 as far out on the
// other half -- a corner the source track took by its apex, a turn on the road. A one-way carriageway is
// "oneway": true, its lanes parted by dashes alone.
// A route may also carry its own buildings ({ h: metres, pts: [[latitude, longitude], ...], c: "#rrggbb" where the
// colour is known, kind: "hall" a
// warehouse's or a works' of metal sheets, with no window, "home" a village's house, its windows floor by floor, its door and
// its porch its own, "stone" the same with its walls of blocks, "ruin" what is left of one's walls, "greenhouse", bays of film,
// or "bows", one without its film, "canopy" a roof on round posts alone (js/homes.js) }, drawn as
// OpenStreetMap's are), trees ({ rows: [lines], woods: [rings], pts: [places] }, and woods by
// their leaves where OpenStreetMap gives them: firs, broad, mixed; leaf, broadleaved with no poplar) in place of the
// scattered ones -- a gorge's only with firs --, traffic lights (signals: [[latitude, longitude,
// heading, sign], ...] on its road, one for each way before its crossing, its riders going so many degrees from the north, always
// green for them; sign "walkers" or "main", on its arm -- the crossing is one of its "edges", "zebra"), a mountain road's guardrails and chevrons (rails: { from, to }: [latitude, longitude]
// each, on its first pass; posts: their colour, the desktop app's on high; beam: false where its "edges" tell the
// barrier, by a film) and
// what stands round it (js/surroundings.js) -- each where OpenStreetMap maps it:
//   roads   [{ w: metres, pts, lanes, c, a }]   the roads it meets and passes, on the ground, rising onto its own; c: an
//                                         unpaved one's colour, with no asphalt nor lines; a: an old dusty
//                                         asphalt's own, its lines worn off; "onward":
//                                         its own road going on past where it turns back or off ("ahead":
//                                         scripts/virtual_ride/roads_ahead.py), marked as it is there; along it, by metres
//                                         of it, edges, plants and "lit": [{ every, side, off, from, to, post, twin }], and between
//                                         a dual road's halves both going on "median", its colour; a point's third number
//                                         is the road's height above the sea there, up to the foot of a flyover
//   over    [{ w, pts, foot, kind, span, rail, c }] bridges over it, a footbridge's (foot) or a road's: the deck's line; a
//                                         footbridge of a kind of the city's as objects/footbridge.js draws them, plain
//                                         without one; "span": true, no pier beside the road, from bank to bank;
//                                         "rail": true, bars over a low kerb in place of a parapet;
//                                         c: its deck's colour where not its route's; a
//                                         point's third number is the deck's height above the sea there: a flyover the
//                                         route turns under, up off its bank, over it on columns and down
//   under   [{ w, pts }]                  roads that go under it, down a cutting; a point's third number says how many
//                                         metres under the land the road lies there, a street sunk below a flyover
//   bridges [[i0, i1]]                    stretches of it on a bridge, as indexes of its points: parapets, "parapet"
//                                         metres high (1.05), 0 for none, its "edges" rails alone; a river runs well under
//                                         the road at one, and level with it where none is told
//   flyovers [[r0, r1]]                   up from r0, over a bridge of its own within and down to r1: the land under it, and
//                                         the streets on that, keep the line between the two, the bridge on columns
//   tunnels [[r0, i0, i1, r1, more, rise]] a stretch in a tunnel between i0 and i1, its ramps from r0 and to r1; more: other
//                                         roofs over the same cutting, [[i0, i1], ...]; rise: the ground stands so many
//                                         metres over the line between its ends, the road running on as it does there
//   lines   [{ k, pts, c, lamp }]         power lines (k "power" on towers, "minor" on poles of the colour c) and railways ("rail");
//                                         "lamp": true -- a street lamp on each of its poles, the app's, on a route that has "lit"
//   water   [{ w, pts } | { area }]       rivers and canals; lakes and ponds as their shore's ring; "below": a river that runs so many
//                                         metres under the road beside it, as evenly as the road climbs, whatever the relief says
//   streets [[i, names | null]]           the streets it rides, each from its point i on, named under the map (null:
//                                         no name there); scripts/virtual_ride/streets.py
// Its road bridges, ramps and cuttings' walls are of the colour "concrete" says, its kerbs' faces of "kerb"'s (none without it).
// A route whose street lights the desktop app sets itself carries "lit": [{ to, every }, ...] -- stretches from its
// start on, each to a point of it (the point's id, on its way there), to a metre of it or, the last one with no "to",
// to its end; a lamp every "every" metres at the road's edge, or [from, to]: ever further apart along the stretch,
// where the lighting fades; side to side, or all on one ("side": 1 right, -1 left), "off" metres past the edge, "post" its
// posts' colour where not the dark one, "twin" with a second head away from the road, "baskets" the colour of flowers hung
// round them. A
// stretch with no "every" is dark, as the road past the last one is, and so is a cutting, but on a stretch with "rim":
// its lamps stand on the wall's top there, over the road below. Such a route's lamps are these alone; a route
// without "lit" has its map's "lamps" (OpenStreetMap's) that stand beside it.
// A map may carry its relief ({ lat: [north, step, rows], lon: [west, step, columns], h: [metres, row by row from the
// north] }): the land round its routes from SRTM, drawn in place of a range beyond the scenery's own ground, which
// rises to it away from the road; relief.detail, grids of the same shape on a finer step, carry a hill the map's own
// grid smooths away, such as one a sight stands on, or the ground along a road alone ("spans": [[row, column, height,
// each next one less the last], ...] in place of h). One that is "fine" has the land cut as fine as by the road, as far as
// it goes: a dam's crest away from the road.
// A route may carry a relief of its own over its map's, on a finer step -- the mountains it is ridden among --, with
// details of its own, or ("evened": true) a city's ground with its roofs and trees smoothed out, which its map's coarser
// details take for the ground; and its land's cells by the road as many metres across as "fine" says, in the land's own colours
// ("land": { tones: [[metres over the sea, colour], ...], by: [[metres from the start line where a stretch begins, its
// ground's, its bare rock's and its shoulders' colour], ...], woods: { a kind of its trees' rings: the ground's colour
// under them, ... }, fields: [[a colour, a ring of ground that has it], ...], cover: { lat: [north, step, rows], lon: [west, step,
// columns], c: [colours], runs: ["12a3b..", ...] } -- what covers it away from the road, in cells of some hundred metres, a row of
// them its runs, so many cells of the colour a letter names, "." of none --, snow: [metres over the sea where it begins
// in patches, where it lies whole, its colour, where it begins by the road itself if not there too] }) (js/land.js). A land with no tones has colours of its own by the road
// alone, and its map's past a stretch of "by" that names none ([metres, null]).
// By a sea such a route's relief goes on under it (relief.py's "coast"), and "sea": { deep, shallow }, its water's colours,
// lays the sea at nought over it, out to the horizon (js/land.js addSea).
// A route whose surroundings weigh much -- its buildings, roads, trees, water, relief -- keeps them out of its map's
// file: "apart": true, and maps/<map>/<route>.js beside it calls addSurroundings with them. The page carries every
// route and is opened by everyone; these are fetched as a ride on the route starts (race.js). A phone's rider is told that
// such a route may run slowly there, but of one that says "light": true: its houses and roads are few.
// A street two routes of a map ride is one street: scripts/virtual_ride/same_places.py gives the one's road, trees,
// lamps, ground and houses there to the other, and is run again after either is built anew.
// What runs along such a route's road, and grows by it, goes by stretches too, a place on it a point's number, 12.5 half
// way from its 13th point to the next, on the first pass of a road ridden out and back (js/roadside.js has each key whole):
//   narrow  [[from, to, w, lanes], ...]   stretches narrower than the route's own width, or wider
//   marks   [[from, { lanes, oneway, edge, strip, centre, road }], ...]   how it is marked from there on, and its asphalt's
//                                         colour
//   sides   [[from, left, right, c], ...] how wide its shoulders are, metres; c: the left one's colour where it is the
//                                         median of a dual road ridden on both its halves, each laying it to its middle
//   other   [[at, gap, w, look, up] | [at, null], ...]   the other half of a dual road, on the left of a one-way route: the
//           median's width and its own, going evenly from place to place, its marks, and how high over the route's it
//           stands on a flyover of its own; null: it runs apart from there on. Tunnels and bridges are then as wide as both
//   edges   [{ k, side, from, to, off, ... }] or, along a line of their own, [{ k, pts, ... }]: rails, rock faces cut for the
//           road, concrete blocks, walls plain or of stones, fences, hedges, pipes, noise screens, a tunnel ramp's vaulted
//           roof, stripes painted by it, posts, a bend's chevrons, a path beside it. By a dual road's other half: off
//           below nought, short of it, or "past": true, beyond it
//   plants  [{ from, to, side, grow: [[kind, how many to 100 m, nearest and farthest metres, size, in a row, colour], ...] }];
//           "median": true: on a dual road's median, metres off its middle
//   leaves  { a tree's kind: [colours], ... }   the colours of its trees that carry none of their own: an autumn's
//   broad   the kind its mapped broadleaved trees are in place of "d": a city's old streets and parks are tall dark elms;
//           a quarter of them are poplars, none with "poplars": false
//   groves  [{ k, pts, rows, each, way, ground, wild }]  an orchard or a vineyard in rows, "wild": true: a wood in none; ground:
//           the colour of the earth under it; lone [[lat, lon, kind, size, colour], ...] trees
//           each in its own place. Kinds: "p" a poplar, "d" a broadleaf, "s" a spruce and roadside.js's GROWS; its woods'
//           rings (trees) go by GROWS's names too
// and a house of its own may have a pitched roof's colour ("roof", js/osm.js), h then its walls' height.
// A kids' route among its relief's: "hung" [[from, to], ...] the metres where its road hangs over land of its own, and
// "through" [{ k, from, to, ... }] what it runs through there (fairy/sea.js): a "bridge" on cables from its towers ("towers":
// metres from its beginning), a tunnel in the "rock", one of "glass" on the sea's floor, a "tube" between two metres of it.
// A racetrack (scenery "racetrack") lies on ground levelled round its road, its cells "fine": "grounds", what is laid on
// it -- gravel, asphalt, painted run-offs --, and "track", its stands, pits, gantries and marshals' posts (js/racetrack.js).
// On any other route "grounds" are the squares and car parks its road runs over or by, "tarmac" level with the road and "lawn"
// and "slabs" on it, no tree, no lamp and no bank there; its land has cells "fine" too, and a relief.detail level under them.
// A sight is { type, name, lat, lon, r } and what its object reads (objects/<type>.js): a sight is shown on a route
// within its reach of it -- reach in metres, else 14 km for one seen from afar (far), else 1.3 km.
// A sight is told of as it comes up, on the side of the road it will stand on, unless it is "told" "ahead" (a U-turn's
// sign: the turn itself) or on the mountains' side ("mountains", js/track.js). One that is "quiet" is drawn, no more: a
// billboard, a bridge by a greater sight is told nobody of and is no point -- on every route or on those named ("quiet": [ids]).
// A route's points ({ id, m, way }) are the sights it passes, where a ride may start, finish or be timed (the
// maintainer, 2026-11-30): the sight's id, metres past the route's start line where the road comes closest to it, and
// on a road ridden there and back "there" or "back". scripts/virtual_ride/route_points.py writes them, and an id onto
// each sight they name; a sight marked "point": false is drawn and told of, never a point (a mast by a lap's line), and
// one with "routes": [ids] is a sight of those routes alone, drawn, told of and a point on them only, and one with
// "way": "there" a point of its first pass alone (the sprint's start and finish on Granfondo's way west, which its way
// back passes on the avenue's other side). A route ridden there and back has a point at its far turn: a sight there,
// else a sign of its own saying so, of that route alone.
// A kids' map's route (maps/fairyland, js/fairy.js) is a run of biomes: "biomes" [{ m: metres where it begins, name,
// icon: what stands on its sign, sign: the sign's colour, ground: [colours], verge: its shoulders' colour, plants:
// [[kind, how many to 100 m, nearest and farthest metres off the road's edge, times its size], ...], animals: [{ k, n:
// how many may be there, p: the chance each is, move: [ways], off: [metres], react, in: "pond" or "volcano", scale }],
// plates: [{ m, side, text, c, way }], river: { off, w, c, cross: metres in, where it crosses the road }, ponds: [{ m, off,
// r, lilies, giant, drink: 'lemonade', ice, lemons }], bridges: [{ m, len, rise, puddle: [across, along] }] -- the road
// arched over a puddle or a river, seen and not felt --, geysers: { n, off }, windmills: { n, off }, clear: no cloud
// overhead }], its clouds
// ("clouds": { n, h, c }), its path's look ("look": { road, lines, side, land, peaks: [rock, snow metres over the road]
// }), its fun ("fun": { stars, rainbows }) and its land's hills ("hills": [[lat, lon, metres high -- a hollow's below
// --, metres along its long axis and across it, the axis's bearing], ...]: the land rises into them past the road's
// shoulder, js/fairy.js fairyLand). What grows where, and which animals are there, is drawn anew every day; a
// route without biomes is built as it always was.
// By a sea of its own (maps/fairyland's Sea of Monsters) an animal's entry may say "over": "road", flying over the road
// itself, and "h": [least, most], metres over the road's level there for one that lives deep. "things" [[kind, latitude,
// longitude, times its size, the way its front faces, degrees from the north], ...] stand in places of their own whatever
// the day; "monsters" [{ k: "sea" | "land", from, to, room: [past the stretch, from, to] }] are its two giants
// (fairy/monsters.js): the stretch of the road each leaps over, and the metres round it, off the road, kept free for it.
// Where traffic keeps left, the map says "drive": "left" (Cyprus; the maintainer, 2026-12-26): on every route of it riders ride
// on the left half of the road, by its left edge, and pass on the right.
// A map's sky ("sky": { cumulus: { n, base: [lowest, highest metres over the sea], towers, byRoad }, altocumulus: { n,
// h: [metres] }, cirrus: { n, h } }): its clouds as real ones are, at their levels, the same on every ride (js/clouds.js).
// A loop that may be ridden either way by the rules of the road says "both_ways": true (the maintainer, 2026-12-27): every road
// of it open both ways and every crossing passed the same going back -- no interchange, no one-way road, no roundabout
// ridden there by another arc. The page then has it the other way round too, worked out of this data (js/reverse.js), and
// the rider chooses the way beside the start; "other_way": { desc, event }, its words where the route's own tell an order.
// A tab lists its map's routes as the map does. A first visit opens on the route marked "first": true, wherever its tab has it.
// A new map: a folder like maps/almaty/ and its line in virtual-ride.html; a new kind of sight: its object's file in
// objects/ and its line (js/landmarks.js).
const CITIES = [], ROUTES = [], LANDMARKS = [];
const firstRoute = () => (ROUTES.find(r => r.first) || ROUTES[0]).id; // a first visit's
function addMap(map) {
  // lamps: the street lamps the desktop app lights at night (scripts/virtual_ride/lamps.py); the web draws none
  CITIES.push({ id: map.id, name: L(map.name), origin: map.origin, mountains: map.mountains || null, relief: map.relief || null, sky: map.sky || null, lamps: map.lamps || null, left: map.drive === 'left' });
  // its name in the page's language, and in every language for what is written for all of them (an event)
  map.routes.forEach(r => {
    const own = Object.assign({}, r, { city: map.id, name: L(r.name), names: r.name, desc: L(r.desc) });
    ROUTES.push(own); if (r.both_ways) ROUTES.push(reversedRoute(own)); // js/reverse.js
  });
  // a sight's name in the page's language, and in every language for an event's words (a ride's finish at it)
  (map.landmarks || []).forEach(l => LANDMARKS.push(Object.assign({}, l, { city: map.id, name: L(l.name), names: l.name })));
}
const mapOf = route => CITIES.find(c => c.id === route.city);
function addSurroundings(id, parts) {
  const r = ROUTES.find(x => x.id === id), back = reverseOf(r);
  Object.assign(r, parts, { apart: false, grids: null }); // grids: js/world.js gridsOf
  if (back) Object.assign(back, reversedRoute(r));
}
// A promise of the route's surroundings: true once they are there, false where their file did not come -- the ride goes
// on without them, and the next start asks again. Not waited for longer than SURROUNDINGS_WAIT_MS: a ride together starts by the clock
const SURROUNDINGS_WAIT_MS = 20000;
function surroundingsOf(route) {
  if (!route.apart) return Promise.resolve(true);
  return new Promise(done => {
    const s = document.createElement('script'), end = () => done(!route.apart);
    s.src = 'virtual-ride/maps/' + route.city + '/' + baseId(route) + '.js';
    s.onload = end; s.onerror = () => { s.remove(); end(); };
    setTimeout(end, SURROUNDINGS_WAIT_MS);
    document.head.appendChild(s);
  });
}
