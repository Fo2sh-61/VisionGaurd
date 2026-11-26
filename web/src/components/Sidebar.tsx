import { getCameraSources, getSystemHealth } from '@/services/api';
import { healthBoard, type BoardSource } from '@/app/healthView';
import { useAsync } from '@/app/useAsync';
import { useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useCameras } from '@/app/CameraContext';
import { useLanguage } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { navSectionsFor, type NavEntry } from '@/app/navigation';
import { useSiteName } from '@/app/SiteContext';
import { useAlertFeed } from '@/app/useAlertFeed';
import { useNavBadges } from '@/app/useNavBadges';
import { formatCount } from '@/services/format';
import type { ToolId } from '@/types';
import { Logo } from './Logo';

/* Text only, as in the design: the label on the start side, a count on the end.
   The card at the foot is a button and says, in this order (spec 029): that
   features are paused, then what needs attention (alerts, cameras offline,
   the licence ending, cameras over the Free limit), then "Site is calm" - and
   calm only when the alert feed answered, is running and is empty
   (`useAlertFeed` decides, one rule for both). Sign out lives in the user menu
   in the top bar.

   A page whose feature the plan does not include leaves the main list: an
   administrator finds it in a folded "Pro features" group, IT never sees it.
   A paused one sits under "Paused" for everyone. An unknown plan (the engine
   did not answer) hides nothing. */

const PRO_OPEN_KEY = 'vg.sidebar.proOpen';

function readOpen(): boolean {
  try {
    return localStorage.getItem(PRO_OPEN_KEY) === '1';
  } catch {
    return false;
  }
}

function writeOpen(open: boolean): void {
  try {
    localStorage.setItem(PRO_OPEN_KEY, open ? '1' : '0');
  } catch {
    /* blocked: the group simply starts folded next time */
  }
}

const LOCK_ICON = (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" />
  </svg>
);

const PAUSE_ICON = (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
    <circle cx="12" cy="12" r="9" /><path d="M10 9v6M14 9v6" />
  </svg>
);

