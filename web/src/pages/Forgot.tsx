import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useLanguage } from '@/app/LanguageContext';
import { Logo } from '@/components/Logo';
import { EmailInput } from '@/components/EmailInput';
import { useSiteName } from '@/app/SiteContext';
import { requestResetCode, resetPassword } from '@/services/api';
import { ApiError } from '@/services/http';

/** The shortest password the engine accepts. The engine decides; this only
 *  saves a round trip, and the code is not spent on a password it refuses. */
const MIN_PASSWORD = 12;

/** Six ASCII digits out of whatever was typed or pasted, Arabic-Indic and
 *  Persian digits included. */
const toCode = (text: string) =>
  text
    .replace(/[\u0660-\u0669]/g, (d) => String(d.charCodeAt(0) - 0x660))
    .replace(/[\u06F0-\u06F9]/g, (d) => String(d.charCodeAt(0) - 0x6f0))
    .replace(/\D/g, '')
    .slice(0, 6);

/** Forgot password (spec 043): ask for a code by email, then spend it on a new
 *  password. Public. Says "if this email has an account" and never "sent": the
 *  engine answers the same either way. */
export function Forgot() {
  const siteName = useSiteName();
  const { t } = useLanguage();
  const navigate = useNavigate();
  const carried = useLocation().state as { email?: string } | null;
  const [email, setEmail] = useState(carried?.email ?? '');
  const [step, setStep] = useState<'email' | 'code'>('email');
  // False when the person came with a code they already have.
  const [asked, setAsked] = useState(false);
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [minutes, setMinutes] = useState(10);
  const [seconds, setSeconds] = useState(0);
  const codeRef = useRef<HTMLInputElement>(null);

  // The resend countdown.
  useEffect(() => {
    if (seconds <= 0) return;
    const timer = setTimeout(() => setSeconds((s) => s - 1), 1000);
    return () => clearTimeout(timer);
  }, [seconds]);

  // The code is the next thing to type.
  useEffect(() => {
    if (step === 'code') codeRef.current?.focus();
  }, [step]);

  /** Plain words by status, in the screen's language. A 401 is an engine that
   *  does not know these paths yet; its own text is not shown. */
  function say(caught: unknown, reset: boolean): string {
    if (!(caught instanceof ApiError)) return t('forgot.failed');
    if (caught.status === 401) return t('forgot.needsUpdate');
    if (caught.offline) return t('forgot.offline');
    if (caught.status === 429) return t('forgot.tooMany');
    if (caught.status === 503) return t('forgot.accountsOff');
    if (caught.status === 400) return t('forgot.badCode');
    if (caught.status === 422) {
      return reset ? t('login.passwordTooShort', { min: MIN_PASSWORD }) : t('forgot.badEmail');
    }
    return caught.message || t('forgot.failed');
  }

  async function ask() {
    setError(null);
    setBusy(true);
    try {
      const answer = await requestResetCode(email.trim());
      if (!answer.available) {
        setError(t('forgot.noEmail'));
        return;
      }
      setMinutes(answer.expiresMinutes ?? 10);
      setSeconds(answer.resendSeconds ?? 60);
      setCode('');
      setAsked(true);
      setStep('code');
    } catch (caught) {
      setError(say(caught, false));
    } finally {
      setBusy(false);
    }
  }

  async function setNew() {
    setError(null);
    if (password.length < MIN_PASSWORD) {
      setError(t('login.passwordTooShort', { min: MIN_PASSWORD }));
      return;
    }
    setBusy(true);
    try {
      await resetPassword(email.trim(), code, password);
      navigate('/login', { replace: true, state: { email: email.trim(), reset: true } });
    } catch (caught) {
      setError(say(caught, true));
    } finally {
      setBusy(false);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (step === 'email') {
      if (email.trim()) void ask();
    } else if (code.length === 6 && password) {
      void setNew();
    }
  }

  /** The page was reloaded while they read the email: no new code needed. */
  function haveCode() {
    setError(null);
    setAsked(false);
    setStep('code');
  }

  function changeEmail() {
    setError(null);
    setCode('');
    setSeconds(0);
    setStep('email');
  }

  const back = () => navigate('/login', { state: { email } });

  return (
    <div className="login">
      <form className="login__card" onSubmit={submit}>
        <div className="login__brand">
          <Logo size={38} />
          <div>
            <div className="login__name">VisionGuard</div>
            {siteName && <div className="login__site">{siteName}</div>}
          </div>
        </div>

        <div className="login__title">{t('forgot.title')}</div>

        {step === 'email' ? (
          <>
            <div style={{ fontSize: 13.5, color: 'var(--tx2)', lineHeight: 1.45 }}>
              {t('forgot.lead')}
            </div>
            <label className="login__field">
              {t('login.email')}
              <EmailInput autoComplete="username" value={email} onChange={setEmail} />
            </label>
          </>
        ) : (
          <>
            <div role="status" style={{ fontSize: 13.5, color: 'var(--tx2)', lineHeight: 1.45 }}>
              {asked ? t('forgot.onItsWay', { minutes }) : t('forgot.typeCode')}
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px 12px', fontSize: 13.5 }}>
              <bdi dir="ltr" style={{ overflowWrap: 'anywhere' }}>{email.trim()}</bdi>
              <button type="button" className="linkbtn" disabled={busy} onClick={changeEmail}>
                {t('forgot.change')}
              </button>
            </div>
            <label className="login__field">
              {t('forgot.code')}
              <input
                ref={codeRef}
                dir="ltr"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                value={code}
                onChange={(e) => setCode(toCode(e.target.value))}
                style={{ letterSpacing: '0.3em', textAlign: 'center' }}
              />
            </label>
            <label className="login__field">
              {t('forgot.newPassword')}
              <input
                type="password"
                autoComplete="new-password"
                aria-describedby="forgot-rule"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <span id="forgot-rule" style={{ fontWeight: 400, fontSize: 12, color: 'var(--tx3)' }}>
                {t('forgot.passwordHint', { min: MIN_PASSWORD })}
              </span>
            </label>
          </>
        )}

        {error && (
          <div role="alert" className="login__error">
            {error}
          </div>
        )}

        {step === 'email' ? (
          <>
            <button
              type="submit"
              className="login__submit login__submit--first"
              disabled={busy || !email.trim()}
            >
              {t(busy ? 'forgot.sending' : 'forgot.send')}
            </button>
            <button
              type="button"
              className="linkbtn"
              style={{ alignSelf: 'flex-start' }}
              disabled={busy || !email.trim()}
              onClick={haveCode}
            >
              {t('forgot.haveCode')}
            </button>
          </>
        ) : (
          <>
            <button
              type="submit"
              className="login__submit login__submit--first"
              disabled={busy || code.length !== 6 || !password}
            >
              {t(busy ? 'forgot.setting' : 'forgot.set')}
            </button>
            <button
              type="button"
              className="linkbtn"
              style={{ alignSelf: 'flex-start' }}
              disabled={busy || seconds > 0}
              onClick={() => void ask()}
            >
              {seconds > 0 ? t('forgot.resendIn', { seconds }) : t('forgot.resend')}
            </button>
            <div style={{ fontSize: 12.5, color: 'var(--tx3)', lineHeight: 1.45 }}>
              {t('forgot.nothingArrived')}
            </div>
          </>
        )}

        <button type="button" className="linkbtn" style={{ alignSelf: 'flex-start' }} onClick={back}>
          {t('forgot.back')}
        </button>
      </form>
    </div>
  );
}
