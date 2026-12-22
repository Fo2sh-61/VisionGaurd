import { startPage } from '@/app/devicePrefs';
import { useEffect, useState, type FormEvent } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { Logo } from '@/components/Logo';
import { useSiteName } from '@/app/SiteContext';
import { Field } from '@/components/ui';
import { EmailInput } from '@/components/EmailInput';
import { ProviderButtons } from '@/components/ProviderButtons';
import { InstallCard, useInstallOffer } from '@/components/InstallCard';
import { lastRememberChoice, rememberEmail, saveRememberChoice } from '@/app/recentEmails';

/** Sign-in — a phone form, the console's behaviour (spec 015, contracts/
 *  phone-screens.md "Sign-in").
 *
 *  Built from `web/src/pages/Login.tsx`: the same call and the same
 *  engine-owned error message. There is no sign-up (spec 038). Spec 030
 *  removed the pre-sign-in language picker, as in the console (P14-FR-910).
 *  Renders outside `AppShell` — there is no session yet
 *  for a tab bar to belong to — so it keeps its own full-height frame and
 *  16px gutter instead of the shell's `.screen`. */
export function Login() {
  // The website's Download button may open the app here: its install card shows too.
  const installCard = useInstallOffer();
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
          <div style={{ fontWeight: 800, fontSize: 20, letterSpacing: '-.02em' }}>
            VisionGuard
          </div>
        </div>

        <form onSubmit={submit} className="card" style={{ padding: '26px 20px' }}>
          <div style={{ fontWeight: 700, fontSize: 17, marginBottom: siteName ? 0 : 18 }}>
            {t('v2.nursery.signInTitle')}
          </div>
          {/* No site name until a deployment sets one. The product name is
              already above the card, so repeating it here says nothing. */}
          {siteName && (
            <div style={{ fontSize: 13.5, color: 'var(--tx2)', margin: '2px 0 18px' }}>
              {siteName}
            </div>
          )}

          <div className="stack">
            <Field label={t('login.email')}>
              <EmailInput
                className="input"
                autoComplete="username"
                value={email}
                onChange={setEmail}
              />
            </Field>

            <Field label={t('login.password')}>
              <input
                className="input"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </Field>

              <label style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 14.5, cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={remember}
                  onChange={(e) => setRemember(e.target.checked)}
                  style={{ width: 18, height: 18, accentColor: 'var(--accent, #2F7560)', margin: 0 }}
                />
                {t('login.rememberMe')}
              </label>

              <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: '4px 16px', marginTop: 8 }}>
                <button type="button" className="linkbtn" onClick={() => navigate('/forgot-password', { state: { email } })}>
                  {t('forgot.link')}
                </button>
                <button type="button" className="linkbtn" onClick={() => navigate('/sign-up')}>
                  {t('signup.link')}
                </button>
              </div>
          </div>

          {news && (
            <div role="status" className="notice" style={{ marginTop: 14 }}>
              {t(news)}
            </div>
          )}

          {setupReason && (
            <div role="status" className="notice" style={{ marginTop: 14 }}>
              {t('v2.setup.accountsOff', { reason: setupReason })}
            </div>
          )}

          {error && (
            <div role="alert" className="notice notice--bad" style={{ marginTop: 14 }}>
              {error}
            </div>
          )}

          <button
            type="submit"
            className="btn btn--block"
            disabled={busy || !ready}
            style={{ marginTop: 18 }}
          >
            {t(busy ? 'login.signingIn' : 'v2.nursery.signInButton')}
          </button>

          <ProviderButtons />

        </form>
      </div>
      {installCard.way && installCard.open && (
        <InstallCard way={installCard.way} onClose={installCard.close} />
      )}
    </div>
  );
}
