import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { Logo } from '@/components/Logo';
import { EmailInput } from '@/components/EmailInput';

/** The shortest password the engine accepts, the same one the accounts page
 *  states. The engine decides; this only saves a round trip. */
const MIN_PASSWORD = 12;

/** First start: "Create the administrator" (spec 038, empty start).
 *
 *  Shown by the routes only while the engine says no account exists at all
 *  (`GET /setup`). Once one does, the route sends everybody to sign-in, so this
 *  page cannot be used to add a second administrator - and the engine refuses
 *  that too. On success the person is already signed in. */
export function Setup() {
  const { createFirstAdmin } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const ready = Boolean(name.trim() && email && password && confirm);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy || !ready) return;
    setError(null);
    if (password.length < MIN_PASSWORD) {
      setError(t('login.passwordTooShort', { min: MIN_PASSWORD }));
      return;
    }
    if (password !== confirm) {
      setError(t('login.passwordsDiffer'));
      return;
    }
    setBusy(true);
    try {
      await createFirstAdmin(name.trim(), email, password, false);
      navigate('/', { replace: true });
    } catch (caught) {
      // The engine's own sentence: weak password, bad email, already done.
      setError(caught instanceof Error ? caught.message : t('login.couldNotCreate'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login">
      <form className="login__card" onSubmit={submit}>
        <div className="login__brand">
          <Logo size={38} />
          <div className="login__name">VisionGuard</div>
        </div>

        <div className="login__title">{t('v2.setup.title')}</div>
        <div className="login__limited">{t('v2.setup.lead')}</div>

        <label className="login__field">
          {t('login.fullName')}
          <input
            autoComplete="name"
            maxLength={80}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>

        <label className="login__field">
          {t('login.email')}
          <EmailInput autoComplete="username" value={email} onChange={setEmail} />
        </label>

        <label className="login__field">
          {t('v2.health.accPassword')}
          <input
            type="password"
            dir="ltr"
            autoComplete="new-password"
            minLength={MIN_PASSWORD}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>

        <label className="login__field">
          {t('login.confirmPassword')}
          <input
            type="password"
            dir="ltr"
            autoComplete="new-password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
          />
        </label>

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
          {t(busy ? 'v2.setup.creating' : 'v2.setup.button')}
        </button>
      </form>
    </div>
  );
}
