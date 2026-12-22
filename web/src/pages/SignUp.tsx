import { useNavigate } from 'react-router-dom';
import { useLanguage } from '@/app/LanguageContext';
import { accountUrl, consoleUrl } from '@/app/siteLinks';
import { Logo } from '@/components/Logo';

/** Sign up (spec 044). No account is made here: it is made on vision-guard.org,
 *  and opens a site only once VisionGuard assigns it one. This page says that
 *  before it sends anybody there. */
export function SignUp() {
  const { t, language } = useLanguage();
  const navigate = useNavigate();

  return (
    <div className="login">
      <div className="login__card">
        <div className="login__brand">
          <Logo size={38} />
          <div className="login__name">VisionGuard</div>
        </div>

        <div className="login__title">{t('signup.title')}</div>
        <div style={{ fontSize: 13.5, color: 'var(--tx2)', lineHeight: 1.45 }}>
          {t('signup.lead')}
        </div>
        <ol style={{ margin: 0, paddingInlineStart: 20, fontSize: 14, lineHeight: 1.6 }}>
          <li>{t('signup.step1')}</li>
          <li>{t('signup.step2')}</li>
          <li>{t('signup.step3')}</li>
        </ol>

        <a
          className="login__submit login__submit--first"
          style={{ display: 'block', textAlign: 'center', textDecoration: 'none', color: 'var(--on-ac)' }}
          href={accountUrl(language)}
          target="_blank"
          rel="noreferrer"
        >
          {t('signup.create')}
        </a>
        <a
          className="linkbtn"
          style={{ alignSelf: 'flex-start' }}
          href={consoleUrl(language)}
          target="_blank"
          rel="noreferrer"
        >
          {t('signup.open')}
        </a>
        <button
          type="button"
          className="linkbtn"
          style={{ alignSelf: 'flex-start' }}
          onClick={() => navigate('/login')}
        >
          {t('forgot.back')}
        </button>
      </div>
    </div>
  );
}
