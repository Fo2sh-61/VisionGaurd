import { alertSound, chime } from '@/app/devicePrefs';
import { useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { isProLive } from '@/app/licenceWords';
import { useSite } from '@/app/SiteContext';
import { useAlertFeed } from '@/app/useAlertFeed';
import { getSystemHealth } from '@/services/api';
import { useAsync } from '@/app/useAsync';
import { formatCount, formatEngineHost } from '@/services/format';
import { Icon } from './Icon';
import { Logo } from './Logo';

/** The top of every tab: who the product is and on which plan, whether the
 *  cameras are up, Ask, the alert bell, and who is signed in (spec 015,
 *  P13-FR-043; spec 030, P14-FR-901/902).
 *
 *  The camera sentence and its colour are the console's top bar's, word for
 *  word (`web/src/components/TopBar.tsx`): before the first answer it says it
 *  is checking, with the engine gone it says so, and with no camera it says
 *  that - never a zero that reads as all well. Tapping it opens System health.
 *
 *  The plan chip appears only once the engine has said which plan this is:
 *  unknown is not Free. An administrator taps it to open the Plan page; for
 *  IT it is a label and nothing more - IT never sees buying (spec 029).
 *
 *  The bell's number comes from `useAlertFeed`, the same hook the console's
 *  bell reads, so the two apps count the same things. Tapping it opens the
 *  phone's alerts screen, which is where "seen" happens. */
export function TopBar() {
  const { language, t } = useLanguage();
  const account = useAccount();
  const navigate = useNavigate();
  const { site, error } = useSite();
  const { licence, askOn } = useLicence();
  const { marker, label, rings, line, unread } = useAlertFeed(false);
  // A chime when the number of unread alerts goes UP, if this phone has
  // sound on (Settings › Appearance). Not on the first reading.
  const lastUnread = useRef<number | null>(null);
  useEffect(() => {
    if (lastUnread.current !== null && unread.length > lastUnread.current && alertSound()) chime();
    lastUnread.current = unread.length;
  }, [unread.length]);

  const isAdmin = account.role === 'admin';
  const pro = isProLive(licence);
  const chip = licence ? t(pro ? 'v2.licence.pro' : 'v2.licence.free') : null;

  // Which machine the engine runs on, exactly as the engine says it. Quiet
  // while unknown, and while the engine cannot be reached.
  const { data: health } = useAsync(
    () => (isAdmin ? getSystemHealth(language) : Promise.resolve(null)),
    [language, isAdmin], null, 30_000);
  const hostNote = error || !health ? null : formatEngineHost(health.engineHost, language);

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
            {chip && (isAdmin ? (
              <button
                type="button"
                className={pro ? 'pchip pchip--pro' : 'pchip'}
                title={t('v2.licence.chipTitle')}
                onClick={() => navigate('/plan')}
              >
                {chip}
              </button>
            ) : (
              <span className={pro ? 'pchip pchip--pro' : 'pchip'}>{chip}</span>
            ))}
          </div>
          <button
            type="button"
            className="topbar__status"
            style={{ color }}
            onClick={() => navigate('/system')}
          >
            <span className="dot" style={{ background: color }} aria-hidden="true" />
            <span aria-live="polite" style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{cameraLabel}</span>
          </button>
          {hostNote && <div className="topbar__host">{hostNote}</div>}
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

      <button
        type="button"
        className={pro ? 'initials initials--pro' : 'initials'}
        aria-label={`${account.name} · ${t(account.role === 'admin' ? 'role.admin' : 'role.it')}`}
        onClick={() => navigate('/more')}
      >
        <span aria-hidden="true">{account.initials}</span>
      </button>
    </header>
  );
}
