import { Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom';
import { AppShell } from './AppShell';
import { useAuth } from './AuthContext';
import { needsSiteLink } from './useConnection';
import { useT } from './LanguageContext';
import { useLicence } from './LicenceContext';
import { Login } from '@/pages/Login';
import { Setup } from '@/pages/Setup';
import { Forgot } from '@/pages/Forgot';
import { SignUp } from '@/pages/SignUp';
import { Reenter } from '@/pages/Reenter';
import { servedFromWebsite } from '@/services/websiteAccount';
import { Pair } from '@/pages/Pair';
import { Open } from '@/pages/Open';
import { Home } from '@/pages/Home';
import { Alerts } from '@/pages/Alerts';
import { Cameras } from '@/pages/Cameras';
import { CameraWall } from '@/pages/CameraWall';
import { CameraView } from '@/pages/CameraView';
import { Attendance } from '@/pages/Attendance';
import { Intrusion } from '@/pages/Intrusion';
import { Rooms } from '@/pages/Rooms';
import { Pickup } from '@/pages/Pickup';
import { Incidents } from '@/pages/Incidents';
import { Insights } from '@/pages/Insights';
import { Evacuation } from '@/pages/Evacuation';
import { Search } from '@/pages/Search';
import { Account } from '@/pages/Account';
import { Weapons } from '@/pages/Weapons';
import { LostItems } from '@/pages/LostItems';
import { TrackPerson } from '@/pages/TrackPerson';
import { SystemHealth } from '@/pages/SystemHealth';
import { Users } from '@/pages/Users';
import { People } from '@/pages/People';
import { Enrol } from '@/pages/Enrol';
import { Settings } from '@/pages/Settings';
import { SentLog } from '@/pages/SentLog';
import { Ask } from '@/pages/Ask';
import { Plan } from '@/pages/Plan';
import type { Role } from '@/types';
import type { ReactElement } from 'react';

/*  The same routes as the console, at the same paths.
 *
 *  **The paths are a contract, not a preference.** Ask answers deep-link into
 *  them carrying query parameters — "any knife alerts this week" opens
 *  `/weapons?window=last7` with the question already applied. Renaming a path
 *  here would not break the build; it would quietly turn every Ask answer on
 *  the phone into a redirect to Home.
 *
 *  Five paths exist here and not on the console (spec 015): `/tools` and
 *  `/more` are tabs that are lists, because a phone has no room for the
 *  console's sidebar; `/alerts` is the console's bell dropdown as a screen;
 *  `/cameras` and `/cameras/:id` show the roster and one camera, which the
 *  console only shows inside each tool. They add no capability - every figure
 *  on them comes from calls the console already makes. `/account` was the old
 *  fifth tab and now forwards to `/more`.
 *
 *  `RequireRole` and `RequireSignIn` are copied from the console rather than
 *  rewritten, comments included, because what they do and do not promise is
 *  the easiest thing in this app to get subtly wrong.
 */

/** Hiding a page the account cannot use. **Not** the security boundary.
 *
 *  The engine enforces roles server-side and would refuse the request anyway;
 *  this only avoids showing somebody a screen whose every action will be
 *  refused. Editing anything in this browser changes what is drawn and
 *  nothing about what is allowed. */
function RequireRole({ role, children }: { role: Role; children: ReactElement }) {
  const { account } = useAuth();
  if (account && account.role !== role) return <Navigate to="/" replace />;
  return children;
}

/** No session, no console. */
function RequireSignIn({ children }: { children: ReactElement }) {
  const { account, checking, unreachable } = useAuth();

  // Served from the website (spec 036): a site that does not answer may have
  // moved to a new outside address. Waiting on the old one helps nobody, so
  // ask the website for the site as it is now, and open that.
  if (checking && unreachable !== null && servedFromWebsite()) return <Reenter />;

  // `checking` is the moment between loading the page and hearing back from
  // /auth/me. Redirecting during it would bounce a signed-in guard to the
  // sign-in form on every refresh — and a phone reloads far more often than a
  // desktop, because the browser discards a backgrounded tab.
  if (checking) return <SigningIn />;
  if (!account) return <Navigate to="/login" replace />;
  return children;
}

/** The person's history and the group's page are not pages of their own any
 *  more (spec 030, as on the console): a person opens full screen on
 *  Attendance, a group as a filter on People. An old link - from Ask, the
 *  bell or a bookmark - still lands in the right place. */
function PersonHistoryRedirect() {
  const { name = '' } = useParams();
  return <Navigate to={`/attendance?person=${encodeURIComponent(name)}`} replace />;
}

function GroupRedirect() {
  const { name = '' } = useParams();
  return <Navigate to={`/people?group=${encodeURIComponent(name)}`} replace />;
}

function SigningIn() {
  const t = useT();
  const { unreachable, retryNow } = useAuth();
  return (
    <div style={{
      minHeight: '100dvh', display: 'flex', flexDirection: 'column', alignItems: 'center',
      justifyContent: 'center', gap: 12, padding: 24, textAlign: 'center',
      color: 'var(--tx2)', fontSize: 14,
    }}>
      {unreachable === null ? t('v2.shell.checkingSession') : (
        <>
          <div>{t('v2.shell.engineWaiting')}</div>
          <div style={{ fontSize: 12, color: 'var(--tx3)' }}>{unreachable}</div>
          <button type="button" className="chip-btn chip-btn--on" onClick={retryNow}>
            {t('v2.shell.tryNow')}
          </button>
        </>
      )}
    </div>
  );
}

/** An app served from the website and not paired: one plain instruction, no
 *  sign-in form (spec 020, T039). The site link is what makes everything else
 *  reachable. */
function OpenSiteLink() {
  const t = useT();
  return (
    <div style={{
      minHeight: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center',
      justifyContent: 'center', gap: 12, padding: 24, textAlign: 'center',
      color: 'var(--tx2)', fontSize: 14,
    }}>
      <div style={{ fontSize: 18, fontWeight: 700, color: 'var(--tx)' }}>{t('v2.remote.openSiteLink')}</div>
      <div style={{ maxWidth: 420 }}>{t('v2.remote.openSiteLinkBody')}</div>
    </div>
  );
}

export function AppRoutes() {
  const { account, checking, unreachable, needsAdmin } = useAuth();
  const { pathname, hash } = useLocation();

  // Opened from the website (`#/open?link=...&ticket=...`, spec 033). It gets a
  // route of its own so the page can strip the ticket from the address and
  // still stay mounted. Checked before the site-link rule below: the link
  // inside it also says `site=`.
  if (hash.startsWith('#/open') && pathname !== '/open') {
    return <Navigate to={`/open${hash}`} replace />;
  }

  // A site link (`#site=...&fp=...`, spec 020) opens the pairing page wherever
  // it was opened, signed in or not.
  if (hash.includes('site=') && pathname !== '/pair' && pathname !== '/open') {
    return <Navigate to={`/pair${hash}`} replace />;
  }

  // Served from the website (spec 036): no site yet, or the site's sign-in
  // ended - the website's own sign-in brings the person back in, so the
  // installed app's icon keeps working.
  if (needsSiteLink() && pathname !== '/pair' && pathname !== '/open') {
    return servedFromWebsite() ? <Reenter /> : <OpenSiteLink />;
  }

  return (
    <Routes>
      {/* Pairing needs no session: it is what makes a session reachable. */}
      <Route path="/pair" element={<Pair />} />
      {/* Opening a site from the website: pairs, then signs in with a ticket. */}
      <Route path="/open" element={<Open />} />
      <Route
        path="/login"
        element={
          checking
            ? (unreachable !== null && servedFromWebsite() ? <Reenter /> : <SigningIn />)
            : account ? <Navigate to="/" replace />
              : needsAdmin && !servedFromWebsite() ? <Navigate to="/first-start" replace />
                : servedFromWebsite() ? <Reenter /> : <Login />
        }
      />
      {/* Forgot password (spec 043): public, same gates as sign-in. */}
      <Route
        path="/forgot-password"
        element={
          checking
            ? (unreachable !== null && servedFromWebsite() ? <Reenter /> : <SigningIn />)
            : account ? <Navigate to="/" replace />
              : needsAdmin && !servedFromWebsite() ? <Navigate to="/first-start" replace />
                : servedFromWebsite() ? <Reenter /> : <Forgot />
        }
      />
      {/* Sign up (spec 044): says how, and leads to vision-guard.org. */}
      <Route
        path="/sign-up"
        element={
          checking
            ? (unreachable !== null && servedFromWebsite() ? <Reenter /> : <SigningIn />)
            : account ? <Navigate to="/" replace />
              : needsAdmin && !servedFromWebsite() ? <Navigate to="/first-start" replace />
                : servedFromWebsite() ? <Reenter /> : <SignUp />
        }
      />
      {/* First start only (spec 038): no account exists yet. Once one does,
          this address leads to sign-in. Not `/setup`: that is an API path.
          Setup is done on the box, never through the relay. */}
      <Route
        path="/first-start"
        element={
          checking ? <SigningIn />
            : account ? <Navigate to="/" replace />
              : needsAdmin && !servedFromWebsite() ? <Setup /> : <Navigate to="/login" replace />
        }
      />

      <Route element={<RequireSignIn><AppShell /></RequireSignIn>}>
        <Route index element={<Home />} />
        <Route path="alerts" element={<Alerts />} />
        {/* Ask, full screen (spec 030). Every role; the engine answers within
            what each account may see. Gone when the owner switches Ask off. */}
        <Route path="ask" element={<AskIfOn />} />

        {/* The Cameras tab: the roster, and one camera at a time. */}
        <Route path="cameras" element={<Cameras />} />
        {/* The wall: every camera at once, either way up (spec 030). */}
        <Route path="cameras/wall" element={<CameraWall />} />
        <Route path="cameras/:id" element={<CameraView />} />

        {/* Staff attendance is the Manager's (spec 038). */}
        <Route path="attendance" element={<RequireRole role="admin"><Attendance /></RequireRole>} />
        <Route path="intrusion" element={<Intrusion />} />
        {/* The nursery pages (spec 038 on the console, 039 here). */}
        <Route path="rooms" element={<Rooms />} />
        <Route path="pickup" element={<Pickup />} />
        <Route path="incidents" element={<Incidents />} />
        <Route path="insights" element={<RequireRole role="admin"><Insights /></RequireRole>} />
        {/* Emergency evacuation: the red button in the top bar, for both roles. */}
        <Route path="evacuation" element={<Evacuation />} />
        <Route path="search" element={<Search />} />
        <Route path="account" element={<Account />} />
        {/* No menu leads here any more; old alerts and bookmarks still do. */}
        <Route path="weapons" element={<Weapons />} />
        <Route path="lost-items" element={<LostItems />} />
        <Route path="track" element={<TrackPerson />} />

        {/* The People tab. Enrolment is admin-only, matching the console. */}
        <Route path="people" element={<RequireRole role="admin"><People /></RequireRole>} />
        <Route
          path="people/enrol"
          element={<RequireRole role="admin"><Enrol /></RequireRole>}
        />
        <Route path="people/groups/:name" element={<RequireRole role="admin"><GroupRedirect /></RequireRole>} />
        <Route path="people/history/:name" element={<RequireRole role="admin"><PersonHistoryRedirect /></RequireRole>} />

        {/* The old office tabs (spec 015) are gone with the office pages:
            an old link to them lands on Home. */}
        <Route path="tools" element={<Navigate to="/" replace />} />
        <Route path="more" element={<Navigate to="/" replace />} />
        <Route path="system" element={<RequireRole role="admin"><SystemHealth /></RequireRole>} />
        <Route path="settings" element={<RequireRole role="admin"><Settings /></RequireRole>} />
        <Route path="settings/sent" element={<RequireRole role="admin"><SentLog /></RequireRole>} />
        <Route path="plan" element={<RequireRole role="admin"><Plan /></RequireRole>} />
        <Route
          path="users"
          element={<RequireRole role="admin"><Users /></RequireRole>}
        />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

/** The Ask page only while the owner has Ask switched on. Switched off, an old
 *  link or bookmark lands on Home; while the licence is still loading, nothing
 *  draws yet rather than Ask for a moment and then Home. */
function AskIfOn() {
  const { licence, askOn } = useLicence();
  if (askOn) return <Ask />;
  return licence ? <Navigate to="/" replace /> : null;
}
