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

// 18 Nov 2026: Ask read one question at a time, so "yes" to its own closing
// question got the same refusal back. The chat now sends its earlier exchanges.
{
  const { ask } = await import('../src/services/api');
  const said = 'I only know this site — want today’s attendance?';
  sent.length = 0;
  await ask('hi').catch(() => undefined);
  eq('ask() with no history sends no history key',
    Object.keys(JSON.parse(String(sent[0]?.body))), ['question']);
  sent.length = 0;
  await ask('yes', [{ asked: 'what is 7 times 8', said }]).catch(() => undefined);
  eq('ask() sends the history unchanged', JSON.parse(String(sent[0]?.body)),
    { question: 'yes', history: [{ asked: 'what is 7 times 8', said }] });

  // The chat: drive send() and read what the third request carries.
  const { send, historyOf, clearChat, upsell } = await import('../src/app/askChat');
  const okAnswer = (say: string | null) => new Response(JSON.stringify({
    outcome: 'chat', understood: null, headline: [], rows: [], note: null,
    deepLink: null, sentOffSite: '', auditId: 'a', say,
  }), { status: 200, headers: { 'content-type': 'application/json' } });
  // Second request fails: the engine never saw that exchange.
  const realFetch = globalThis.fetch;
  let n = 0;
  globalThis.fetch = (async (url: string, init: RequestInit = {}) => {
    sent.push({ url: String(url), method: init.method ?? 'GET', body: init.body });
    // Saving the chat (`/ask/chats/...`) is not a question: it does not count.
    if (!/\/ask(\?|$)/.test(String(url))) {
      return new Response('[]', { status: 200, headers: { 'content-type': 'application/json' } });
    }
    n += 1;
    if (n === 2) throw new TypeError('down');
    return okAnswer(n === 1 ? 'first say?' : null);
  }) as typeof fetch;
  sent.length = 0;
  clearChat();
  await send('one');
  await send('two');
  await send('three');
  await send('yes');
  // Questions only: since spec 031 part 3 the chat also saves itself on the
  // box after every answer (`/ask/chats/...`), which is not a question.
  const bodyOf = (i: number) => JSON.parse(String(
    sent.filter((s) => /\/ask(\?|$)/.test(s.url))[i].body));
  eq('first question has no history', bodyOf(0), { question: 'one' });
  eq('failed exchange is left out, answered one is kept', bodyOf(2),
    { question: 'three', history: [{ asked: 'one', said: 'first say?' }] });
  eq('history is oldest first and "yes" is sent as typed', bodyOf(3),
    { question: 'yes', history: [
      { asked: 'one', said: 'first say?' }, { asked: 'three', said: null }] });
  eq('historyOf keeps only the last 10', historyOf(Array.from({ length: 12 }, (_, i) => [
    { id: 2 * i, who: 'me' as const, text: `q${i}` },
    { id: 2 * i + 1, who: 'bot' as const, kind: 'answer' as const,
      answer: { say: null } as never },
  ]).flat())[0].asked, 'q2');
  // An upsell clicked while a question is in flight must not break the pairing.
  clearChat();
  let release: () => void = () => undefined;
  globalThis.fetch = (async (url: string, init: RequestInit = {}) => {
    sent.push({ url: String(url), method: init.method ?? 'GET', body: init.body });
    await new Promise<void>((r) => { release = r; });
    return okAnswer('say?');
  }) as typeof fetch;
  sent.length = 0;
  const pending = send('first');
  upsell();
  release();
  await pending;
  globalThis.fetch = (async (url: string, init: RequestInit = {}) => {
    sent.push({ url: String(url), method: init.method ?? 'GET', body: init.body });
    return okAnswer(null);
  }) as typeof fetch;
  await send('yes');
  eq('upsell while busy keeps the answered exchange', bodyOf(1),
    { question: 'yes', history: [{ asked: 'first', said: 'say?' }] });
  clearChat();
  eq('clearChat clears the history', historyOf([]), []);
  globalThis.fetch = realFetch;
}

