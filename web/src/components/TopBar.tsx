import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAccount, useAuth } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useSite } from '@/app/SiteContext';
import { useLicence } from '@/app/LicenceContext';
import type { MessageKey } from '@/i18n';
import { formatCount } from '@/services/format';
import { AlertBell } from './AlertBell';
import { Avatar } from './v2/Avatar';

const SITE = 'https://www.vision-guard.org';

/** Pages of the public site that answer today (each was fetched and returned
 *  200 on 16 Nov 2026). Arabic pages live under /ar. */
const LEARN: { key: MessageKey; path: string }[] = [
  { key: 'v2.menu.lmHow', path: '/#how' },
  { key: 'v2.menu.lmHonest', path: '/#honest' },
  { key: 'v2.menu.lmMobile', path: '/#mobile' },
  { key: 'v2.menu.lmAbout', path: '/about.html' },
  { key: 'v2.menu.lmTrust', path: '/trust.html' },
  { key: 'v2.menu.lmPrivacy', path: '/trust.html#privacy' },
];

/** A serial read left to right inside Arabic text: hyphens that cannot break,
 *  the whole thing isolated. */
function isolateSerial(serial: string): string {
  return `⁦${serial.replace(/-/g, '‑')}⁩`;
}

function MenuIcon({ children }: { children: ReactNode }) {
  return (
    <svg className="usermenu__icon" aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      {children}
    </svg>
  );
}

function Chev() {
  return (
    <svg className="vg-chev" aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M9 6l6 6-6 6" />
    </svg>
  );
}

/** The name and avatar are a button: Settings (Ctrl+,), language, Help, the
 *  plan (admin), Learn more and Log out (spec 029 FR-850). System health,
 *  Accounts and the theme live elsewhere now. The menu closes the way the alert
 *  bell does: on Escape, on a click outside, and when the page changes. The
 *  submenus sit inside `root`, so a click in one is not "outside". */
