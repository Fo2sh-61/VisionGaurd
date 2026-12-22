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
    <div className="login">
      <div className="login__card">
        <div className="login__brand">
          <Logo size={38} />
          <div className="login__name">VisionGuard</div>
        </div>

        {step === 'form' && <SignUpFrame onDone={done} onMissing={missing} />}

        {step !== 'form' && (
          <>
            <div className="login__title">
              {t(step === 'done' ? 'signup.doneTitle' : 'signup.title')}
            </div>
            <div role="status" style={{ fontSize: 13.5, color: 'var(--tx2)', lineHeight: 1.45 }}>
              {t(step === 'done' ? 'signup.done' : 'signup.missing')}
            </div>
            <a
              className="login__submit login__submit--first"
              style={{ display: 'block', textAlign: 'center', textDecoration: 'none', color: 'var(--on-ac)' }}
              href={step === 'done' ? consoleUrl(language) : accountUrl(language)}
              target="_blank"
              rel="noreferrer"
            >
              {t(step === 'done' ? 'signup.open' : 'signup.create')}
            </a>
          </>
        )}
        {step === 'form' && (
          <a
            className="linkbtn"
            style={{ alignSelf: 'flex-start' }}
            href={consoleUrl(language)}
            target="_blank"
            rel="noreferrer"
          >
            {t('signup.have')}
          </a>
        )}
        {step === 'missing' && (
          <button
            type="button"
            className="linkbtn"
            style={{ alignSelf: 'flex-start' }}
            onClick={() => setStep('form')}
          >
            {t('signup.retry')}
          </button>
        )}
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
