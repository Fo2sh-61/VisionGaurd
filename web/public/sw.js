// VisionGuard's service worker (spec 020, P10-FR-112). Two jobs, nothing else:
//
// 1. It makes the app installable ("Install app" / "Add to Home screen"):
//    Chrome's own install prompt wants a page with a fetch handler.
// 2. When a PAGE cannot load at all, it shows one plain page saying so,
//    instead of the browser's error. It does not guess why: the site may be
//    switched off, or this device may have no internet.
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
