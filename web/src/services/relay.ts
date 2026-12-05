/** The sealed channel to the site, from the app's side (spec 020).
 *
 *  An app served from the website (not from the site's own computer) reaches
 *  the site through a relay that ends its own HTTPS and so could read
 *  anything sent in the clear. Everything that crosses it is therefore sealed
 *  here, with published methods only, and opened by the engine.
 *
 *  Wire format: specs/020-private-remote-access/contracts/relay.md.
 *  The engine's side: engine/vg/remote/channel.py. Both are held to one
 *  frozen test vector, engine/tests/data/relay_vector.json (`npm run
 *  check:relay`), so the two can never drift apart.
 *
 *  What the pieces do:
 *
 *  - **Pairing.** The site link carries the relay address and the site key's
 *    fingerprint. They are kept under `vg.site`. A paired app talks to the
 *    site through the relay always, also on the site's own Wi-Fi.
 *  - **Identity.** `hello()` asks the relay for the site's key and refuses to
 *    go on unless the fingerprint it names AND the fingerprint of the key it
 *    sends both equal the paired one. That is `IdentityMismatch`, never
 *    "offline": an impostor answering at the relay address is not an outage.
 *  - **Sealing.** A fresh P-256 key pair per app start; ECDH with the site
 *    key; HKDF-SHA256 gives one AES-256-GCM key per direction.
 *  - **Pace.** At most five requests a second reach the relay (its own limit
 *    is stricter than we want to find out). Extra calls wait; none is dropped.
 *
 *  This file imports nothing from the app, so `check:relay` can run it in
 *  plain Node. Identical in web/ and mobile/ (tools/check_parity.py). */

// ---------------------------------------------------------------- constants

/** Sent on every request to the relay, or zrok answers with its own page. */
export const SKIP_INTERSTITIAL_HEADER = 'skip_zrok_interstitial';

export const VERSION = 1;
const INFO = 'vg-relay-1';
export const NONCE_BYTES = 12;
export const POINT_BYTES = 65;

/** Which way a message goes, so a sealed answer can never be replayed as a
 *  request, nor a stream chunk as an answer. */
const AAD_REQUEST = 0x01;
const AAD_RESPONSE = 0x02;
const AAD_STREAM = 0x03;

/** Stream frame kinds. */
export const KIND_HEAD = 1;
export const KIND_DATA = 2;
export const KIND_END = 3;

/** The only request headers the site passes on; anything else is dropped here
 *  rather than sealed and ignored there. */
const ALLOWED_HEADERS = ['authorization', 'content-type', 'accept-language'];

/** At most this many requests a second reach the relay. */
export const MAX_PER_SECOND = 5;

const PAIRING_KEY = 'vg.site';

const encoder = new TextEncoder();
const decoder = new TextDecoder();

// ------------------------------------------------------------------- errors

/** The site could not be confirmed as the paired one. Never "offline". */
export class IdentityMismatch extends Error {
  constructor(message = "This site's identity could not be confirmed") {
    super(message);
    this.name = 'IdentityMismatch';
  }
}

/** The relay could not be reached, or refused. `status` is the relay's own
 *  HTTP status (0 when nothing answered). */
export class RelayError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = 'RelayError';
  }
}

// -------------------------------------------------------------------- bytes

type Bytes = Uint8Array;

export function concat(...parts: Bytes[]): Bytes {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
}

