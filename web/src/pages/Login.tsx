import { startPage } from '@/app/devicePrefs';
import { useEffect, useState, type FormEvent } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { Logo } from '@/components/Logo';
import { EmailInput } from '@/components/EmailInput';
import { ProviderButtons } from '@/components/ProviderButtons';
import { lastRememberChoice, rememberEmail, saveRememberChoice } from '@/app/recentEmails';
import { useSiteName } from '@/app/SiteContext';

export function Login() {
  const siteName = useSiteName();
  const { signIn, setupReason } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();
  // Empty, not prefilled: a real address and password were once typed into
  // this file. No account is made here: Sign up leads to vision-guard.org.
  // Carried back from "Forgot password?": the typed email, and the news that
  // the password was changed (the page after a reset). Also the news that an
  // account was made (Sign up).
  const carried = useLocation().state as
    { email?: string; reset?: boolean; signedUp?: boolean } | null;
  const [email, setEmail] = useState(carried?.email ?? '');
  const [password, setPassword] = useState('');
  // Said once: out of the page's history at once, so a reload does not say it
  // again, and gone when the person signs in.
  const [news, setNews] = useState<'login.passwordChanged' | 'signup.done' | null>(
    carried?.reset ? 'login.passwordChanged' : carried?.signedUp ? 'signup.done' : null,
  );
  useEffect(() => {
    if (carried) navigate('/login', { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // "Remember me": 7 days instead of 12 hours. Starts as this device left it.
  const [remember, setRemember] = useState(lastRememberChoice);

  const ready = Boolean(email && password);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy || !ready) return;
    setError(null);
    setNews(null);

    setBusy(true);
    try {
      // The engine decides. This used to be `signIn('admin')` - the form
      // collected an email and password and threw them away, and the role was
      // an argument the page chose for itself.
      await signIn(email, password, remember);
      // Kept on this device for the email suggestions, and the tick as left.
      rememberEmail(email);
      saveRememberChoice(remember);
      // The page this device chose to open on (Settings › Appearance).
      navigate(startPage(), { replace: true });
    } catch (caught) {
      // The engine's own message, not one invented here. For sign-in it says
      // the same thing for a wrong password and an unknown account on purpose,
      // so a guessed school address cannot be confirmed from this form.
      setError(caught instanceof Error ? caught.message : t('login.couldNotSignIn'));
    } finally {
      setBusy(false);
    }
  }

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

        <div className="login__title">
          {t('v2.nursery.signInTitle')}
        </div>

        <label className="login__field">
          {t('login.email')}
          <EmailInput
            autoComplete="username"
            value={email}
            onChange={setEmail}
          />
        </label>

        <label className="login__field">
          {t('login.password')}
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>

          <label style={{ display: 'flex', alignItems: 'center', gap: 9, fontSize: 13.5, cursor: 'pointer', margin: '2px 0 4px' }}>
            <input
              type="checkbox"
              checked={remember}
              onChange={(e) => setRemember(e.target.checked)}
              style={{ width: 16, height: 16, accentColor: 'var(--accent, #2F7560)', margin: 0 }}
            />
            {t('login.rememberMe')}
          </label>

        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: '4px 16px' }}>
          <button type="button" className="linkbtn" onClick={() => navigate('/forgot-password', { state: { email } })}>
            {t('forgot.link')}
          </button>
          <button type="button" className="linkbtn" onClick={() => navigate('/sign-up')}>
            {t('signup.link')}
          </button>
        </div>

        {news && (
          <div role="status" className="login__limited">
            {t(news)}
          </div>
        )}

        {setupReason && (
          <div role="status" className="login__limited">
            {t('v2.setup.accountsOff', { reason: setupReason })}
          </div>
        )}

        {error && (
          <div role="alert" className="login__error">
            {error}
          </div>
        )}

        <button
          type="submit"
          className="login__submit login__submit--first"
          disabled={busy || !ready}
        >
          {t(busy ? 'login.signingIn' : 'v2.nursery.signInButton')}
        </button>

        <ProviderButtons />

      </form>
    </div>
  );
}
