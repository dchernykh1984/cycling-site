// A ride's snapshots the page asks the app to save into a folder (the maintainer, 2026-12-16): JPEGs named as the page
// names them (js/shots.js shotName), at most a ride's thirty. Anything else is refused: of the page's word the app
// takes nothing but the bytes and a name it checks, and the folder is the member's own choice in the system's window.
export const SHOTS_MAX = 30, SHOT_BYTES_MAX = 40 * 1024 * 1024;
const NAME = /^virtual-ride-[a-z0-9-]{1,100}\.jpg$/;

// [{ name, bytes: Buffer }] to write, or null for anything that is not a ride's snapshots
export function shotsToSave(files) {
  if (!Array.isArray(files) || !files.length || files.length > SHOTS_MAX) return null;
  const out = [];
  for (const f of files) {
    const bytes = f && f.bytes;
    if (!f || typeof f.name !== 'string' || !NAME.test(f.name) || !(bytes instanceof Uint8Array)) return null;
    // a JPEG begins FF D8 FF
    if (bytes.length < 4 || bytes.length > SHOT_BYTES_MAX || bytes[0] !== 0xFF || bytes[1] !== 0xD8 || bytes[2] !== 0xFF) return null;
    out.push({ name: f.name, bytes: Buffer.from(bytes.buffer, bytes.byteOffset, bytes.length) });
  }
  return out;
}
// the k-th name tried for one: a file of that name in the folder already keeps it
export const numbered = (name, k) => (k === 1 ? name : name.replace(/\.jpg$/, `-${k}.jpg`));
