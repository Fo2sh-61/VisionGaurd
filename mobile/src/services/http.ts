/** Talking to the engine.
 *
 *  One fetch wrapper so every call gets the same timeout, the same error shape
 *  and the same degraded behaviour. Pages should never call `fetch` directly.
 *
 *  Base URL comes from `VITE_API_BASE`; create `web/.env.local` with
 *
 *      VITE_API_BASE=http://127.0.0.1:8000
 *
 *  and start the engine with `python engine/tools/serve.py`. */

import { IdentityMismatch, RelayError, call as relayCall, isPaired } from './relay';

/** Where the engine is, from the browser's point of view.
 *
 *  **Empty by default, and that is deliberate.** An empty base means every
 *  request is same-origin and goes through the dev server's proxy (see
 *  `vite.config.ts`), which forwards it to the engine.
 *
 *  Pointing this straight at `http://127.0.0.1:8000` works for JSON — those
 *  calls carry an Authorization header — but silently breaks the camera
 *  streams. An `<img src=...>` cannot send a header, so its only credential
 *  is the session cookie, and that cookie is `SameSite=Strict`: the browser
 *  will not attach it to a *different site*. Every stream came back 401 and
 *  drew a black rectangle, while detection carried on working because it
 *  never touches the browser at all.
 *
 *  Set `VITE_API_BASE` only if you deliberately want to talk to an engine on
 *  another origin, and expect the live views to be blank if you do. */
const BASE = (import.meta.env.VITE_API_BASE ?? '').replace(/\/$/, '');

/** Spec 020: an app paired with a site (`vg.site`) sends every call through
 *  the relay, sealed, whatever page it was loaded from. Not paired: nothing
 *  below changes, calls go to the page's own origin as always. */

/** What an `ApiError.detail` says when the site could not be confirmed. */
const IDENTITY_DETAIL = 'identity-mismatch';

/** Whether this device is getting answers from the site (spec 020, T039).
 *
 *  An answer is anything the site (or the page's own origin) sent back. Nothing
 *  coming back, or the relay saying it cannot reach the site, is "no answer".
 *  The page says "Site offline" only after `OFFLINE_AFTER_MS` of that, and any
 *  answer in the meantime cancels it: one lost request is not the site being
 *  away, and the live view asks several times a second. The identity check is
 *  separate and immediate: an address answering as somebody else is never
 *  reported as "offline" (it says nothing about the site being away). */
export const OFFLINE_AFTER_MS = 5_000;

export interface SiteLinkState {
  state: 'ok' | 'offline' | 'mismatch';
  /** When the last answer came (ISO, UTC), for "offline since"; null if none
   *  ever did on this page. Set when the state turns to `offline`. */
  lastAnswerAt: string | null;
}

let linkState: SiteLinkState = { state: 'ok', lastAnswerAt: null };
let lastAnswer: string | null = null;
let offlineTimer: ReturnType<typeof setTimeout> | null = null;
const linkListeners = new Set<() => void>();

function setLinkState(next: SiteLinkState): void {
  if (linkState.state === next.state && linkState.lastAnswerAt === next.lastAnswerAt) return;
  linkState = next;
  linkListeners.forEach((listener) => listener());
}

function clearOfflineTimer(): void {
  if (offlineTimer !== null) {
    clearTimeout(offlineTimer);
    offlineTimer = null;
  }
}

function gotAnswer(): void {
  clearOfflineTimer();
  lastAnswer = new Date().toISOString();
  setLinkState({ state: 'ok', lastAnswerAt: null });
}

function gotNoAnswer(): void {
  if (offlineTimer !== null || linkState.state !== 'ok') return;
  offlineTimer = setTimeout(() => {
    offlineTimer = null;
    setLinkState({ state: 'offline', lastAnswerAt: lastAnswer });
  }, OFFLINE_AFTER_MS);
}

function gotMismatch(): void {
  clearOfflineTimer();
  setLinkState({ state: 'mismatch', lastAnswerAt: null });
}

export const getSiteLinkState = (): SiteLinkState => linkState;

export function subscribeSiteLink(listener: () => void): () => void {
  linkListeners.add(listener);
  return () => {
    linkListeners.delete(listener);
  };
}

/** How long before we give up. Everything should be quick or is broken:
 *  the lost-bag search that once needed ninety seconds now starts a job and
 *  returns at once, so nothing is left that waits on a long answer. */
const DEFAULT_TIMEOUT_MS = 15_000;

