import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { AuthProvider } from '@/app/AuthContext';
import { CameraProvider } from '@/app/CameraContext';
import { CapabilityProvider } from '@/app/CapabilityContext';
import { LanguageProvider } from '@/app/LanguageContext';
import { SiteProvider } from '@/app/SiteContext';
import { ThemeProvider } from '@/app/ThemeContext';
import { AppRoutes } from '@/app/routes';
import '@/styles/app.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      {/* SiteProvider fetches the school name, the site's today and the camera
          tally once, so the chrome and every page agree on them. */}
      <SiteProvider>
        {/* CameraProvider owns the roster: which cameras exist. Held above the
            router so it survives navigation and outages — every page shows the
            same cameras, and they stay on screen as NO SIGNAL when the engine
            is unreachable rather than vanishing. */}
        <CameraProvider>
          {/* CapabilityProvider says which features are measured and which
              are not, with the reason. Pages check it before rendering a
              number, because an empty register and a broken one arrive
              looking identical. */}
          <CapabilityProvider>
            <AuthProvider>
              {/* Inside AuthProvider because the account is what decides the
                  language — the gate station is shared, and a browser-wide
                  setting would give the next guard on shift the previous
                  guard's language. Outside the router so the sign-in page is
                  readable before there is an account to ask. */}
              <LanguageProvider>
                <BrowserRouter>
                  <AppRoutes />
                </BrowserRouter>
              </LanguageProvider>
            </AuthProvider>
          </CapabilityProvider>
        </CameraProvider>
      </SiteProvider>
    </ThemeProvider>
  </StrictMode>,
);
