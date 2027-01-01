// The app's sign-in through the site (issue #618, FR-DSK-010): a loopback address on this computer to come back to,
// a PKCE challenge and a state; the site's allow page in the system browser; the code it sends back exchanged, with
// the verifier, for the member's token.
import { createHash, randomBytes } from 'node:crypto';
import http from 'node:http';

export const pkce = () => {
  const verifier = randomBytes(48).toString('base64url');
  return { verifier, challenge: createHash('sha256').update(verifier).digest('base64url') };
};

// What came back to the loopback address: the code for our state, else why not; the site's page's language beside it
export function callbackOf(address, state) {
  let url;
  try { url = new URL(address, 'http://127.0.0.1'); } catch { return { error: 'bad' }; }
  if (url.pathname !== '/callback') return { error: 'bad' };
  if (url.searchParams.get('state') !== state) return { error: 'state' };
  const lang = url.searchParams.get('lang');
  if (url.searchParams.get('error')) return { error: url.searchParams.get('error'), lang };
  const code = url.searchParams.get('code');
  return code ? { code, lang } : { error: 'bad' };
}

// The whole round: open(allowUrl) shows the site's page; resolves to { token, id, user_id, name } or rejects
// with an Error whose message names what went wrong ('state', 'access_denied', 'timeout', 'exchange')
export function signIn({ site, lang, installation, name, open, answered, waitMs = 10 * 60 * 1000, post = defaultPost }) {
  const { verifier, challenge } = pkce(), state = randomBytes(16).toString('base64url');
  return new Promise((resolve, reject) => {
    const server = http.createServer(async (req, res) => {
      const back = callbackOf(req.url, state);
      if (back.error === 'bad') { res.writeHead(404).end(); return; }
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }).end(answered(back.error, back.lang));
      clearTimeout(timer); server.close();
      if (back.error) { reject(new Error(back.error)); return; }
      try {
        const got = await post(`${site}/api/v1/virtual-ride/app/token`, { code: back.code, code_verifier: verifier, redirect_uri: redirect, installation });
        if (!got || !got.token) throw new Error('exchange');
        resolve(got);
      } catch { reject(new Error('exchange')); }
    });
    let redirect = '', timer = null;
    // bound to this computer's loopback address alone: nothing else on the network can answer for the site
    server.listen(0, '127.0.0.1', () => {
      redirect = `http://127.0.0.1:${server.address().port}/callback`;
      const query = new URLSearchParams({ redirect_uri: redirect, state, code_challenge: challenge, code_challenge_method: 'S256', installation, name });
      open(`${site}/${lang}/virtual-ride/app/allow/?${query}`);
      timer = setTimeout(() => { server.close(); reject(new Error('timeout')); }, waitMs);
    });
  });
}

async function defaultPost(url, body) {
  const answer = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify(body), redirect: 'error' });
  return answer.ok ? answer.json() : null;
}
