// What the app lets the page do beyond its own files (issue #618): each rule a pure function, tested in test/rules.test.js
import { HOST } from './serve.js';

export const OWN_ORIGIN = `app://${HOST}`;

// An address or an origin of the app's own (Node gives app:// no origin of its own, so its parts are compared)
export function isOwn(address) {
  try {
    const url = new URL(address);
    return url.protocol === 'app:' && url.host === HOST;
  } catch { return false; }
}

// The site the app talks to: its https origin, or a local one for a developer's own site
export function siteOrigin(address) {
  const url = new URL(address);
  const local = url.protocol === 'http:' && ['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname);
  if (url.protocol !== 'https:' && !local) throw new Error(`the site must be https: ${address}`);
  return url.origin;
}

// The only calls the bridge makes for the page: the virtual ride's API, a plain path and a plain query, so no dot
// segment, encoded or not, and no other host can hide in it; joined to the site's origin by the app, never resolved
const API_PATH = /^\/api\/v1\/virtual-ride(?:\/[A-Za-z0-9_-]+)*\/?(?:\?[A-Za-z0-9_=&%.,:+-]*)?$/;
export function bridgePath(path) {
  return typeof path === 'string' && API_PATH.test(path) && !/%2e|%2f|%5c/i.test(path) ? path : null;
}
export const METHODS = new Set(['GET', 'POST', 'PATCH', 'PUT', 'DELETE']);

// The app's own page, which the window may load (and reload)
export function isOwnPage(address) {
  return isOwn(address) && new URL(address).pathname === '/virtual-ride.html';
}

// Hosts a page's link may open in the system browser besides the site: a ride's activity, a race's voice room
const ELSEWHERE = new Set(['www.strava.com', 'strava.com', 'discord.gg', 'discord.com']);

// Where a link the page opens goes in the system browser, or null: a site-relative address (the page was written for
// a frame inside the site) is the site's page; an https address of the site or of an allowed host is itself
export function externalFor(address, site) {
  let url;
  try { url = new URL(address); } catch { return null; }
  if (isOwn(address)) return isOwnPage(address) ? null : site + url.pathname + url.search + url.hash;
  if (url.protocol === 'https:' && (url.origin === site || ELSEWHERE.has(url.hostname))) return url.href;
  return null;
}

// A link that acts as the member -- their cabinet, connecting a service, entering a race, a ride or a race gathered
// from what the app typed (?gather) -- goes through the site's check that the browser's session is the app's member
// (FR-DSK-008); any other page of the site opens as it is
const MEMBER_BOUND = /^\/(?:ru|kk|en)\/(?:accounts\/|virtual-ride\/(?:strava|intervals|services)\/|.*\/(?:register|participants)\/)/;
export function asMember(address, site, member) {
  const url = new URL(address);
  if (url.origin !== site || !(MEMBER_BOUND.test(url.pathname) || url.searchParams.has('gather'))) return address;
  const lang = url.pathname.slice(1, 3);
  return `${site}/${lang}/virtual-ride/app/open/?${new URLSearchParams({ next: url.pathname + url.search + url.hash, member: String(member) })}`;
}

// What the trainer asks of the browser: devices (Bluetooth, USB, serial, HID), full screen, the screen kept awake and a
// link copied. Everything else -- camera, microphone, place, notifications -- is refused, and to the app's page only.
const PERMISSIONS = new Set(['fullscreen', 'screen-wake-lock', 'wake-lock', 'clipboard-sanitized-write', 'bluetooth', 'hid', 'serial', 'usb']);
export function allowPermission(permission, origin) {
  return isOwn(origin) && PERMISSIONS.has(permission);
}
export const DEVICES = new Set(['hid', 'serial', 'usb', 'bluetooth']);

// The app's pages run its own scripts alone, styles inline as the page sets them, its own fonts (lib/serve.js)
export const CSP = [
  "default-src 'self'", "script-src 'self'", "style-src 'self' 'unsafe-inline'",
  "font-src 'self'", "img-src 'self' data: blob:", "media-src 'self' blob:",
  // blob: the page's own: a model's pictures, read out of its file by three.js's loader (createImageBitmap's fetch)
  "connect-src 'self' blob:", "worker-src 'self'", "object-src 'none'", "base-uri 'none'", "frame-src 'none'",
  "form-action 'none'",
].join('; ');
