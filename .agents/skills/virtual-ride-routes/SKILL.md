---
name: virtual-ride-routes
description: Building a route for the virtual ride as the real place is - the roads it meets running off where they really go, turns made on the real road, widths and lanes, the rider on the side traffic keeps to, buildings with their floors and look, the relief and what is seen far off, tunnels and bridges, water, trees, and the sources and checks that keep it honest. Read before adding a route to the trainer's maps or changing one.
---

# Virtual ride routes

The maintainer rides these routes on a smart trainer and knows the real places: a route is finished when
riding it looks like riding there. These are their requirements (2026-11-26) and what was added to them.
The data format is in `trainer/static/trainer/virtual-ride/js/maps.js`; the scene is drawn by `js/world.js`.

**Every route comes with its sounds** (the maintainer, 2026-12-19): a kids' biome gets its zone in
`audio/zones.js`, a real route its own zones by its metres, a new animal or thing that sounds in nature its line
there -- the `virtual-ride-sounds` skill; `tests/test_virtual_ride_sounds.py` fails a route without them.

**Every route is a loop** (`"loop": true`): ridden round, or out and back along its road, turned round on it at both
ends (`turn_on_road.py`). No route from one place to another is added -- the page no longer knows that kind, and
`tests/test_virtual_ride_maps.py` refuses one (the maintainer, 2026-12-05). A stretch people race on a longer road --
the Al-Farabi sprint on Granfondo 2026 -- is two of its points, a start and a finish (a sight of type `place`, marked
`"way": "there"` where only one pass of it is the stretch).

**A ring that can be ridden either way says so** (`"both_ways": true` in its map; the maintainer, 2026-12-27), and the
page then offers its other way round beside the start and the finish. A ring is one when the way back is the same road by
the rules of the road there: no way of it is `oneway` on OpenStreetMap, it is one carriageway all along, and every
crossing is passed the same going back -- no interchange or ramp (Small ring leaves for the ring road by one road and
would come back by another), no roundabout, no stretch ridden twice, no place where a rider would not know which way to
go. Check it way by way on the map for every new ring; where one does not hold, leave the mark out and say why. A road
ridden out and back is never one. Nothing else is laid or drawn for the way back: `js/reverse.js` works it out of the
ring's data (sides changed over, the same start line), so a new kind of data told by the points, by metres or by a side
is turned there too, and `tests/e2e/test_virtual_ride_both_ways.py` compares the two ways place by place. Where the
ring's description or its event's words tell an order, `"other_way": {"desc", "event"}` tells the other one. Run
`scripts/virtual_ride/route_shapes.mjs`, and look at the way back in the app: a sign, a board or a stand that faces one
way only is seen from behind there.

## What every route carries