/** The session token, held in memory for the life of the page.
 *
 *  Deliberately **not** in localStorage. Anything in localStorage is readable
 *  by any script that ends up on the page, and this token is a working
 *  session for a system holding face data for children. The engine also sets
 *  an HttpOnly cookie, which is what survives a refresh and what the MJPEG
 *  `<img src=...>` streams travel on — a script cannot read that one.
 *
 *  So: the variable below is a convenience for the Authorization header, and
 *  losing it on refresh costs nothing, because `/auth/me` re-establishes the
 *  session from the cookie. */
let sessionToken: string | null = null;

/** Spec 020: the one exception to the rule above. An app paired with a site
 *  keeps the token in localStorage so a reopened app stays signed in (there is
 *  no cookie through the relay). The engine ends a session unused for 12 hours,
 *  which is the "sign in again after a while". Not paired: memory only, as
 *  always, and any copy left behind is removed. */
const TOKEN_KEY = 'vg.token';

function readStoredToken(): string | null {
  try {
    if (isPaired()) return window.localStorage.getItem(TOKEN_KEY);
    window.localStorage.removeItem(TOKEN_KEY); // forgotten site: nothing stays behind
    return null;
  } catch {
    return null;
  }
}

function currentToken(): string | null {
  if (!sessionToken) sessionToken = readStoredToken();
  return sessionToken;
}

export function setSessionToken(token: string | null): void {
  sessionToken = token;
  try {
    if (token && isPaired()) window.localStorage.setItem(TOKEN_KEY, token);
    else window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage blocked: the token stays in memory, which is today's behaviour */
  }
}

/** Called when the engine says 401 on a request we thought was authenticated.
 *  The app subscribes so it can drop straight back to the sign-in screen
 *  rather than rendering a page full of "could not load". */
type Unauthorised = () => void;
let onUnauthorised: Unauthorised | null = null;

export function setUnauthorisedHandler(handler: Unauthorised | null): void {
  onUnauthorised = handler;
}

/** The engine said 401 to a call made with `sent`. Only when that is still our
 *  session: the answer to a call from before a sign-in can arrive after it,
 *  and would throw out the person who just came in. */
function sessionRefused(sent: string | null): void {
  if (currentToken() !== sent) return;
  setSessionToken(null);
  onUnauthorised?.();
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly retryable: boolean,
    readonly detail?: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }

  /** True when the engine could not be reached at all, as opposed to reached
   *  and refused. The UI shows a different message for each. */
  get offline(): boolean {
    return this.status === 0 && this.detail !== IDENTITY_DETAIL;
  }

  /** The relay answered, but not as the paired site. Never "offline": it may
   *  be somebody else answering at that address. */
  get identityMismatch(): boolean {
    return this.detail === IDENTITY_DETAIL;
  }
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  query?: Record<string, string | number | boolean | undefined | null>;
  timeoutMs?: number;
  signal?: AbortSignal;
}

function buildUrl(path: string, query?: RequestOptions['query']): string {
  // The second argument is not optional here. `BASE` is empty by default so
  // that requests are same-origin, which makes `BASE + path` a relative path
  // like "/auth/login" - and `new URL()` throws a TypeError on a relative URL
  // with no base to resolve it against.
  //
  // That throw happened inside the request's try block, was not an ApiError
  // and not an AbortError, and so fell through to the branch that reports
  // "Cannot reach the engine. Is it running?". The engine was running, and
  // answering: no request was ever made. Every call in the app failed this
  // way, including sign-in.
  //
  // `window.location.origin` resolves a relative path against the page, which
  // is exactly where the dev-server proxy and a same-origin deployment both
  // want it to go. An absolute `BASE` still wins, because a base argument is
  // ignored when the first argument is already absolute.
  const url = new URL(BASE + path, window.location.origin);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null) url.searchParams.set(key, String(value));
    }
  }
  return url.toString();
}

/** Turn the page's FormData into the bytes and content type fetch would send. */
async function formBytes(form: FormData): Promise<{ bytes: Uint8Array; type: string }> {
  const packed = new Response(form);
  return {
    type: packed.headers.get('content-type') ?? 'multipart/form-data',
    bytes: new Uint8Array(await packed.arrayBuffer()),
  };
}

/** One call to the engine: a plain fetch, or a sealed call through the relay.
 *  Either way the answer is an ordinary `Response`, so everything after this
 *  point is the same code. */
async function send(
  path: string,
  query: RequestOptions['query'],
  init: {
    method: string;
    headers: Record<string, string>;
    body?: BodyInit | null;
    signal: AbortSignal;
    /** The caller's own signal: a call the page cancelled says nothing about the site. */
    callerSignal?: AbortSignal;
  },
): Promise<Response> {
  try {
    const answer = await sendOnce(path, query, init);
    gotAnswer();
    return answer;
  } catch (error) {
    if (error instanceof ApiError && error.identityMismatch) gotMismatch();
    else if (!init.callerSignal?.aborted) gotNoAnswer();
    throw error;
  }
}

