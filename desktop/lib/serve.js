// app://trainer/<path>: the shared trainer files the app is built from, and nothing outside them (issue #618)
import path from 'node:path';

export const HOST = 'trainer';

// The file an app:// address names, or null: another host, a path that leaves the folder in any spelling (`..`,
// an encoded slash or backslash, a NUL), or no file name at all
export function fileFor(root, address) {
  let url;
  try { url = new URL(address); } catch { return null; }
  if (url.protocol !== 'app:' || url.host !== HOST) return null;
  let name;
  try { name = decodeURIComponent(url.pathname); } catch { return null; }
  if (/[\\\0]/.test(name) || name.split('/').some(part => part === '..' || part === '.')) return null;
  const file = path.resolve(root, '.' + name);
  return file.startsWith(path.resolve(root) + path.sep) ? file : null;
}

// What a file is served as: a module script needs a JavaScript type, a page its HTML
const TYPES = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.svg': 'image/svg+xml',
  '.webp': 'image/webp', '.mp3': 'audio/mpeg', '.woff2': 'font/woff2', '.glb': 'model/gltf-binary', '.ktx2': 'image/ktx2',
  '.wasm': 'application/wasm', '.txt': 'text/plain; charset=utf-8',
};
export function typeOf(file) { return TYPES[path.extname(file).toLowerCase()] || 'application/octet-stream'; }
