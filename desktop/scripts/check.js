// The app's own code parses: every .js and .cjs file outside node_modules (a lint with no dependency)
import { execFileSync } from 'node:child_process';
import { readdirSync } from 'node:fs';
import path from 'node:path';

const files = [];
(function walk(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    // the dependencies, a build's output and the packs built are not the app's own code
    if (['node_modules', 'dist', 'build'].includes(entry.name) || entry.name.startsWith('.')) continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full);
    else if (/\.(c?js)$/.test(entry.name)) files.push(full);
  }
})(path.resolve(path.dirname(new URL(import.meta.url).pathname), '..'));
for (const file of files) execFileSync(process.execPath, ['--check', file], { stdio: 'inherit' });
console.log(`${files.length} files parse`);
