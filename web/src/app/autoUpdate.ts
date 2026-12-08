/** The installed app updates itself (owner, 7 Dec 2026).
 *
 *  Opening the app fresh already loads the newest version: the service worker
 *  always asks the website for the page (sw.js, `cache: 'no-cache'`). But an
 *  app left in the phone's recent apps is only brought back, never reloaded,
 *  so it could keep showing an old version for days.
 *
 *  So each time the app comes back to the screen after being away a while,
 *  it asks for the page and compares the script it names with the one running.
 *  Different: a new version is out, and the app reloads at once, before
 *  anything is touched, and the new version opens with the intro again.
 *  Same, offline, or in development: nothing happens.
 *  Identical copy in the phone app (`mobile/src/app/autoUpdate.ts`). */

const AWAY_MS = 30_000; // shorter absences (a glance at a message) are left alone

function runningScript(): string | null {
  const el = document.querySelector<HTMLScriptElement>('script[type="module"][src*="/assets/index-"]');
  return el ? new URL(el.src, location.href).pathname : null;
}

async function newVersionOut(running: string): Promise<boolean> {
  const response = await fetch(import.meta.env.BASE_URL, { cache: 'no-store' });
  if (!response.ok) return false;
  const html = await response.text();
  const named = /<script[^>]+type="module"[^>]+src="([^"]*\/assets\/index-[^"]+\.js)"/.exec(html)?.[1];
  return !!named && new URL(named, location.href).pathname !== running;
}

export function watchForUpdates(): void {
  const running = runningScript();
  if (!running) return; // development server: nothing to compare
  let hiddenAt = 0;
  let checking = false;
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') {
      hiddenAt = Date.now();
      return;
    }
    if (checking || !hiddenAt || Date.now() - hiddenAt < AWAY_MS) return;
    checking = true;
    newVersionOut(running)
      .then((yes) => {
        if (!yes) return;
        try {
          sessionStorage.removeItem('vg.intro.played'); // app/intro.ts
        } catch {
          /* storage blocked: the intro plays anyway */
        }
        location.reload();
      })
      .catch(() => { /* offline: keep the version that is running */ })
      .finally(() => { checking = false; });
  });
}
