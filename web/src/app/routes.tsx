import { Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom';
import { AppShell } from './AppShell';
import { useAuth } from './AuthContext';
import { needsSiteLink } from './useConnection';
import { Login } from '@/pages/Login';
import { Setup } from '@/pages/Setup';
import { Forgot } from '@/pages/Forgot';
import { SignUp } from '@/pages/SignUp';
import { Pair } from '@/pages/Pair';
import { Open } from '@/pages/Open';
import { Home } from '@/pages/Home';
import { Attendance } from '@/pages/Attendance';
import { Intrusion } from '@/pages/Intrusion';
import { Rooms } from '@/pages/Rooms';
import { Incidents } from '@/pages/Incidents';
import { Insights } from '@/pages/Insights';
import { Report } from '@/pages/Report';
import { Weapons } from '@/pages/Weapons';
import { LostItems } from '@/pages/LostItems';
import { TrackPerson } from '@/pages/TrackPerson';
import { SystemHealth } from '@/pages/SystemHealth';
import { Users } from '@/pages/Users';
import { People } from '@/pages/People';
import { Pickup } from '@/pages/Pickup';
import { Enrol } from '@/pages/Enrol';
import { Cameras } from '@/pages/Cameras';
import { CameraWall } from '@/pages/CameraWall';
import { Recordings } from '@/pages/Recordings';
import { useT } from './LanguageContext';
import { Account } from '@/pages/Account';
import { Settings } from '@/pages/Settings';
import { Plan } from '@/pages/Plan';
import { SentLog } from '@/pages/SentLog';
import type { Role } from '@/types';
import type { ReactElement } from 'react';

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

/** No session, no console.
 *
 *  The shell used to render for anyone who loaded the page. With the engine
 *  now refusing unauthenticated calls, that would have meant a full console
 *  of "could not load" boxes and no hint that signing in was the answer. */
function RequireSignIn({ children }: { children: ReactElement }) {
  const { account, checking } = useAuth();

  // `checking` is the moment between loading the page and hearing back from
  // /auth/me. Redirecting during it would bounce a signed-in operator to the
  // sign-in form on every refresh.
  if (checking) return <SigningIn />;
  if (!account) return <Navigate to="/login" replace />;
  return children;
}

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
      minHeight: '100vh', display: 'flex', flexDirection: 'column', alignItems: 'center',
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
  const { account, checking, needsAdmin } = useAuth();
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

  if (needsSiteLink() && pathname !== '/pair' && pathname !== '/open') return <OpenSiteLink />;

  return (
    <Routes>
      {/* Pairing needs no session: it is what makes a session reachable. */}
      <Route path="/pair" element={<Pair />} />
      {/* Opening a site from the website: pairs, then signs in with a ticket. */}
      <Route path="/open" element={<Open />} />
      <Route
        path="/login"
        element={
          checking ? <SigningIn />
            : account ? <Navigate to="/" replace />
              : needsAdmin ? <Navigate to="/first-start" replace /> : <Login />
        }
      />
      {/* Forgot password (spec 043): public, same gates as sign-in. Not
          `/forgot`: the dev proxy would send a page address to the engine. */}
      <Route
        path="/forgot-password"
        element={
          checking ? <SigningIn />
            : account ? <Navigate to="/" replace />
              : needsAdmin ? <Navigate to="/first-start" replace /> : <Forgot />
        }
      />
      {/* Sign up (spec 044): says how, and leads to vision-guard.org. */}
      <Route
        path="/sign-up"
        element={
          checking ? <SigningIn />
            : account ? <Navigate to="/" replace />
              : needsAdmin ? <Navigate to="/first-start" replace /> : <SignUp />
        }
      />
      {/* First start only (spec 038): no account exists yet. Once one does,
          this address leads to sign-in. Not `/setup`: that is an API path. */}
      <Route
        path="/first-start"
        element={
          checking ? <SigningIn />
            : account ? <Navigate to="/" replace />
              : needsAdmin ? <Setup /> : <Navigate to="/login" replace />
        }
      />

      <Route element={<RequireSignIn><AppShell /></RequireSignIn>}>
        <Route index element={<Home />} />
        {/* Attendance and People are admin-only (spec 022). The engine refuses
            an IT account on these paths; this only stops it landing on a page
            whose every call would fail. */}
        <Route path="attendance" element={<RequireRole role="admin"><Attendance /></RequireRole>} />
        {/* Incidents is open to both roles; the engine limits a Teacher to today
            and keeps notes and export for a Manager. Insights is the Manager's
            (the engine refuses a Teacher on /insights as well). */}
        <Route path="rooms" element={<Rooms />} />
        <Route path="incidents" element={<Incidents />} />
        <Route path="pickup" element={<Pickup />} />
        <Route path="insights" element={<RequireRole role="admin"><Insights /></RequireRole>} />
        {/* The report reader: singular, so the dev proxy for the /reports API does
            not swallow the page. Manager only, like the engine's path rule. */}
        <Route path="report/daily" element={<RequireRole role="admin"><Report kind="daily" /></RequireRole>} />
        <Route path="report/weekly" element={<RequireRole role="admin"><Report kind="weekly" /></RequireRole>} />
        <Route path="intrusion" element={<Intrusion />} />
        {/* Weapons, lost-items and track: out of the navigation (spec 022),
            code kept, still reachable by address. */}
        <Route path="weapons" element={<Weapons />} />
        <Route path="lost-items" element={<LostItems />} />
        <Route path="track" element={<TrackPerson />} />
        <Route path="people" element={<RequireRole role="admin"><People /></RequireRole>} />
        <Route path="people/enrol" element={<RequireRole role="admin"><Enrol /></RequireRole>} />
        {/* Ask answers still link here: keep both addresses working. */}
        <Route path="people/groups/:name" element={<RequireRole role="admin"><GroupRedirect /></RequireRole>} />
        <Route path="people/history/:name" element={<RequireRole role="admin"><PersonHistoryRedirect /></RequireRole>} />
        <Route path="cameras" element={<Cameras />} />
        <Route path="cameras/wall" element={<CameraWall />} />
        <Route path="cameras/recordings" element={<Recordings />} />
        <Route path="settings" element={<RequireRole role="admin"><Settings /></RequireRole>} />
        {/* Every signed-in role: the personal page (password, alerts, devices). */}
        <Route path="account" element={<Account />} />
        {/* The plan: administrators only (spec 029). The engine refuses activation to IT. */}
        <Route path="plan" element={<RequireRole role="admin"><Plan /></RequireRole>} />
        <Route path="settings/sent" element={<RequireRole role="admin"><SentLog /></RequireRole>} />
        {/* System health is the Manager's: the engine refuses a Teacher on it. */}
        <Route path="system" element={<RequireRole role="admin"><SystemHealth /></RequireRole>} />

        {/* Not in the sidebar: it is "Accounts" in the user menu (Manager). */}
        <Route
          path="users"
          element={
            <RequireRole role="admin">
              <Users />
            </RequireRole>
          }
        />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