async function sendOnce(
  path: string,
  query: RequestOptions['query'],
  init: { method: string; headers: Record<string, string>; body?: BodyInit | null; signal: AbortSignal },
): Promise<Response> {
  if (!isPaired()) {
    return fetch(buildUrl(path, query), {
      method: init.method,
      headers: Object.keys(init.headers).length ? init.headers : undefined,
      body: init.body,
      signal: init.signal,
      // Send the session cookie. The engine is on another origin in
      // development, so without this the cookie never leaves the browser and
      // a page refresh would look like being signed out.
      credentials: 'include',
    });
  }

  // Through the relay there is no cookie: the token travels inside the sealed
  // envelope, as `Authorization`, and the page's origin is not the engine's.
  const url = new URL(path, 'http://site.invalid');
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null) url.searchParams.set(key, String(value));
  }
  const headers = { ...init.headers };
  const language = typeof document !== 'undefined' ? document.documentElement.lang : '';
  if (language) headers['Accept-Language'] = language;

  let body: Uint8Array | string | null = null;
  if (typeof init.body === 'string') body = init.body;
  else if (init.body instanceof FormData) {
    const form = await formBytes(init.body);
    body = form.bytes;
    headers['Content-Type'] = form.type;
  }

  try {
    const answer = await relayCall(init.method, url.pathname + url.search, headers, body, init.signal);
    // A body is not allowed on these statuses.
    const empty = answer.status === 204 || answer.status === 205 || answer.status === 304;
    return new Response(empty ? null : answer.body, { status: answer.status, headers: answer.headers });
  } catch (error) {
    if (error instanceof IdentityMismatch) {
      throw new ApiError("This site's identity could not be confirmed", 0, false, IDENTITY_DETAIL);
    }
    // The relay answered, but refused (a 502 when the site is off, a 400 when
    // this device's clock is wrong): say what it said, not "cannot reach".
    if (error instanceof RelayError && error.status) {
      throw new ApiError(error.message, error.status, error.status >= 500);
    }
    throw error;
  }
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, query, timeoutMs = DEFAULT_TIMEOUT_MS, signal } = options;

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  // Let a caller cancel too — the lost-item search is long enough that the user
  // may navigate away mid-flight.
  if (signal) signal.addEventListener('abort', () => controller.abort(), { once: true });

  try {
    // FormData carries its own multipart Content-Type, complete with the
    // boundary. Setting the header by hand omits the boundary and the server
    // rejects the body, so let the browser write it.
    const isForm = typeof FormData !== 'undefined' && body instanceof FormData;

    const headers: Record<string, string> = {};
    if (body && !isForm) headers['Content-Type'] = 'application/json';
    const token = currentToken();
    if (token) headers.Authorization = `Bearer ${token}`;

    const response = await send(path, query, {
      method,
      headers,
      body: isForm ? (body as FormData) : body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
      callerSignal: signal,
    });

    if (!response.ok) {
      let message = `${method} ${path} failed (${response.status})`;
      let detail: string | undefined;
      try {
        const problem = await response.json();
        detail = problem?.detail ?? problem?.error;
        if (typeof detail === 'string') message = detail;
      } catch {
        /* a non-JSON error body is not worth failing over */
      }
      // The session went away - expired, signed out elsewhere, or the
      // account was disabled. Handled in one place so every page does not
      // need its own "am I still signed in" branch.
      // Forgot-password calls are public: a 401 there is an older engine that
      // does not know the path, not a session that ended.
      if (response.status === 401 && !/^\/auth\/(login|forgot|reset)/.test(path)) {
        sessionRefused(token);
      }

      // 5xx and 429 are worth retrying; a 404 or a validation error is not.
      const retryable = response.status >= 500 || response.status === 429;
      throw new ApiError(message, response.status, retryable, detail);
    }

    if (response.status === 204) return undefined as T;

    try {
      return (await response.json()) as T;
    } catch {
      // A 200 that is not JSON almost always means the dev server answered
      // instead of the engine: with no proxy configured, Vite falls back to
      // serving index.html for any unknown path, so `/auth/login` returns the
      // web page with a cheerful 200.
      //
      // This used to fall through to the network-error branch below and say
      // "Cannot reach the engine. Is it running?" - which sent people to look
      // at an engine that was running perfectly. Say what actually happened.
      const prefix = `/${path.replace(/^\//, '').split('/')[0]}`;
      throw new ApiError(
        `The engine did not answer — the dev server did, for ${prefix}. `
        + `Two causes, in the order they happen: ${prefix} may be missing from `
        + 'API_PATHS in web/vite.config.ts (a new endpoint the proxy has never '
        + 'been told about), or the dev server is running with an older copy of '
        + 'that list. Add it if absent, then restart `npm run dev` either way — '
        + 'Vite reloads source on save but never its own proxy settings.',
        response.status,
        false,
        `${method} ${path} returned ${response.headers.get('content-type') ?? 'no content-type'}`,
      );
    }
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new ApiError(`${path} timed out`, 0, true);
    }
    // Network-level failure: the engine is not running, or CORS blocked it.
    throw new ApiError(
      'Cannot reach the engine. Is it running?',
      0,
      true,
      error instanceof Error ? error.message : undefined,
    );
  } finally {
    clearTimeout(timer);
  }
}