1. **Buildings.** Where each one stands, how many floors it has (about 3 m a floor; a shop's or a
   garage's ground floor higher) and, as far as can be found, its look: walls' colour and material,
   windows, roof. Footprints from OpenStreetMap; floors from its `building:levels` or `height`, else
   from photos; colour from `building:colour` or photos. A route's own buildings are its `buildings`
   field (footprints and a height each, drawn as OpenStreetMap's are).
2. **The relief, and what is seen far off.** The ground along the route and the view from it:
   mountain ranges, hills, valleys, lakes and reservoirs. Heights from data -- the land's from SRTM
   30 m through OpenTopoData, the road's from the barometer of a ride on the route averaged over its
   laps, never from SRTM alone ("Heights that are a relief's own noise" below). A range must not end
   in view where the real one goes on: a range 90 km long ended on the left on the way back to
   Kyrbaltabay, 45 km east of the origin, while the real one runs on to 78.3 E.
3. **Tunnels and bridges** the road goes through or over, and bridges over it (footbridges,
   overpasses): OpenStreetMap's `tunnel`, `bridge` and `layer`, and photos.
4. **The road network round the route.**
   - Every road the route meets runs off in its real direction for a stretch: to the horizon on open
     land, a block or two in town.
   - Where the route turns onto a road, both roads are there.
   - Where it turns back, it turns on the road itself, and the road goes on past the turn as in life.
   - Widths and lanes as the road has them: OpenStreetMap's `lanes`, `width` and `oneway`, a dual
     carriageway as its two ways, else measured on satellite imagery. The markings follow the lanes.
   - The rider keeps to the side of the road traffic keeps to there, out and back alike: the right, or
     the left on a map that says `"drive": "left"` (Cyprus; the maintainer, 2026-12-26), where every turn
     on the road goes the other way round too -- but where the source track takes a corner by its apex
     while the road runs otherwise, the road is laid as it really runs and the rider follows the track's
     line through the apex. The rider's line and the lanes are metres into their half either way; `laneOf`
     (`js/track.js`) alone lays them on the left.
   - Alone, the rider rides along the edge of the carriageway on that side, on every route (the maintainer,
     2026-12-28: on Medeu they rode by the edge of the second lane): 1.5 m in from the asphalt's edge, half a
     metre from the edge line where a paved strip goes on past it. The page works that line out from the road
     as wide as it is there (`js/track.js` `keptLine`), so a route gives none: a point carries a fourth value
     only where the rider leaves it, a share of the way out to it from the road's middle -- by a corner's apex
     the laps took, 0 in the middle of a turn on the road. The page evens that share out over 8 m either side
     (`APEX_EASE`): from point to point along straight lines the rider swerved by 16 degrees before a corner. A rider
     leans by their line's curve (issue #783), so a break in it shows as a jerk: `tests/e2e/test_virtual_ride_lean.py`
     goes over every route for one.
     `test_a_rider_alone_keeps_along_the_edge_of_the_carriageway` goes over every route.

## Proposed on top -- keep these too

- **Water.** Rivers, canals, lakes and reservoirs (OSM `natural=water`, `waterway`), flat at their
  level, with a bridge where the route crosses one. On flat land the water further than about 5-10 km
  is below the horizon: do not draw what cannot be seen from a saddle.
  A mountain stream is small (the maintainer, 2026-12-30: "tiny ones in life, on the map a metre and a half"): 0.6 m,
  the maker's default (`surroundings.py` `WATER_M`), for the width is its water's, not its bed's -- the Kokshukyr's is
  0.5 to 0.8 m in a mudflow bed of ten. Wider only where the map's `width`, a film or the satellite's picture tells it,
  the line then listed with its source in `test_a_stream_is_as_narrow_as_it_is_in_life_unless_a_source_tells_it_wider`.
  Its bridge is no narrower for it: the opening stays 2.5 m wide at the least, the stream on its floor.
- **Trees where they grow.** OpenStreetMap's tree rows, woods, orchards and parks rather than random
  planting (a route's `trees` field), and the trees the place has: poplars and elms in the steppe,
  firs in the gorges, where the poplars narrow as a pillar end at 1600 m (`POPLARS_TO_M`): people plant them. A kind new to `GROWS` needs its picture in the desktop app too (`desktop-client`, Models).
- **Land cover.** Fields, steppe, grass, sand and paved areas from OSM `landuse`/`natural`, not one
  colour to the horizon.
- **Lines seen from the road.** Railways and their level crossings, power lines, canals, walls and
  fences (OSM `railway`, `power=line`, `barrier`).
- **What marks the road.** Signals at junctions, bus stops, kilometre posts; on a circuit its kerbs,
  painted run-offs, gravel, rails, catch fences, stands and pits (`js/racetrack.js`; "A circuit" below).
- **A sign in three languages.** A board by the road -- a hotel's or a river's name, a warning, a welcome, a signpost,
  a canopy -- gets its words in ru, kk and en (`text`, `sign`, `words`) as it is added, even where the film, a photo or
  the map shows it in one language alone, and is drawn in the page's (the maintainer, 2026-12-31, #804: the Alpen Rose's
  was in English for everyone). Look the name up in the other two first -- photos, the place's own page, OpenStreetMap's
  `name:*` --, then translate it. Not a banner's or a logo's: a logo stands as the place writes it, one string, listed in
  `LOGOS` (`tests/trainer_page.py`). `test_a_word_written_in_the_world_is_in_every_language` holds the maps' data,
  `test_every_word_painted_in_the_world_is_in_the_page_s_language` what is drawn.
- **A point at the far turn.** A road ridden there and back has a point a ride can finish or be timed at
  where it turns: a sight within 100 m of the turn, else a sign of the route's own (`"type": "sign"`,
  `"routes": [its id]`, the text `{ru, kk, en}` "U-turn") on the rider's side of the way there, 15 m before it.
  A sight that should not be a point (a mast by a lap's line) is `"point": false`. Rerun
  `scripts/virtual_ride/route_points.py` after; `test_every_route_ridden_there_and_back_has_a_point_at_its_far_turn`
  holds it.
- **Street lights as the place has them** (the desktop app's, at night). Where the maintainer says how a road is
  lit, that is the route's `lit`: stretches from its start, each to a point or a metre of it, a lamp every so many
  metres -- about 25 where a street is well lit, `[25, 250]` where the lighting fades, 250 for single lamps, nothing
  past the last stretch. A city's streets are lit from end to end; a mountain road at its foot. OpenStreetMap's lamps
  (a map's `lamps`, `scripts/virtual_ride/lamps.py`) are a fallback for a route without `lit`: they are patchy in a
  city and some are mapped on the road itself. No post stands on a road, the route's own or one that meets it.
  Outside towns and villages a road is dark (the maintainer, 2026-12-25): a new route has `lit`, its lamps where the
  road runs between houses -- a few by a group of buildings, one by a guard's booth -- and nowhere else; in a city,
  street by street, as OpenStreetMap's `lit`, photographs and other open sources have it. Posts that stand by a road
  and light nothing there (the bicycle path's under Ushkonyr, on the maintainer's video) are `posts` with an `arm`
  among its `edges`.
  "In the city, so lit" is checked street by street: the ways' `lit`, then the posts themselves -- on street photos every
  250 m, their heads on a close satellite picture --, which side or median they stand on and how far apart, counted on
  photos in a row. A cutting's stand on its walls' tops (`rim`).
- **Sights the rider would name.** Monuments, stadiums, towers -- a map's `landmarks`, built from
  `objects/<type>.js`, each looked at beside a picture of the real one, from the road at the distance it is seen
  from. Of two within 250 m along the road the second is told of late, after the first: the lesser may be `"quiet"`,
  drawn and no more, told nobody of and no point -- on the routes it names (`[ids]`) or everywhere (`true`). A new object that
  spreads over the land is put together with `sightParts` (`js/landmarks.js`), each part as deep as its ground asks.
- **What moves over and over in life moves.** Whatever by a route goes through the same movement again and again moves
  in the model too: a chimney's smoke, a lift's cabins, a Ferris wheel, wind turbines, a fountain, a spring's water, a flag, a
  windsock, wings over a landing field (the maintainer, 2026-12-26: Kok-Tobe's cabins hung still; 2026-12-27: "a smoking
  chimney, a cable car and so on"). Look for them on the film and in OpenStreetMap before a route is called done:
  `man_made=chimney|flagpole`, `aerialway`, `attraction=big_wheel`, `generator:source=wind`, `amenity=fountain`,
  `aeroway=windsock`, `natural=spring` -- a tall thing kilometres away, not by the road alone: Olympus rode past 41 turbines
  nobody had drawn, seen for 17 km. The object sets `G.userData.tick`, a function of the site's time in seconds
  (`js/loop.js`), so that every rider sees the same; `sightFlag` and `sightJets` (`js/landmarks.js`) wave a flag and
  run water; look the speed and the number up (`cabins`, `speed`, `rpm`). A great flag flies in folds
  (`objects/flagpole.js`), a plain rectangle on low and on the web (the maintainer, 2026-12-28). One that stands out of its
  season stands, and a chimney nobody has seen smoke does not. Checked by `tests/e2e/test_virtual_ride_moving.py`: a new kind
  gets a check there.
- **A kids' map's butterflies and bees go from flower to flower over what grows there** (the maintainer, issue #845:
  Thumbelina's flew two thirds of the time lower than its grass, 4 to 7 m tall): `js/fairy.js fairyRound` lays each one's way over
  the tops under it, near enough to them to be seen, from one blooming plant to the next. A plant with flowers on it is
  marked `bloom: true` (`fairy/plants.js`), or nobody sits on it; one whose model in the app stands taller than the web's
  figure is told in `TALLER` (`desktop/page/props.js`), or they fly inside it there; a new insect that flutters needs
  nothing more.
- **A kids' route may have a land of its own, made up** (the Sea of Monsters, issue #814;
  `scripts/virtual_ride/sea_of_monsters.py` writes its entry and its surroundings, `fairyland.py` leaves it alone): a
  `relief` and a `sea` by a function of the place. Its road may hang over that land (`hung`: the land under it keeps its own
  height) and go through what `through` says -- a bridge on cables, rock, glass under the sea, a tube --, drawn by
  `fairy/sea.js`, heard from mouth to mouth (the `virtual-ride-sounds` skill). What stands in one place whatever the day
  -- a wrecked town, a lighthouse, a ship on the floor -- is one of its `things`; the rest is its biomes', drawn anew every
  day. A new kind by the sea says where it `lives` (on the water, the floor, in the deep) and comes only where the water is
  as deep as it needs; one that comes by the dozen is a `flock`, drawn in one call a shape. The measure of a biome: some
  eleven kinds that stand and three that move, at least.
- **A giant goes by the site's time alone** (`fairy/monsters.js`): where each part of it is, is a function of the moment, so
  riders together see one, and a test may ask for any moment. In a ride alone its leap may be set just ahead of the page's
  own rider; in anything shared never by who is near. It is over the road only in the air, metres clear of a rider, the
  bridge and its cables, keeps to its room (`"monsters"`), and a land's one never touches the water.
- **A creature's model is the site's own or freely licensed.** The two monsters are built by a script from a table of
  numbers, the web's light figure and the app's finer model from the same one (`scripts/virtual_ride/build_monsters.py`).
  Files with no author and no licence, as for a 3D printer, are looked at and measured, nothing of them goes into the
  repository; nor does the name of a film or of anyone in it, in a word, a file or a commit.
- **By night what is magic on a kids' map glows**: crystals, jellyfish, runes, the monsters' spots and the slits of their
  gills (the maintainer, 2027-01-02: they stay).
- **Footbridges as the city builds them.** One in a route's `over` is a plain deck; with a `kind` it is the city's
  own by its picture -- truss, arch, bow, cable or hanging (`objects/footbridge.js`).
- **The real start and finish.** Where the event starts (a race's own track, its regulations), not the
  first point of a line.
- **The sky.** A map's clouds (`sky`, `js/clouds.js`) as the place's climate has them: their kinds by its climate table,
  a cumulus's flat base at the air's condensation level, the other kinds within WMO's levels; none on a road.
- **The surface.** The asphalt as the place has it -- a circuit's light grey, a village road's patched
  one -- and gravel or concrete where tagged.

## Sources, and saying which is which

- The maintainer's own photos of a route are held against the drawing at the same metre before it is called done, and
  every reviewer is given their folder: the Small Ring was merged with no right edge line on its flyover -- it stands
  1.8 m from the kerb there, a mark's `strip` -- and the street under it on the land, both plain on two of
  their photos (2026-12-26).
- A film or a photo is held against the drawing for its things, not for its shades (the maintainer, 2027-01-01): each thing
  there, looking as it does and standing where it does. A sunny day's film with one colour correction and an overcast day's
  with another differ by themselves: no time goes on tuning a shade to a frame, and a shade alone is no finding. What a
  rule gives a colour -- a steel rail, a bend's boards -- keeps that colour. What a film shows faded, a sign or a
  barrier's paint, is drawn as new: where the two differ, the new one's colours win (the maintainer, 2027-01-01).
- Prefer, in order: the maintainer's own tracks (GPX, FIT) and photos; OpenStreetMap; SRTM through
  OpenTopoData; public articles and photos for heights and looks; satellite imagery only to check
  where things are.
- **A route without a film: street photos on Mapillary** (#812: 535 of them drew the 200 km of Cyprus's two routes). Its API
  gives, by a place and a radius, each photo's spot, angle and year. The photos are CC BY-SA 4.0: look at them and build our
  own simple things -- no photo goes into the repository, nor the objects Mapillary itself picks out of them --, and name
  "Mapillary contributors, CC BY-SA 4.0" with a link where the page names its sources. People, plates and names on them are
  never described or written down.
  - *Ask by the route's own line*: every 400-500 m within 40-60 m, in a village every 100-150 m within 30 m, four photos each; for
    one object its own spot within 7-9 m. A question brings 100 at the most, and one photo with no picture stops the whole of
    it: ask place by place.
  - *Which way a photo looks* is its angle less the line's bearing: about 0 the rider's view, 180 back (left and right change
    places), 90 a side window. Exactly 0 or 90 is often not measured, and a phone's compass is up to 50 degrees out: check on a
    mast or a church whose place is known.
  - *The newest for the road* -- lines, rails, posts --, any year for houses and rocks, the year written beside each fact. A
    panorama is best for which side a rail is on: cut a view to either side out of it.
  - *What it does not show*: what stands 50 m off behind trees, a size, a house's far side. The satellite gives the plan,
    OpenStreetMap the names, open footprints the houses (below), the photos the look; one picture's own coordinates had put
    Polis's wall of icons 5.4 km from its place.
- **Houses OpenStreetMap lacks**: Microsoft's open footprints (GlobalMLBuildingFootprints, ODbL, credited like the map's).
  Polis's plain had 552 houses on the map and 3144 with them. They give an outline and no height, and a greenhouse or a shed as a
  house: lay them over the satellite. Keep every house the map has, add an outline that overlaps none, no ruin and no side
  road either: a village's lane is as narrow as its houses leave it (6 m had been guessed), and a house still on one is moved
  off it by 3 m at the most or left out. Roads ran through 110 of Cyprus's (review, 2027-01-02).
- Tools that answered: `api.openstreetmap.org/api/0.6/map.json?bbox=...` when Overpass is at
  capacity; `api.opentopodata.org/v1/srtm30m` takes 100 points a request, one request a second, 1000 a
  day; `fitdecode` reads a FIT file (positions are semicircles: times 180 / 2^31).
- Tracks are never pulled from Strava's API: its terms forbid it. A track the maintainer gives is fine.
- A ride's power and speed from a bunch are not the road's physics (drafting): take its line and its
  barometer only.
- Every value that is not from a source is a guess: say so where the route's sources are told, in its pull request.

## Building a route from a ride's laps (`scripts/virtual_ride/`)

The Institute of Nuclear Physics and Granfondo 2026 routes were built this way; rerun on the same inputs, the tools
give the same data byte for byte.

1. **The laps.** Decode the FIT with `fitdecode` into records of latitude, longitude, height and distance;
   `laps.py ride.json name` finds the passes of an anchor 300 m into the ride. A lap through its anchor twice (a
   figure-eight, a road out and back) is two passes; a first lap that went elsewhere is left out.
2. **OpenStreetMap.** Geofabrik's country extract and `extract_boxes.py` (pyosmium's `FileProcessor` with a
   `KeyFilter`: a Python handler for every node, catching an exception for every way, took an hour, this takes 90 s).
3. **The road** (`build_route.py config.json`): the median lap matched to OSM's ways (Viterbi over distance,
   direction, one-way, class and continuity), a match run past a junction's node and back dropped, the loop
   simplified in two halves, each corner rounded to the road's width plus 8 m. Heights: the barometer, each lap's
   mean taken off, averaged over the laps by place and set on SRTM's mean; one road ridden twice -- a dual
   carriageway's halves, a crossing passed on each loop -- gets one height, since the barometer reads late, by its
   lag times the slope, high one way and low the other. The rider's line: the laps' mean offset from the road's
   middle, used only where the road turns and only toward the turn's inside -- one outside is GPS and the map apart --,
   written into the points there as a share of the way out to the line a rider keeps by the road's edge.
   The start line is given with its bearing: beside a dual carriageway its nearest road may run the other way.
   A ride that kept to one carriageway of a dual one both ways, against its one-way tag (the Institute of Nuclear
   Physics' Alatau road, ridden on the left), takes `"against_oneway": true` in the config: matched by traffic's way,
   the course crossed itself.
4. **What stands round it** (`surroundings.py route.json osm.json out.json [near]`): buildings within 250 m (tall
   ones to 500 m) with heights from `height`, `building:levels` or the kind, colours where tagged; roads that meet
   the route to 400 m, the others to 150 m, no parking aisles; bridges crossing over it, roads under it, its own
   bridges and tunnels; power lines, railways and rivers as far as they are seen (2.5 km, 1.5 km), lakes, trees; a
   pond or a wood too small to draw left out. `near` widens a reach where a rider sees further: the Institute of
   Nuclear Physics in the steppe took `'{"buildings": 400, "trees": 1300, "side": 400}'`; `"own_rest": 1` there draws
   the route's own ways where it does not ride them, such as a dual carriageway's other half. About 60 KB for 7 km in
   the country, 280 KB for 15 km in a city: the map file is the page's, so keep what a rider sees. Where the map
   gives neither height nor floors, `"kinds": {"hotel": 10.5}` says what a kind stands as high as there.
5. **Into the map** (`finish.py route.json around.json meta.json map.js`, meta the names, description and event in
   three languages): a tunnel gets its real profile, 6.5 m under the ground line between ramps of 100 m -- the
   barometer smooths the dip away -- and the route goes into the map's routes, the other entries' text untouched.
   A tab lists the routes as the map's `routes` does, the maintainer's own order (2026-12-28): a new one goes last there
   unless they say where.
6. **Look at it.** The route on satellite imagery (zoom 17 to 19, coloured from start to end, arrows every 150 m),
   then in a browser: its start, every turn, the tunnel, under each footbridge, sideways at each sight, and from above
   round the sights.

A route made before these tools (Almaty's four, Kyrbaltabay -- Tuganbay, the Sokol Racetrack) got what stands round it
with `surround_existing.py map.js osm.json id [keep,...]`: its own bridges and tunnels found from OSM, points put in
along them so a stretch begins and ends where they do, `surroundings.py`, a tunnel's profile as `finish.py` lays it,
and the entry written where it stands. Sokol keeps its buildings and trees (`buildings,trees`), set by hand. Rerun
from the maps before it on the same extracts, it gives the same files byte for byte.

More passes over a map entry, each writing it where it stands:

- `streets.py map.js osm.json id [--whole]`: the streets the route rides, named under the mini-map in three
  languages from OSM's names (the ones OSM lacks in its NAMES); `--whole` names a route no named street runs along
  by its own name (the Sokol Racetrack, Kyrbaltabay -- Tuganbay).
- `turn_on_road.py map.js osm.json id`: an out-and-back route turned round on its road at its far end and at its
  start -- a loop -- from edge to edge, the road going on past each turn as OpenStreetMap has it (`"onward"` roads,
  drawn as the route's own) (Kyrbaltabay -- Tuganbay); a loop turned at its start finishes a race on its way back
  past its line.
- `roads_ahead.py map.js osm.json id '[{...}]'`: the road a route turns back on or turns off, going on past the turn as
  the route's own, each half of a dual one.
- `same_places.py maps/<map>/map.js`, the last of all, and again after any route of the map is built anew: a street two
  of its routes ride is given one look and the same houses round it on both. A pair not in its `SHARED` yet fails
  `tests/test_virtual_ride_same_places.py`; add it, the giver the route whose look there came from photos.

A route's picture for an event's link card is its view in the virtual world, `maps/<map>/views/<id>.jpg`, 1200 by
630: rendered from its scene (headless Chromium draws it with SwiftShader), a rider in front of what the route is
known for; the site puts the logo, the day, the time and the title over it (`calendar_app/ride_picture.py`).

Sights for a route: a sight that spreads over the land (a cable car, ski jumps) stands each of its parts on the land
under it and marks them (`userData.stands`), a dam lies on the land it crosses; one that lies flat on the land (a
rink) gives its pad (`addObject`'s third argument) and the ground under it is laid at its level; a building
OpenStreetMap outlines is the `building` object, its name lit on its roof; its `reach` keeps it to the routes it
stands on drawn land for. A hill a
sight stands on gets a detail grid in the map's relief (SRTM 30 m about 150 m apart, through OpenTopoData), and the
summit itself one 30 m fine: between points 150 m apart Kok-Tobe's wheel stood in a dip 24 m under its top.

## Mistakes made on earlier routes -- look for each on a new one

Each was found by the maintainer riding a route; the engine or a tool now avoids it, and a test pins it.

- **A lake's shore in squares.** The land under a lake was laid level below its water inside the outline and left as
  it was outside: the land's cells, 40 m across, then cut the water at their own corners, and Big Almaty Lake's shore
  ran in squares seen from the road (the maintainer, 2026-12-18). A lake's pad has a shore (`objects/lake.js`,
  `sinkUnderPad` in `js/world.js`): the land on a slope through the water's level by its distance from the outline,
  so the water meets it along the outline; `tests/e2e/test_virtual_ride_surroundings.py` holds it. Look at a new
  lake from above.

- **One half of a dual road** (the small ring, 2026-12-25). Its other half is the route's `other`, its median, width and
  lanes measured from OpenStreetMap every 20 m: as a street beside the route it was a grey strip with no marks, no median
  and no lamps. Look for each of these on such a route:
  - *The halves' own levels.* By each half's `bridge`, `tunnel` and `layer`: at km 32.4-32.9 one runs on a flyover over
    the ground the other lies on, and was first drawn flat beside it (`other`'s fifth value).
  - *A deck that ends over the road or in the air*, where OSM cuts one bridge into two ways: every deck's two ends.
  - *Where the halves part*, the street that carries the other one on begins under its end, not metres after it.
  - *What stands beside the road* -- a bridge's piers, traffic lights, lamps, trees -- is beside both halves or on the
    median: 37 lamp posts stood in the oncoming lanes.
  - *A street under the route's own bridge* that OpenStreetMap marks `covered` has no `tunnel` and comes with those on
    the ground: beside a cutting it was taken for one over it, a roof 2 m over the road. For every `bridge` of the ways
    ridden: what passes under it; for every roof: the source's `tunnel` as long as it, and 4.5 m over both halves.
  - *What crosses under* -- a river's walls, a street's -- keeps under both halves, not the route's own alone.
  - *Roofs over ramps and painted gores* are on the satellite picture alone, the map has neither.
  - *A street photo taken from the other half* shows that half's right side, the rider's far left: note its heading.
  - *A street sunk below a flyover.* OpenStreetMap's `tunnel` ways under a roundabout that itself lies under the route's
    flyover (Zhansugurov) are an open cutting between walls, the roundabout's bridges over it: drawn on the land, they
    crossed the roundabout at its level. It is an `under` whose points carry a third number, metres under the land
    (`underCuts`), its two halves one street as wide as both; the ways of it left out of `roads`, those crossing it kept.
- **Turning back.** A loop round twice the road's width was drawn as a ring where the road goes straight on
  (Kyrbaltabay): riders turn on the road itself, from edge to edge, and the road goes on past the turn as OSM has it
  (`turn_on_road.py`, `"onward"` roads). A loop turned at its start finishes a race on its way back past its line.
- **Laps.** Every route is ridden lap after lap: a route from one place to another, its finish stopping the ride, is
  no longer made (the maintainer, 2026-12-05).
- **The land under a sight.** A coarse relief grid set a sight in a dip (the wheel above) or buried it (Medeu's
  rink, 22 m): give a summit a fine grid, a flat sight its pad, and compare the sight's base with SRTM's height there.
- **A sight no rider sees.** A ring thinner than a pixel from the route (the wheel's rim from 1.4 km), a tower behind
  buildings, a business centre no route passed: check each sight from the route at the game's field of view (98
  degrees, not only zoomed in) -- the line of sight over the land and past the buildings -- and draw what is thin
  from afar as lines (wireframe) or thicker the further it stands.
- **Land and roads that do not meet.** Ground over the road (984 points on Medeu), roads round the route sunk in
  folds of the land (6 m), OpenStreetMap's buildings hanging over it (9 m), a street beside a tunnel's ramp over its
  cutting (3 m): the engine handles each now (`sinkUnderRoad`, `onLand`, `footOf`, streets narrowed to the ramp's
  wall); the scene tests find a new case.
- **Jerks.** Heights in steps of 10 points of grade, corners as straight lines between points, a rider swinging round
  a corner in four jerks, a turn of a lane's radius entered at once: heights averaged, positions on a cubic,
  curvature easing in -- the smoothness tests (`test_a_rider_turns_through_every_corner_smoothly`) pin them.
- **A place passed twice.** A loop that passes its start again put that turn's points -- and their rider's line -- at
  its end: a point lies where the route first passes it.
- **Testing a part.** A run of a few tests missed a failing API call and tests whose stubs the page outgrew: after a
  change to the engine or a map, run the four files whole -- `tests/test_virtual_ride_maps.py`,
  `tests/e2e/test_virtual_ride.py`, `tests/e2e/test_virtual_race.py`, `tests/e2e/test_virtual_ride_surroundings.py`
  (`-n 6`; a test that fails only under that load passes on its own: rerun it alone before chasing it).
- **A climb ridden up and down one road** (the Cosmostation): by place along the lap the way down's barometer was
  taken for the way up's, 500 m off on a mountain road -- `build_route.py`'s `out_and_back` takes the way up alone,
  its heights from its records in order; `end` stops it where the asphalt ends, not where the ride went on foot; a
  detour off the road and back (water, a stop: 14 minutes at 16.4 km) is cut out; `turn_on_road.py` turns it there on
  a straight. Ask where the road really ends and look at the track's walking part (slow records) before choosing.
- **A tunnel that is a dam's gallery.** OpenStreetMap's tunnel under a mudflow dam got the 6.5 m dip of a tunnel cut
  under the ground: the road through a dam keeps its barometer's level and the dam stands over it as a sight
  (`surroundings.py` skips a tunnel inside a `waterway=dam`; `objects/checkdam.js`).
- **Under a wood SRTM has the trees' tops.** Of a level yard under spruces it made a bank 12 m high by the road (the
  Cosmostation, 16.4 km; review, 2026-12-27): where a film or a photo has level ground, those points of the relief's
  detail go down to the road's height, and a test holds them there.
- **A dam SRTM does not know, or knows.** SRTM is from 2000: a dam built since (Ayusai's, 2023) is missing from the
  land. One the route climbs is the land's own, not a body laid over it: a detail of the route's relief with `"fine":
  true` (`js/maps.js`), its heights every 8 m worked out from the measured plan -- the level lines held (crest,
  berms, the road less .25 m, the stairs' slopes), the rest evened between them. As a body its face ran on past the
  lowest road, a bank 6 m high behind its blocks where the film has level ground (review, 2026-12-27), and its crest
  lay 40 m from the real one, so that nobody read it as a dam (the maintainer, 2027-01-01). Open boxes, a chute, a slot
  are a sight (`objects/spillway.js`) whose pad gives `boxes`, the land left out whole under it; its walls' tops come
  from the land beside them, taken at each box's lower end, or they stand over the stair. What lies level with the
  road beside it goes in under the asphalt's edge, as a lay-by does; the app's grass is kept off by `T.roadsDrawn`.
  An older dam (Big Almaty Lake's) is in SRTM, smoothed: its crest goes a few metres over SRTM's or it is not seen.
  Medeu's, 150 m high and in SRTM too, was given its whole height a second time and hung over the rink like a lid:
  `objects/dam.js` takes what stands over the land's own heights (10 m), its stair, its terraces and its rows of firs
  lie on the land, and nothing of it may be open from below
  (`test_a_dam_the_land_s_heights_know_lies_on_them_and_hangs_nowhere`).
- **One traffic light of OpenStreetMap's is not one light.** It puts a `traffic_signals` point on each way of a crossing, so
  Medeu had lights in pairs along the kerb with no crossing between them (#802). Each light is written for its riders:
  `signals`, its place, their heading and its sign, on their right, 2 m past the stop line; the crossing is an edge,
  `"k": "zebra"`, measured off the satellite (the axis, the slant, which stripes are yellow) and given its sign from a
  photo. A zebra keeps to its own road: over the street that meets it there it lay on the grass
  (`test_each_way_s_traffic_light_stands_alone_before_its_own_crossing`, over every route with `signals`).
- **A river beside the road, higher than the road.** Its water follows the relief, whose cells are 100 m across in a valley
  no wider: by Medeu's road it ran up to 5 m over the asphalt and fell 7 m in 20. A water's `"below"` keeps it so many
  metres under the road beside it, falling as evenly as the road climbs; pieces of one river are joined first
  (`test_a_river_told_to_run_under_its_road_does_and_falls_as_evenly`).
- **A business's name.** A new thing gets none; the names already in `LOGOS` (`tests/trainer_page.py`) stay, as the maintainer
  agreed on 2026-12-31 (#804).
- **Coarse land on a long route.** 64 km out and back had the land in cells 50 by 85 m under a 260-cell cap: the
  serpentines lay on smooth mounds. The land keeps 40 m cells up to 200 000 points now; look at a serpentine from
  above after a change to the land.
- **One object file stopping another.** Two files of `objects/` declaring one constant at their top (`DAM_STEP`):
  the second never loaded and Medeu's dam left the map with no visible error --
  `test_every_object_file_loads_and_adds_its_object` finds it; prefix a file's constants with its name.
- **A sight facing the way down.** On a road ridden out and back, a sight's nearest point may lie on the way back:
  a sign read on the way up gives its turn (`rot`).
- **What the maintainer remembers of the colours.** In the Big Almaty gorge grass gives way to stone from 2600 to
  2800 m and snow lies from 3000 m, white from 3200 m; woods follow OpenStreetMap's `leaf_type` (spruces, broadleaved,
  mixed), not one kind at random. A route's own films may tell it nearer: in early October snow lies in the gullies over
  Big Almaty Lake from 2750 m and whole from 3200 (`land.snow`).
- **A road hanging over its slope.** On the Cosmostation's serpentines the road hung up to 30 m over the land: a
  gorge's road lies on an earth fill down to it (`addFills`), and where its own way back made the room beside it read
  as none (`roomBeside`), no fill was built -- the same road ridden back is not a neighbour. A road a sight shapes
  the land under (the Ayusai dam's hairpins, `SHAPES`) gets no fill: the land is moved instead.
- **Rivers that climb.** Drawn on the coarse land, the gorge's river climbed onto the road's shelf and down again: a
  gorge's river runs down its bed now (`carveRivers`, never rising). Each corner of the land under it comes down to
  the river's height where the river is nearest to that corner, and one of the road's own triangles no lower than the
  road's bank goes (`FILL_SLOPE`). Cut to the lowest of the river in the cell, and the road's not at all, the land hid
  four fifths of the rivers beside the Cosmostation's road and two thirds of Medeu's on the web (audit, 2026-12-24;
  a test holds a quarter); cut again and again after the water, a slope of 1 in 3 turned into a canyon 38 m deep. A
  river's water area whose shore falls more than 3 m is drawn by its line, not as a flat sheet across the slope, in a
  gorge and wherever the map's river runs through it. A band's heights come by the point's
  index: its edge points carry no height, and one NaN culled all the water, lakes too.
- **A pipe laid as the land waves.** The BAO pipe lay half a metre over the land: it went up 25 m in all, bent every
  3 m, humped at each side of the road and hid behind our own bank of rock. A penstock runs straight from one anchor
  block to the next, level or down (issue #806), so its line in the data is its blocks, each with the height of the
  tube's middle: their places off the satellite, their heights from our own land and the road's crossings, never
  rising. The land gives way, not the tube: a trench cut as a river's bed is (`T.trenches`, `carveRivers`), a box left
  out of the land where it goes under the road (`channelsOf`), the road over it on a slab .6 m thick with a low kerb
  under its rail (`overCuts`). Its thickness is one number, `d`; made thicker, see first whether it still goes under
  the road. Nothing of the route's own may stand in its way: two poles stood in the tube.
- **A fill ending in the air.** A serpentine's fill stopped half way to the stretch below, high over it: from that
  stretch its underside hung overhead like a roof. It comes down to the other stretch's bank now, ends on the land
  past 80 m, and is grass as the slopes are; it falls from the shoulder's edge, or the shoulder and its guardrail hang in
  the air. Brought down to the stretch below's edge, it lay over that one's shoulder and road (the Cosmostation's
  serpentines, 2026-12-02): it ends clear of them, steeper where it must. Look up at the stretch above, and along the
  shoulder below, from the saddle on every serpentine.
- **Trees where the rider is.** Thinned evenly with woods kilometres off, a forest beside the road stood in scattered
  trees, and a wood drawn round a valley planted its river. The woods by the road take their trees first, none stands
  in the water; where the maintainer knows a forest OpenStreetMap lacks (the Cosmostation's spruces up to the Alpen
  Rose), the route's `firs` get its rings and the map's comment says whose word it is.
- **A road over the land with nothing under its edges.** The land is laid 1.2 m under the road, and only a gorge's
  slope falling away had a fill: on every route the road and its shoulders stood over a gap a rider looked into, and
  the riders stood on the route's line, their tyres 7.6 cm into the asphalt drawn over it (the maintainer, 2026-12-01).
  Every edge over low land has a bank now, under a road meeting it or running beside it too, and a rider stands on the
  road as drawn. Look along each edge from low beside the road, and at the tyres from the side.
- **A turn on a road too narrow for it.** At the Cosmostation's top the road ends: a turn from edge to edge of its 7 m
  broke its road into triangles. Where the road ends, `turn_on_road.py ... circle` turns round a circle of asphalt.
- **What goes on past a turn.** A dual carriageway turned back on across its median, or left for its frontage road
  (Granfondo), read as a loop with grey pieces of road ahead: `roads_ahead.py` draws each half on ahead as the route's
  own, down a cutting where it goes under the route; a stretch on a narrower road gets its width and lanes
  (`narrow.py`). Ask how the riders really turn there: the GPS shows where they went, not which roads go on.
- **A sight passed twice.** Told at its nearest point, Flow Park came on the wrong side: on a road ridden both ways
  it is told at its first pass, and a sight beside a road ridden out and back on two carriageways can be told as on
  the mountains' side (`"told": "mountains"`).
- **A sign read one way only.** Turned as the video down the road showed it, the kumis board had its back to those
  riding up to Ushkonyr; so had the picture boards there, the Alpen Rose, the Cosmostation's sign, the pine's signpost,
  and Kato Platres' welcome read in a mirror (the maintainer, 2026-12-26: "it should stand along the road, then it is
  read on the way there and on the way back"). A place's sign has its words on both faces, its posts under it and off
  them; a small board stands along the road, its face to it. Only the ride's own, a U-turn's, is one-faced.
- **One road up and down where traffic splits.** Medeu went down its way up reversed: where OpenStreetMap draws the
  road as two one-way carriageways (below the mosaic, below the cable car, round the island at the rink) its riders
  went down the way up, and it turned round on a 9 m road at 3.9 m -- the road's inner edge folded over itself, the
  track's 4 m points drew the turn in three strokes, and the carriageway down stood beside it as a stub of side road
  (the maintainer, 2026-12-03). Match the way down to OpenStreetMap's `oneway` as well as the way up:
  `carriageways.py` puts the way back on the other carriageway and turns round where the carriageways come together
  at the island's tip and the road goes on as one, a lane each way: on that road, as `turn_on_road.py` turns a route,
  the two ways meeting at the tip. A circle round the junction read as a pedestal, the road on up the serpentine
  running into the hill (the maintainer, 2026-12-04); where the satellite shows a square there, on its asphalt ("A square
  drawn of ribbons", below). A median is measured from the carriageways' own edges, not the route's width.
- **A road parting in crooked pieces.** Medeu's carriageways, each its own width from OpenStreetMap's lanes (3.8 m,
  7.1 m), narrowed the road on a curve 20 m either side, its markings stuck out of the narrowing, one lane both ways
  turned into two each way, concrete barriers stood between them like blocks, and the two lanes side by side stood up to
  a metre apart in height (the maintainer, 2026-12-04: "one lane each way, a neat fork"). Each carriageway is one lane
  of the road (a `narrow` stretch of one lane, half the route's width): the page draws it as that lane, beside the
  other way's while the two run within a lane of each other and on its own apart, the later way's at the earlier's
  height there (`js/track.js` narrowHalves), with no barrier by it; `carriageways.py` gives the way back the way
  there's heights where it runs within 20 m of it, the difference carried straight along the way between such places
  and eased out over 60 m where they part -- weighed by how far apart they stood, the way down round the rink's island
  was held up at a corner of the way up and fell 17 %. `test_a_road_parting_into_a_lane_each_way_leaves_no_gap_and_no_step`
  finds a hole or a step where a road parts.
- **A square drawn of ribbons.** By Medeu's rink the road runs over a square: its lanes parted by paint alone, islands of
  grass round a fountain, car parks between the way up and the way down. Drawn of OpenStreetMap's roads, each a ribbon
  on a shelf of its own over uneven land, its edges by the turn were torn to pieces (the maintainer, 2026-12-28). Where
  the satellite shows one asphalt, draw one: `grounds`, a ring of "tarmac" with "lawn" and "slabs" for its islands, over
  a `detail` grid of the relief level across the road, the route's cells `fine`; the lanes on their middles as the
  satellite has them, the turn on the square's asphalt; the paint between them `hatch` edges with "up", the islands'
  kerbs low walls along their own `pts`; no ribbon of a side road over it, each cut where it runs onto it, and no bus
  stop on the asphalt (the page keeps trees, lamps and banks off it).
  `test_a_square_lies_level_with_the_road_over_it_and_nothing_grows_on_its_asphalt` measures one from the road.
- **A lap changed at one end moves all along it.** Its samples stand 4 m apart by its whole length, and a place told by a
  point is the nearest of them: with the points by Medeu's rink moved, a rock face and a pavement's corner 2 km before
  began 2 m sooner, over the river by a bridge (2026-12-28). After a change of points run the checks of the whole route
  and look at its bridges again, not at the changed place alone.
- **What a new square pushes aside lands somewhere: look where.** A lamp, a sign or a tree whose place the square took
  goes to the next free one, and the first free one may be the other way's shoulder: when the square by Medeu's rink was
  drawn, a lamp of the way up came to stand inside the kerb of the way down, right by the flag (2026-12-28). After a
  square is added, list what stood on it before and see by eye where each thing is now.
- **A road ending in a block past a turn.** Medeu turned round at its start on Dostyk Avenue, and the road on past the
  turn was 31 m of it: `turn_on_road.py` follows the one OpenStreetMap way the route rides there, and the city splits
  an avenue into a way between each two crossings. The road stood on its shelf over the land, ending square, the side
  roads round it at ground level (the maintainer, 2026-12-04: "a pedestal"). `roads_ahead.py` with `"m"` carries a road
  on through the ways after it of the same name and class: Dostyk 1.5 km on, as Kyrbaltabay's goes into the distance.
- **A turn on the road in pieces, the road going on bare.** Past a turn on the road the route's shoulders and banks
  ended square, and the road going on lay bare on the land: Medeu's start stood on a pedestal; at Kyrbaltabay's start
  OpenStreetMap's way ran 2.8 m off the route's line, so the turn stuck out of the road going on in pieces; up Medeu's
  serpentine, the road's height easing away from the route's, the hillside ran over it (the maintainer, 2026-12-04).
  The page draws a road going on past a turn as the route's own (`js/surroundings.js`): on its way where the turn
  lies on it -- lay a turn along the road's bends, as `carriageways.py` lays Medeu's top: laid straight, its round
  stood 11 m off the serpentine, which bends 50 degrees in 40 m --, else from the route's middle, straight along it under
  the whole turn before it joins its way (`onLine`, `turnOnWay`); at the route's own height round the turn, then to the
  land no steeper than 12% (`onwardProfile`); with the route's shoulders, no wider than half the strip to another road
  going on, and banks from their edge or the asphalt's (`addOnwardShoulders`, `addFills`); the land under it as under
  the route's road, cut into a hill and filled under it (`onwardLand`, `sinkUnderOnward`); a street's own
  OpenStreetMap pieces along it left out (`alongOnward`). A turn beside a lane keeps its own rider's line, not eased
  into the lanes' (`laneLines`). `test_a_turn_on_the_road_lies_on_the_road_going_on_past_it`,
  `test_a_rider_round_a_turn_on_the_road_rides_on_its_road`,
  `test_a_road_going_on_past_a_turn_has_the_shoulders_of_the_route_s_road`,
  `test_a_road_going_on_past_a_turn_climbs_and_falls_as_a_road_does` and
  `test_no_land_lies_over_a_road_going_on_past_a_turn` find them.
- **An avenue ending in the grass past a turn off it.** Shirokaya Shchel turns off the Eastern Bypass up to the
  mountains, and the bypass ended there (the maintainer, 2026-12-26: "it must go on into the distance, we only turn off
  it"). Look straight ahead at every turn, where a route joins an avenue behind too: `roads_ahead.py` carries both
  halves on, with the median's colour, rails, trees and lamps told on them (`median`, `edges`, `plants`, `lit`). Such a
  road begins where the route's line as drawn crosses the avenue's, not at the junction's node -- a route of sparse points
  is drawn up to 2 m off its street --, and the other half told on the route runs `LEAD_M` into its own road going on:
  ended at it, a strip of grass lay across the asphalt. Over a cutting it goes on a deck between parapets.
- **One street, two looks.** Where two routes of a map ride one street, its houses had other colours on each, its
  sights stood on one alone, its other half, trees, fences and underpasses too (the maintainer, 2026-12-26: "one place
  must look the same on both"). A house's colour and front go by its place, never by its number in a list; a sight by a
  shared street names both routes in its `routes`; the rest is `same_places.py`'s. What stands by the road -- a wall, a
  stop, an arch, traffic lights -- is put by the road's real width there (`wideHalf`), not the route's nominal one: a
  street of 14 m given to a route told as 9 had its traffic lights on the asphalt. Nor on a side street's: a light steps
  aside of one that comes in at its place.
- **A house missing by a narrow road.** A house within half the route's own width and two metres of its line was left out
  by `surroundings.py`, and by the page any within 5.5 m of the road on a route that tells no `sides`: a restaurant right
  on a bend, 59 houses by Shirokaya Shchel's lanes, 30 in Olympus' villages, 51 along the Cosmostation's (the maintainer,
  2026-12-26: "the building itself is not there"). The maker keeps all but what the line itself runs by, the page leaves
  out what stands on the road as wide as it is there (`js/osm.js`). A building a place is known by gets a model of its
  own: its plan and roof from the picture from above, its walls and lettering from a photo off the road; where the line
  cuts its corner, the corner is drawn back, never the route's points, whose records are ridden. A tower or a tank mapped
  as a building gets windows and floors: it is a quiet sight instead (`watertower`), out of the route's `buildings`.
- **A roof over nothing.** The Bakytkeldy mosque's drum and dome stood by the middle of its OpenStreetMap outline, which joins
  the mosque and a house beside it into one Z: they hung over its notch, and from the road one looked up under them (the
  maintainer, 2026-12-27: "make the building look whole from every side"). Two hundred houses by the roads of five routes
  had the same, a pitched roof over the whole rectangle round a footprint with a notch: it lies over the footprint now
  (`pitchedRoof`, `js/osm.js`). An outline is looked at on the picture from above before a sight is built of it: one of
  two buildings is parted, and what stands on a roof stands within its walls. A sight is looked at from eight sides and
  from the road both ways, not from its front alone; where a ray from the rider's eyes meets a face's back first, one
  looks inside it (`test_a_great_mosque_is_whole_from_every_side`).
- **A lane count mapped wrong.** OpenStreetMap gives Seifullin's two underpasses 7 lanes between streets of 2: 24 m
  wide, their walls ran across the road beside them. `surroundings.py` takes the lanes of the ways such a one goes on as.
- **A road's mouth under the route's bank.** The bank's shelf beside the route's road, at its shoulder's height, hid
  the first metres of every road meeting the route -- 157 of the Central loop's 163 -- and showed as gaps in Medeu's
  shoulders with no road in them (the maintainer, 2026-12-04). At a road's mouth, from where the road leaves the
  route's own, the shelf is left out and the bank starts at the road's edge, under the road meeting it, the shoulder
  left out there and a sample either side (`mouthsOf`, `addFills`); a road round the route keeps the
  slope across it, raised only where a fold of the land rises over it (`addRoads`).
  `test_a_road_meeting_the_route_is_not_hidden_under_its_bank` and
  `test_the_roads_round_the_route_keep_to_the_land_across_a_slope` find them.
- **An arch askew at a turn.** A ride started at Kyrbaltabay's U-turn stood its arch at the turn's line, which leaves
  the road's middle for the rider's turn from edge to edge: one post on the road, the other past its edge (the
  maintainer, 2026-12-04). Where the route turns round on a road going on past the turn, an arch stands across that
  road at its middle as drawn -- not its way's, 3 m off under Kyrbaltabay's start --, and on a carriageway over its own
  lane -- started at Medeu's rink, it spanned the whole road from
  one carriageway with a post on the island --, each post pushed out past any road it would stand on, the other way's
  lane where the two touch or part (`js/landmarks.js` archAt).
- **Water in the air.** A gorge's river ran flat along its bed, its points 6 m apart: where a bank lay lower than the
  bed, or the land dipped between two points, its edge hung up to 3.6 m in the air and its dark underside showed
  (Medeu, the Cosmostation). Its edges lie on the land at points every 2 m;
  `test_no_river_s_edge_hangs_over_its_land` finds a new case.
- **A bridge read as a block.** On the Central loop's descent down Seyfullin Avenue, a road bridge over the route
  and its two footbridges, set in the cutting's walls, read from the saddle as one block across the road (the
  maintainer, 2026-12-15): they were taken out of its `over`. `surroundings.py` puts every OSM bridge across a route
  into `over`, so a rebuilt loop brings them back: take them out again --
  `test_nothing_stands_over_the_central_loop_s_descent` fails until then. Look at every `over` on the approach, from
  the saddle and from behind: a thin deck with its parapets reads as a bridge, one sitting in walls as a wall.
- **Granfondo 2026, ridden in the app** (the maintainer, 2026-12-21; each looked for and fixed on every real map):
  - *The land in steps.* The land by the route took the height of its nearest coarse point, 32 m apart: a stair along
    every slope. `nearest()` (`js/track.js`) reads between them.
  - *The land beside a tunnel.* Over a tunnel's zone it stood at the route's level, 1.2 m under the streets crossing
    it; it comes up to the ground line over the ramp (`tunnelCover`).
  - *A river level with the road.* The Big Almatinka and the Esentai ran flat across Al-Farabi's bridges: a river
    under a route's bridge runs down to 4.5 m under the road in a channel of its own between walls, never rising, the
    land over it left out (`riverProfile`, `channelRivers`, `addChannels`; rivers cannot flow up). A gorge's river too,
    beside the bridge (`channelsOf`): taken down there it went under the land kept for the road, and the Cosmostation's
    and the Medeu road's bridges crossed a meadow (audit, 2026-12-24). The app's river lies at the channel's height,
    not on the land left out over it (`desktop/page/streams.js`, a point's `bed`). And it comes down to the bridge
    evenly (`GORGE_FALL`): level and then 9 m down in 12, a wall of water stood before the Cosmostation's at 19.44 km,
    where the films show it foaming by the road's height (2026-12-27). The map cuts a river in two at a
    bridge: its pieces are one river (`wholeRivers`), or the one before the bridge stays level with the bank, a step
    of 3 m in Granfondo's (audit, 2026-12-24); where a fork's arms meet, their walls open (`addChannels`).
  - *A river is crossed on a bridge above it.* The page takes a river down under the route's `bridges` alone. Where
    OSM marks the river's culvert (`tunnel=culvert`) and nothing of the road, the builder finds no bridge, and the
    river came up to the asphalt on both sides: Ushkonyr's first (the maintainer, 2026-12-27). Tell a bridge at
    every river that crosses the road, its `parapet` as the place has it (0: rails alone), unless the road really
    goes through the water, a ford. A stream under 2 m wide goes in a pipe. The path along the road goes over the
    bridge with it, the rail past the path. `test_a_river_crosses_a_route_s_road_under_a_bridge` asks every route;
    look at each crossing from the road both ways and from beside it.
  - *Under the shoulder at a U-turn.* Where the route crosses over a road going on down its cutting, OSM marks no
    bridge: it is drawn as one, its sides and deck, its pavement ending 6 m short of the cutting's wall, the wall a
    parapet (`overCuts`, `cutBeside`).
  - *A slip road ending square.* Rozybakiev's slip road stopped in Al-Farabi's pavement: the route maker cuts a way
    where it runs within 35 degrees of the route and half its width of its line, and the route is drawn narrower on
    some stretches. A road stopping in the pavement goes on onto the route's road, turning onto it where it runs all
    but alongside -- never down a tunnel's ramp, on a bridge, onto one over the route, over a cutting or along an
    underpass's cutting (`reachRoute`): 147 of 148 such ends on the real maps.
  - *A street under the route at its level.* Zharokov's cutting under Al-Farabi lay under the land, two walls on the
    grass, and the street going on from it rose onto the route: the land over an underpass's cutting is left out --
    by the land as drawn, in boxes halved where they bend, the cutting going on the way its road leaves it -- no
    street or tree stands in it, and wherever the route's road lies over land left out but a tunnel's, the route is
    on a bridge, its sides and deck (`underCuts`, `outOfCuttings`, `overCuts`); a street crossing a cutting is on a
    deck between parapets, and no pavement lies over land left out, a bridge's own too (`cutBeside`, `mouth`);
    `test_a_road_under_the_route_is_seen_down_its_cutting_with_no_street_lying_over_it` holds every map's land to 90
    boxes at once, a phone's shader's own limit -- a long route's nearest to the camera, `LAND_HOLES_MAX` --, and
    `test_the_route_s_road_lies_over_land_left_out_only_on_a_bridge_or_in_a_tunnel` the road, the bridges and the
    pavements.
  - *A pavement on the road.* A piece beside the road was kept off it by one of its points: Al-Farabi's shoulder going
    on past the turn onto Granfondo's frontage road by its middle, its inner edge 1.2 m on the rider's lane; the
    route's inner shoulder round its far U-turn by its middle, folded over onto the road; a road meeting Medeu's at a
    sharp angle by its corners, a quad between them showing through the asphalt as a grey wedge; and the route's bank
    at that U-turn lay over the road going on ahead from it, the road turned on grassed over. Each is kept off the
    road across its whole width: a road going on's shoulder cut back to the route's edge, by how far it lies on the
    road between two samples (`addOnwardShoulders`, `inRoad`), the route's shoulder half the room to any stretch's road
    or road going on straight out from its edge, its corners off them too (`intoBand`), a road meeting the route under
    its road by its whole quad at the route's height between its samples -- by its nearest sample's, 4 m off on
    Medeu's 14%, it stood 28 cm out (`addRoads`) --, no bank over a road going on (`addFills`);
    `test_nothing_beside_the_route_s_road_lies_on_it` checks every triangle of the shoulders, banks, medians and roads
    round every route against the route's road and the roads going on past its turns.
  - *A sight as no-one knows it.* Kok-Tobe's TV tower was a lattice cone: it is a steel tube with two pods and a
    striped antenna (`objects/tubetower.js`, from its lighting project's elevation); Esentai Tower, its mall and Nurly
    Tau were boxes and cylinders. A city's calling card is drawn from its drawings and photos (Wikimedia Commons), the
    old lattice tower kept a lattice; look at each from the saddle where the route passes it.
- **Heights that are a relief's own noise** (2026-12-29; riders found the climbs too hard, and every route was laid
  against a ride with a barometer, or two reliefs where there was none). A trainer gives each hump of a few metres, so a road's grade over 200 m is what must
  be right; the road's place among the hills may be metres out and nobody feels it.
  - Medeu stood on SRTM alone: 1.2 km over 10 per cent where there are 90 m, 12.3 over 200 m of a road of 10.6. A road's
    heights come from a barometer ridden *up* the climb (down it, it reads late), else from Copernicus GLO-30
    (`copernicus-dem-30m.s3.amazonaws.com`, a GeoTIFF a degree) averaged over 120 to 200 m: against barometers its
    grades were 0.6 to 1.3 points out, SRTM's 1.0 to 2.0, and the two averaged no better than Copernicus alone.
  - A track's heights may be no barometer's. Both of Cyprus's had some relief's written into them -- the same place there
    and back equal to 0.3 m, which no barometer gives -- and climbed 16 per cent where there are 12, or lay level on a
    slope of 7. Lay a track's grades against two reliefs before it is trusted: where both part from it to one side, it
    is the track that is wrong.
  - Never check heights against the source they came from: Medeu "agreed with the relief" because it was the relief.
  - A street said by its two ends climbs as one ramp: `densify.py <map.js> <route> 20` first, then the heights.
  - One street, one height: where two routes ride it, or one route both ways, they take the same.
- **Five routes at once** (issue #741, 2026-12-25; each found while they were built, before the maintainer rode them):
  - *A barometer that jumps.* A device sets its height right in a jump now and then: 42 m in ten seconds on the ring from
    Polis, 62 % over 60 m where the road falls 7 %; 30 m within 400 m under Platres. Compare the ride's heights with the
    relief's (SRTM) over 60 and over 200 m and take the relief's change where the two part, before the route is built.
  - *Legs of a zigzag averaged.* Two legs of a mountain road 20 m apart were taken for one road ridden twice, their
    heights averaged, and the grade jumped at each hairpin: a lap that rides no road twice says `"twice": false`.
  - *A zigzag GPS does not tell apart.* Where the legs stand nearer each other than GPS is exact, the line ran between
    them and a hairpin was lost: lay that stretch on OpenStreetMap's way and spread the ride's heights along it.
  - *The way back in the summit's colours.* A land's colours by the metres of the route (`land.by`) given for the way out
    alone paint the whole way back as the last stretch, the summit: give the way back its own, the same in reverse.
  - *A lake's arms under the land.* An arm narrower than the land's cells drowned in it: look at a lake from above
    against the satellite's picture, its arms as well as its middle.
  - *A rock face with an open end.* A cutting's face (`edges`, `cut`) broken off at a quarter of its height showed its
    hollow back as a black flap: by a valley it goes down under the ground at both ends.
  - *Crags apart from their mountain.* Such a face, by a slope as high as itself, stood before it like a wall with a
    hollow behind (Ushkonyr's first crags; the maintainer, 2026-12-26): where the slope comes up to its crest within 3.5
    of its heights the page runs its top on to the slope and turns its ends into it (`cutFace`). What the data owes it: a
    face begins and ends where the satellite's picture shows the scar -- not across the river that runs before it (give it
    `pts` of its own beyond the water), not over a track that comes down there, and not in the crook of a bend. The
    road's level ground goes on under the foot of one by the road (`CUT_BENCH_M`), not out to one far off (`CUT_BY_M`):
    ended before it, the slope came out through the rock in teeth of grass by 15 places of the Cosmostation's road.
  - *The start line of a ring.* Its last point is joined to its first by a stretch no point of the data lies on: there the
    road swelled to the route's widest, a jog in both its edges before the arch. Look at the line from straight above.
  - *One lap's GPS is no apex line.* The rider's line at corners is the laps' mean; one lap strays as far as a lane is
    wide, and in Cyprus, where traffic keeps left, it runs on the road's other side: the rider was thrown across the road
    58 times on Shirokaya Shchel, 253 on Polis. Built from one lap, or from such a country, a route says `"apex": false`.
  - *A corner sharper than a road.* The map's line has a crossroads or a hairpin in two or three points a couple of
    metres apart; a rider jerked round it by 13 degrees in half a metre. Lay an arc there of the radius a car takes.
  - *A tree on the shoulder.* A tree placed by a picture stands a metre or two off, and where the shoulder is wide that
    is on it: `offShoulders` moves it out, but a whole row found there means the shoulder is too wide or the row too near.
  - *An Almaty hotel in a village.* A hotel, a block of flats or a first-aid post whose floors OpenStreetMap does not
    give came out nine floors high among a Cypriot village's houses: list a new place's houses by height, look the
    highest up (photos, a hotel's own page), and give the place its `kinds` or the house its floors.
  - *A lake with a sight and no water.* The place's name stood in the list of sights over bare grass. A lake near the
    road is a sight of type `lake`, its shore from OpenStreetMap; where trees or reeds hide it from the saddle, as at
    Yunnatskoe, they grow before it, seen in the maintainer's own film.
  - *A road ending before the rider's eyes.* Where the route bends off a wide avenue the avenue's next piece does not
    touch the route, so it was left out and the avenue ended in grass: look straight ahead at every bend.
  - *A flyover ending in the air.* The roads were taken within some hundreds of metres of the route, and a long bridge
    over it ended further off, 8 m up, with nothing under its end; long decks hung over 300 m of land with no pier.
    `surroundings.py` takes what leads on from both ends of a bridge however far it lies (`LEAD_M`), an edit of the
    route's own may not drop it again, and the test asks every route's bridges for it. Look at each one from the side.
  - *A crown over the lane.* A bush's leaves are wider than the place it stands at: its width, not its stem, is kept off
    the asphalt. A short piece of a cutting, higher than it is long, is a spike of rock: it is left out.
  - *A white road.* A colour measured in a photo is a sunlit one, and the ride's own sun lights it again: by a tenth on
    the web, by a third in the app at noon. Old asphalt told as the maintainer's film shows it, (143, 152, 151), came
    out at 180, Olympus's at 200: tell about 0.8 of what is measured, and look on High at noon. A pale ground too --
    pavements, marl, stubble -- or it lies there like snow.
  - *Grass on the asphalt in the app.* Its grass knows the route's road alone: a turning circle, a dual road's other half
    and any new ground of asphalt are told to it (`asphaltOf`, `desktop/page/grass.js`). A road that meets the route is
    led on to it by the page: the grass keeps off it as drawn too (`T.roadsDrawn`), not by its data alone.
  - *A thing along the road in a turning circle.* A wall, a fence or a rail told up to the route's end follows its line
    round the circle and stands in the circle's middle: end it where the circle begins.
  - *A crown in the lane.* A tree down the slope beside the road has its crown at the riders' heads, and the app draws a
    leaning one nearly twice as wide as the web: it stands that much farther out (`offShoulders`, `js/roadside.js`), and
    one whose leaves would hang low over any other stretch near it, a serpentine's next leg, is left out.
  - *A flyover open to the air.* A rail breaks where a street meets the road, not over one that passes metres below; a
    tree keeps off a road's bridge over the route as it does off the road.
  - *A side road cut short.* `surroundings.py` cuts a way within half the route's `width` and a metre of its line: on a
    lane narrower than that, a track and a junction's legs ended metres from the road. Look at each short piece near it.
- **A road drawn from films of a ride along it** (the Cosmostation, 2026-12-26; the maintainer's two films, up to the lake
  and down from it):
  - *Tie the film to the route first.* By what both have -- a bridge, a dam, a hairpin, the height on the overlay --, a
    place every kilometre or two, the way back by the road's own metres (there and back together, 65 m less than the
    route's length there). Leave out where the rider left the route. Then write down facts by stretches, each with its
    kilometre and frame, and only then draw: barriers, shoulders, lines, rock, trees, houses.
  - *Compare at the film's own season and hour.* The same place in the app on High and in the film side by side; one
    season for a route (`leaves`, the ground's colours): two films of two seasons are not to be mixed.
  - *A cutting as steep as it is.* Every face stood as Ushkonyr's rock does; there they lie back at 40 to 65 degrees: tell
    its `lean`. A face lets a stream through, 13 m clear either way -- counted in metres, the route's points stand 4 to
    19 m apart. In a hairpin the next stretch is a dozen metres off: a face leaning back at its ease laid its grass in the
    middle of the road above (`cutRoom` holds it to the room there is).
  - *A stream in a pipe.* The map's piece in a culvert is left out with the tunnels: the stream ended in the grass and
    began again across the road. Let the upper piece run on to where the lower one begins, and the page draws one river
    up to the road on both sides.
  - *Every track of asphalt.* OpenStreetMap's `surface` and `highway=track` say which are not: `surroundings.py` tells
    their colour (`c`), the place's own by its `"unpaved"` -- the satellite's hue of its bare tracks, as much brighter
    than the route's ground as there --, one on every route of the map that draws the road (half the side roads by Polis
    were asphalt with edge lines until 2026-12-27). A service road's zigzag becomes a ramp straight up the smoothed
    relief: cut it where it is steeper than a road can be.
  - *A side road draped over the slope.* The page levels asphalt itself (`levelRoads`, `js/surroundings.js`): level
    across, no steeper along than 12 % or than the relief over 100 m, half cut and half filled, at the height of what it
    meets. A track (`c`) lies on the land as it is; where it would stand as a wall -- over 30 % along 20 m, or tilted
    over 50 % -- it is left out, and no piece under 30 m is kept (the maintainer, 2026-12-31, #802). So tell a road's
    kind truly, and lead its end on to the road it meets: three ended 10 to 13 m beside the asphalt. A turn made in one
    point needs no arc of points: `roundTurns`. Strips one over another side by side (a car park), and strips of plain
    grey (a petrol station), are a yard: it lies on the land whole -- levelled one by one they stood in steps. Strips
    that only touch lie at one level, the one nearer the route laid first. The route's own bank ends at a street that
    lies lower beside it: along the Small ring it lay over a kilometre of them. A flyover of `over` is the road itself:
    its carriageways, which the map has among the roads too, are taken out of `roads`, or they lie a second time on the
    ground under it.
  - *A slope's foot.* A dam's sloping face comes nearer the road at the road's level than its crest does, and stood 0.7 m
    over the asphalt's edge: measure what clears the road there, not at the top.
  - *What stood on the ground that was moved.* The dam's face was laid anew for the level ground at its foot, and its
    spillway's steps leaned like ski jumps on it: look at all that stands on a changed piece of land.
  - *A detail of the relief under the road.* The land round a road is lifted by as much as the road runs over its relief:
    a `detail` that touched the relief under the road moved a river's bank 50 m off it by 0.9 m. Within 14 m of the road
    it keeps the relief as it was.
  - *A slab of plates lies in one plane.* A river's concrete bank (`objects/riverbank.js`) had its foot on the river's
    floor, stepped at each sill, and its joints waved like cloth: the foot goes straight on under the floor.
  - *Land left out along a bending line.* Square boxes laid end to end left wedges of land standing through the bank at its
    bends and a slit past its end wall: each ends along the bank's own section there. Look at such a thing from above.
  - *A river right by the road.* The land keeps a slope for the road, over cells 8 m wide: it lay on half the river at the
    concrete bank's foot and once right across it. A trench with `steep` is cut up to the land under the road itself;
    measure the land against the water across its whole width, not along its middle.
  - *The relief's hill under a yard.* Its points stand 45 m apart: a row of huts on level ground by the road stood half
    in mounds. Where the film shows a yard, set the points round it to the yard's height.
  - *A bridge's side across a mouth.* A side runs on 6 m past its bridge: it ends before the road that comes in there.
  - *A row of junipers as a wall.* A hedge is a trimmed box; a loose row is little trees (`plants`, kind `s`, very dark).
  - *Snow by height alone.* It lay in soft waves: on steep ground it lies in the gullies, the ribs bare (`land.snow`).
  - *What a finer land takes away.* Once the land by the road is drawn finer (`fine`), it is level beside it for some
    10 m and falls past that: a rail put where the land drops 2.5 m within 6 m of the edge went from 3.3 km to 150 m,
    unseen by every test, and boulders laid by the ground under their middles hung over the road. Count rails,
    fences and boulders before and after such a change, and look at the drops first.
  - *A width that changes.* Where one stretch of `narrow` follows another the edges must ease, not step, and the
    painted middle line stay straight: look along the road at every change of width.
  - *One opening's width for both.* The film's note told how wide one of a dam's two openings is, and the road through it
    was drawn that wide for both ways: a width is the whole road's, the wall between the openings with it.
  - *What stood there before the rock.* A cutting's face is laid over the land after the trees are planted: they stood
    inside it, 1300 there and hundreds on Ushkonyr and Olympus. They go up onto its top or its ledges. So does a row of
    poles every 45 m put one in the middle of a stream: begin the row a little further on.
  - *A bank of rock told in short pieces.* A film's rocky bank written down piece by piece, some of 20 to 40 m, left loose
    teeth of rock in grass slopes that rise as steeply themselves: such a face is under its slope but for a corner or a
    dark panel. Tell a face where the film shows bare rock, let a long one run through, and look at each short one.
  - *A board seen from behind.* The boards of arrows stood along the bend's edge, read by both ways: half of them pointed
    against the turn. Note in the film which way each one faces: `way` 1 as the route's points run, -1 back, `h` the
    height of its top -- in the films it stands over the barrier. Along a bend's outside with no `way`, both ways read it.
    Its arrows are red and white, as the rules have them, on every route, even where a film shows black on yellow: painted
    by the film, the Cosmostation's top looked wrong to the maintainer (2026-12-28).
  - *A rail's paint worn or in glare.* A road's steel rails are black and white, as the traffic rules mark them (GOST R
    51256-2018, 2.5: two metres of white to one of black, `RAIL_STRIPES`), on every route: paint a film shows faded, burnt
    out by the sun or yellow is drawn as if it had never faded (the maintainer, 2026-12-31: drawn by the film, some on the
    way to the Cosmostation were yellow and white). Black fades to yellow, white does not (the maintainer, 2027-01-01).
  - *Concrete blocks are as the film shows them*: yellow between black ends, white between black ends, or whitewashed
    whole -- yellow beside black is their own, beside white it is black that has faded. Made black and white with the
    rails, the yellow ones by the mudflow dam were wrong (the maintainer, 2027-01-01). A block's end in the shade beside
    its sunlit side reads as a black stripe from afar: look from near by.
  - *A railing of another look stays so*: red and white in life, a metre of each (`"stripes": [1, 1]`, Olympus); steel or
    concrete with no paint on it, bare. Nor does one place's barrier go on to the next: Al-Farabi's median had the yellow
    bands of the bridge before it, where a later film has a beam of bare steel (review, 2027-01-01).
  - *A told colour lost in the app.* The app picks a house's front, brick among them, by the house itself: a kiosk told
    grey came out in red brick. A house with a `c` of its own is never of brick (`windows.js`); look at each on High.
  - *A check that knew one width.* Two tests took every shoulder for 2.5 m and missed trees standing in cells: ask the
    page (`shouldersOf`, `edgeOn`), and walk the whole scene.
  - *A look the maintainer approved, a film of another season.* The Cosmostation's top is white by their own word
    (2026-11-27); a June film of the way down from it has hardly any snow. The film gave the barriers, the stony banks, the
    poles, the grass under 3000 m, and the top kept its snow. Look for their words on the place before changing its look,
    and ask in the report.
  - *A second film's stretch goes on in the first one's season and tones* (`land.by`, `leaves`): look at the last kilometre
    of the one and the first of the other, both ways.
  - *A mountain road's uphill side is a bank leaning back, stones set in it*: a `cut` with its `lean` and plants of `stone`,
    which sit half in any slope (a `rock` lies on none so steep). Its barrier stands where the film shows it (`edges`, with
    `rails` told `"beam": false`), not wherever the land falls away, and no bank of snow over it.
  - *A lay-by is one surface with its road.* A viewpoint's gravel laid on the land was a torn sheet with a strip of grass
    before it and a rail in crooked pieces (the maintainer, issue #809). It is an edge of its own, `layby`: `of` what it is,
    `w` its widths evenly along it, read off the picture from above. It lies level with the road; the shoulder, the bank, the
    plants and the one rail told along that side go out round it by themselves, for their `off` counts from its outer edge.
  - *A rail goes on where the next begins*: two told to one place come to one line there by themselves; tell them so, not
    with a gap of a metre or a step sideways between them. A rail's `off` is the same all along its side.
  - *A wall by the road is ONE edge of one height.* The avalanche walls after Kommunalnik were sixteen pieces read off a film,
    1.3 to 4 m high by turns, the rock coming over the low ones: "gnawed in places" (the maintainer, issue #802). One `wall`
    from end to end (`of` "cast": panels with joints and ties' holes), one `cut` behind it from end to end too, its foot a
    metre past the wall's back; where the film shows its top in steps, the maintainer wants it level.
  - *What stands by a viewpoint is its own*: a slab, a handrail, a path, a gazebo each at its place read off the picture from
    above (`objects/viewpoint.js`). A roof of four slopes is four tipped slabs: a cone of four sides is cut finer by the
    app's higher looks and came out round.
  - *A gorge's houses are of one storey.* Most of those the map tells no height of came out 6 m high with two rows of windows, the
    huts and the yurts too (195 along the Cosmostation's gorge, issue #802): 2.7 to 3.4 m under a pitched `roof`. A round one gets
    a cone by itself (`js/osm.js` `coneRoof`): a yurt or a tent is a white `hall` 2 m high; a shed under 15 sq m has no windows.
  - *A thing seen small in a film is looked at close before it is named*: three "bus shelters" of the notes had waste bins in them.
  - *How wide the road is, a small sight asks of the road* (`halfAt`), not of the route's `width`: a checkpoint's arms and booth
    stood on the asphalt where it is 11 m wide. And a sight keeps trees and bushes off its own place alone, `r` metres round it: of
    five gazebos told as one sight two had a spruce in them, so each is a sight of its own; the visitor centre, 46 m wide, was
    told 3 m, and a tree stood in its wall, a bush on its boards. One test walks them all
    (`test_the_small_things_by_the_cosmostation_s_road_stand_on_their_land_with_no_tree_in_them`): a ray down through each plant
    meets none of the sight's meshes.
  - *A bank right by the road is a `cut`*, never the relief's: beside the road the land is level for some 14 m. A stair goes up it
    (`objects/stairs.js`), clear of it at both edges -- measured at its middle alone, half of each step was inside, as the bank
    falls across it --, a hut stands on it (`house` with `up`); short of some 20 m its ends slope down all along it.
  - *A pylon whose line nobody knows* stands alone: a `power` line of one point.
  - *The road itself first.* Where a thing will not stand right beside the road, lay the picture from above out straight along
    the route and look whether the road is where it should be: the Cosmostation's was 3 to 7 m off at six places.
  - *Snow by the road begins higher than up the slopes* (`land.snow`'s fourth number), the road's own ground under it, not
    the range's bare slate.
  - *A film's own counter* may run 12 % long: tie it by its coordinates and check it at every hairpin.

- **A city street drawn from a film** (Dulati Street up to the lower mudflow dam and a piece of Al-Farabi, 2026-12-27; the
  maintainer's film of a ride down), besides what a mountain road asks for:
  - *Tie it to the satellite, not to the distance ridden.* The film's own kilometres lagged 15 to 45 m behind. Lay the satellite
    picture out along the route -- metres along, metres across --, find each crossing, arch and stop line on both and tie
    seconds to metres by them. The satellite gives places and widths, the film the looks; where the two differ, the newer.
  - *Behind a kerb is a lawn or a path, not a paved shoulder.* `path` with `"lawn": true` is level grass as far as it is told or to the
    first road, and trees, rails and fences stand on it; a path of asphalt or slabs is told its width and colour. The town's
    pavement (`sides`, `by`) is then as wide as the paving, or .2 m under a lawn: the kerb's own top.
  - *A street's tall trees are `elm`s.* A `d` scaled up to a street's height is a pale gnarled tree on High; an elm is dense and dark,
    its trunk bare to over a rider's head. A great round one is three elms standing close, bushes at their foot.
  - *Flower beds are not a hedge.* Behind a path lie many short low beds, each of its colour, grass between them: a `hedge` with
    `"of": "flowers"` for each. Told as one long smooth one they read as a yellow pipe along the kerb (review, 2026-12-27). Cut
    the film into a strip of what passes behind the path, two frames a second, each marked with its metre, and read them off.
  - *Private houses.* OpenStreetMap's low houses with no height stood as flat boxes of two storeys: 3.4 m under a pitched roof of
    the colour the satellite shows there, a shed 2.6.
  - *A striped island before a slip road* is paint on asphalt: a `hatch` with `"flat": true`. Told as a shoulder's, it hung a metre
    over the bank, for no shoulder is laid at a road's mouth. White paint on asphalt leaves half of its band bare or
    more: `"part": 0.55`, the asphalt's share (.27, the default, is a red island's white stripes). Without it the square by
    Medeu's rink came out three quarters white (2026-12-28): measure the stripes from above or on a film's frame.
  - *Towers.* Over 47 m a house is of glass on medium and high unless the route tells it a warm colour: tell each one the film shows.
  - *A street under the avenue comes up by its own ramps.* `under` with two points goes straight on for 110 m; its curls ended as
    a slab in the grass. Give each point its depth, from the map's ways past the tunnel's mouths, to 0 a few metres over the
    street that goes on (`test_a_street_sunk_under_a_route_comes_up_onto_the_streets_it_goes_on_as`).
  - *One half of an avenue, two routes.* What is filmed on one half is seen from the other one's route across the median: write it
    into the route that gives (`same_places.py` SHARED) and run that script; `lone` trees and edges with `pts` go by hand into both.
  - *No cars.* None stands or drives on a route, no bus at a stop (the maintainer, 2026-12-27); and no business by its name.

- **A dual road, a bypass, a race's laps** (Al-Farabi Avenue, the Eastern Bypass, Granfondo 2026's big lap and small one,
  Medeu, the old town and the centre, 2026-12-28; the maintainer's films, a race's film and track, the satellite):
  - *The newest film wins* where two disagree on a look -- a rail's colour, flower boxes, a wall painted since --, the
    satellite on a place or a width. A race's film is cut: tie each piece by its counter, then check at the crossings.
  - *A street two routes share is changed where it is given.* `same_places.py`, the last step after any route of the map is
    built anew (never cut its output short), lays the giver's stretch over the taker's: a thing changed in the taker alone
    comes back as it was. Bridges, flyovers, streets and points it does not carry: by hand into both.
  - *A route that rides both halves* takes the second from the giver's other half, its things past the median on side -1.
    Only two routes that ride a half each describe each its own.
  - *Two halves lie clear of each other*: half their widths together at least .6 m short of the distance between their lines,
    measured all along. A narrow median has one rail; two halves in one cutting have piers between them, not a wall; the
    other half is marked as its own riders see it.
  - *Rows of `narrow` abut*: each is eased over 20 m outside itself, and of two the wider wins.
  - *A ramp by its kerb, a junction from straight above*, the app's picture beside the satellite's of the same place and size;
    what is tall leans on the satellite's. A lane that splits off takes its marks and edges with it.
  - *A road going on to a flyover has heights of its own* up to the deck's foot, and begins under the route's own road. A lane
    or a bay beside a ramp is a road of its own along the ramp's edge; a yard over 12 m wide is laid in strips of 9 m, 6 on a slope.
  - *A row of trees by a kerb is elms*: a `d` is pale in the app whatever its colour, several stems from the ground. `broad`
    says what the mapped broadleaved trees of a city are. A pine on a median stands in its middle.
  - *Concrete in the shade* shows at less than half its colour in the app: a cutting's is told pale (`concrete`), its facing is
    `ashlar`; a white board fence is a thin `wall`, for a `fence` of sheets is dark on the rider's side.
  - *Posts past the stretch the maintainer lit* are `posts` with an arm and no light: `lit` is theirs, not a film's.
  - *A city's relief sees roofs and crowns* (SRTM): open it, even it out, bring it to the road's heights and mark it `"evened"`,
    or the map's coarser details lie over it. Under a road drawn `fine` a pit at a gap shows at once.
  - *What is there already.* List the sights within 100 m before adding one. Bus stops come from OpenStreetMap, within 60 m,
    on neither half's asphalt, no tree in them. A route kept in a file of its own needs its own zones of sound, and its id in the
    `routes` of every sight it passes.
  - *Whole numbers.* `bridges` and the two ends of a tunnel's ramps are numbers of points with no fraction,
    unlike an edge's `from` and `to`.
  - *A kerb runs through a crossing and is cut there by itself*; a pavement behind a lawn lies on a bank of its own.
  - *Look from the rider's own line*, and at the horizon through a long lens: the middle of the road hides what stands by it.

- **An industrial zone's lap** (the Industrial Zone, 2026-12-27; the maintainer's film of a race of four laps, a ride's
  track, the satellite):
  - *A device's heights come late.* On the street ridden down and up again the two passes stood 3.7 m apart: the barometer's
    heights were written 8 s after the places. Slide them back along the time until the passes agree (0.6 m), then build.
  - *A street ridden both ways is one line.* Lay the way back on the way out's own points, turned round, heights and all, and
    tell `narrow` for both passes at the same points: up to 15 m out of step, its lines bent where its width changed.
    The rider's turning round (issue #816, `js/turn-round.js`) goes by it, the map naming no place: within 2 m of each other,
    at one height to half a metre and facing each other, the two ways are one road to turn on. Ride a new route through
    `twinAt(world.T, s)`: none for a few metres in the middle of a plain road is a line out of step there.
  - *A junction is level.* The page evens a route's heights out over some tens of metres: falling 2 to 3.5 % through a crossing,
    the lap put its rider 6 cm under the asphalt of the street going on. Level its heights for 24 to 50 m either side.
  - *A street ridden twice has one height.* Evened out the same way, the pass that turns off downhill lay 1.2 m under the other's
    asphalt by the corner. Fit both passes' heights together until they lie within some centimetres, the descent begun past the
    corner (`test_a_road_ridden_again_lies_where_its_first_pass_drew_it`).
  - *A street going on begins before the turn*, 10 to 25 m back under the lap's own road: from the turn itself its square end
    showed, and a gap at the corner. One that comes out on the route again further on is a plain side road, not `onward`:
    the page takes the second meeting for a crossing under the route.
  - *Each corner from above, layer by layer.* The road, the streets, shoulders, banks and the land flat on one picture: bare
    land between two of them is a hole a rider sees as a step.
  - *Widths off the satellite.* Measure each street across the picture every few hundred metres: the map's lane count gave
    14 m where the asphalt is 9. A kerb stops short of a turn's inner corner and at every mouth.
  - *Halls and yards.* A warehouse or a works' hall is `"kind": "hall"`: sheets, no windows. A yard's ground is
    `land.fields`, `[colour, ring]`: written flat, colour and points in one row, none was drawn and nothing said so. Run
    `tests/test_virtual_ride_maps.py` after the first build, before looking.
  - *Leave the race out.* Its fences, banners, marshals and parked cars are the day's, not the place's.

- **A coast and its villages, two long routes without a film** (Polis and Olympus, 2027-01-02, #812; the maintainer: "a great many
  villages and houses, farms and gardens, and yours has none"):
  - *An empty plain is a gap in the map, not the place.* Count the houses on the satellite against the map's, village by village,
    before a route is called done; then its orchards, greenhouses, yards, poles and lone trees.
  - *A village house* is `"kind": "home"`: a plain box of one to three floors, its roof flat or tiled; `"stone"` is one of blocks,
    `"ruin"` its walls alone (`building=ruins` was left out, and a whole abandoned village with it), `"greenhouse"` bays of film,
    `"bows"` one without its film (`js/homes.js`).
  - *An orchard stands in rows across its strip.* Drawn tree by tree, a plain of them nearly doubled a frame's time: past 30 m
    from the road one tree stands for four, past 100 m for nine, half as big again, and none is drawn past 1.5 km.
  - *The land far off has the colour of what covers it*: `land.cover`, a coarse raster of it by classes -- a wood, scrub, an
    orchard, dry grass, bare rock. Colours by stretches of the road alone made a desert of the hills over it.
  - *A rail, a cut, a fall change sides at each hairpin.* One side told for a whole climb stood the rail against the bank: where the
    land falls 5 m within 30 on one side is where it stands, checked on photos.
  - *Wires hang on wooden poles, and a village's lamps on them* (`lines` of the kind `minor`, `"lamp": true`), no city's posts;
    a pole stands out of houses, walks and side roads.
  - *A hump's teeth, its board, a kerb of two colours, flexible posts* are `paint` from a width to a point, `chevrons` of
    `hump`, a path's `kerb` and `posts` with `bands`. A pair stands for its two ways: turn each to its own riders.
  - *A church is not any church*: a barrel under tiles, a flat porch, a door to the south, its own place -- OpenStreetMap had
    drawn the chapel's outline off a shifted picture, 6 m too near the road.
  - *Nothing grows in the sea*, no house stands in it: by a coast a tree's ground is its shore's height at least.
  - *A bush is soft lumps*, not a ball with faces, which reads as a boulder; it stands clear of walls, hedges and walks.
  - *What is read off the satellite is set by the road's own metre and how far off it*, not by its coordinates: our line lies up to
    3 m beside the real road, and a churchyard's wall laid by them began on its axis, in the lane of those riding the other way.
    Look at each sight from both ways.
  - *Measure a frame by turns*, the tree before and the one after, at the heaviest place of each kind: a village, an orchard.

- **A circuit** (Sokol, 2026-12-27, 2026-12-28) is a place of its own, not a road with a fence on either side: `"scenery": "racetrack"`
  levels the land round its road, `grounds` is what is laid on it and `track` what stands by it (`js/racetrack.js`).
  - *It runs straight or turns, nothing between* (the maintainer, 2026-12-28: the start straight and its borders waved, by up
    to 4 m). A line laid through the asphalt's middle measured every few metres carries the noise of each measurement. Sum a
    straight's two edges over its whole length on the satellite, lay it as one line, and fit arcs of one radius with an even
    change between them to the bends; then every kerb, wall, rail, lane and edge of a ground beside it goes parallel to that
    line, at the one distance its own readings give on the whole, never through the readings one by one. Heights kept to
    0.1 m step the grade: even them along the lap, two decimals. A barrier round a bend goes in arcs, not from corner to corner.
  - *Each barrier where it stands.* Rails and fences drawn a set distance off the asphalt's edge ran across the links and
    stood in the pit lane. Trace each on the satellite, lay the drawn data over the satellite's picture and look, corner by
    corner; then `tests/e2e/test_virtual_ride_racetrack.py`: it found three the eye had passed.
  - *Three sources, each for its own thing*: the satellite for where, photos for the colours and heights, a film of a race
    there, the newest first, for what a rider sees from the saddle. Read a colour off several photos: one taken against the
    sun is no colour. A game's render shows what its maker drew: two gantries over Sokol's back straight came off one, and
    the place has none (the maintainer saw one of them on a single leg, 2026-12-28).
  - *An arch has both its supports*, each past the road's edge, its beam closed square on them: look at it from both ways.
  - *A film's own map lags*: Sokol's by some 50 m. Find by how much at a thing seen in the frame and on the satellite, a
    bridge or the arch, before reading any place off it.
  - *A painted band is measured, not guessed*: read off the satellite how green or blue each metre past the road's edge is,
    every 5 m along; two bands put down by eye lay 2-3 m too near, one of them on the road.
  - *Tyre marks* lie over the asphalt at both edges of their band, for the road falls along its way; and what is drawn over
    things and seen through casts no shadow in the app (`casts`, `desktop/page/shadows.js`): theirs striped the road.
  - *Asphalt is seldom grey*: Sokol's is a warm brown, its paddock paler, its run-offs green and blue, its kerbs red and white.
  - *Flat things flicker far off*: what lies on the land a few centimetres up takes `laidOver` with its layer.
  - *A race is not the circuit*: no banners, sponsors' names, tents, cars or people off its photos.

- **Cliffs, tunnels and giants made up** (the Sea of Monsters, 2027-01-02; the author's eye and its own rides found these):
  - *A drop beside the road reads as a black wedge*: all that is seen of the land past the shoulder is its shaded side. A
    parapet of stones stands along it (`edges`), and the rock is of a lighter colour. Find where the land falls away by
    reckoning the land's height a few metres off each edge all along the line, not by eye.
  - *A thing set by one leg of a serpentine stood over another*: a waterfall's rocks covered half of the road one leg down.
    A big thing is measured against the whole line: `test_nothing_that_grows_or_stands_on_a_kids_route_is_drawn_over_its_road`.
    And a pirates' cave set 14 m from the lower leg hung half buried in the cliff between the two, its chest seen by nobody:
    a big thing goes where the land rises by a metre at most across its foot and lies near the road's height, then is looked
    at from the saddle.
  - *Windows in a tunnel's wall* showed the whole mountain's thickness between them, dark triangles from the saddle: a run
    of windows has one thin wall all along it.
  - *A day's own luck hid a fault*: the rainbows are set anew each day, and on one day in five one stood inside a tunnel. Four
    reviews and a film of the whole ride saw a single day. What is placed by the day's seed is tried over hundreds of days
    both ways (`test_a_rainbow_by_the_sea_stands_over_the_open_road_on_any_day`), and the film is taken on other days too.
  - *Where an animal goes, not only where it stands*: on every day looked at the giant swam through the seals' rocks, ships
    through the stacks, gulls through the bridge's towers; each one's middle stood clear. What moves is tried by its whole
    round against all that stands there (`test_on_no_day_does_a_creature_of_the_sea_s_route_go_through_a_thing`).
  - *A gap measured where nothing is drawn*: a mesh keeps points no triangle uses, a pavement's where there is none. Measure
    what is drawn by rays or by triangles, never by a mesh's points.
  - *Spray as white balls*: 140 opaque ones were discs from the saddle; 320 small ones, soft at the edge and half clear.
  - *Each figure drawn by itself*: 540 draw calls a frame on the rocks, twice the other routes': a `flock`, one mesh for a
    bridge.
  - *There and not seen*: the sea's monster swimming back under the bridge was hardly noticed from the saddle: its back now
    comes out of the water there, with foam behind it.
  - *Colours told twice*: such a route's ground is drawn by its land's colours (`land.by`, the script's `GROUNDS`), not by
    its biomes' `ground`: change both.
  - *A giant's way measured at one place* (this and the next four: the review): the sea's monster swam by the glass tunnel
    along a line taken at the bridge's middle, and in every other round went into the floor past the abyss, in one of
    twenty through the glass. A big thing's way is measured against road, floor and glass along its whole stretch, round
    after round.
  - *One on its feet is no flier*: gulls and ravens set to walk kept a flier's leave to be over anything and its speed --
    up to 2 m over the sand, running at 6.5 m/s --, and goats stood on the serpentine's next leg. A kind is tried in each
    way it moves.
  - *The other way round* the bridge's towers were still told from its far end on, and its cables, hung from one to the next,
    went 30 m under the water; a plate told of the bridge ahead past the bridge, by the finish. What is told from one end, or
    says "ahead" (a plate's `"way"`), is looked at both ways round.
  - *A strip down the cliff*: where the land's cells left a notch under the verge, one row of the road's bank ran 20 m down
    to the leg below, its neighbours ending at the verge. By the sea a bank only closes the notch (`addFills`).
  - *Water hidden, not left out*: where the glass tunnel comes out of the sea, lids no one sees hid the water in it; the camera
    cut off the one next to the rider's eyes, and a band of water stood across the view for two seconds. What may not be seen
    in a place is not laid there (`seaHollows`, `addSea`). Where the eyes go through a surface the ride is looked at metre by
    metre, both ways, and what shows beyond it too: the shore's palms and the clouds came in all at once.

## Checks before calling a route done

- The data tests: `tests/test_virtual_ride_maps.py` (names in three languages, origins within 50 km,
  keys, shapes of buildings and trees, a circuit's grounds and stands).
- After any change of a route's points, a mend of its heights too: `node scripts/virtual_ride/route_shapes.mjs`, then every
  `tests/test_virtual_ride*.py`. The page and the site know a route by its shape (`data/route-shapes.js`), and that file, not
  written anew after the last mend of the Industrial Zone's heights, failed the pipeline (2026-12-27).
- The scene tests: `tests/e2e/test_virtual_ride.py` -- trees, houses and sights in the ground, a tree on a road's bank rather than buried in it, nothing
  on the road or its shoulder, road ridden twice drawn once -- and
  `tests/e2e/test_virtual_ride_surroundings.py`: roads under the route where they cross it, bridges clear of it and the roads onto them climbing onto their decks,
  a tunnel's roof over it and no land left in it or its cutting, a median's barrier and power lines off it, the rider's line on the road,
  a bank at every edge over low land. A check that calls `_faults` goes over every route of the list, so a route added
  is under it at once, on the web's preset. A few look at one place alone, so look at these by eye on a new route: the
  rider standing on the road as drawn (the old town), a shoulder over its shelf, a serpentine's upper bank, water and
  banks lit from under (the Cosmostation), a slip road and a road between two bridges (a route made up for it). A thing
  of a new kind comes with a check of its own there, on every route, not at the one place it was seen: the audit of
  2026-12-24 found the same gap, ledge or buried river on the next route each time one had been mended.
- What moves over and over in life moves (above), each thing of the film and the map gone through: `tests/e2e/test_virtual_ride_moving.py`.
- A route on one half of a dual road, with flyovers, or with several roofs over a cutting:
  `tests/e2e/test_virtual_ride_dual_road.py`.
- The app's own ground, water and buildings are other files (`desktop/page/`): ride the route in the app on Low,
  Medium and High, by day and by night.
- Look at it: screenshots from the saddle at the start, at every turn and junction, on the way back
  and towards the far relief; a top view next to satellite imagery.
- Keep it light for phones: trees and posts instanced, a route's buildings one mesh, far relief on a
  coarse grid.
