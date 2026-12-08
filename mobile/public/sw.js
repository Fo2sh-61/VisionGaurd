// VisionGuard's service worker (spec 020, P10-FR-112 and P9-FR-101). Three jobs,
// nothing else - the third is the phone app's alone:
//
// 1. It makes the app installable ("Install app" / "Add to Home screen"):
//    Chrome's own install prompt wants a page with a fetch handler.
// 2. When a PAGE cannot load at all, it shows one plain page saying so,
//    instead of the browser's error. It does not guess why: the site may be
//    switched off, or this device may have no internet.
// 3. It shows an alert notification while the phone is locked and the app is
//    closed, and a tap opens the app on that kind of alert's page. The
//    notification says only what kind, which camera and when (the engine
//    builds it that way); the details load in the app, through the site, when
//    it is opened. Every address here is relative to this worker's own scope
//    (the app may live under /app/), so a tap opens the app on the website
//    it was installed from - never the relay's address.
//
// It caches NOTHING - not the app shell, and never an engine answer. Every
// request goes through as if there were no service worker, and the page below
// is built here, in memory. An installed app must never show yesterday's
// pages, lists or pictures as if they were now. (Everything the app asks the
// site for is sealed and sent with POST, which a cache could not hold anyway.)
//
// Served with Cache-Control: no-cache, so a new version is picked up on the
// next open after an update.

const OFFLINE_PAGE = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#33705b">
<title>VisionGuard cannot be reached</title>
<style>
  :root { color-scheme: light dark; }
  body { margin: 0; min-height: 100vh; display: grid; place-items: center;
         font: 16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
         background: #f2f5f2; color: #17201b; }
  @media (prefers-color-scheme: dark) { body { background: #121815; color: #e4eae5; } }
  main { max-width: 26rem; padding: 2rem 1.25rem; }
  h1 { font-size: 1.25rem; margin: 0 0 .75rem; }
  p { margin: 0 0 .75rem; }
  button { margin-top: .5rem; font: inherit; padding: .6rem 1.2rem; border: 0;
           border-radius: .6rem; background: #33705b; color: #fff; cursor: pointer; }
</style>
</head>
<body>
<main>
  <h1>VisionGuard cannot be reached right now.</h1>
  <p>Check that this device is online. If it is, the site's computer may be switched off or without internet.</p>
  <button type="button" onclick="location.reload()">Try again</button>
</main>
</body>
</html>`;

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));

self.addEventListener('fetch', (event) => {
  // Pictures, streams and every engine call go straight through, untouched.
  if (event.request.mode !== 'navigate') return;
  event.respondWith(
    // cache: 'no-cache' - always ask the website whether the page changed
    // (a tiny "not modified" when it has not). Without it the phone reused
    // its copy for up to 10 minutes (GitHub Pages: max-age=600), so a new
    // version did not show on the next open.
    fetch(event.request, { cache: 'no-cache' }).catch(() => new Response(OFFLINE_PAGE, {
      status: 503,
      headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' },
    })),
  );
});

self.addEventListener('push', (event) => {
  let note = {};
  try {
    note = event.data ? event.data.json() : {};
  } catch (error) {
    note = {};
  }
  const icon = new URL('icon-192.png', self.registration.scope).href;
  event.waitUntil(self.registration.showNotification(note.title || 'VisionGuard', {
    body: note.body || '',
    icon,
    badge: new URL('badge-96.png', self.registration.scope).href,
    data: { path: note.path || '' },
  }));
});

// The page a tap opens: the app's own page for that kind of alert, resolved
// against this worker's scope. Anything that is not a plain path inside the
// scope opens the app's start instead - a notification can never send the
// phone to another address.
function targetUrl(path) {
  const scope = self.registration.scope;
  if (typeof path !== 'string' || !path.startsWith('/') || path.startsWith('//')) return scope;
  try {
    const url = new URL(path.slice(1), scope);
    return url.href.startsWith(scope) ? url.href : scope;
  } catch (error) {
    return scope;
  }
}

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = targetUrl(event.notification.data && event.notification.data.path);
  event.waitUntil((async () => {
    const open = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const client of open) {
      if ('focus' in client && client.url.startsWith(self.registration.scope)) {
        if ('navigate' in client) await client.navigate(url).catch(() => undefined);
        return client.focus();
      }
    }
    return self.clients.openWindow(url);
  })());
});