export function Sidebar() {
  const siteName = useSiteName();
  const account = useAccount();
  const navigate = useNavigate();
  const { language, t } = useLanguage();
  const badges = useNavBadges();
  const { feed, line, items } = useAlertFeed(false);
  const { cameras, degraded } = useCameras();
  const { licence, status } = useLicence();
  const [proOpen, setProOpen] = useState(readOpen);
  const isAdmin = account.role === 'admin';
  // System health's number is the count of things its page lists under Needs
  // attention, worked out the same way, so the two never disagree.
  const { data: health } = useAsync(() => getSystemHealth(language), [language], null, 30_000);
  const { data: healthSources } = useAsync<BoardSource[] | null>(
    () => (isAdmin ? getCameraSources().then((list) => list.map((s) => ({
      id: s.id, name: s.name, status: s.status, enabled: s.enabled,
    }))) : Promise.resolve(null)),
    [isAdmin], null, 30_000);
  const healthIssues = health ? healthBoard(t, language, health, healthSources).issues.length : 0;

  // The number says how many; the tooltip and screen readers say of what.
  const badgeTitle = (id: ToolId, count: number) =>
    id === 'system' ? t('v2.health.verdictMany', { n: formatCount(count, language) })
    : id === 'attendance' ? t('nav.badge.attendance', { count: formatCount(count, language) })
      : id === 'vehicles' ? t('nav.badge.vehicles', { count: formatCount(count, language) })
        : id === 'intrusion' ? t('nav.badge.zones', { count: formatCount(count, language) })
          : id === 'stations' ? t('nav.badge.stations', { count: formatCount(count, language) })
            : undefined;

  // System health carries the design's longer name here; its page keeps its own.
  const labelOf = (id: ToolId) => (id === 'system' ? t('v2.shell.healthNav') : t(`nav.${id}.label`));

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    isActive ? 'navlink navlink--active' : 'navlink';

  // ---- the plan --------------------------------------------------------
  // Pro only when the engine says so and it has not ended (the same rule that
  // tints the page, `LicenceContext`). Null = unknown: no chip, no wash.
  const isPro = licence?.plan === 'pro' && licence.state !== 'expired';
  const chipText = licence ? (isPro ? t('v2.licence.pro') : t('v2.licence.free')) : null;

  const featureState = (item: NavEntry) => (item.feature ? status(item.feature) : 'included');
  const all = navSectionsFor(account.role, account.hiddenPages ?? []);
  const mainItems = all.find((g) => g.section === 'main')?.items ?? [];
  const paused = mainItems.filter((i) => featureState(i) === 'paused');
  const notPlan = isAdmin ? mainItems.filter((i) => featureState(i) === 'not_in_plan') : [];
  const stays = (i: NavEntry) => {
    const s = featureState(i);
    return s === 'included' || s === 'unknown';
  };

  // ---- the status card -------------------------------------------------
  const alertCount = feed === 'ready' ? items.length : 0;
  const camsDown = degraded ? 0 : cameras.filter((c) => c.offline && !c.switchedOff).length;
  const ending = licence?.state === 'expiring' || licence?.state === 'grace';
  const over = licence?.placesOver ?? 0;
  const why: string[] = [];
  if (alertCount > 0) {
    why.push(alertCount === 1 ? t('v2.licence.whyAlert1')
      : t('v2.licence.whyAlerts', { n: formatCount(alertCount, language) }));
  }
  if (camsDown > 0) {
    why.push(camsDown === 1 ? t('v2.licence.whyCam1')
      : t('v2.licence.whyCams', { n: formatCount(camsDown, language) }));
  }
  if (ending) why.push(t('v2.licence.whyLic'));
  if (over > 0) {
    why.push(over === 1 ? t('v2.licence.whyOver1')
      : t('v2.licence.whyOver', { n: formatCount(over, language) }));
  }
  const attention = alertCount + (camsDown > 0 ? 1 : 0) + (ending ? 1 : 0) + (over > 0 ? 1 : 0);

  const planPath = isAdmin ? '/plan' : '/';
  let card: { color: string; title: string; sub: string | null; go: string; kind: 'paused' | 'attention' | 'calm' | 'other' };
  if (paused.length > 0) {
    card = {
      kind: 'paused', color: 'var(--rd)', go: planPath,
      title: paused.length === 1 ? t('v2.licence.stsPausedOne')
        : t('v2.licence.stsPausedN', { n: formatCount(paused.length, language) }),
      sub: t('v2.licence.stsPausedS'),
    };
  } else if (attention > 0) {
    card = {
      kind: 'attention', color: 'var(--am)',
      go: alertCount > 0 ? '/' : camsDown > 0 ? '/system' : planPath,
      title: attention === 1 ? t('v2.licence.stsOne')
        : t('v2.licence.stsN', { n: formatCount(attention, language) }),
      sub: why.join(' · '),
    };
  } else if (feed === 'ready' && items.length === 0) {
    card = { kind: 'calm', color: 'var(--ac)', go: '/', title: t('sidebar.calm'), sub: t('sidebar.calmSub') };
  } else {
    // The feed cannot vouch for anything: say what it cannot know.
    card = { kind: 'other', color: line.color, go: '/', title: line.title, sub: null };
  }

  const itemLink = (item: NavEntry, trailing?: JSX.Element) => {
    const count = item.id === 'system' ? healthIssues : badges[item.id];
    return (
      <NavLink key={item.id} to={item.path} className={linkClass}>
        <span>{labelOf(item.id)}</span>
        {trailing ?? (count !== undefined && count > 0 && (
          <span className="navlink__badge" title={badgeTitle(item.id, count)}>
            {formatCount(count, language)}
          </span>
        ))}
      </NavLink>
    );
  };

  return (
    <nav className={isPro ? 'sidebar sidebar--pro' : 'sidebar'}>
      <div className="sidebar__brand">
        <Logo size={34} />
        <div style={{ minWidth: 0 }}>
          <div className="sidebar__name">
            <span style={{ fontWeight: 700, fontSize: 15, letterSpacing: '-.01em' }}>VisionGuard</span>
            {chipText && (isAdmin
              ? (
                <button type="button" className={isPro ? 'plan-chip plan-chip--pro' : 'plan-chip'}
                  title={t('v2.licence.chipTitle')} onClick={() => navigate('/plan')}>
                  {chipText}
                </button>
              )
              : <span className={isPro ? 'plan-chip plan-chip--pro' : 'plan-chip'}>{chipText}</span>)}
          </div>
          {siteName && (
            <div style={{ fontSize: 11, color: 'var(--tx3)', lineHeight: 1.2 }}>{siteName}</div>
          )}
        </div>
      </div>

      <div className="sidebar__nav">
        <NavLink to="/" end className={linkClass}>
          <span>{t('nav.home')}</span>
        </NavLink>

        {all.map((group) => (
          <div key={group.section} className="sidebar__group">
            {group.section === 'system' && (
              <div className="sidebar__section">{t('nav.section.system')}</div>
            )}
            {group.items.filter((i) => group.section !== 'main' || stays(i)).map((item) => itemLink(item))}
          </div>
        ))}
      </div>

      <div style={{ flex: 1 }} />

      {paused.length > 0 && (
        <div className="sidebar__group sidebar__plangroup">
          <div className="sidebar__planhead">{t('v2.licence.navPausedH')}</div>
          {paused.map((item) => itemLink(item, <span className="navlink__icon">{PAUSE_ICON}</span>))}
        </div>
      )}

      {notPlan.length > 0 && (
        <div className="sidebar__group sidebar__plangroup">
          <button type="button" className="sidebar__planhead sidebar__planhead--btn"
            aria-expanded={proOpen}
            onClick={() => { const next = !proOpen; setProOpen(next); writeOpen(next); }}>
            <span>{t('v2.licence.navAddH')}</span>
            <span className="vg-chev-fold" aria-hidden="true">{proOpen ? '▾' : '▸'}</span>
          </button>
          {proOpen && notPlan.map((item) => itemLink(item, <span className="navlink__icon">{LOCK_ICON}</span>))}
        </div>
      )}

      <button type="button" className="sidebar__status" onClick={() => navigate(card.go)}>
        <span className="sidebar__status-title" style={{ color: card.kind === 'other' ? card.color : undefined }}>
          {card.kind === 'other'
            ? line.glyph && <span className="glyph" style={{ background: line.color }}>{line.glyph}</span>
            : <span className="dot" style={{ background: card.color }} />}
          {card.title}
        </span>
        {card.sub && <span className="sidebar__status-sub">{card.sub}</span>}
      </button>
    </nav>
  );
}
