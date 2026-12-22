import { useCallback, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useLanguage } from '@/app/LanguageContext';
import { accountUrl, consoleUrl } from '@/app/siteLinks';
import { Logo } from '@/components/Logo';
import { SignUpFrame } from '@/components/SignUpFrame';

/** Sign up (spec 044), inside the app: the form is vision-guard.org's own, so
 *  it makes the same account as the website. No approval; it opens a site only
 *  once VisionGuard assigns it one, and the last step says that. */
export function SignUp() {
  const { t, language } = useLanguage();
  const navigate = useNavigate();
  const [step, setStep] = useState<'form' | 'missing' | 'done'>('form');
  const done = useCallback(() => setStep('done'), []);
  const missing = useCallback(() => setStep((now) => (now === 'form' ? 'missing' : now)), []);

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
          {step === 'form' && <SignUpFrame onDone={done} onMissing={missing} />}

          {step !== 'form' && (
            <>
              <div style={{ fontWeight: 700, fontSize: 17, marginBottom: 14 }}>
                {t(step === 'done' ? 'signup.doneTitle' : 'signup.title')}
              </div>
              <div role="status" style={{ fontSize: 14, color: 'var(--tx2)', lineHeight: 1.45 }}>
                {t(step === 'done' ? 'signup.done' : 'signup.missing')}
              </div>
              <a
                className="btn btn--block"
                style={{ marginTop: 18, textDecoration: 'none', color: 'var(--on-ac)' }}
                href={step === 'done' ? consoleUrl(language) : accountUrl(language)}
                target="_blank"
                rel="noreferrer"
              >
                {t(step === 'done' ? 'signup.open' : 'signup.create')}
              </a>
            </>
          )}
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 4, marginTop: 10 }}>
            {step === 'form' && (
              <a className="linkbtn" href={consoleUrl(language)} target="_blank" rel="noreferrer">
                {t('signup.have')}
              </a>
            )}
            {step === 'missing' && (
              <button type="button" className="linkbtn" onClick={() => setStep('form')}>
                {t('signup.retry')}
              </button>
            )}
            <button type="button" className="linkbtn" onClick={() => navigate('/login')}>
              {t('forgot.back')}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
