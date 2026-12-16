import { NavLink, useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { navSectionsFor } from '@/app/navigation';
import { useSiteName } from '@/app/SiteContext';
import { useAlertFeed } from '@/app/useAlertFeed';
import { useNavBadges } from '@/app/useNavBadges';
import { formatCount } from '@/services/format';
import type { ToolId } from '@/types';
import { Logo } from './Logo';
import { useNoCameras } from './NoCamerasYet';

/* Text only, as in the design: the label on the start side, a count on the end.
   The nursery sidebar has no plan chip and no Pro / Paused groups (spec 038).
   The card at the foot is a button and says what needs attention, or that the
   nursery is calm - and calm only when the alert feed answered, is running and
   is empty (`useAlertFeed` decides, one rule for both). Sign out lives in the
   user menu in the top bar.

   The sidebar asks for no System health numbers any more: a Teacher may not
   read them, and the design draws no such badge. */

export function Sidebar() {
  const siteName = useSiteName();
  const account = useAccount();
  const navigate = useNavigate();
  const { language, t } = useLanguage();
  const badges = useNavBadges();
  const { feed, line, homeItems: items } = useAlertFeed(false);
  // With no camera there is nothing to be calm about: no tick, no "All is calm".
  const noCameras = useNoCameras();

  // The number says how many; the tooltip and screen readers say of what.
  const badgeTitle = (id: ToolId, count: number) =>
    id === 'attendance' ? t('nav.badge.attendance', { count: formatCount(count, language) })
      : id === 'intrusion' ? t('nav.badge.zones', { count: formatCount(count, language) })
        : id === 'rooms' ? t('nav.badge.rooms', { count: formatCount(count, language) })
          : id === 'incidents' ? t('v2.incidents.navBadge', { count: formatCount(count, language) })
            : undefined;

  // System health carries the design's longer name here; its page keeps its own.
  const labelOf = (id: ToolId) => (id === 'system' ? t('v2.shell.healthNav') : t(`nav.${id}.label`));

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    isActive ? 'navlink navlink--active' : 'navlink';

  const all = navSectionsFor(account.role, account.hiddenPages ?? []);

  // ---- the status card -------------------------------------------------
  // Every alert in the list needs a person; nothing else is counted, so the
  // card and the list on Home can never disagree.
  const attention = feed === 'ready' ? items.length : 0;
  let card: { color: string; title: string; sub: string | null; kind: 'attention' | 'calm' | 'down' | 'other' };
  if (attention > 0) {
    card = {
      kind: 'attention', color: 'var(--am)',
      title: attention === 1 ? t('v2.nursery.statusAttentionOne')
        : t('v2.nursery.statusAttentionN', { n: formatCount(attention, language) }),
      sub: t('v2.nursery.statusAttentionSub'),
    };
  } else if (feed === 'ready' && noCameras) {
    card = { kind: 'other', color: line.color, title: line.title, sub: null };
  } else if (feed === 'ready') {
    card = {
      kind: 'calm', color: 'var(--ac)',
      title: siteName ? t('v2.nursery.statusCalm', { name: siteName }) : t('v2.nursery.statusCalmNoName'),
      sub: t('v2.nursery.statusCalmSub'),
    };
  } else if (feed === 'down') {
    // No "Last update" time: nothing here remembers when the engine last answered.
    card = { kind: 'down', color: 'var(--am)', title: t('v2.nursery.statusDown'), sub: null };
  } else {
    // The feed cannot vouch for anything: say what it cannot know.
    card = { kind: 'other', color: line.color, title: line.title, sub: null };
  }

  return (
    <nav className="sidebar">
      <div className="sidebar__brand">
        <Logo size={34} />
        <div style={{ minWidth: 0 }}>
          <div className="sidebar__name">
            <span style={{ fontWeight: 700, fontSize: 15, letterSpacing: '-.01em' }}>VisionGuard</span>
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
            {group.items.map((item) => {
              const count = badges[item.id];
              return (
                <NavLink key={item.id} to={item.path} className={linkClass}>
                  <span>{labelOf(item.id)}</span>
                  {count !== undefined && count > 0 && (
                    <span className="navlink__badge" title={badgeTitle(item.id, count)}>
                      {formatCount(count, language)}
                    </span>
                  )}
                </NavLink>
              );
            })}
          </div>
        ))}
      </div>

      <div style={{ flex: 1 }} />

      <button type="button" className="sidebar__status" onClick={() => navigate('/')}>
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