export function toHex(bytes: Bytes): string {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

export function fromHex(hex: string): Bytes {
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  return out;
}

export function fromBase64(text: string): Bytes {
  // Accepts base64 and base64url, with or without padding.
  const std = text.replace(/-/g, '+').replace(/_/g, '/');
  const padded = std + '='.repeat((4 - (std.length % 4)) % 4);
  const raw = atob(padded);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

const BASE32 = 'abcdefghijklmnopqrstuvwxyz234567';

/** Base32, lower case, no padding (RFC 4648 alphabet). */
export function base32(bytes: Bytes): string {
  let bits = 0, value = 0, out = '';
  for (const b of bytes) {
    value = (value << 8) | b;
    bits += 8;
    while (bits >= 5) {
      out += BASE32[(value >>> (bits - 5)) & 31];
      bits -= 5;
    }
    value &= (1 << bits) - 1;
  }
  if (bits > 0) out += BASE32[(value << (5 - bits)) & 31];
  return out;
}

const subtle = () => globalThis.crypto.subtle;

/** WebCrypto and fetch want `ArrayBuffer`-backed views; ours may be typed as
 *  backed by anything. Every byte string here is made by this file or by
 *  `fetch`, so it is always a plain ArrayBuffer. */
const view = (b: Bytes) => b as Bytes & BufferSource & BodyInit;

// -------------------------------------------------------------------- keys

/** The site key's short name: 20 bytes of SHA-256 of its SPKI DER, base32. */
export async function fingerprintOf(spki: Bytes): Promise<string> {
  const digest = new Uint8Array(await subtle().digest('SHA-256', view(spki)));
  return base32(digest.slice(0, 20));
}

const P256 = { name: 'ECDH', namedCurve: 'P-256' } as const;

/** The site's public key from its SPKI DER, and its uncompressed point. */
export async function importSite(spki: Bytes): Promise<{ key: CryptoKey; point: Bytes }> {
  const key = await subtle().importKey('spki', view(spki), P256, true, []);
  const point = new Uint8Array(await subtle().exportKey('raw', key));
  return { key, point };
}

export interface ChannelKeys {
  /** app to site */
  kUp: Bytes;
  /** site to app */
  kDown: Bytes;
  up: CryptoKey;
  down: CryptoKey;
}

/** ECDH, then HKDF-SHA256 (salt = SHA-256(app point || site point), info
 *  "vg-relay-1", 64 bytes): the first 32 seal what the app sends, the last 32
 *  what the site sends. */
export async function deriveKeys(
  appPrivate: CryptoKey, sitePublic: CryptoKey, appPoint: Bytes, sitePoint: Bytes,
): Promise<ChannelKeys> {
  const shared = await subtle().deriveBits({ name: 'ECDH', public: sitePublic }, appPrivate, 256);
  const ikm = await subtle().importKey('raw', shared, 'HKDF', false, ['deriveBits']);
  const salt = new Uint8Array(await subtle().digest('SHA-256', view(concat(appPoint, sitePoint))));
  const okm = new Uint8Array(await subtle().deriveBits(
    { name: 'HKDF', hash: 'SHA-256', salt, info: encoder.encode(INFO) }, ikm, 512));
  const kUp = okm.slice(0, 32), kDown = okm.slice(32, 64);
  const up = await subtle().importKey('raw', kUp, 'AES-GCM', false, ['encrypt']);
  const down = await subtle().importKey('raw', kDown, 'AES-GCM', false, ['decrypt']);
  return { kUp, kDown, up, down };
}

// ---------------------------------------------------------------- envelopes

function aad(direction: number, appPoint: Bytes): Bytes {
  return concat(new Uint8Array([direction]), appPoint);
}

const seal = async (key: CryptoKey, nonce: Bytes, plain: Bytes, additional: Bytes): Promise<Bytes> =>
  new Uint8Array(await subtle().encrypt(
    { name: 'AES-GCM', iv: view(nonce), additionalData: view(additional), tagLength: 128 }, key, view(plain)));

const open = async (key: CryptoKey, nonce: Bytes, sealed: Bytes, additional: Bytes): Promise<Bytes> =>
  new Uint8Array(await subtle().decrypt(
    { name: 'AES-GCM', iv: view(nonce), additionalData: view(additional), tagLength: 128 }, key, view(sealed)));

export interface RequestHead {
  /** unix milliseconds on the app's clock; the site refuses more than 60 s off */
  t: number;
  m: string;
  p: string;
  h: Record<string, string>;
}

function join(head: object, body: Bytes): Bytes {
  return concat(encoder.encode(JSON.stringify(head)), new Uint8Array([0x0a]), body);
}

function split<H>(plain: Bytes): { head: H; body: Bytes } {
  const at = plain.indexOf(0x0a);
  if (at < 0) throw new RelayError('The site answered with something unreadable', 0);
  return { head: JSON.parse(decoder.decode(plain.slice(0, at))) as H, body: plain.slice(at + 1) };
}

/** 0x01 || app point (65) || nonce (12) || AES-GCM(k_up, ..., aad = 0x01 || app point) */
export async function sealRequest(
  keys: ChannelKeys, appPoint: Bytes, head: RequestHead, body: Bytes, nonce: Bytes,
): Promise<Bytes> {
  const sealed = await seal(keys.up, nonce, join(head, body), aad(AAD_REQUEST, appPoint));
  return concat(new Uint8Array([VERSION]), appPoint, nonce, sealed);
}

export interface ResponseHead {
  s: number;
  h: Record<string, string>;
}

/** nonce (12) || AES-GCM(k_down, ..., aad = 0x02 || app point) of head "\n" body */
export async function openResponse(
  keys: ChannelKeys, appPoint: Bytes, sealed: Bytes,
): Promise<{ head: ResponseHead; body: Bytes }> {
  const plain = await open(
    keys.down, sealed.slice(0, NONCE_BYTES), sealed.slice(NONCE_BYTES), aad(AAD_RESPONSE, appPoint));
  return split<ResponseHead>(plain);
}

/** One stream frame without its length: nonce (12) || sealed (kind || payload). */
export async function openFrame(
  keys: ChannelKeys, appPoint: Bytes, sealed: Bytes,
): Promise<{ kind: number; payload: Bytes }> {
  const plain = await open(
    keys.down, sealed.slice(0, NONCE_BYTES), sealed.slice(NONCE_BYTES), aad(AAD_STREAM, appPoint));
  return { kind: plain[0], payload: plain.slice(1) };
}

/** Cut whole frames (4-byte big-endian length, then that many bytes) off the
 *  front of `buffer`. What is left is a partial frame, to be kept. */
export function splitFrames(buffer: Bytes): { frames: Bytes[]; rest: Bytes } {
  const frames: Bytes[] = [];
  let at = 0;
  while (buffer.length - at >= 4) {
    const length = new DataView(buffer.buffer, buffer.byteOffset + at, 4).getUint32(0, false);
    if (buffer.length - at - 4 < length) break;
    frames.push(buffer.slice(at + 4, at + 4 + length));
    at += 4 + length;
  }
  return { frames, rest: buffer.slice(at) };
}

// ------------------------------------------------------------------ pairing

export interface Pairing {
  relay: string;
  fp: string;
}

const FINGERPRINT = /^[a-z2-7]{32}$/;

/** A relay address from whatever a link carried: a bare host, or a URL.
 *  https only, except a machine's own address (a dev stand-in). */
export function normaliseRelay(text: string): string | null {
  const raw = text.trim();
  if (!raw) return null;
  try {
    const url = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(raw) ? raw : `https://${raw}`);
    const own = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname);
    if (url.protocol !== 'https:' && !(own && url.protocol === 'http:')) return null;
    return url.origin;
  } catch {
    return null;
  }
}

