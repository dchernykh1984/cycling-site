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
  // numbered from 5 and in no order: neither the list's own nor the names' (1.0.10 before 1.0.9) is the dates'
  const mixed = count => Array.from({ length: count }, (_, n) => (n * 5 + 3) % count + 5);
  const builds = (name, first, count) => mixed(count).map(n => ({ id: first + n, name, created_at: day(n) }));
  const releases = [
    ...['desktop-packs', 'desktop-pack-sources', 'desktop-voices'].map(tagName => ({ tagName, publishedAt: day(1) })),
    ...mixed(12).map(n => ({ tagName: `desktop-v1.0.${n}`, publishedAt: day(n) })),
  ];
  const pages = [
    { artifacts: builds('zips-ubuntu', 100, 12) },
    { artifacts: [...builds('zips-macos', 200, 11), ...builds('playwright-traces', 300, 12)] },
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
      'release delete desktop-v1.0.6 --yes',
      'release delete desktop-v1.0.5 --yes',
      ...[205, 106, 105].map(id => `api -X DELETE repos/o/r/actions/artifacts/${id}`),
    ]);
  } finally {
    rmSync(at, { recursive: true });
  }
});
