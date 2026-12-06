import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAccount, useAuth } from '@/app/AuthContext';
import { useLanguage, useT } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { isProLive, planStatus } from '@/app/licenceWords';
import { LEARN, helpUrl, isolateSerial, siteRoot } from '@/app/siteLinks';
import { useTheme } from '@/app/ThemeContext';
import { Icon } from '@/components/Icon';
import { InstallCard } from '@/components/InstallCard';
import { useInstallWay } from '@/app/install';
import { LANGUAGES } from '@/i18n';

/** The More tab (spec 015, P13-FR-042, P13-FR-049; spec 030, P14-FR-936).
 *
 *  Everything the console reaches from its account menu and the foot of its
 *  sidebar: who is signed in (name and email from the account, the plan chip
 *  from the licence), the plan row, System health, Settings, Accounts, dark
 *  mode and language, Help, Learn more, sign out and the serial.
 *
 *  Reads: `useAccount` (name, email, initials, role), `useLicence` (plan chip,
 *  plan row, serial), `useTheme`, `useLanguage`. Adds no capability: every row
 *  opens a page both apps share, and the engine decides access either way.
 *
 *  Rules:
 *  - The plan chip and the plan row are for an admin only, and only once the
 *    engine has said which plan this is (`licence !== null`); an unknown
 *    licence draws neither, never "Free" by default.
 *  - IT accounts never see buying, a Plan row or a plan chip.
 *  - Accounts is hidden from IT as a courtesy, exactly as the console hides it.
 *  - No version line anywhere; the serial line is drawn only when there is one. */
