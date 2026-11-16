import { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { formatCount, formatDayMonthYear, formatList } from '@/services/format';
import type { MessageKey } from '@/i18n/keys';

/** One banner slot under the top bar (spec 029, P14-FR-830..833).
 *
 *  The most severe message shows; the rest fold under "N more". Every date and
 *  every number of days is the engine's (`licence.validUntil`, `graceUntil`,
 *  `daysLeft`) - this file never reads the browser's clock. Unknown (the
 *  engine did not answer) draws nothing, never a guess. IT gets the same
 *  words plus "Ask your administrator to renew it." and no buttons. */

type Level = 1 | 2 | 3;

interface Note {
  id: string;
  level: Level;
  text: string;
  /** Offers Renew (a licence that is ending or ended). */
  renew?: boolean;
  /** Ends with "Ask your administrator to renew it." for IT. */
  itTail?: boolean;
  dismissable?: boolean;
}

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
  const { licence, justActivated, dismissActivated } = useLicence();
  const [open, setOpen] = useState(false);

  if (!licence) return null;

  const isAdmin = account.role === 'admin';
  const date = (iso?: string | null) => (iso ? formatDayMonthYear(iso, language) : '');
  // What an ending Pro licence would stop: the engine marks which features
  // Free keeps (`free`), and only features this console has pages for are
  // named — never a raw code name on screen.
  const SHOWN: Record<string, MessageKey> = {
    vehicles: 'v2.licence.featVehicles', stations: 'v2.licence.featStations',
  };
  const names = formatList(
    licence.features.filter((f) => !f.free && SHOWN[f.feature]).map((f) => t(SHOWN[f.feature])),
    language);
  const days = licence.daysLeft;
  const n = days === null || days === undefined ? '' : formatCount(days, language);

  const notes: Note[] = [];

  if (justActivated) {
    const until = date(justActivated.validUntil ?? licence.validUntil);
    notes.push({
      id: 'activated', level: 1, dismissable: true,
      text: justActivated.kind === 'renew'
        ? t('v2.licence.bnOkRenew', { d: until })
        : t('v2.licence.bnOkPro', { d: until }),
    });
  }

  if (licence.state === 'expiring' && days !== null && days !== undefined) {
    notes.push({
      id: 'expiring', level: 2, renew: true, itTail: true,
      text: t(days === 0 ? 'v2.licence.bnExpiringLast' : days === 1 ? 'v2.licence.bnExpiringOne' : 'v2.licence.bnExpiring',
        { d: date(licence.validUntil), n, list: names }),
    });
  } else if (licence.state === 'grace' && days !== null && days !== undefined) {
    notes.push({
      id: 'grace', level: 2, renew: true, itTail: true,
      text: t(days === 0 ? 'v2.licence.bnGraceLast' : days === 1 ? 'v2.licence.bnGraceOne' : 'v2.licence.bnGrace',
        { d: date(licence.validUntil), g: date(licence.graceUntil), n, list: names }),
    });
  } else if (licence.state === 'expired') {
    notes.push({
      id: 'expired', level: 3, renew: true, itTail: true,
      text: t('v2.licence.bnExpired', { d: date(licence.validUntil), g: date(licence.graceUntil), list: names }),
    });
  }

  if (licence.placesOver > 0 && licence.placesAllowed !== null && licence.placesAllowed !== undefined) {
    notes.push({
      id: 'over', level: 3,
      text: t('v2.licence.bnOver', {
        n: formatCount(licence.placesOver, language),
        used: formatCount(licence.placesInUse, language),
        allowed: formatCount(licence.placesAllowed, language),
      }),
    });
  }

  if (licence.problem) {
    notes.push({ id: 'problem', level: 2, text: t('v2.licence.bnProblem', { problem: licence.problem }) });
  }

  if (notes.length === 0) return null;

  // Most severe first; the order above breaks ties.
  const sorted = [...notes].sort((a, b) => b.level - a.level);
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
