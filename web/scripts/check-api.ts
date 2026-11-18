/** Checks for services/api.ts — what actually goes over the wire.
 *
 *  Run with `npm run check:api`.
 *
 *  Nothing here talks to an engine. `fetch` is replaced with a recorder, so a
 *  check sees the request exactly as the browser would send it.
 *
 *  Same shape as check-format.ts: there is no test runner in this app yet.
 *  When one arrives, this becomes an ordinary spec file with no other changes. */

let pass = 0, fail = 0;
const eq = (name: string, got: unknown, want: unknown) => {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (ok) { pass++; } else { fail++; console.log(`FAIL ${name}\n  got  ${JSON.stringify(got)}\n  want ${JSON.stringify(want)}`); }
};

// http.ts resolves paths against the page's origin.
(globalThis as unknown as { window: unknown }).window = { location: { origin: 'http://localhost' } };

interface Sent { url: string; method: string; body: unknown }
const sent: Sent[] = [];
globalThis.fetch = (async (url: string, init: RequestInit = {}) => {
  sent.push({ url: String(url), method: init.method ?? 'GET', body: init.body });
  // Fail the call: these checks are about the request, not the answer.
  throw new TypeError('no engine in a check');
}) as typeof fetch;

const { editCamera } = await import('../src/services/api');

// 18 Nov 2026: editCamera stringified its changes and request() stringified
// them again, so the engine received a JSON *string* and refused every camera
// edit with a 422, on the console and the phone alike.
await editCamera('cam-1', { name: 'Gate', enabled: false }).catch(() => undefined);
const edit = sent.find((s) => s.method === 'PATCH');
eq('editCamera sends a PATCH', edit?.url, 'http://localhost/sources/cam-1');
eq('editCamera body is an object, encoded once',
  JSON.parse(String(edit?.body)), { name: 'Gate', enabled: false });

// 18 Nov 2026: ask() used the 15 s default, but the engine's model call may
// take up to 120 s, so a slow answer was reported as "engine unreachable".
// Capture the delay of the abort timer that request() arms for the call.
{
  const { ask } = await import('../src/services/api');
  const delays: number[] = [];
  const realSetTimeout = globalThis.setTimeout;
  globalThis.setTimeout = ((fn: () => void, ms?: number, ...rest: unknown[]) => {
    delays.push(Number(ms));
    return realSetTimeout(fn, 0, ...rest);
  }) as typeof setTimeout;
  try { await ask('who is inside?'); } catch { /* no engine in a check */ }
  globalThis.setTimeout = realSetTimeout;
  eq('ask() waits at least 120 s', delays.some((d) => d >= 120_000), true);
}

console.log(`${pass} passed, ${fail} failed`);
if (fail) process.exit(1);
