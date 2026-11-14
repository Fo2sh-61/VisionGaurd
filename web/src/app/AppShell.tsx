import { useEffect, useRef, useState } from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { DevSignInBanner } from '@/components/DevSignInBanner'; // DEV-SIGNIN
import { Sidebar } from '@/components/Sidebar';
import { TopBar } from '@/components/TopBar';
import { DetailSlotContext } from '@/components/v2/DetailPanel';
import { useAuth } from './AuthContext';
import { ToastProvider } from './ToastContext';

/** The design's frame: sidebar on the left, a top bar over the rest, and under
 *  it a row of two columns - the page, which scrolls on its own, and the slot a
 *  `DetailPanel` docks into, which scrolls on its own too. The window never
 *  scrolls; that is what lets a detail panel stay beside the page it belongs to
 *  instead of floating over it. */
export function AppShell() {
  const { account } = useAuth();
  const location = useLocation();
  const body = useRef<HTMLElement>(null);
  const [slot, setSlot] = useState<HTMLElement | null>(null);

  useEffect(() => {
    window.scrollTo(0, 0);
    body.current?.scrollTo(0, 0);
  }, [location.pathname]);

  if (!account) return <Navigate to="/login" replace />;

  return (
    <ToastProvider>
      <div className="shell">
        <Sidebar />
        <div className="shell__main">
          <DevSignInBanner /> {/* DEV-SIGNIN */}
          <TopBar />
          <div className="shell__row">
            <DetailSlotContext.Provider value={slot}>
              <main ref={body} className="shell__body">
                <div className="page">
                  <Outlet />
                </div>
              </main>
            </DetailSlotContext.Provider>
            <div ref={setSlot} className="shell__detail" />
          </div>
        </div>
      </div>
    </ToastProvider>
  );
}
