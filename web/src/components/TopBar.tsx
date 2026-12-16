import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAccount, useAuth } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useSite } from '@/app/SiteContext';
import { useTheme } from '@/app/ThemeContext';
import { useLicence } from '@/app/LicenceContext';
import { getSystemHealth } from '@/services/api';
import { useAsync } from '@/app/useAsync';
import { formatCount, formatEngineHost } from '@/services/format';
import { AlertBell } from './AlertBell';
import { RollCallStartButton } from './rollcall/StartButton';
import { SearchButton } from './search/SearchButton';
import { Avatar } from './v2/Avatar';

function MenuIcon({ children }: { children: ReactNode }) {
  return (
    <svg className="usermenu__icon" aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      {children}
    </svg>
  );
}

/** The name and avatar are a button (notes/shell.md 1.6): System health and
 *  Accounts (Manager), Settings (Ctrl+,), the plan (Manager, plan D12), the
 *  other language, the dark theme, Sign out. The menu closes the way the alert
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
    const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  const isAdmin = account.role === 'admin';
  // An ended Pro licence behaves as Free (spec 028), and the menu says so —
  // the same rule as the sidebar chip and the page tint.
  const pro = licence?.plan === 'pro' && licence.state !== 'expired';
  const gold = pro;
  const { dark, toggle: toggleTheme } = useTheme();

  useEffect(() => { setOpen(false); }, [visit]);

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
    setOpen((v) => !v);
  }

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
            {t(isAdmin ? 'v2.nursery.roleManager' : 'v2.nursery.roleTeacher')}
          </span>
        </span>
        <Avatar initials={account.initials} size={34} />
      </button>

      {open && (
        <div className="usermenu__panel" role="menu" aria-label={t('menu.open')}>
          <div className="usermenu__head">
            <div className="usermenu__headname">{account.name}</div>
            <div className="usermenu__role">
              {t(isAdmin ? 'v2.nursery.roleManager' : 'v2.nursery.roleTeacher')}
            </div>
            <div className="usermenu__email" dir="ltr">{account.email}</div>
          </div>

          {/* Manager only: the engine refuses System health and Accounts to a
              Teacher either way. */}
          {isAdmin && (
            <button type="button" role="menuitem" className="usermenu__item" onClick={() => go('/system')}>
              <MenuIcon>
                <path d="M3 12h4l2.5-6 4 12 2.5-6H21" />
              </MenuIcon>
              <span className="usermenu__label">{t('v2.nursery.menuHealth')}</span>
            </button>
          )}

          <button type="button" role="menuitem" className="usermenu__item" onClick={() => go('/settings')}>
            <MenuIcon>
              <circle cx="12" cy="12" r="3" />
              <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z" />
            </MenuIcon>
            <span className="usermenu__label">{t('v2.nursery.menuSettings')}</span>
            <span className="usermenu__hint" dir="ltr">Ctrl+,</span>
          </button>

          {isAdmin && (
            <button type="button" role="menuitem" className="usermenu__item" onClick={() => go('/users')}>
              <MenuIcon>
                <circle cx="12" cy="8" r="3.5" />
                <path d="M5 20c0-3.6 3.1-6 7-6s7 2.4 7 6" />
              </MenuIcon>
              <span className="usermenu__label">{t('v2.nursery.menuAccounts')}</span>
            </button>
          )}

          {/* The plan stays reachable here (plan D12). Nothing is drawn until
              the engine has said which plan this is. */}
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

          {/* The other language, not the current one. */}
          <button
            type="button"
            role="menuitem"
            className="usermenu__item"
            lang={language === 'ar' ? 'en' : 'ar'}
            onClick={() => setLanguage(language === 'ar' ? 'en' : 'ar')}
          >
            <MenuIcon>
              <circle cx="12" cy="12" r="9" />
              <path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" />
            </MenuIcon>
            <span className="usermenu__label">{language === 'ar' ? 'English' : 'العربية'}</span>
          </button>

          <button
            type="button"
            role="menuitemcheckbox"
            aria-checked={dark}
            className="usermenu__item"
            onClick={toggleTheme}
          >
            <MenuIcon>
              <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z" />
            </MenuIcon>
            <span className="usermenu__label">{t('v2.nursery.menuDark')}</span>
            {dark && (
              <svg className="usermenu__tick" aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M5 12.5l4.5 4.5L19 7.5" />
              </svg>
            )}
          </button>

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
            <span className="usermenu__label">{t('v2.nursery.menuSignOut')}</span>
          </button>
        </div>
      )}
    </div>
  );
}

export function TopBar() {
  const { site, error, todayLabel } = useSite();
  const { language, t } = useLanguage();
  const isAdmin = useAccount().role === 'admin';

  // Which machine the engine runs on, exactly as the engine says it. Quiet
  // while unknown, and while the engine cannot be reached. Only a Manager may
  // read System health, so a Teacher never asks (the engine would refuse).
  const { data: health } = useAsync(
    () => (isAdmin ? getSystemHealth(language) : Promise.resolve(null)),
    [language, isAdmin], null, 30_000);
  const hostNote = error || !health ? null : formatEngineHost(health.engineHost, language);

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

      <SearchButton />

      {/* A Manager's line opens System health, where the cameras are listed.
          A Teacher has no such page, so for them it is only a statement. */}
      {isAdmin ? (
        <Link to="/system" className="topbar__cams" style={{ color }}>
          <span className="topbar__camdot" style={{ background: color }} />
          {cameraLabel}
        </Link>
      ) : (
        <span className="topbar__cams" style={{ color }}>
          <span className="topbar__camdot" style={{ background: color }} />
          {cameraLabel}
        </span>
      )}
      {hostNote && <span className="topbar__host">{hostNote}</span>}

      <RollCallStartButton />

      <AlertBell />

      <UserMenu />
    </header>
  );
}