export const get = <T>(path: string, query?: RequestOptions['query'], timeoutMs?: number) =>
  request<T>(path, { query, timeoutMs });

export const post = <T>(path: string, body?: unknown, query?: RequestOptions['query'], timeoutMs?: number) =>
  request<T>(path, { method: 'POST', body, query, timeoutMs });

export const put = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: 'PUT', body });

export const patch = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: 'PATCH', body });

export const del = <T>(path: string, query?: RequestOptions['query']) =>
  request<T>(path, { method: 'DELETE', query });

/** Multipart upload. Embedding a photo runs two models on the CPU, so this gets
 *  a longer leash than an ordinary call. */
export const postFile = <T>(path: string, file: Blob, filename = 'photo.jpg') => {
  const form = new FormData();
  form.append('file', file, filename);
  return request<T>(path, { method: 'POST', body: form, timeoutMs: 30_000 });
};

/** Fetch a file the engine builds, and hand it to the browser to save.
 *
 *  `request()` cannot do this: it parses every reply as JSON, and a CSV is
 *  not one. This carries the same session — the Authorization header **and**
 *  the cookie — because a bare `fetch` sends neither to another origin, which
 *  is a 401 the moment the engine is not being proxied. */
export async function download(
  path: string,
  options: { method?: 'GET' | 'POST'; query?: RequestOptions['query']; fallbackName: string },
): Promise<void> {
  const headers: Record<string, string> = {};
  const token = currentToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await send(path, options.query, {
    method: options.method ?? 'GET',
    headers,
    signal: new AbortController().signal,
  });

  if (!response.ok) {
    let message = `Download failed (${response.status})`;
    try {
      const problem = await response.json();
      if (typeof problem?.detail === 'string') message = problem.detail;
    } catch {
      /* a non-JSON error body is not worth failing over */
    }
    if (response.status === 401) {
      sessionRefused(token);
    }
    throw new ApiError(message, response.status, response.status >= 500);
  }

  // Use the filename the engine chose, so the file is named after what is in
  // it rather than after the endpoint.
  const disposition = response.headers.get('Content-Disposition') ?? '';
  const named = /filename="([^"]+)"/.exec(disposition)?.[1];
  const href = URL.createObjectURL(await response.blob());

  const link = document.createElement('a');
  link.href = href;
  link.download = named ?? options.fallbackName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Revoking immediately can cancel the download in some browsers.
  setTimeout(() => URL.revokeObjectURL(href), 10_000);
}

/** The headers every sealed call carries: the session and the language. For
 *  the relay's live stream, which `request()` cannot carry. */
export function authHeaders(): Record<string, string> {
  const headers: Record<string, string> = {};
  const token = currentToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const language = typeof document !== 'undefined' ? document.documentElement.lang : '';
  if (language) headers['Accept-Language'] = language;
  return headers;
}

/** One GET whose answer is bytes, not JSON (the tile picture bundle). Same
 *  session, same relay routing and same 401 handling as `request()`. */
export async function getBytes(
  path: string,
  query?: RequestOptions['query'],
  timeoutMs = DEFAULT_TIMEOUT_MS,
): Promise<ArrayBuffer> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const headers: Record<string, string> = {};
    const token = currentToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    const response = await send(path, query, { method: 'GET', headers, signal: controller.signal });
    if (!response.ok) {
      if (response.status === 401) {
        sessionRefused(token);
      }
      throw new ApiError(`GET ${path} failed (${response.status})`, response.status,
        response.status >= 500 || response.status === 429);
    }
    return await response.arrayBuffer();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError('Cannot reach the engine. Is it running?', 0, true,
      error instanceof Error ? error.message : undefined);
  } finally {
    clearTimeout(timer);
  }
}

/** Absolute URL for a snapshot, clip or stream path the engine handed back. */
export function assetUrl(path: string | null | undefined): string | undefined {
  if (!path) return undefined;
  return /^https?:/.test(path) ? path : BASE + path;
}

export const apiBase = BASE;
