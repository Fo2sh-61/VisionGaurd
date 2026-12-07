import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { RouterProvider, createBrowserRouter } from 'react-router-dom';
import { AuthProvider } from '@/app/AuthContext';
import { CameraProvider } from '@/app/CameraContext';
import { CapabilityProvider } from '@/app/CapabilityContext';
import { LanguageProvider } from '@/app/LanguageContext';
import { LicenceProvider } from '@/app/LicenceContext';
import { SiteProvider } from '@/app/SiteContext';
import { ThemeProvider } from '@/app/ThemeContext';
import { ToastProvider } from '@/app/ToastContext';
import { AppRoutes } from '@/app/routes';
import { playIntro } from '@/app/intro';
import { watchForUpdates } from '@/app/autoUpdate';
import { watchInstallPrompt } from '@/app/install';
import '@/styles/app.css';
import '@/styles/v2.css';
import '@/styles/detect.css';
import '@/styles/plate-glow.css';
import '@/styles/scene.css';

/*  The nesting order is a real constraint, not a preference — and it is the
 *  console's order, because these are the console's providers, copied.
 *
 *      AuthProvider      needs nothing else
 *      LanguageProvider  needs Auth      — the account decides the language
 *      CameraProvider    needs Language  — a camera's status is a sentence
 *
 *  Language sat below CameraProvider until 29 Aug 2026 and the whole console
 *  threw on load. `tsc` cannot see it: a context read is only wrong at
 *  runtime, in a particular tree. Anything that starts calling `useLanguage`
 *  has to sit under LanguageProvider, and moving a provider means checking
 *  this list again.
 *
 *  The fixture phone app mounted two of these six. The other four are what
 *  every copied page assumes is above it.
 */
function Root() {
  return (
    <ThemeProvider>
      <AuthProvider>
        {/* Inside AuthProvider because the account is what decides the
            language — a gate station's phone is shared, and a browser-wide
            setting would give the next guard on shift the previous guard's
            language. Above the routes so the sign-in page is readable
            before there is an account to ask. */}
        <LanguageProvider>
          {/* SiteProvider fetches the school name, the site's today and the
              camera tally once, so the chrome and every page agree on them. */}
          <SiteProvider>
            {/* CameraProvider owns the roster: which cameras exist. Held above
                the router so it survives navigation and outages — every page
                shows the same cameras, and they stay on screen as NO SIGNAL
                when the engine is unreachable rather than vanishing. */}
            <CameraProvider>
              {/* CapabilityProvider says which features are measured and which
                  are not, with the reason. Pages check it before rendering a
                  number, because an empty register and a broken one arrive
                  looking identical. */}
              <CapabilityProvider>
                {/* The plan (spec 030): fetched once for the chip, banner,
                    Tools tags, Plan page and locked pages, so they agree.
                    Unknown until the engine answers - never "Free". */}
                <LicenceProvider>
                  <ToastProvider>
                    <AppRoutes />
                  </ToastProvider>
                </LicenceProvider>
              </CapabilityProvider>
            </CameraProvider>
          </SiteProvider>
        </LanguageProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}

/*  A data router rather than `<BrowserRouter>`, as in the console, because
 *  `useBlocker` (Enrol asks before an in-app leave throws away staged photos)
 *  only works under one (spec 030, slice 2). A single catch-all route keeps
 *  `AppRoutes` exactly as it was: it still owns every path. The providers
 *  moved inside the route's element, which is still above every page; none
 *  of them read the router. */
// `basename` is the Vite base (`/app/`, `/console/`, or `/` on the site's own
// computer), so the same build routes correctly wherever it is served from.
const router = createBrowserRouter([{ path: '*', element: <Root /> }], {
  basename: import.meta.env.BASE_URL.replace(/\/$/, '') || '/',
});

// Spec 036: Chrome may offer its install question before React has drawn
// anything, so the listener goes up first.
watchInstallPrompt();

// The VG start-up intro on every opening, including coming back from the
// phone's recent apps (app/intro.ts). It lays over the app and never holds
// it up: React starts underneath at the same moment.
playIntro({ onReturn: true });
// A new version on the website reaches an app left open in the background.
watchForUpdates();

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
);

// Spec 020: the service worker that makes the app installable and shows a plain
// "cannot be reached" page when a page cannot load at all. It caches nothing
// (public/sw.js). Built apps only: the dev server never registers it, so a
// developer never debugs a page a worker answered.
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register(`${import.meta.env.BASE_URL}sw.js`).catch(() => {
      /* No worker means no install prompt and the browser's own error page
         when offline; the app itself works the same. */
    });
  });
}
