// The smoke tests on the engine of the file for an old macOS (package.json's oldMacosElectron, issue #833). The present
// engine's own packages fetch it, check its sum and unpack it: those of its own version leave nothing under a new Node
import { execSync } from 'node:child_process';
import { rmSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';

const require = createRequire(createRequire(import.meta.url).resolve('electron'));
const { downloadArtifact } = require('@electron/get'), { extract } = require('@electron-internal/extract-zip');
const version = process.env.npm_package_config_oldMacosElectron, engine = path.resolve('node_modules/.electron-old-macos');
rmSync(engine, { recursive: true, force: true });
await extract(await downloadArtifact({ version, artifactName: 'electron', platform: process.platform, arch: process.arch }), { dir: engine });
execSync('npm run smoke', { stdio: 'inherit', env: { ...process.env, ELECTRON_OVERRIDE_DIST_PATH: engine, SMOKE_ENGINE: version } });
