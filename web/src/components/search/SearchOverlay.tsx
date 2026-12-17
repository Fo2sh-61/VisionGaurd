import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useSite } from '@/app/SiteContext';
import { useTheme } from '@/app/ThemeContext';
import { GROUP_KEY, searchView, type SearchResult, type Target } from '@/app/searchView';
import { useRollCall } from '@/app/useRollCall';
import { useSearch } from '@/app/useSearch';
import { SearchPreview } from './SearchPreview';
import { SearchRow } from './SearchRow';

const NO_PAGES: readonly string[] = [];

/** The Ctrl K overlay (spec 038, search everything, S-D7). A list on one side
 *  and, when there is a result, a 360 px preview of the active one on the
 *  other. Focus stays in the box: Tab does not leave it, the arrows move the
 *  choice (and wrap), Enter does the main thing, Ctrl or Cmd + Enter the
 *  second thing when there is one, Esc and the backdrop close it, and focus
 *  goes back to where it was. */
export function SearchOverlay() {
  const { open, source, loading, recent, remember, closeSearch } = useSearch();
  if (!open) return null;
  return (
    <Palette source={source} loading={loading} recent={recent} remember={remember} onClose={closeSearch} />
  );
}

function Palette({ source, loading, recent, remember, onClose }: {
  source: ReturnType<typeof useSearch>['source'];
  loading: boolean;
  recent: string[];
  remember: (key: string) => void;
  onClose: () => void;
}) {
  const { t, language } = useLanguage();
  const account = useAccount();
  const admin = account.role === 'admin';
  const hidden = account.hiddenPages ?? NO_PAGES;
  const navigate = useNavigate();
  const { requestStart, known } = useRollCall();
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const [typed, setTyped] = useState('');
  const [active, setActive] = useState(0);
  // One cache-buster for every row picture this visit shows.
  const stamp = useRef(Date.now()).current;

  const site = useSite().site;
  const today = site?.today ?? '';
  const timezone = site?.timezone ?? '';
  const { dark } = useTheme();
  // The pages the developer console hid are not searched, as the sidebar does;
  // and "Start roll call" is offered only while its header button exists.
  const view = useMemo(
    () => searchView({ t, language, admin, today, dark, hidden, rollCallKnown: known }, source, typed, recent),
    [t, language, admin, today, dark, hidden, known, source, typed, recent]);
  const { groups, flat } = view;
  // The list can shrink under the highlight (a source arrives, a group fails):
  // everything reads the clamped position.
  const act = Math.min(active, Math.max(0, flat.length - 1));
  const current: SearchResult | undefined = flat[act];

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    input.current?.focus();
    return () => { before?.focus?.(); };
  }, []);

  useEffect(() => { setActive(0); }, [typed]);
  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
  }, [active, flat]);

  /** Do what the result says. `which` is Enter (primary) or Ctrl+Enter. */
  function run(result: SearchResult | undefined, which: 'primary' | 'second') {
    if (!result) return;
    const target: Target | null = which === 'primary' ? result.primary : result.second;
    if (!target) return;   // no second thing to do: nothing happens
    remember(result.key);
    onClose();
    if (target.intent === 'rollcall') { requestStart(); return; }   // only asks; never starts
    navigate(target.intent === 'play' ? `${target.path}&clip=1` : target.path);
  }

  const latest = useRef({ flat, active, run });
  latest.current = { flat, active: act, run };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.isComposing) return;
      const { flat: items, active: now, run: go } = latest.current;
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); onClose(); }
      else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (items.length === 0) return;
        const step = e.key === 'ArrowDown' ? 1 : -1;
        setActive((now + step + items.length) % items.length);
      } else if (e.key === 'Enter') {
        e.preventDefault();
        e.stopPropagation();
        go(items[now], e.ctrlKey || e.metaKey ? 'second' : 'primary');
      } else if (e.key === 'Tab') {
        // The box is the only stop: the dialog traps focus.
        e.preventDefault();
        e.stopPropagation();
        input.current?.focus();
      }
    };
    document.addEventListener('keydown', onKey, true);
    return () => document.removeEventListener('keydown', onKey, true);
  }, [onClose]);

  const failed = view.failed;
  const placeholder = t(admin ? 'v2.search.placeholderManager' : 'v2.search.placeholderTeacher');
  let note = '';
  if (view.note === 'blank') note = t('v2.search.blank');
  else if (view.note === 'minimum') note = t('v2.search.minimum');
  else if (view.note === 'none' || view.note === 'noneLoaded') {
    note = loading ? t('v2.search.loading')
      : t(view.note === 'none' ? 'v2.search.none' : 'v2.search.noneLoaded');
  }

  let index = -1;
  return (
    <>
      <button type="button" className="sr__back" tabIndex={-1} aria-label={t('v2.search.close')}
        onMouseDown={onClose} onClick={onClose} />
      <div className={`sr${current ? ' sr--two' : ''}`} role="dialog" aria-modal="true" aria-label={placeholder}>
        <div className="sr__field">
          <svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="11" cy="11" r="7" />
            <path d="M20 20l-3.5-3.5" />
          </svg>
          <input
            ref={input}
            className="sr__input"
            type="text"
            role="combobox"
            aria-expanded={flat.length > 0}
            aria-controls="sr-list"
            aria-autocomplete="list"
            aria-label={placeholder}
            aria-activedescendant={current ? `sr-opt-${act}` : undefined}
            placeholder={placeholder}
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            autoComplete="off"
            spellCheck={false}
          />
          <button type="button" className="srkey sr__esc" dir="ltr" tabIndex={-1}
            aria-label={t('v2.search.close')} onClick={onClose}>Esc</button>
        </div>

        <div className="sr__body">
          <div ref={list} id="sr-list" className="sr__list" role="listbox" aria-label={placeholder}>
            {groups.map(({ id: group, items, more }) => (
              <div key={group} role="group" aria-label={t(GROUP_KEY[group])}>
                <div className="sr__group">{t(GROUP_KEY[group])}</div>
                {items.map((r) => {
                  index += 1;
                  const mine = index;
                  return (
                    <SearchRow
                      key={r.key}
                      id={`sr-opt-${mine}`}
                      result={r}
                      on={mine === act}
                      t={t}
                      language={language}
                      stamp={stamp}
                      onPick={() => run(r, 'primary')}
                      onHover={() => { if (mine !== act) setActive(mine); }}
                    />
                  );
                })}
                {more > 0 && <div className="sr__more">{t('v2.search.more', { n: String(more) })}</div>}
              </div>
            ))}
            {note && <div className="sr__note" role="status">{note}</div>}
            {failed.map((g) => (
              <div key={g} className="sr__note sr__note--bad" role="status">
                <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M12 4 L21 19 H3 Z M12 10v4 M12 16.5v.5" />
                </svg>
                {t('v2.search.failed', { group: t(GROUP_KEY[g]) })}
              </div>
            ))}
          </div>

          {current && (
            <SearchPreview
              result={current}
              ctx={{ t, language, admin, today, timezone, dark, source }}
              onRun={(which) => run(current, which)}
            />
          )}
        </div>

        <div className="sr__foot">
          <span><kbd className="srkey" dir="ltr">↑ ↓</kbd> {t('v2.search.hintMove')}</span>
          <span><kbd className="srkey" dir="ltr">Enter</kbd> {t('v2.search.hintOpen')}</span>
          <span><kbd className="srkey" dir="ltr">Esc</kbd> {t('v2.search.hintClose')}</span>
        </div>
      </div>
    </>
  );
}
