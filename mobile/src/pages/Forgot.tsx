import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useLanguage } from '@/app/LanguageContext';
import { Logo } from '@/components/Logo';
import { Field } from '@/components/ui';
import { EmailInput } from '@/components/EmailInput';
import { useSiteName } from '@/app/SiteContext';
import { checkResetCode, requestResetCode, resetPassword } from '@/services/api';
import { ApiError } from '@/services/http';

/** The shortest password the engine accepts. The engine decides; this only
 *  saves a round trip, and the code is not spent on a password it refuses. */
const MIN_PASSWORD = 12;

/** The ASCII digits out of whatever was typed or pasted, Arabic-Indic and
 *  Persian digits included. A box's own code has 6, the website's 8. */
const toCode = (text: string) =>
  text
    .replace(/[\u0660-\u0669]/g, (d) => String(d.charCodeAt(0) - 0x660))
    .replace(/[\u06F0-\u06F9]/g, (d) => String(d.charCodeAt(0) - 0x6f0))
    .replace(/\D/g, '')
    .slice(0, 8);

/** Forgot password (spec 043): the email, the code that arrives, a new password.
 *  One small form at a time. Public. Moves to the code only when an email was really sent;
 *  anything else is said here, on the email (spec 049). */
export function Forgot() {
  const siteName = useSiteName();
  const { t } = useLanguage();
  const navigate = useNavigate();
  const carried = useLocation().state as { email?: string; asked?: boolean } | null;
  const [email, setEmail] = useState(carried?.email ?? '');
  const [step, setStep] = useState<'email' | 'code' | 'password'>(carried?.asked && carried.email ? 'code' : 'email');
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
    if (caught.status === 502) return t('forgot.noWebsite');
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
        setError(t(answer.reason === 'no_account' ? 'forgot.noAccount'
          : answer.reason === 'switched_off' ? 'forgot.switchedOff'
          : answer.reason === 'not_sent' ? 'forgot.notSent' : 'forgot.noEmail'));
        return;
      }
      setMinutes(answer.expiresMinutes ?? 10);
      setSeconds(answer.resendSeconds ?? 60);
      setCode('');
      setStep('code');
      // Kept with this page's address, so a refresh while they read the email comes back to the code.
      navigate('.', { replace: true, state: { email: email.trim(), asked: true } });
    } catch (caught) {
      setError(say(caught, false));
    } finally {
      setBusy(false);
    }
  }

  async function check() {
    setError(null);
    setBusy(true);
    try {
      await checkResetCode(email.trim(), code);
      setStep('password');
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
      // The code ran out while they were choosing: back to the code, where another can be sent.
      if (caught instanceof ApiError && caught.status === 400) {
        setCode('');
        setStep('code');
      }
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
    } else if (step === 'code') {
      if (code.length >= 6) void check();
    } else if (password) {
      void setNew();
    }
  }

  function changeEmail() {
    setError(null);
    setCode('');
    setSeconds(0);
    setStep('email');
    navigate('.', { replace: true, state: { email: email.trim() } });
  }

  const back = () => navigate('/login', { state: { email } });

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

        <form onSubmit={submit} className="card" style={{ padding: '26px 20px' }}>
          <div style={{ fontWeight: 700, fontSize: 17, marginBottom: siteName ? 0 : 18 }}>
            {t('forgot.title')}
          </div>
          {siteName && (
            <div style={{ fontSize: 13.5, color: 'var(--tx2)', margin: '2px 0 18px' }}>
              {siteName}
            </div>
          )}

          <div className="stack">
            {step === 'email' ? (
              <>
                <div style={{ fontSize: 14, color: 'var(--tx2)', lineHeight: 1.45 }}>
                  {t('forgot.lead')}
                </div>
                <Field label={t('login.email')}>
                  <EmailInput
                    className="input"
                    autoComplete="username"
                    value={email}
                    onChange={setEmail}
                  />
                </Field>
              </>
            ) : (
              <>
                <div role="status" style={{ fontSize: 14, color: 'var(--tx2)', lineHeight: 1.45 }}>
                  {step === 'code' ? t('forgot.onItsWay', { minutes }) : t('forgot.choose')}
                </div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px 12px', fontSize: 13.5 }}>
                  <bdi dir="ltr" style={{ overflowWrap: 'anywhere' }}>{email.trim()}</bdi>
                  {step === 'code' && (
                    <button type="button" className="linkbtn" disabled={busy} onClick={changeEmail}>
                      {t('forgot.change')}
                    </button>
                  )}
                </div>
                {step === 'code' ? (
                <Field label={t('forgot.code')}>
                  <input
                    ref={codeRef}
                    className="input"
                    dir="ltr"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={8}
                    value={code}
                    onChange={(e) => setCode(toCode(e.target.value))}
                    style={{ letterSpacing: '0.3em', textAlign: 'center' }}
                  />
                </Field>
                ) : (
                <>
                <Field label={t('forgot.newPassword')}>
                  <input
                    autoFocus
                    className="input"
                    type="password"
                    autoComplete="new-password"
                    aria-describedby="forgot-rule"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                </Field>
                <div id="forgot-rule" style={{ fontSize: 12.5, color: 'var(--tx3)' }}>
                  {t('forgot.passwordHint', { min: MIN_PASSWORD })}
                </div>
                </>
                )}
              </>
            )}
          </div>

          {error && (
            <div role="alert" className="notice notice--bad" style={{ marginTop: 14 }}>
              {error}
            </div>
          )}

          {step === 'email' && (
            <button
              type="submit"
              className="btn btn--block"
              disabled={busy || !email.trim()}
              style={{ marginTop: 18 }}
            >
              {t(busy ? 'forgot.sending' : 'forgot.send')}
            </button>
          )}
          {step === 'code' && (
            <>
            <button
              type="submit"
              className="btn btn--block"
              disabled={busy || code.length < 6}
              style={{ marginTop: 18 }}
            >
              {t(busy ? 'forgot.checking' : 'forgot.next')}
            </button>
              <button
                type="button"
                className="linkbtn"
                style={{ marginTop: 8 }}
                disabled={busy || seconds > 0}
                onClick={() => void ask()}
              >
                {seconds > 0 ? t('forgot.resendIn', { seconds }) : t('forgot.resend')}
              </button>
              <div style={{ fontSize: 13, color: 'var(--tx3)', lineHeight: 1.45, marginTop: 4 }}>
                {t('forgot.nothingArrived')}
              </div>
            </>
          )}
          {step === 'password' && (
            <button
              type="submit"
              className="btn btn--block"
              disabled={busy || !password}
              style={{ marginTop: 18 }}
            >
              {t(busy ? 'forgot.setting' : 'forgot.set')}
            </button>
          )}

          <button type="button" className="linkbtn" style={{ marginTop: 8 }} onClick={back}>
            {t('forgot.back')}
          </button>
        </form>
      </div>
    </div>
  );
}
