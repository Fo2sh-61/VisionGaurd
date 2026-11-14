import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAccount, useAuth } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useSite } from '@/app/SiteContext';
import { useTheme } from '@/app/ThemeContext';
import { formatCount } from '@/services/format';
import { AlertBell } from './AlertBell';
import { Avatar } from './v2/Avatar';

/** The name and avatar are a button: Health, Settings, Accounts (admin),
 *  language, theme and Sign out (spec 022 FR-106). Accounts is here and not in
 *  the sidebar on purpose. The menu closes the way the alert bell does: on
 *  Escape, on a click outside, and when the page changes. */
function UserMenu() {
  const account = useAccount();
  const { signOut } = useAuth();
  const { language, setLanguage, t } = useLanguage();
  const { dark, toggle } = useTheme();
  const navigate = useNavigate();
  const { key: visit } = useLocation();

  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => setOpen(false), [visit]);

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

  return (
    <div ref={root} className="usermenu">
      <button
        ref={button}
        type="button"
        className="usermenu__button"
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label={t('menu.open')}
        onClick={() => setOpen((v) => !v)}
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
          <div className="usermenu__head">
            <div className="usermenu__headname">{account.name}</div>
            <div className="usermenu__email" dir="ltr">{account.email}</div>
          </div>
          <div className="usermenu__sep" />
          <button type="button" role="menuitem" className="usermenu__item" onClick={() => go('/system')}>
            {t('v2.shell.healthNav')}
          </button>
          <button type="button" role="menuitem" className="usermenu__item" onClick={() => go('/settings')}>
            {t('nav.settings.label')}
          </button>
          {account.role === 'admin' && (
            <button type="button" role="menuitem" className="usermenu__item" onClick={() => go('/users')}>
              {t('nav.users.label')}
            </button>
          )}
          {/* One row that flips the language: it names the other one. */}
          <button
            type="button"
            role="menuitem"
            className="usermenu__item"
            onClick={() => setLanguage(language === 'ar' ? 'en' : 'ar')}
          >
            {t('v2.shell.switchLang')}
          </button>
          <button type="button" role="menuitem" className="usermenu__item" onClick={toggle}>
            {t(dark ? 'menu.theme.light' : 'menu.theme.dark')}
          </button>

          <div className="usermenu__sep" />
          <button
            type="button"
            role="menuitem"
            className="usermenu__item usermenu__item--danger"
            onClick={() => { setOpen(false); void signOut(); }}
          >
            {t('action.signOut')}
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
