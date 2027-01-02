// The ways to a Mac's graphics card, each the switches the engine is started with (issue #864). On an old Mac the engine may have the
// processor draw, a frame a second, where other programs draw with the card: the card is on its list of those not to be trusted, or
// its Metal is older than the engine asks for and its OpenGL has failed. So first the engine's own way; then the card asked for all the
// same; then the engine's own again -- its processor draws four times as fast as the one the system gives without a card
export const WAYS = [{}, { 'ignore-gpu-blocklist': '', 'disable-angle-features': 'requireGpuFamily2,disableMetalOnNvidia' }, {}];

// the way kept by this version of the app, or the first: each new one asks for the card again -- its engine may be another, and a card
// not had at one bad start would be given up for good
export const wayKept = (kept, version) => (kept && kept.app === version && WAYS[kept.way] ? kept.way : 0);
