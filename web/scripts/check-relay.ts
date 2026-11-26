/** Checks for services/relay.ts — the app's side of the sealed channel (spec 020).
 *
 *  Run with `npm run check:relay`.
 *
 *  The engine's side (engine/vg/remote/channel.py) is checked against the same
 *  frozen file, engine/tests/data/relay_vector.json, so the two can never
 *  drift apart. Nothing here talks to a network: `fetch` is a recorder.
 *
 *  Same shape as check-api.ts: there is no test runner in this app yet. */

import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

let pass = 0, fail = 0;
const eq = (name: string, got: unknown, want: unknown) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (ok) { pass++; } else { fail++; console.log(`FAIL ${name}\n  got  ${JSON.stringify(got)}\n  want ${JSON.stringify(want)}`); }
};

const R = await import('../src/services/relay');

// `npm run` starts in web/. (Not import.meta.url: node_modules may be a link to
// another checkout, and the bundle then lives there.)
const vector = JSON.parse(
  readFileSync(resolve(process.cwd(), '../engine/tests/data/relay_vector.json'), 'utf8'),
);

const subtle = globalThis.crypto.subtle;
const P256 = { name: 'ECDH', namedCurve: 'P-256' } as const;
const text = new TextEncoder();

// ---- the site's identity --------------------------------------------------
const spki = R.fromBase64(vector.site_spki_b64url);
eq('fingerprint of the site key', await R.fingerprintOf(spki), vector.fingerprint);
eq('fingerprint is 32 characters', vector.fingerprint.length, 32);

const site = await R.importSite(spki);
eq('site point', R.toHex(site.point), vector.site_point_hex);

// ---- the keys ---------------------------------------------------------------
const appPrivate = await subtle.importKey(
  'pkcs8', R.fromBase64(vector.app_private_pkcs8_b64), P256, false, ['deriveBits']);
const appPoint = R.fromHex(vector.app_point_hex);
const keys = await R.deriveKeys(appPrivate, site.key, appPoint, site.point);
eq('k_up', R.toHex(keys.kUp), vector.k_up_hex);
eq('k_down', R.toHex(keys.kDown), vector.k_down_hex);

// ---- a request, byte for byte -------------------------------------------------
const req = vector.request;
const envelope = await R.sealRequest(
  keys, appPoint, req.head, text.encode(req.body_utf8), R.fromHex(req.nonce_hex));
eq('request envelope', R.toHex(envelope), req.envelope_hex);

// ---- the answer ----------------------------------------------------------------
const res = vector.response;
const opened = await R.openResponse(keys, appPoint, R.fromHex(res.sealed_hex));
eq('response head', opened.head, res.head);
eq('response body', new TextDecoder().decode(opened.body), res.body_utf8);

// A bit changed, or the wrong direction, must not open.
const tampered = R.fromHex(res.sealed_hex);
tampered[tampered.length - 1] ^= 1;
let refused = false;
try { await R.openResponse(keys, appPoint, tampered); } catch { refused = true; }
eq('a changed byte does not open', refused, true);

let asRequest = false;
try { await R.openFrame(keys, appPoint, R.fromHex(res.sealed_hex)); } catch { asRequest = true; }
eq('an answer is not a stream chunk', asRequest, true);

// ---- a stream chunk ----------------------------------------------------------------
const chunk = vector.chunk;
const cut = R.splitFrames(R.fromHex(chunk.framed_hex));
eq('one whole frame', cut.frames.length, 1);
eq('nothing left over', cut.rest.length, 0);
const frame = await R.openFrame(keys, appPoint, cut.frames[0]);
eq('chunk kind', frame.kind, chunk.kind);
eq('chunk payload', new TextDecoder().decode(frame.payload), chunk.payload_utf8);

// A frame arriving in two pieces is kept, not lost.
const whole = R.fromHex(chunk.framed_hex);
const half = R.splitFrames(whole.slice(0, 20));
eq('half a frame waits', [half.frames.length, half.rest.length], [0, 20]);

// ---- the link ----------------------------------------------------------------------
eq('relay from a bare host', R.normaliseRelay('abc.shares.zrok.io'), 'https://abc.shares.zrok.io');
eq('relay from a url', R.normaliseRelay('https://abc.shares.zrok.io/'), 'https://abc.shares.zrok.io');
eq('plain http is refused', R.normaliseRelay('http://abc.shares.zrok.io'), null);
eq('plain http on this machine is allowed', R.normaliseRelay('http://127.0.0.1:8002'), 'http://127.0.0.1:8002');
eq('hash parses',
  R.parsePairHash(`#site=abc.shares.zrok.io&fp=${vector.fingerprint}`),
  { relay: 'https://abc.shares.zrok.io', fp: vector.fingerprint });
eq('hash with a short fingerprint', R.parsePairHash('#site=abc.shares.zrok.io&fp=abc'), null);
eq('hash with nothing', R.parsePairHash(''), null);

// ---- hello: identity, never "offline" ---------------------------------------------------
const pairing = { relay: 'https://abc.shares.zrok.io', fp: vector.fingerprint };
const sentHeaders: string[] = [];
let answer: unknown = { v: 1, key: vector.site_spki_b64url, fp: vector.fingerprint };
globalThis.fetch = (async (_url: string, init: RequestInit = {}) => {
  sentHeaders.push(new Headers(init.headers).get(R.SKIP_INTERSTITIAL_HEADER) ?? '');
  return new Response(JSON.stringify(answer), { status: 200 });
}) as typeof fetch;

const good = await R.hello(pairing);
eq('hello on a match', good.fp, vector.fingerprint);

const outcome = async (): Promise<string> => {
  try { await R.hello(pairing); return 'ok'; } catch (e) { return e instanceof R.IdentityMismatch ? 'mismatch' : String(e); }
};
answer = { v: 1, key: vector.site_spki_b64url, fp: 'a'.repeat(32) };
eq('hello: the named fingerprint differs', await outcome(), 'mismatch');
const other = R.fromBase64(vector.site_spki_b64url);
other[other.length - 1] ^= 1;
answer = { v: 1, key: btoa(String.fromCharCode(...other)), fp: vector.fingerprint };
eq('hello: the key does not match its fingerprint', await outcome(), 'mismatch');
answer = 'not the site';
eq('hello: something else answering', await outcome(), 'mismatch');

// ---- every request to the relay carries the header, at most 5 a second -----------------------
eq('skip header on every fetch', sentHeaders.every((h) => h === '1') && sentHeaders.length >= 4, true);
answer = { v: 1, key: vector.site_spki_b64url, fp: vector.fingerprint };
const before = Date.now();
await Promise.all(Array.from({ length: 11 }, () => R.hello(pairing)));
const took = Date.now() - before;
// 11 requests at 5 a second: the last one starts at 2 s. Queued, none dropped.
eq('11 requests are all answered, paced', took >= 1800 && took < 4000, true);

console.log(`relay: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
