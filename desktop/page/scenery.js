// The scenery along the route as wide as the land round it (the maintainer, 2026-12-18): "by the road some things,
// past them emptiness". On the higher presets a kids' map's plants and its biomes' land, a real map's woods and a
// mountain road's stones stand WIDE times as far off the road as the web's, as thick -- WIDE times as many. The web's
// 1; low keeps it, for a slower computer. Read by the page as appHooks.wide (js/fairy.js, js/world.js) and by
// desktop/page/rocks.js; set before any world is built.
export const WIDE = { low: 1, medium: 2, high: 4 };
export function startScenery() {
  appHooks.wide = WIDE[quality()] || 1;
}
