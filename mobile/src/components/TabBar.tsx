import { useCallback, useEffect, useLayoutEffect, useRef } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useNavBadges } from '@/app/useNavBadges';
import { usePhoneWords } from '@/app/phoneWords';
import { tabFor, tabsFor, type TabId } from '@/app/tabs';
import { formatCount } from '@/services/format';
import type { ToolId } from '@/types';

/** Which badge each tab shows. A tab missing here has no number; a number the
 *  engine could not give is missing too, never 0 (`useNavBadges`). */
const BADGE_OF: Partial<Record<TabId, ToolId>> = {
  rooms: 'rooms',
  intrusion: 'intrusion',
  incidents: 'incidents',
  pickup: 'pickup',
  attendance: 'attendance',
};

/** The nursery phone's one bottom bar (spec 039, P9-FR-001): every page in a
 *  row that scrolls sideways. The current tab slides to the middle; an arrow
 *  at either edge shows there is more that way, and the far arrow goes once
 *  the end is reached. On first open the bar nudges once, so a thumb learns
 *  that it moves. */
export function TabBar() {
  const { role } = useAccount();
  const { language } = useLanguage();
  const w = usePhoneWords();
  const location = useLocation();
  const navigate = useNavigate();
  const badges = useNavBadges();
  const tabs = tabsFor(role);
  const active = tabFor(location.pathname);
  const wrap = useRef<HTMLDivElement>(null);
  const nav = useRef<HTMLElement>(null);

  const sync = useCallback(() => {
    const el = nav.current;
    const box = wrap.current;
    if (!el || !box) return;
    const x = Math.abs(el.scrollLeft);
    const max = el.scrollWidth - el.clientWidth;
    box.dataset.start = x <= 4 ? '1' : '0';
    box.dataset.end = x >= max - 4 ? '1' : '0';
  }, []);

  // The current tab to the middle: instantly on first draw, smoothly after.
  const first = useRef(true);
  useLayoutEffect(() => {
    const el = nav.current;
    const on = el?.querySelector<HTMLElement>('[aria-current="page"]');
    if (el && on) {
      const r = on.getBoundingClientRect();
      const n = el.getBoundingClientRect();
      el.scrollBy({ left: (r.left + r.width / 2) - (n.left + n.width / 2), behavior: first.current ? 'auto' : 'smooth' });
    }
    const timer = setTimeout(sync, first.current ? 30 : 450);
    first.current = false;
    return () => clearTimeout(timer);
  }, [active, language, sync]);

  // One nudge on open, only when the bar starts at its beginning.
  useEffect(() => {
    const el = nav.current;
    if (!el || Math.abs(el.scrollLeft) > 4 || el.scrollWidth <= el.clientWidth) return;
    const dir = getComputedStyle(el).direction === 'rtl' ? -1 : 1;
    const out = setTimeout(() => el.scrollBy({ left: dir * 90, behavior: 'smooth' }), 700);
    const back = setTimeout(() => el.scrollBy({ left: -dir * 90, behavior: 'smooth' }), 1500);
    return () => { clearTimeout(out); clearTimeout(back); };
  }, []);

  useEffect(() => {
    window.addEventListener('resize', sync);
    return () => window.removeEventListener('resize', sync);
  }, [sync]);

  function step(k: 1 | -1) {
    const el = nav.current;
    if (!el) return;
    const dir = getComputedStyle(el).direction === 'rtl' ? -1 : 1;
    el.scrollBy({ left: k * dir * el.clientWidth * 0.7, behavior: 'smooth' });
  }

  return (
    <div className="ptabs" ref={wrap} data-start="1" data-end="0">
      <nav className="ptabs__bar" ref={nav} onScroll={sync}>
        {tabs.map((tab) => {
          const on = active === tab.id;
          const tool = BADGE_OF[tab.id];
          const badge = tool ? badges[tool] : undefined;
          return (
            <button
              key={tab.id}
              type="button"
              aria-current={on ? 'page' : undefined}
              className={on ? 'ptabs__item ptabs__item--on' : 'ptabs__item'}
              onClick={() => {
                // Tapping the tab you are already on goes back to its top.
                if (location.pathname !== tab.path) navigate(tab.path);
                else document.querySelector('.app__content')?.scrollTo({ top: 0, behavior: 'smooth' });
              }}
            >
              <span className="ptabs__icon">
                {badge !== undefined && badge > 0 && (
                  <span className="ptabs__badge">{formatCount(badge, language)}</span>
                )}
                <svg aria-hidden="true" width="20" height="20" viewBox="0 0 18 18" fill="none">
                  <path d={tab.icon} stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </span>
              <span className="ptabs__label">{w(tab.label)}</span>
            </button>
          );
        })}
      </nav>
      <div className="ptabs__hint ptabs__hint--start">
        <button type="button" aria-label={w('tabs.prev')} onClick={() => step(-1)}>
          <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M15 5l-7 7 7 7" /></svg>
        </button>
      </div>
      <div className="ptabs__hint ptabs__hint--end">
        <button type="button" aria-label={w('tabs.next')} onClick={() => step(1)}>
          <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M9 5l7 7-7 7" /></svg>
        </button>
      </div>
    </div>
  );
}
