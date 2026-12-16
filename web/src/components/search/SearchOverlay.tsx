import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import {
  GROUP_KEY, GROUP_ORDER, MIN_LETTERS, searchResults, type SearchResult,
} from '@/app/searchView';
import { useSearch } from '@/app/useSearch';

/** The Ctrl K overlay (spec 038, slice 5). Focus stays in the box: Tab does
 *  not leave it, the arrows move the choice (and wrap), Enter opens it, Esc and
 *  the backdrop close it, and focus goes back to where it was. */
export function SearchOverlay() {
  const { open, source, loading, closeSearch } = useSearch();
  if (!open) return null;
  return <Palette source={source} loading={loading} onClose={closeSearch} />;
}

function Palette({ source, loading, onClose }: {
  source: ReturnType<typeof useSearch>['source'];
  loading: boolean;
  onClose: () => void;
}) {
  const { t, language } = useLanguage();
  const admin = useAccount().role === 'admin';
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const [typed, setTyped] = useState('');
  const [active, setActive] = useState(0);

  const results = useMemo(
    () => searchResults(t, language, admin, source, typed),
    [t, language, admin, source, typed]);

  // Grouped, in the fixed order; `flat` is the order the arrows walk.
  const groups = useMemo(() => GROUP_ORDER
    .map((group) => ({ group, items: results.filter((r) => r.group === group) }))
    .filter((g) => g.items.length > 0), [results]);
  const flat = useMemo(() => groups.flatMap((g) => g.items), [groups]);

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    input.current?.focus();
    return () => { before?.focus?.(); };
  }, []);

  useEffect(() => { setActive(0); }, [typed]);
  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
  }, [active, flat]);

  function choose(result: SearchResult | undefined) {
    if (!result) return;
    onClose();
    navigate(result.path);
  }

  const latest = useRef({ flat, active });
  latest.current = { flat, active };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.isComposing) return;
      const { flat: items, active: now } = latest.current;
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); onClose(); }
      else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (items.length === 0) return;
        const step = e.key === 'ArrowDown' ? 1 : -1;
        setActive((now + step + items.length) % items.length);
      } else if (e.key === 'Enter') {
        e.preventDefault();
        e.stopPropagation();
        choose(items[now] ?? items[0]);
      } else if (e.key === 'Tab') {
        // The box is the only stop: the dialog traps focus.
        e.preventDefault();
        e.stopPropagation();
        input.current?.focus();
      }
    };
    document.addEventListener('keydown', onKey, true);
    return () => document.removeEventListener('keydown', onKey, true);
    // choose() only reads props that never change while this is mounted.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [onClose, navigate]);

  const needle = typed.trim();
  const failed = source ? GROUP_ORDER.filter((g) => source.failed.includes(g)) : [];
  const placeholder = t(admin ? 'v2.search.placeholderManager' : 'v2.search.placeholderTeacher');
  let note = '';
  if (needle.length === 0) note = t('v2.search.blank');
  else if (needle.length < MIN_LETTERS) note = t('v2.search.minimum');
  else if (flat.length === 0) {
    // A group that could not be searched is not an empty answer: say only that.
    if (loading && !source) note = t('v2.search.loading');
    else if (failed.length === 0) note = t('v2.search.none');
  }

  let index = -1;
  return (
    <>
      <div className="sr__back" onMouseDown={onClose} />
      <div className="sr" role="dialog" aria-modal="true" aria-label={placeholder}>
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
            aria-activedescendant={flat.length > 0 ? `sr-opt-${Math.min(active, flat.length - 1)}` : undefined}
            placeholder={placeholder}
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            autoComplete="off"
            spellCheck={false}
          />
          <button type="button" className="srkey sr__esc" dir="ltr" tabIndex={-1}
            aria-label={t('v2.search.close')} onClick={onClose}>Esc</button>
        </div>

        <div ref={list} id="sr-list" className="sr__list" role="listbox" aria-label={placeholder}>
          {groups.map(({ group, items }) => (
            <div key={group} role="group" aria-label={t(GROUP_KEY[group])}>
              <div className="sr__group">{t(GROUP_KEY[group])}</div>
              {items.map((r) => {
                index += 1;
                const mine = index;
                const on = mine === active;
                return (
                  <div
                    key={r.key}
                    id={`sr-opt-${mine}`}
                    role="option"
                    aria-selected={on}
                    className={`sr__row${on ? ' sr__row--on' : ''}`}
                    onMouseMove={() => { if (!on) setActive(mine); }}
                    onClick={() => choose(r)}
                  >
                    <span className="sr__text">
                      <span className="sr__title" dir="auto">{r.title}</span>
                      <span className="sr__ctx" dir="auto">{r.context}</span>
                    </span>
                    {on && <span className="sr__enter" dir="ltr" aria-hidden="true">↵</span>}
                  </div>
                );
              })}
            </div>
          ))}
          {note && <div className="sr__note" role="status">{note}</div>}
          {failed.map((g) => (
            <div key={g} className="sr__note sr__note--bad" role="status">
              {t('v2.search.failed', { group: t(GROUP_KEY[g]) })}
            </div>
          ))}
        </div>

        <div className="sr__foot">{t('v2.search.keys')}</div>
      </div>
    </>
  );
}