// Opening a site from the website (spec 033): the ticket goes to /auth/website
// as { ticket }, a refusal comes back as the site's own words and no session,
// and the website link calls use PUT and DELETE on /remote/website.
{
  const { signInWithTicket, signInWithWebsite, saveWebsiteLink, removeWebsiteLink, ticketOutcome } = await import('../src/services/api');
  const realFetch = globalThis.fetch;
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
  const words = 'This site has no account for your email. Ask its administrator to add you.';
  let reply: Response = json({ refused: words });
  globalThis.fetch = (async (url: string, init: RequestInit = {}) => {
    sent.push({ url: String(url), method: init.method ?? 'GET', body: init.body });
    return reply.clone();
  }) as typeof fetch;

  sent.length = 0;
  const refused = await signInWithTicket('abcdefgh.ijklmnop');
  eq('ticket goes to /auth/website', sent[0]?.url, 'http://localhost/auth/website');
  eq('ticket is posted', sent[0]?.method, 'POST');
  eq('ticket body is { ticket }, encoded once', JSON.parse(String(sent[0]?.body)), { ticket: 'abcdefgh.ijklmnop' });
  eq('a refusal carries the site words exactly', refused, { refused: words });
  sent.length = 0;
  await signInWithWebsite({ token: 'AAAAAAAA.BBBBBBBB.CCCCCCCC' });
  eq('token goes to /auth/website', [sent[0]?.method, sent[0]?.url], ['POST', 'http://localhost/auth/website']);
  eq('token body is { token } and nothing else', JSON.parse(String(sent[0]?.body)), { token: 'AAAAAAAA.BBBBBBBB.CCCCCCCC' });

  reply = json({
    token: 't', expiresAt: { utc: '2026-11-29T10:00:00Z', tzOffsetMinutes: 120 },
    user: { id: 'u1', name: 'Ali', email: 'ali@example.com', role: 'admin', initials: 'A', language: 'en' },
  });
  const ok = await signInWithTicket('abcdefgh.ijklmnop');
  eq('a good answer signs in as the site account', 'account' in ok ? [ok.account.email, ok.account.role] : null,
    ['ali@example.com', 'admin']);
  let threw = false;
  try { ticketOutcome({}); } catch { threw = true; }
  eq('an unreadable answer is an error, never a sign-in', threw, true);

  reply = json({ state: 'not_set', directory: null, lastOkAt: null, since: null, reason: null });
  sent.length = 0;
  await saveWebsiteLink('vgl1.abc');
  eq('saving a link code is a PUT with { code }', [sent[0]?.method, sent[0]?.url, JSON.parse(String(sent[0]?.body))],
    ['PUT', 'http://localhost/remote/website', { code: 'vgl1.abc' }]);
  await removeWebsiteLink();
  eq('removing the link is a DELETE', [sent[1]?.method, sent[1]?.url], ['DELETE', 'http://localhost/remote/website']);

  reply = json({ detail: 'That is not a link code' }, 400);
  const bad = await saveWebsiteLink('nonsense').catch((e: Error) => e.message);
  eq('a refused code shows the engine reason as sent', bad, 'That is not a link code');
  globalThis.fetch = realFetch;
}

// Spec 038: accounts are added by a Manager; there is no self sign-up route.
{
  const { createUser, getTimesheet, excusePerson, getRegister } = await import('../src/services/api');
  sent.length = 0;
  await createUser({ email: 'a@b.c', name: 'A', role: 'it', password: 'x'.repeat(12) }, 'en').catch(() => undefined);
  eq('createUser is a POST to /users', [sent[0]?.method, sent[0]?.url], ['POST', 'http://localhost/users']);
  eq('createUser sends the body once', JSON.parse(String(sent[0]?.body)),
    { email: 'a@b.c', name: 'A', role: 'it', password: 'x'.repeat(12) });

  sent.length = 0;
  await getTimesheet('2026-12-01', '2026-12-07', 'en', { type: 'Staff' }).catch(() => undefined);
  eq('getTimesheet reads /attendance/timesheet with the range and type', sent[0]?.url,
    'http://localhost/attendance/timesheet?from=2026-12-01&to=2026-12-07&type=Staff');

  sent.length = 0;
  await getRegister('2026-12-01', 'Everyone', 'en', 'Staff').catch(() => undefined);
  eq('getRegister passes type', sent[0]?.url?.includes('type=Staff'), true);
  sent.length = 0;
  await getRegister('2026-12-01', 'Everyone', 'en').catch(() => undefined);
  eq('getRegister without type sends none', sent[0]?.url?.includes('type='), false);

  sent.length = 0;
  await excusePerson('p1', '2026-12-01', '  sick  ').catch(() => undefined);
  eq('excusePerson sends the trimmed reason', JSON.parse(String(sent[0]?.body)),
    { personId: 'p1', date: '2026-12-01', reason: 'sick' });
  sent.length = 0;
  await excusePerson('p1', '2026-12-01').catch(() => undefined);
  eq('excusePerson without a reason sends none', JSON.parse(String(sent[0]?.body)),
    { personId: 'p1', date: '2026-12-01' });
}

console.log(`${pass} passed, ${fail} failed`);
if (fail) process.exit(1);
