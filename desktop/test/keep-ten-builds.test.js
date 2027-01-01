import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';

test('a release deletes all but the ten newest releases and builds of the app, and never the packs', () => {
  const script = readFileSync(new URL('../../.github/workflows/desktop-release.yml', import.meta.url), 'utf8')
    .split('  keep-ten-builds:\n')[1].split('run: |\n')[1].replace(/^ {10}/gm, '');
  const day = n => new Date(Date.UTC(2027, 0, n)).toISOString();
  const twelve = Array.from({ length: 12 }, (_, n) => n);
  const releases = [
    { tagName: 'desktop-packs', publishedAt: day(1) },
    { tagName: 'desktop-pack-sources', publishedAt: day(1) },
    ...twelve.map(n => ({ tagName: `desktop-v1.0.${n}`, publishedAt: day(2 + n) })),
  ];
  const pages = [
    { artifacts: twelve.map(n => ({ id: 100 + n, name: n % 2 ? 'zips-ubuntu' : 'playwright-traces', created_at: day(2 + n) })) },
    { artifacts: twelve.map(n => ({ id: 200 + n, name: 'zips-ubuntu', created_at: day(20 + n) })) },
  ];
  const at = mkdtempSync(join(tmpdir(), 'keep-ten-'));
  try {
    writeFileSync(join(at, 'releases'), JSON.stringify(releases));
    writeFileSync(join(at, 'artifacts'), JSON.stringify(pages));
    // gh's stand-in answers from these lists and writes down what it is told to delete
    writeFileSync(join(at, 'gh'), `#!/bin/bash
      case "$*" in
        "release list "*) jq -r "\${@: -1}" "${at}/releases" ;;
        "api --paginate "*) cat "${at}/artifacts" ;;
        *) echo "$*" >> "${at}/deleted" ;;
      esac`, { mode: 0o755 });
    writeFileSync(join(at, 'sleep'), '#!/bin/bash\n', { mode: 0o755 });
    execFileSync('bash', ['-eo', 'pipefail', '-c', script], { env: { ...process.env, PATH: `${at}:${process.env.PATH}`, GH_REPO: 'o/r' } });
    assert.deepEqual(readFileSync(join(at, 'deleted'), 'utf8').trim().split('\n'), [
      'release delete desktop-v1.0.1 --yes',
      'release delete desktop-v1.0.0 --yes',
      ...[201, 200, 111, 109, 107, 105, 103, 101].map(id => `api -X DELETE repos/o/r/actions/artifacts/${id}`),
    ]);
  } finally {
    rmSync(at, { recursive: true });
  }
});
