import { useId } from 'react';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useSearch } from '@/app/useSearch';

/** The header search button (spec 038, slice 5): both roles see it. It says
 *  what this role can find, shows the shortcut, and is off while a roll call
 *  runs. */
export function SearchButton() {
  const { t } = useLanguage();
  const admin = useAccount().role === 'admin';
  const { available, openSearch } = useSearch();
  const placeholder = t(admin ? 'v2.search.placeholderManager' : 'v2.search.placeholderTeacher');
  const tip = useId();
  return (
    <span className="srbtn__wrap" tabIndex={available ? undefined : 0}>
      <button
        type="button"
        className="srbtn"
        disabled={!available}
        aria-describedby={available ? undefined : tip}
        aria-haspopup="dialog"
        aria-keyshortcuts="Control+K Meta+K"
        onClick={openSearch}
      >
        <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="11" cy="11" r="7" />
          <path d="M20 20l-3.5-3.5" />
        </svg>
        <span className="srbtn__text">{placeholder}</span>
        <kbd className="srkey" dir="ltr">Ctrl K</kbd>
      </button>
      {/* A disabled button gets no hover or focus, so the wrapper carries them. */}
      {!available && <span id={tip} role="tooltip" className="srbtn__tip">{t('v2.search.offRollCall')}</span>}
    </span>
  );
}
