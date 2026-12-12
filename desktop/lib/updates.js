// A newer release of the app (issue #618, FR-DSK-061): looked for among the app's own releases -- their desktop-v* tags,
// never the packs' -- and named to the member with its link; the app never updates itself.
const TAG = /^desktop-v(\d+)\.(\d+)\.(\d+)$/;
const parts = version => String(version).split('.').map(Number);
const later = (a, b) => { for (let i = 0; i < 3; i++) if (a[i] !== b[i]) return a[i] > b[i]; return false; };

// the newest published release after `current`, { version, url }, or null
export function newest(releases, current) {
  let best = null;
  for (const r of Array.isArray(releases) ? releases : []) {
    const found = !r.draft && !r.prerelease && TAG.exec(r.tag_name || '');
    if (!found) continue;
    const version = found.slice(1, 4).map(Number);
    if (later(version, parts(current)) && (!best || later(version, best.parts))) best = { parts: version, version: version.join('.'), url: r.html_url };
  }
  return best && { version: best.version, url: best.url };
}
