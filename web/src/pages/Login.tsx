import { startPage } from '@/app/devicePrefs';
import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { Logo } from '@/components/Logo';
import { EmailInput } from '@/components/EmailInput';
import { lastRememberChoice, rememberEmail, saveRememberChoice } from '@/app/recentEmails';
import { useSiteName } from '@/app/SiteContext';

/** Shortest password the engine will hash — `auth/passwords.MIN_LENGTH`.
 *
 *  Repeated here only so the form can say so before a round trip. The engine
 *  is still the authority: it re-checks, and its message is what gets shown
 *  if the two ever disagree. */
const MIN_PASSWORD = 12;

type Mode = 'in' | 'up';

export function Login() {
  const siteName = useSiteName();
  const { signIn, register } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();
  // Signing in is the common case, so it is the one the page opens on.
  const [mode, setMode] = useState<Mode>('in');
  // Empty, not prefilled. A real address and password were typed into this
  // file - anyone opening the page or the repository had a working account.
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // "Remember me": 7 days instead of 12 hours. Starts as this device left it.
  const [remember, setRemember] = useState(lastRememberChoice);

  const signingUp = mode === 'up';

  // Only the fields the current mode actually shows can block the button. A
  // disabled button with no visible reason reads as a broken page.
  const ready = signingUp
    ? Boolean(name.trim() && email && password && confirm)
    : Boolean(email && password);

  function switchTo(next: Mode) {
    setMode(next);
    // The error belonged to the other form. Carrying "email or password is
    // wrong" onto the sign-up card would be answering a question nobody asked.
    setError(null);
    setConfirm('');
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy || !ready) return;
    setError(null);

    if (signingUp) {
      // Checked here because the engine never sees the second box — it is a
      // typo guard for the person typing, not a rule the server enforces.
      if (password !== confirm) {
        setError(t('login.passwordsDiffer'));
        return;
      }
      if (password.length < MIN_PASSWORD) {
        setError(t('login.passwordTooShort', { min: MIN_PASSWORD }));
        return;
      }
    }

    setBusy(true);
    try {
      // The engine decides. This used to be `signIn('admin')` - the form
      // collected an email and password and threw them away, and the role was
      // an argument the page chose for itself.
      if (signingUp) {
        await register(name, email, password);
      } else {
        await signIn(email, password, remember);
      }
      // Kept on this device for the email suggestions, and the tick as left.
      rememberEmail(email);
      saveRememberChoice(remember);
      // The page this device chose to open on (Settings › Appearance).
      navigate(startPage(), { replace: true });
    } catch (caught) {
      // The engine's own message, not one invented here. For sign-in it says
      // the same thing for a wrong password and an unknown account on purpose,
      // so a guessed school address cannot be confirmed from this form. For
      // sign-up it names the real reason - too short, already registered -
      // because a person who cannot get in has to be told why.
      setError(
        caught instanceof Error
          ? caught.message
          : t(signingUp ? 'login.couldNotCreate' : 'login.couldNotSignIn'),
      );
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
          {t(signingUp ? 'login.createAccountTitle' : 'login.signIn')}
        </div>

        {signingUp && (
          <label className="login__field">
            {t('login.fullName')}
            <input
              type="text"
              autoComplete="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
        )}

        <label className="login__field">
          {t('login.email')}
          <EmailInput
            autoComplete={signingUp ? 'email' : 'username'}
            value={email}
            onChange={setEmail}
          />
        </label>

        <label className="login__field">
          {t('login.password')}
          <input
            type="password"
            autoComplete={signingUp ? 'new-password' : 'current-password'}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>

        {!signingUp && (
          <label style={{ display: 'flex', alignItems: 'center', gap: 9, fontSize: 13.5, cursor: 'pointer', margin: '2px 0 4px' }}>
            <input
              type="checkbox"
              checked={remember}
              onChange={(e) => setRemember(e.target.checked)}
              style={{ width: 16, height: 16, accentColor: 'var(--accent, #2F7560)', margin: 0 }}
            />
            {t('login.rememberMe')}
          </label>
        )}

        {signingUp && (
          <label className="login__field">
            {t('login.confirmPassword')}
            <input
              type="password"
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
            />
          </label>
        )}

        {/* Said plainly, because it is what the new account will actually
            find: the read-only half of the product. Enrolment, cameras and
            accounts stay with an administrator, and the engine enforces that
            whatever this page draws. */}
        {signingUp && <div className="login__limited">{t('login.limitedAccess')}</div>}

        {error && (
          <div role="alert" className="login__error">
            {error}
          </div>
        )}

        <button
          type="submit"
          className={signingUp ? 'login__submit' : 'login__submit login__submit--first'}
          disabled={busy || !ready}
        >
          {signingUp
            ? t(busy ? 'login.creating' : 'login.createAccount')
            : t(busy ? 'login.signingIn' : 'login.signIn')}
        </button>

        <div className="login__switch">
          {signingUp ? (
            <>
              {t('login.haveAccount')}{' '}
              <button type="button" onClick={() => switchTo('in')} disabled={busy}>
                {t('login.signIn')}
              </button>
            </>
          ) : (
            <>
              {t('login.noAccount')}{' '}
              <button type="button" onClick={() => switchTo('up')} disabled={busy}>
                {t('login.createOne')}
              </button>
            </>
          )}
        </div>
      </form>
    </div>
  );
}
