import { alertSound, chime } from '@/app/devicePrefs';
import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { useSite } from '@/app/SiteContext';
import { useAlertFeed } from '@/app/useAlertFeed';
import { formatCount } from '@/services/format';
import { usePhoneWords } from '@/app/phoneWords';
import { Icon } from './Icon';
import { Logo } from './Logo';

/** The top of every tab on the nursery phone (spec 039, P9-FR-003): the
 *  product and whether the cameras are up, Ask, the alert bell and the red
 *  Emergency evacuation button. Who is signed in moved to the Account tab.
 *
 *  The camera sentence and its colour are the console's top bar's, word for
 *  word (`web/src/components/TopBar.tsx`): before the first answer it says it
 *  is checking, with the engine gone it says so, and with no camera it says
 *  that - never a zero that reads as all well. A Manager taps it to open
 *  System health; a Teacher has no such page, so for a Teacher it is a label.
 *
 *  The bell's number comes from `useAlertFeed`, the same hook the console's
 *  bell reads, so the two apps count the same things. Tapping it opens the
 *  phone's Alerts screen, which is where "seen" happens. */
export function TopBar() {
  const { language, t } = useLanguage();
  const account = useAccount();
  const navigate = useNavigate();
  const { site, error } = useSite();
  const { askOn } = useLicence();
  const w = usePhoneWords();
  const { marker, label, rings, line, unread } = useAlertFeed(false);
  // A chime when the number of unread alerts goes UP, if this phone has
  // sound on (Settings › Appearance). Not on the first reading.
  const lastUnread = useRef<number | null>(null);
  useEffect(() => {
    if (lastUnread.current !== null && unread.length > lastUnread.current && alertSound()) chime();
    lastUnread.current = unread.length;
  }, [unread.length]);

  const isAdmin = account.role === 'admin';

  const online = site?.camerasOnline ?? 0;
  const total = site?.camerasTotal ?? 0;

  // What the cameras line can honestly say - the console's five states, word
  // for word. Before the first answer and when the engine cannot be reached
  // it says so, and with no camera configured it says that: "0 of 0 up" is
  // nothing measured, so it gets no reassuring colour.
  const state: 'down' | 'checking' | 'none' | 'ok' | 'some' = error
    ? 'down'
    : !site
      ? 'checking'
      : total === 0
        ? 'none'
        : online === total ? 'ok' : 'some';
  const color = state === 'ok' ? 'var(--ac)'
    : state === 'some' ? 'var(--am)'
      : state === 'down' ? 'var(--rd)'
        : 'var(--tx3)';
  const cameraLabel = state === 'down'
    ? t('topbar.engineUnreachable')
    : state === 'checking'
      ? t('topbar.checkingCameras')
      : state === 'none'
        ? t('v2.shell.noCameras')
        : t('v2.shell.camsUp', {
          up: formatCount(online, language), total: formatCount(total, language),
        });

  return (
    <header className="topbar">
      <div className="topbar__brand">
        <Logo size={34} />
        <div style={{ minWidth: 0 }}>
          <div className="topbar__line">
            <span className="topbar__name">VisionGuard</span>
          </div>
          <button
            type="button"
            className="topbar__status"
            style={{ color, cursor: isAdmin ? 'pointer' : 'default' }}
            onClick={isAdmin ? () => navigate('/system') : undefined}
          >
            <span className="dot" style={{ background: color }} aria-hidden="true" />
            <span aria-live="polite" style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{cameraLabel}</span>
          </button>
        </div>
      </div>

      {/* Ask is in every plan (spec 028), but the owner can switch it off in
          the developer app: then the orb goes too. */}
      {askOn && (
        <button
          type="button"
          className="orbbtn"
          aria-label={t('v2.home.askTitle')}
          title={t('v2.home.askTitle')}
          onClick={() => navigate('/ask')}
        >
          <span aria-hidden="true" className="vg-orb vg-orb-live" style={{ width: 28, height: 28 }} />
        </button>
      )}

      <button
        type="button"
        className="iconbtn"
        aria-label={label}
        title={line.title}
        onClick={() => navigate('/alerts')}
      >
        <span key={rings} className={rings > 0 ? 'bell-ring' : undefined} style={{ display: 'inline-flex' }}>
          <Icon name="bell" size={22} />
        </span>
        {marker && (
          <span className="iconbtn__marker" style={{ background: marker.color }}>{marker.text}</span>
        )}
      </button>

      {/* Emergency evacuation (spec 039): for everyone, on every tab. */}
      <button
        type="button"
        className="evacbtn"
        aria-label={w('evacuation')}
        title={w('evacuation')}
        onClick={() => navigate('/evacuation')}
      >
        <span>
          <svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round"><path d="M13 4a1 1 0 1 0 2 0 1 1 0 0 0-2 0M10 21l2-6 3 3v3M8 12l3-4 3 2 3 1M12 15l-2-3" /></svg>
        </span>
      </button>
    </header>
  );
}
