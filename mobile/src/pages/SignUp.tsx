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
    <div
      style={{
        minHeight: '100dvh',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
        padding: 16,
        background: 'var(--bg)',
      }}
    >
      <div style={{ width: '100%', maxWidth: 400, margin: '0 auto' }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            justifyContent: 'center',
            marginBottom: 24,
          }}
        >
          <Logo size={36} />
          <div style={{ fontWeight: 800, fontSize: 20, letterSpacing: '-.02em' }}>VisionGuard</div>
        </div>

        <div className="card" style={{ padding: '26px 20px' }}>
          <div style={{ fontWeight: 700, fontSize: 17, marginBottom: 14 }}>{t('signup.title')}</div>
          <div style={{ fontSize: 14, color: 'var(--tx2)', lineHeight: 1.45 }}>
            {t('signup.lead')}
          </div>
          <ol style={{ margin: '12px 0 0', paddingInlineStart: 20, fontSize: 14.5, lineHeight: 1.6 }}>
            <li>{t('signup.step1')}</li>
            <li>{t('signup.step2')}</li>
            <li>{t('signup.step3')}</li>
          </ol>
          <a
            className="btn btn--block"
            style={{ marginTop: 18, textDecoration: 'none' }}
            href={accountUrl(language)}
            target="_blank"
            rel="noreferrer"
          >
            {t('signup.create')}
          </a>
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 4, marginTop: 10 }}>
            <a className="linkbtn" href={consoleUrl(language)} target="_blank" rel="noreferrer">
              {t('signup.open')}
            </a>
            <button type="button" className="linkbtn" onClick={() => navigate('/login')}>
              {t('forgot.back')}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
