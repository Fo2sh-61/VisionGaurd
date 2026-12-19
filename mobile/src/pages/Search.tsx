import '@/styles/nursery/search.css';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useSite } from '@/app/SiteContext';
import { useTheme } from '@/app/ThemeContext';
import { GROUP_KEY, searchView, type SearchResult } from '@/app/searchView';
import { useRollCall } from '@/app/useRollCall';
import { SearchRow } from '@/components/search/SearchRow';
import { useSearchSource } from '@/components/search/useSearchSource';

/*  Search on a phone (spec 039): the console's Ctrl K overlay
 *  (`web/src/components/search/SearchOverlay.tsx`) as a screen of its own. The
 *  same `searchView` builds the list, so the same role rules hold: a Teacher's
 *  list never holds a Manager-only item, because it is not built.
 *
 *  What differs: no side preview and no second action (there is no keyboard
 *  on a phone to choose between two); a tap does the result's main thing. A
 *  result that opens a page this app does not have is left out, never shown as
 *  a link that goes nowhere: the report reader, and "Start roll call", whose
 *  confirm lives in the console's header. Cameras are drawn as glyphs, never
 *  as pictures, so no name can appear here. */

const NO_PAGES: readonly string[] = [];

/** The pages this app has. A result pointing anywhere else is not offered. */
const PAGES = [
  '/cameras', '/rooms', '/attendance', '/people', '/pickup', '/incidents', '/settings',
  '/intrusion', '/insights', '/system', '/weapons', '/lost-items', '/track',
];

function opens(r: SearchResult): boolean {
  if (r.kind === 'action' && r.action === 'roll-call') return false;
  const path = r.primary.path.split('?')[0];
  if (r.primary.intent) return false;
  return path === '/' || PAGES.some((p) => path === p || path.startsWith(`${p}/`));
}

export function Search() {
  const { t, language } = useLanguage();
  const account = useAccount();
  const admin = account.role === 'admin';
  const hidden = account.hiddenPages ?? NO_PAGES;
  const navigate = useNavigate();
  const site = useSite().site;
  const today = site?.today ?? '';
  const { dark } = useTheme();
  const { call, known } = useRollCall();
  const { source, loading, recent, remember } = useSearchSource();
  const [typed, setTyped] = useState('');
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => { input.current?.focus(); }, []);

  const view = useMemo(
    () => searchView({ t, language, admin, today, dark, hidden, rollCallKnown: known }, source, typed, recent),
    [t, language, admin, today, dark, hidden, known, source, typed, recent]);

  const groups = useMemo(() => view.groups
    .map((g) => ({ ...g, items: g.items.filter(opens) }))
    .filter((g) => g.items.length > 0), [view.groups]);
  const shown = groups.reduce((n, g) => n + g.items.length, 0);

  const placeholder = t(admin ? 'v2.search.placeholderManager' : 'v2.search.placeholderTeacher');
  let note = '';
  if (view.note === 'blank') note = t('v2.search.blank');
  else if (view.note === 'minimum') note = t('v2.search.minimum');
  else if (view.note === 'none' || view.note === 'noneLoaded' || (view.note === null && shown === 0)) {
    note = loading ? t('v2.search.loading')
      : t(view.note === 'noneLoaded' ? 'v2.search.noneLoaded' : 'v2.search.none');
  }

  function pick(r: SearchResult) {
    remember(r.key);
    navigate(r.primary.path);
  }

  return (
    <div className="srp">
      <div className="srp__field">
        <svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="11" cy="11" r="7" />
          <path d="M20 20l-3.5-3.5" />
        </svg>
        <input
          ref={input}
          className="srp__input"
          type="search"
          enterKeyHint="search"
          aria-label={placeholder}
          placeholder={placeholder}
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
        />
        {typed && (
          <button type="button" className="srp__clear" aria-label={t('v2.search.close')}
            onClick={() => { setTyped(''); input.current?.focus(); }}>×</button>
        )}
      </div>

      {call && <div className="srp__note" role="status">{t('v2.search.offRollCall')}</div>}

      {groups.map(({ id, items, more }) => (
        <section key={id} className="srp__group" aria-label={t(GROUP_KEY[id])}>
          <h2 className="srp__head">{t(GROUP_KEY[id])}</h2>
          <div className="srp__list">
            {items.map((r) => (
              <SearchRow key={r.key} result={r} t={t} language={language} onPick={() => pick(r)} />
            ))}
          </div>
          {more > 0 && <div className="srp__more">{t('v2.search.more', { n: String(more) })}</div>}
        </section>
      ))}

      {note && <div className="srp__note" role="status">{note}</div>}
      {view.failed.map((g) => (
        <div key={g} className="srp__note srp__note--bad" role="status">
          {t('v2.search.failed', { group: t(GROUP_KEY[g]) })}
        </div>
      ))}
    </div>
  );
}