export function More() {
  const navigate = useNavigate();
  const account = useAccount();
  const { signOut } = useAuth();
  const t = useT();
  const { language, setLanguage } = useLanguage();
  const { dark, toggle } = useTheme();
  const { licence } = useLicence();
  const [learnOpen, setLearnOpen] = useState(false);
  const installWay = useInstallWay();
  const [installing, setInstalling] = useState(false);

  const isAdmin = account.role === 'admin';
  const pro = isProLive(licence);
  const showPlan = isAdmin && licence !== null;
  const site = siteRoot(language);

  return (
    <>
      <h1 className="ph1">{t('nav.tab.more')}</h1>

      <div className="pcard pacct">
        <span className={pro ? 'pacct__av pacct__av--pro' : 'pacct__av'} aria-hidden="true">
          {account.initials}
        </span>
        <div style={{ minWidth: 0, flex: 1 }}>
          <div className="pacct__name">{account.name}</div>
          <div className="pacct__mail"><bdi dir="ltr">{account.email}</bdi></div>
        </div>
        {showPlan && (
          <span className={pro ? 'pchip pchip--pro' : 'pchip'}>
            {t(pro ? 'v2.licence.pro' : 'v2.licence.free')}
          </span>
        )}
      </div>

      {showPlan && licence && (
        <button
          type="button"
          className={pro ? 'pplan pplan--pro' : 'pplan'}
          onClick={() => navigate('/plan')}
        >
          <span className="pplan__ic" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 3l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.4 6.8 19.1l1-5.8L3.5 9.2l5.9-.9z" />
            </svg>
          </span>
          <span className="prow__main">
            <span className="prow__title">{t(pro ? 'v2.menu.yourPlan' : 'v2.menu.upgrade')}</span>
            <span className="prow__sub">
              {pro ? planStatus(licence, t, language).text : t('v2.phone.planFreeSub')}
            </span>
          </span>
          <span className="prow__chev"><Icon name="chevron" size={18} mirror /></span>
        </button>
      )}

      <div className="pcard">
        <button type="button" className="prow" onClick={() => navigate('/system')}>
          <span className="prow__ic" aria-hidden="true"><Icon name="system" /></span>
          <span className="prow__main">
            <span className="prow__title">{t('health.title')}</span>
            <span className="prow__sub">{t('v2.phone.healthB')}</span>
          </span>
          <span className="prow__chev"><Icon name="chevron" size={18} mirror /></span>
        </button>

        <button type="button" className="prow" onClick={() => navigate('/settings')}>
          <span className="prow__ic" aria-hidden="true"><Icon name="settings" /></span>
          <span className="prow__main">
            <span className="prow__title">{t('nav.settings.label')}</span>
            <span className="prow__sub">{t('v2.phone.settingsB')}</span>
          </span>
          <span className="prow__chev"><Icon name="chevron" size={18} mirror /></span>
        </button>

        {isAdmin && (
          <button type="button" className="prow" onClick={() => navigate('/users')}>
            <span className="prow__ic" aria-hidden="true"><Icon name="user" /></span>
            <span className="prow__main">
              <span className="prow__title">{t('nav.users.label')}</span>
              <span className="prow__sub">{t('v2.phone.accountsB')}</span>
            </span>
            <span className="prow__chev"><Icon name="chevron" size={18} mirror /></span>
          </button>
        )}

        {/* Spec 036: only where installing really works, and gone once installed. */}
        {installWay && (
          <button type="button" className="prow" onClick={() => setInstalling(true)}>
            <span className="prow__ic" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <rect x="6" y="2" width="12" height="20" rx="3" /><path d="M12 7v7M9 11l3 3 3-3" />
              </svg>
            </span>
            <span className="prow__main">
              <span className="prow__title">{t('v2.phone.installRow')}</span>
              <span className="prow__sub">{t('v2.phone.installRowSub')}</span>
            </span>
            <span className="prow__chev"><Icon name="chevron" size={18} mirror /></span>
          </button>
        )}
      </div>

      {installWay && installing && (
        <InstallCard way={installWay} onClose={() => setInstalling(false)} />
      )}

      <div className="pgroup">{t('v2.phone.appearance')}</div>
      <div className="pcard">
        <div className="prow prow--static prow--switch">
          <span className="prow__ic" aria-hidden="true"><Icon name="moon" /></span>
          <span className="prow__main">
            <span className="prow__title">{t('phone.more.dark')}</span>
          </span>
          <button
            type="button"
            role="switch"
            aria-checked={dark}
            aria-label={t('phone.more.dark')}
            className="pswitch"
            onClick={toggle}
          >
            <span />
          </button>
        </div>

        <div
          className="prow prow--static"
          style={{ flexDirection: 'column', alignItems: 'stretch', gap: 10 }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <span className="prow__ic" aria-hidden="true"><Icon name="globe" /></span>
            <span className="prow__title">{t('settings.language')}</span>
          </div>
          <div className="pseg" role="group" aria-label={t('settings.language')}>
            {LANGUAGES.map((code) => (
              <button
                key={code}
                type="button"
                lang={code}
                className={code === 'ar' ? 'pseg__ar' : undefined}
                aria-pressed={language === code}
                onClick={() => setLanguage(code)}
              >
                {t(`settings.language.${code}`)}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="pgroup">{t('v2.phone.helpInfo')}</div>
      <div className="pcard">
        <a
          className="prow prow--link"
          href={helpUrl(language)}
          target="_blank"
          rel="noopener noreferrer"
        >
          <span className="prow__ic" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="12" r="9" />
              <path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14M12 17.2v.1" />
            </svg>
          </span>
          <span className="prow__main">
            <span className="prow__title">{t('v2.menu.help')}</span>
          </span>
        </a>

        <button
          type="button"
          className="prow prow--link"
          aria-expanded={learnOpen}
          onClick={() => setLearnOpen((v) => !v)}
        >
          <span className="prow__ic" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="12" r="9" />
              <path d="M12 11v6M12 7.5v.1" />
            </svg>
          </span>
          <span className="prow__main">
            <span className="prow__title">{t('v2.menu.learn')}</span>
          </span>
          <span className={learnOpen ? 'prow__chev prow__chev--open' : 'prow__chev'}>
            <Icon name="chevron" size={18} mirror />
          </span>
        </button>

        {learnOpen && LEARN.map((l) => (
          <a
            key={l.key}
            className="prow prow--sub"
            href={site + l.path}
            target="_blank"
            rel="noopener noreferrer"
          >
            {t(l.key)}
          </a>
        ))}
      </div>

      <button type="button" className="psignout" onClick={() => void signOut()}>
        {t('v2.menu.logOut')}
      </button>

      {licence?.serial && (
        <div className="pabout">{t('v2.menu.serial', { s: isolateSerial(licence.serial) })}</div>
      )}
    </>
  );
}