/** `#site=<relay host or url>&fp=<fingerprint>` -> a pairing, or null. */
export function parsePairHash(hash: string): Pairing | null {
  const params = new URLSearchParams(hash.replace(/^#/, ''));
  const relay = normaliseRelay(params.get('site') ?? '');
  const fp = (params.get('fp') ?? '').trim().toLowerCase();
  if (!relay || !FINGERPRINT.test(fp)) return null;
  return { relay, fp };
}

function storage(): Storage | null {
  try { return globalThis.localStorage ?? null; } catch { return null; }
}

export function loadPairing(): Pairing | null {
  try {
    const raw = storage()?.getItem(PAIRING_KEY);
    if (!raw) return null;
    const value = JSON.parse(raw) as Partial<Pairing>;
    const relay = normaliseRelay(String(value.relay ?? ''));
    const fp = String(value.fp ?? '');
    return relay && FINGERPRINT.test(fp) ? { relay, fp } : null;
  } catch {
    return null;
  }
}

export function savePairing(pairing: Pairing): void {
  session = null;
  try { storage()?.setItem(PAIRING_KEY, JSON.stringify({ relay: pairing.relay, fp: pairing.fp })); } catch { /* private window */ }
}

export function forgetPairing(): void {
  session = null;
  try { storage()?.removeItem(PAIRING_KEY); } catch { /* private window */ }
}

/** True when this app talks to its site through the relay. */
export const isPaired = (): boolean => loadPairing() !== null;

// --------------------------------------------------------------------- gate

/** Requests waiting for their turn, oldest first. */
interface Waiter {
  go: () => void;
  signal?: AbortSignal;
  leave?: () => void;
}
const waiting: Waiter[] = [];
let lastStart = -Infinity;
let pumpTimer: ReturnType<typeof setTimeout> | null = null;
const SPACING_MS = 1000 / MAX_PER_SECOND;

const aborted = () => new DOMException('Aborted', 'AbortError');

/** Let the next waiter go as soon as its turn has come. */
function pump(): void {
  pumpTimer = null;
  while (waiting.length > 0) {
    const due = lastStart + SPACING_MS;
    const now = Date.now();
    if (now < due) {
      pumpTimer = setTimeout(pump, due - now);
      return;
    }
    const next = waiting.shift() as Waiter;
    if (next.leave) next.signal?.removeEventListener('abort', next.leave);
    lastStart = now;
    next.go();
  }
}

/** Wait for this request's turn: one every 1000 / MAX_PER_SECOND ms. A queue,
 *  never a drop; a caller that gives up while waiting gets its AbortError.
 *
 *  A caller that gives up also LEAVES the queue. It once kept its turn: the
 *  page asked for more than five a second, the queue grew past the 15 s every
 *  request waits, and from then on each one timed out before its turn while
 *  still holding it - so nothing was ever sent again and the console said
 *  "Site offline" until it was reloaded (2 Dec 2026). */
function gate(signal?: AbortSignal): Promise<void> {
  if (signal?.aborted) return Promise.reject(aborted());
  return new Promise<void>((resolve, reject) => {
    const me: Waiter = { go: resolve, signal };
    if (signal) {
      me.leave = () => {
        const at = waiting.indexOf(me);
        if (at >= 0) waiting.splice(at, 1);
        reject(aborted());
      };
      signal.addEventListener('abort', me.leave, { once: true });
    }
    waiting.push(me);
    if (pumpTimer === null) pump();
  });
}

/** How many requests are waiting for their turn. The tile pictures ask only
 *  when this is 0: they take what the page's own data leaves over, and never
 *  hold that data up. */
export const relayQueueLength = (): number => waiting.length;

/** Every fetch to the relay goes through here. */
async function toRelay(
  relay: string, route: string, init: RequestInit, signal?: AbortSignal,
): Promise<Response> {
  await gate(signal);
  const headers = new Headers(init.headers);
  headers.set(SKIP_INTERSTITIAL_HEADER, '1');
  try {
    return await fetch(relay + route, { ...init, headers, signal });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new RelayError('Cannot reach the relay', 0);
  }
}

// ------------------------------------------------------------------- hello

export interface Hello {
  /** SPKI DER of the site key */
  spki: Bytes;
  fp: string;
}

/** Ask the relay for the site's key and check it is the paired site's.
 *
 *  Throws `IdentityMismatch` when the fingerprint it names, or the fingerprint
 *  of the key it sends, is not the paired one. Throws `RelayError` when nothing
 *  answers (that one IS "cannot reach"). */
export async function hello(pairing: Pairing | null = loadPairing(), signal?: AbortSignal): Promise<Hello> {
  if (!pairing) throw new RelayError('This app is not paired with a site', 0);
  const response = await toRelay(pairing.relay, '/hello', { method: 'GET' }, signal);
  if (!response.ok) throw new RelayError(`The relay answered ${response.status}`, response.status);

  let body: { v?: unknown; key?: unknown; fp?: unknown };
  try {
    body = await response.json();
  } catch {
    // Something other than the site is answering at this address.
    throw new IdentityMismatch();
  }
  if (body.v !== VERSION || typeof body.key !== 'string' || typeof body.fp !== 'string') {
    throw new IdentityMismatch();
  }
  let spki: Bytes;
  try { spki = fromBase64(body.key); } catch { throw new IdentityMismatch(); }
  if (body.fp !== pairing.fp || (await fingerprintOf(spki)) !== pairing.fp) {
    throw new IdentityMismatch();
  }
  return { spki, fp: pairing.fp };
}

// ----------------------------------------------------------------- session

interface Session {
  relay: string;
  appPoint: Bytes;
  keys: ChannelKeys;
}

/** One key pair per app start. The private key never leaves WebCrypto. */
let appKeys: Promise<{ privateKey: CryptoKey; point: Bytes }> | null = null;
let session: Promise<Session> | null = null;

function appKeyPair() {
  appKeys ??= (async () => {
    const pair = await subtle().generateKey(P256, false, ['deriveBits']) as CryptoKeyPair;
    return { privateKey: pair.privateKey, point: new Uint8Array(await subtle().exportKey('raw', pair.publicKey)) };
  })();
  return appKeys;
}

/** Hello once, derive once; a failure is not remembered, so the next call asks again. */
function getSession(signal?: AbortSignal): Promise<Session> {
  const pairing = loadPairing();
  if (!pairing) return Promise.reject(new RelayError('This app is not paired with a site', 0));
  if (!session) {
    const made = (async () => {
      const [site, mine] = await Promise.all([hello(pairing, signal), appKeyPair()]);
      const { key, point } = await importSite(site.spki);
      return { relay: pairing.relay, appPoint: mine.point, keys: await deriveKeys(mine.privateKey, key, mine.point, point) };
    })();
    session = made;
    made.catch(() => { if (session === made) session = null; });
  }
  return session;
}

function sealedRequest(s: Session, method: string, path: string, headers: Record<string, string>, body: Bytes) {
  const inner: Record<string, string> = {};
  for (const [name, value] of Object.entries(headers)) {
    const lower = name.toLowerCase();
    if (ALLOWED_HEADERS.includes(lower) && value) inner[lower] = value;
  }
  const nonce = globalThis.crypto.getRandomValues(new Uint8Array(NONCE_BYTES));
  return sealRequest(s.keys, s.appPoint, { t: Date.now(), m: method, p: path, h: inner }, body, nonce);
}

function asBytes(body: Bytes | string | null | undefined): Bytes {
  if (body == null) return new Uint8Array(0);
  return typeof body === 'string' ? encoder.encode(body) : body;
}

function refused(status: number): RelayError {
  return new RelayError(
    status === 400
      ? 'The site did not accept the message. Check that this device’s clock is right.'
      : `The relay answered ${status}`,
    status);
}

// -------------------------------------------------------------------- call

export interface RelayResponse {
  status: number;
  headers: Record<string, string>;
  body: ArrayBuffer;
}

/** Run `attempt`, and once more if a READ never reached the relay.
 *
 *  About one relay call in a hundred failed in a tenth of a second with nothing
 *  sent (2 Dec 2026): the relay's public edge closes an idle connection just
 *  as the browser reuses it. A browser re-sends a GET by itself then, but every
 *  relay call is a POST, so it does not. Only an inner GET is sent again: a
 *  change (acknowledge, save) might have arrived, and must never run twice.
 *  `attempt` seals afresh each time; the site refuses an envelope it has seen. */
export async function onceMoreIfRead<T>(method: string, attempt: () => Promise<T>): Promise<T> {
  try {
    return await attempt();
  } catch (error) {
    const lost = error instanceof RelayError && error.status === 0;
    if (!lost || (method !== 'GET' && method !== 'HEAD')) throw error;
    return attempt();
  }
}

/** One sealed request, one sealed answer. `path` includes the query. */
export async function call(
  method: string, path: string, headers: Record<string, string> = {},
  body?: Bytes | string | null, signal?: AbortSignal,
): Promise<RelayResponse> {
  const s = await getSession(signal);
  const response = await onceMoreIfRead(method, async () => {
    const envelope = await sealedRequest(s, method, path, headers, asBytes(body));
    return toRelay(s.relay, '/call', {
      method: 'POST', headers: { 'content-type': 'application/octet-stream' }, body: view(envelope),
    }, signal);
  });
  if (!response.ok) throw refused(response.status);
  let opened;
  try {
    opened = await openResponse(s.keys, s.appPoint, new Uint8Array(await response.arrayBuffer()));
  } catch (error) {
    if (error instanceof RelayError) throw error;
    // Sealed by anyone but the paired site (or altered on the way).
    throw new IdentityMismatch();
  }
  const out = opened.body;
  return {
    status: opened.head.s,
    headers: opened.head.h ?? {},
    body: out.buffer.slice(out.byteOffset, out.byteOffset + out.byteLength) as ArrayBuffer,
  };
}

// ------------------------------------------------------------------ stream

/** A sealed stream (a camera's live view). `onChunk` gets each opened frame in
 *  order: KIND_HEAD (JSON), KIND_DATA (the picture bytes), KIND_END (JSON).
 *  Resolves when the stream ends; rejects on abort or a refusal. */
export async function stream(
  path: string, headers: Record<string, string>,
  onChunk: (kind: number, payload: Bytes) => void, signal?: AbortSignal,
): Promise<void> {
  const s = await getSession(signal);
  const envelope = await sealedRequest(s, 'GET', path, headers, new Uint8Array(0));
  const response = await toRelay(s.relay, '/stream', {
    method: 'POST', headers: { 'content-type': 'application/octet-stream' }, body: view(envelope),
  }, signal);
  if (!response.ok) throw refused(response.status);
  if (!response.body) throw new RelayError('The relay sent no stream', 0);

  const reader = response.body.getReader();
  let pending: Bytes = new Uint8Array(0);
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      pending = concat(pending, value);
      const cut = splitFrames(pending);
      pending = cut.rest;
      for (const frame of cut.frames) {
        let opened;
        try { opened = await openFrame(s.keys, s.appPoint, frame); } catch { throw new IdentityMismatch(); }
        onChunk(opened.kind, opened.payload);
      }
    }
  } finally {
    reader.cancel().catch(() => { /* already closed */ });
  }
}
