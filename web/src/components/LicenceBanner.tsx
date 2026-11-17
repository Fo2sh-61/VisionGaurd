import { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { formatCount } from '@/services/format';
import { licenceNotes, openNotes, type NoteLevel } from '@/app/licenceWords';

/** One banner slot under the top bar (spec 029, P14-FR-830..833).
 *
 *  The most severe message shows; the rest fold under "N more". Every date and
 *  every number of days is the engine's (`licence.validUntil`, `graceUntil`,
 *  `daysLeft`) - this file never reads the browser's clock. Unknown (the
 *  engine did not answer) draws nothing, never a guess. IT gets the same
 *  words plus "Ask your administrator to renew it." and no buttons. */

type Level = NoteLevel;

const ICON: Record<Level, JSX.Element> = {
  1: <><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8h.01" /></>,
  2: <><path d="M12 4 3 20h18Z" /><path d="M12 10v4M12 17h.01" /></>,
  3: <><path d="M8 3h8l5 5v8l-5 5H8l-5-5V8Z" /><path d="M12 8v5M12 16h.01" /></>,
};

export function LicenceBanner() {
  const { language, t } = useLanguage();
  const account = useAccount();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { licence, dismissActivated, closed, closeNote } = useLicence();
  const [open, setOpen] = useState(false);

  if (!licence) return null;

  const isAdmin = account.role === 'admin';
  // An ending or grace note closed with its X stays closed until its next,
  // more urgent step; "Pro ended" has no X (owner, 17 Nov 2026).
  const sorted = openNotes(licenceNotes(licence, t, language), closed);
  if (sorted.length === 0) return null;

  const shown = open ? sorted : sorted.slice(0, 1);
  const rest = sorted.length - 1;
  const onPlan = pathname === '/plan';

  return (
    <div className="lic-banners" role="status">
      {shown.map((note, index) => (
        <div key={note.id} className={`lic-banner lic-banner--${note.level}`}>
          <svg className="lic-banner__icon" width="16" height="16" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            {ICON[note.level]}
          </svg>
          <span className="lic-banner__text">
            {note.text}
            {!isAdmin && note.itTail && ` ${t('v2.licence.bnItTail')}`}
          </span>
          {isAdmin && note.renew && !onPlan && (
            <button type="button" className="lic-btn lic-btn--dark" onClick={() => navigate('/plan')}>
              {t('v2.licence.renewPro')}
            </button>
          )}
          {isAdmin && !onPlan && !note.dismissable && (
            <button type="button" className="lic-banner__link" onClick={() => navigate('/plan')}>
              {t('v2.licence.bnDetails')}
            </button>
          )}
          {note.dismissable && (
            <button type="button" className="lic-banner__plain" onClick={dismissActivated}>
              {t('v2.licence.dismiss')}
            </button>
          )}
          {note.closeKey && (
            <button
              type="button"
              className="lic-banner__x"
              aria-label={t('v2.shell.close')}
              title={t('v2.shell.close')}
              onClick={() => closeNote(note.closeKey!)}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
            </button>
          )}
          {index === 0 && rest > 0 && (
            <button type="button" className="lic-banner__more" aria-expanded={open} onClick={() => setOpen(!open)}>
              {open ? t('v2.licence.bnLess') : t('v2.licence.bnMore', { n: formatCount(rest, language) })}
            </button>
          )}
        </div>
      ))}
    </div>
  );
}
