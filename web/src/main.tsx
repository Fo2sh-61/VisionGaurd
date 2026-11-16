import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { RouterProvider, createBrowserRouter } from 'react-router-dom';
import { AuthProvider } from '@/app/AuthContext';
import { CameraProvider } from '@/app/CameraContext';
import { CapabilityProvider } from '@/app/CapabilityContext';
import { LicenceProvider } from '@/app/LicenceContext';
import { LanguageProvider } from '@/app/LanguageContext';
import { SiteProvider } from '@/app/SiteContext';
import { ThemeProvider } from '@/app/ThemeContext';
import { AppRoutes } from '@/app/routes';
import '@/styles/app.css';
import '@/styles/v2/shell.css';
import '@/styles/v2/home.css';
import '@/styles/v2/ask.css';
import '@/styles/v2/attendance.css';
import '@/styles/v2/people.css';
import '@/styles/v2/population.css';
import '@/styles/v2/plates.css';
import '@/styles/v2/plates-page.css';
import '@/styles/v2/zones.css';
import '@/styles/v2/stations.css';
import '@/styles/v2/editor.css';
import '@/styles/v2/cameras.css';
import '@/styles/v2/health.css';
import '@/styles/v2/scene.css';
import '@/styles/v2/detect.css';
import '@/styles/v2/plate-glow.css';
import '@/styles/v2/licence.css';
import '@/styles/v2/menu.css';
import '@/styles/v2/sent.css';

/*  The nesting order is a real constraint, not a preference:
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
 */
function Root() {
  return (
    <ThemeProvider>
      <AuthProvider>
        {/* Inside AuthProvider because the account is what decides the
            language — the gate station is shared, and a browser-wide setting
            would give the next guard on shift the previous guard's language.
            Outside the router so the sign-in page is readable before there is
            an account to ask. */}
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
                {/* LicenceProvider holds this box's plan (spec 029): the chip,
                    banner, sidebar groups and locked pages read one answer.
                    Under AuthProvider because it asks only once signed in. */}
                <LicenceProvider>
                  <AppRoutes />
                </LicenceProvider>
              </CapabilityProvider>
            </CameraProvider>
          </SiteProvider>
        </LanguageProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}

/*  A data router rather than `<BrowserRouter>`, because `useBlocker` (Enrol
 *  asks before an in-app leave throws away staged photos) only works under
 *  one. A single catch-all route keeps `AppRoutes` exactly as it was: it still
 *  owns every path. The providers moved inside the route's element, which is
 *  still above every page; none of them read the router. */
const router = createBrowserRouter([{ path: '*', element: <Root /> }]);

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
);