function UserMenu() {
  const account = useAccount();
  const { signOut } = useAuth();
  const { language, setLanguage, t } = useLanguage();
  const { licence } = useLicence();
  const navigate = useNavigate();
  const { key: visit } = useLocation();

  const [open, setOpen] = useState(false);
  const [sub, setSub] = useState<'language' | 'learn' | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  const isAdmin = account.role === 'admin';
  // An ended Pro licence behaves as Free (spec 028), and the menu says so —
  // the same rule as the sidebar chip and the page tint.
  const pro = licence?.plan === 'pro' && licence.state !== 'expired';
  const gold = pro;
  const site = SITE + (language === 'ar' ? '/ar' : '');

  useEffect(() => { setOpen(false); setSub(null); }, [visit]);

  // Ctrl+, (Cmd+, on a Mac) opens Settings from anywhere. Bound for as long as
  // the top bar is on screen, not only while the menu is open.
  useEffect(() => {
    const onShortcut = (event: KeyboardEvent) => {
      // The physical key, not the character: on an Arabic layout the comma
      // key types another letter, and the hint must still be true.
      if (event.code !== 'Comma' || !(event.ctrlKey || event.metaKey)) return;
      if (event.altKey || event.shiftKey) return;
      event.preventDefault();
      navigate('/settings');
    };
    document.addEventListener('keydown', onShortcut);
    return () => document.removeEventListener('keydown', onShortcut);
  }, [navigate]);

  useEffect(() => {
    if (!open) return;
    const onPointer = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      setOpen(false);
      button.current?.focus();
    };
    document.addEventListener('pointerdown', onPointer);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onPointer);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  function go(path: string) {
    setOpen(false);
    navigate(path);
  }

  function toggle() {
    setSub(null);
    setOpen((v) => !v);
  }

  const serial = licence?.serial ?? null;

  return (
    <div ref={root} className="usermenu">
      <button
        ref={button}
        type="button"
        className={`usermenu__button${gold ? ' usermenu__button--pro' : ''}`}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label={t('menu.open')}
        onClick={toggle}
      >
        <span className="usermenu__who">
          <span className="usermenu__name">{account.name}</span>
          <span className="usermenu__role">
            {t(account.role === 'admin' ? 'v2.shell.roleAdmin' : 'role.it')}
          </span>
        </span>
        <Avatar initials={account.initials} size={34} />
      </button>

      {open && (
        <div className="usermenu__panel" role="menu" aria-label={t('menu.open')}>
          <div className="usermenu__email" dir="ltr">{account.email}</div>

          <button type="button" role="menuitem" className="usermenu__item" onClick={() => go('/settings')}>
            <MenuIcon>
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z" />
            </MenuIcon>
            <span className="usermenu__label">{t('v2.menu.settings')}</span>
            <span className="usermenu__hint" dir="ltr">Ctrl+,</span>
          </button>

          <button
            type="button"
            role="menuitem"
            aria-haspopup="menu"
            aria-expanded={sub === 'language'}
            className="usermenu__item"
            onClick={() => setSub(sub === 'language' ? null : 'language')}
          >
            <MenuIcon>
              <circle cx="12" cy="12" r="9" />
              <path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" />
            </MenuIcon>
            <span className="usermenu__label">{t('v2.menu.language')}</span>
            <span className="usermenu__hint">{language === 'ar' ? 'العربية' : 'English'}</span>
            <Chev />
          </button>
          {sub === 'language' && (
            <div className="usermenu__sub usermenu__sub--lang" role="menu" aria-label={t('v2.menu.language')}>
              {([['en', 'English'], ['ar', 'العربية']] as const).map(([code, name]) => (
                <button
                  key={code}
                  type="button"
                  role="menuitemradio"
                  aria-checked={language === code}
                  lang={code}
                  className="usermenu__item"
                  onClick={() => { setLanguage(code); setSub(null); }}
                >
                  <span className="usermenu__label">{name}</span>
                  {language === code && (
                    <svg className="usermenu__tick" aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M5 12.5l4.5 4.5L19 7.5" />
                    </svg>
                  )}
                </button>
              ))}
            </div>
          )}

          <a
            role="menuitem"
            className="usermenu__item"
            href={`${site}/help.html`}
            target="_blank"
            rel="noopener noreferrer"
          >
            <MenuIcon>
              <circle cx="12" cy="12" r="9" />
              <path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17h.01" />
            </MenuIcon>
            <span className="usermenu__label">{t('v2.menu.help')}</span>
          </a>

          <div className="usermenu__sep" />

          {/* Nothing is drawn until the engine has said which plan this is. */}
          {isAdmin && licence && (
            <button type="button" role="menuitem" className="usermenu__item" onClick={() => go('/plan')}>
              <MenuIcon>
                <circle cx="12" cy="12" r="9" />
                <path d="M12 16V8M8.5 11.5 12 8l3.5 3.5" />
              </MenuIcon>
              <span className="usermenu__label">{t(pro ? 'v2.menu.yourPlan' : 'v2.menu.upgrade')}</span>
              <span className={`usermenu__plan${pro ? ' usermenu__plan--pro' : ''}`}>
                {t(pro ? 'v2.menu.planPro' : 'v2.menu.planFree')}
              </span>
            </button>
          )}

          <button
            type="button"
            role="menuitem"
            aria-haspopup="menu"
            aria-expanded={sub === 'learn'}
            className="usermenu__item"
            onClick={() => setSub(sub === 'learn' ? null : 'learn')}
          >
            <MenuIcon>
              <path d="M4 5.5A1.5 1.5 0 0 1 5.5 4H11v16H5.5A1.5 1.5 0 0 1 4 18.5ZM20 5.5A1.5 1.5 0 0 0 18.5 4H13v16h5.5a1.5 1.5 0 0 0 1.5-1.5Z" />
            </MenuIcon>
            <span className="usermenu__label">{t('v2.menu.learn')}</span>
            <Chev />
          </button>
          {sub === 'learn' && (
            <div className="usermenu__sub usermenu__sub--learn" role="menu" aria-label={t('v2.menu.learn')}>
              {LEARN.map((l) => (
                <a
                  key={l.key}
                  role="menuitem"
                  className="usermenu__item"
                  href={site + l.path}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <span className="usermenu__label">{t(l.key)}</span>
                </a>
              ))}
              {/* No version here, on purpose; the serial is the engine's. */}
              <div className="usermenu__sep" />
              <div className="usermenu__about">
                <b>VisionGuard</b>
                {serial && <div>{t('v2.menu.serial', { s: isolateSerial(serial) })}</div>}
              </div>
            </div>
          )}

          <div className="usermenu__sep" />
          <button
            type="button"
            role="menuitem"
            className="usermenu__item usermenu__item--danger"
            onClick={() => { setOpen(false); void signOut(); }}
          >
            <MenuIcon>
              <path d="M9 4H5.5A1.5 1.5 0 0 0 4 5.5v13A1.5 1.5 0 0 0 5.5 20H9M16 8l4 4-4 4M20 12H9" />
            </MenuIcon>
            <span className="usermenu__label">{t('v2.menu.logOut')}</span>
          </button>
        </div>
      )}
    </div>
  );
}

export function TopBar() {
  const { site, error, todayLabel } = useSite();
  const { language, t } = useLanguage();

  const online = site?.camerasOnline ?? 0;
  const total = site?.camerasTotal ?? 0;

  // What the cameras line can honestly say. Before the first answer and when
  // the engine cannot be reached it says so, and with no camera configured it
  // says that: "0 of 0 up" is nothing measured, so it gets no reassuring
  // colour.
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
      <div className="topbar__date">{todayLabel}</div>

      {/* Opens System health, where the cameras are listed. */}
      <Link to="/system" className="topbar__cams" style={{ color }}>
        <span className="topbar__camdot" style={{ background: color }} />
        {cameraLabel}
      </Link>

      <AlertBell />

      <UserMenu />
    </header>
  );
}
