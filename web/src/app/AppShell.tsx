import { useEffect, useRef, useState } from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { DevSignInBanner } from '@/components/DevSignInBanner'; // DEV-SIGNIN
import { LicenceBanner } from '@/components/LicenceBanner';
import { SiteLinkBanner } from '@/components/SiteLinkBanner';
import { Sidebar } from '@/components/Sidebar';
import { TopBar } from '@/components/TopBar';
import { DetailSlotContext } from '@/components/v2/DetailPanel';
import { PageCoverContext } from '@/components/v2/PageCover';
import { RollCallOverlay } from '@/components/rollcall/RollCallOverlay';
import { SearchOverlay } from '@/components/search/SearchOverlay';
import { useAuth } from './AuthContext';
import { RollCallProvider } from './useRollCall';
import { SearchProvider } from './useSearch';
import { ToastProvider } from './ToastContext';

/** The design's frame: sidebar on the left, a top bar over the rest, and under
 *  it a row of two columns - the page, which scrolls on its own, and the slot a
 *  `DetailPanel` docks into, which scrolls on its own too. The window never
 *  scrolls; that is what lets a detail panel stay beside the page it belongs to
 *  instead of floating over it.
 *
 *  Over the page column only sits the cover slot: a `PageCover` (a camera
 *  opened large) fills the page's place and leaves the detail panel showing. */
export function AppShell() {
  const { account } = useAuth();
  const location = useLocation();
  const body = useRef<HTMLElement>(null);
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  const [cover, setCover] = useState<HTMLElement | null>(null);

  useEffect(() => {
    window.scrollTo(0, 0);
    body.current?.scrollTo(0, 0);
  }, [location.pathname]);

  if (!account) return <Navigate to="/login" replace />;

  return (
    <ToastProvider>
      <RollCallProvider>
      <SearchProvider>
      <div className="shell">
        <Sidebar />
        <div className="shell__main">
          <DevSignInBanner /> {/* DEV-SIGNIN */}
          <TopBar />
          <SiteLinkBanner />
          <LicenceBanner />
          <div className="shell__row">
            <DetailSlotContext.Provider value={slot}>
              <PageCoverContext.Provider value={cover}>
                <div className="shell__pagecol">
                  <main ref={body} className="shell__body">
                    <div className="page">
                      <Outlet />
                    </div>
                  </main>
                  <div ref={setCover} className="shell__cover" />
                </div>
              </PageCoverContext.Provider>
            </DetailSlotContext.Provider>
            <div ref={setSlot} className="shell__detail" />
          </div>
        </div>
      </div>
      <RollCallOverlay />
      <SearchOverlay />
      </SearchProvider>
      </RollCallProvider>
    </ToastProvider>
  );
}
