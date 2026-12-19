import { useEffect, useRef, useState } from 'react';
import { Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { DevSignInBanner } from '@/components/DevSignInBanner'; // DEV-SIGNIN
import { ActivationSheet } from '@/components/ActivationSheet';
import { InstallCard, useInstallOffer } from '@/components/InstallCard';
import { Icon } from '@/components/Icon';
import { TabBar } from '@/components/TabBar';
import { LicenceBanner } from '@/components/LicenceBanner';
import { PullToRefresh } from '@/components/PullToRefresh';
import { SiteLinkBanner } from '@/components/SiteLinkBanner';
import { ScreenHeader } from '@/components/ScreenHeader';
import { TopBar } from '@/components/TopBar';
import { useAskChat } from './askChat';
import { askMeter } from './askWords';
import { PageChromeProvider, usePageChrome } from './PageChrome';
import { isTabRoot, screenFor, type TitleKey } from './tabs';
import { usePhoneWords } from './phoneWords';
import { RollCallProvider } from './useRollCall';
import { RollCallOverlay } from '@/components/rollcall/RollCallOverlay';
import { useAuth } from './AuthContext';
import { useT } from './LanguageContext';
import { useTheme } from './ThemeContext';

/** The phone's frame: a header, the licence banner, a scrolling screen, and
 *  the tab bar.
 *
 *  Spec 039 (nursery phone). A tab's own screen gets the top bar - the
 *  product, camera status, Ask, the alert bell and Emergency evacuation - with
 *  the search bar under it, and the sideways-scrolling tab bar at the bottom.
 *  Every screen below a tab gets a back header with its title instead and no
 *  tab bar; Back returns to the screen it was opened from.
 *
 *  Spec 030 adds the licence banner under the header, and Ask as a screen of
 *  its own: a back header with the orb and the plan badge.
 *
 *  The screens themselves know nothing about which header they are under. A
 *  screen that wants its own title in the header (a camera's name) or an
 *  action there (Export) asks through `PageChrome`. */
export function AppShell() {
  const { account } = useAuth();
  if (!account) return <Navigate to="/login" replace />;
  return (
    <PageChromeProvider>
      {/* A running roll call covers every screen, whoever started it. */}
      <RollCallProvider>
        <Frame />
        <RollCallOverlay />
      </RollCallProvider>
    </PageChromeProvider>
  );
}

function Frame() {
  const location = useLocation();
  const navigate = useNavigate();
  const t = useT();
  const { dark } = useTheme();
  // The phone's status bar: the dark palette's chrome colour in dark mode, the
  // page's own colour in light (the intro sets its own while it plays).
  useEffect(() => {
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#0a0d0c' : '#33705b');
  }, [dark]);
  const chrome = usePageChrome();
  const w = usePhoneWords();
  const role = useAuth().account?.role;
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
  const titleOf = (title: TitleKey) => ('key' in title ? t(title.key) : w(title.phone));
  const isAsk = location.pathname === '/ask';
  const content = useRef<HTMLElement>(null);

  return (
    <div className={isAsk ? 'app app--ask' : 'app'}>
      <DevSignInBanner /> {/* DEV-SIGNIN */}

      {root ? (
        <>
          <TopBar />
          {/* The search bar under the top bar opens search full screen. */}
          <div className="psearch">
            <button type="button" aria-label={w('searchPh')} onClick={() => navigate('/search')}>
              <Icon name="search" size={17} strokeWidth={2} />
              <span>{w('searchPh')}</span>
            </button>
          </div>
        </>
      ) : (
        <ScreenHeader
          title={chrome.title ?? (screen ? titleOf(screen.title) : '')}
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

      <main className="app__content" ref={content}>
        {/* Pull down at the top to refresh. Not on Ask: its conversation
            scrolls on its own. */}
        <PullToRefresh target={content} off={isAsk} />
        {/* Every screen gets the same gutter and rhythm; a screen that wants a
            picture edge to edge steps out of it with negative margins. */}
        <div className="screen">
          <Outlet />
        </div>
      </main>

      {/* One bar that scrolls sideways (spec 039). Only on a tab's own
          screen: a screen below a tab has a back header and the whole height. */}
      {root && <TabBar />}

      {installCard.way && installCard.open && !isAsk && (
        <InstallCard way={installCard.way} onClose={installCard.close} />
      )}

      {role === 'admin' && <ActivationSheet open={entering} onClose={() => setEntering(false)} />}
    </div>
  );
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
