// The scenery along the route on past the web's band (the maintainer, 2026-12-18): "by the road some things, past
// them emptiness". On the higher presets what is seen across the land -- a kids' map's trees, dunes and houses and its
// biomes' land, Medeu's spruces, a mountain road's outcrops on high -- stands on to WIDE times as far off the road,
// short of the land's edge, a third as thick there (OUTER_THICK); a real map's woods keep more of their trees past
// 150 m of the road. The band by the road stays the web's. The web's 1; low keeps it, for a slower computer. Read by
// the page as appHooks.wide (js/fairy.js, js/world.js) and by desktop/page/rocks.js; set before any world is built.
export const WIDE = { low: 1, medium: 2, high: 4 };
export function startScenery() {
  appHooks.wide = WIDE[quality()] || 1;
}
