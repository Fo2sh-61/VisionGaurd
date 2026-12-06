import { useEffect, useState } from 'react';
import { Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { DevSignInBanner } from '@/components/DevSignInBanner'; // DEV-SIGNIN
import { ActivationSheet } from '@/components/ActivationSheet';
import { InstallCard } from '@/components/InstallCard';
import { Icon } from '@/components/Icon';
import { LicenceBanner } from '@/components/LicenceBanner';
import { SiteLinkBanner } from '@/components/SiteLinkBanner';
import { ScreenHeader } from '@/components/ScreenHeader';
import { TopBar } from '@/components/TopBar';
import { useAskChat } from './askChat';
import { markOffered, takeAskedFromWebsite, useInstallWay, wasOffered } from './install';
import { askMeter } from './askWords';
import { PageChromeProvider, usePageChrome } from './PageChrome';
import { TABS, isTabRoot, screenFor, tabFor } from './tabs';
import { useAuth } from './AuthContext';
import { useT } from './LanguageContext';

/** The phone's frame: a header, the licence banner, a scrolling screen, and
 *  five tabs.
 *
 *  Spec 015 (phone-first redesign). A tab's own screen gets the top bar -
 *  brand and plan, camera status, Ask, the alert bell, who is signed in.
 *  Every screen below a tab gets a back header with its title instead, so a
 *  tool always has a way back. Both sit above the scrolling area, so they
 *  stay put while it scrolls.
 *
 *  Spec 030 adds the licence banner under the header, and Ask as a screen of
 *  its own: a back header with the orb, the plan badge and New chat, and no
 *  tab bar, so the conversation has the whole screen.
 *
 *  The screens themselves know nothing about which header they are under. A
 *  screen that wants its own title in the header (a camera's name) or an
 *  action there (Export) asks through `PageChrome`. */
export function AppShell() {
  const { account } = useAuth();
  if (!account) return <Navigate to="/login" replace />;
  return (
    <PageChromeProvider>
      <Frame />
    </PageChromeProvider>
  );
}

function Frame() {
  const location = useLocation();
  const navigate = useNavigate();
  const t = useT();
  const chrome = usePageChrome();
  const role = useAuth().account?.role;
  const tabs = TABS.filter((tab) => tab.id !== 'people' || role === 'admin');
  // The banner's Renew opens the key sheet from any screen.
  const [entering, setEntering] = useState(false);
  const installCard = useInstallOffer();

  // The phone scrolls a div inside a fixed viewport, not the window, so that
  // is what has to be sent back to the top on a new screen. Without this,
  // opening a person from halfway down the directory lands you halfway down
  // their history.
  useEffect(() => {
    document.querySelector('.app__content')?.scrollTo(0, 0);
  }, [location.pathname]);

  const root = isTabRoot(location.pathname);
  const screen = root ? null : screenFor(location.pathname);
  const active = tabFor(location.pathname);
  const isAsk = location.pathname === '/ask';

  return (
    <div className={isAsk ? 'app app--ask' : 'app'}>
      <DevSignInBanner /> {/* DEV-SIGNIN */}

      {root ? (
        <TopBar />
      ) : (
        <ScreenHeader
          title={chrome.title ?? (screen ? t(screen.title) : '')}
          parent={screen?.parent ?? '/'}
          lead={isAsk
            ? <span aria-hidden="true" className="vg-orb vg-orb-live screenhead__orb" style={{ width: 26, height: 26 }} />
            : undefined}
          action={isAsk ? <AskHeaderActions /> : chrome.action}
        />
      )}

      <SiteLinkBanner />

      {/* The banner draws Renew and Details for administrators only. */}
      <LicenceBanner
        onPlan={location.pathname === '/plan'}
        onRenew={() => setEntering(true)}
        onDetails={() => navigate('/plan')}
      />

      <main className="app__content">
        {/* Every screen gets the same gutter and rhythm; a screen that wants a
            picture edge to edge steps out of it with negative margins. */}
        <div className="screen">
          <Outlet />
        </div>
      </main>

      {/* The bar needs no `dir` handling: it is a grid, and the document's
          `dir` - set by LanguageContext - reverses the column order for free. */}
      {/* People is administrator-only since spec 022; an IT account gets no
          tab that would only send it back to Home. Ask hides the bar. */}
      {!isAsk && (
        <nav className="tabbar"
             style={{ gridTemplateColumns: `repeat(${tabs.length}, minmax(0, 1fr))` }}>
          {tabs.map((tab) => {
            const on = active === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                aria-current={on ? 'page' : undefined}
                className={on ? 'tabbar__item tabbar__item--active' : 'tabbar__item'}
                onClick={() => {
                  // Tapping the tab you are already in goes back to its top.
                  if (location.pathname !== tab.path) navigate(tab.path);
                  else document.querySelector('.app__content')?.scrollTo({ top: 0, behavior: 'smooth' });
                }}
              >
                <span className="tabbar__icon">
                  <Icon name={tab.icon} size={21} strokeWidth={on ? 2 : 1.7} />
                </span>
                <span className="tabbar__label">{t(tab.label)}</span>
              </button>
            );
          })}
        </nav>
      )}

      {installCard.way && installCard.open && !isAsk && (
        <InstallCard way={installCard.way} onClose={installCard.close} />
      )}

      {role === 'admin' && <ActivationSheet open={entering} onClose={() => setEntering(false)} />}
    </div>
  );
}

/** The one-time install offer (spec 036, P36-FR-001). The first time this phone
 *  can install the app, the card shows once. It is marked as offered the moment
 *  it shows, so closing it, ignoring it or leaving all count as the one answer.
 *  The website's Console page can ask for it again on purpose. */
function useInstallOffer() {
  const way = useInstallWay();
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!way || open) return;
    if (takeAskedFromWebsite() || !wasOffered()) {
      markOffered();
      setOpen(true);
    }
  }, [way, open]);
  return { way, open, close: () => setOpen(false) };
}

/** Ask's header: the plan badge from `/ask/usage` (none when it could not be
 *  read). No New chat (owner, 17 Nov 2026): every visit starts a clean
 *  conversation anyway. */
function AskHeaderActions() {
  const t = useT();
  const chat = useAskChat();
  const { plan } = askMeter(chat.usage);
  return (
    <>
      {plan && (
        <span className={`askplan askplan--${plan}`}>
          {t(plan === 'limited' ? 'v2.home.askLimited' : 'v2.home.askPremium')}
        </span>
      )}
    </>
  );
}
