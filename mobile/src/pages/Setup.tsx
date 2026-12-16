import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { Logo } from '@/components/Logo';
import { Field } from '@/components/ui';
import { EmailInput } from '@/components/EmailInput';

/** The shortest password the engine accepts, the same one the accounts page
 *  states. The engine decides; this only saves a round trip. */
const MIN_PASSWORD = 12;

/** First start: "Create the administrator", the phone's version of the
 *  console's page (spec 038, empty start). Shown by the routes only while the
 *  engine says no account exists at all; on success the person is signed in.
 *  Renders outside `AppShell`, like sign-in, with the same frame. */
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
            display: 'flex', alignItems: 'center', gap: 10,
            justifyContent: 'center', marginBottom: 24,
          }}
        >
          <Logo size={36} />
          <div style={{ fontWeight: 800, fontSize: 20, letterSpacing: '-.02em' }}>
            VisionGuard
          </div>
        </div>

        <form onSubmit={submit} className="card" style={{ padding: '26px 20px' }}>
          <div style={{ fontWeight: 700, fontSize: 17, marginBottom: 6 }}>
            {t('v2.setup.title')}
          </div>
          <div style={{ fontSize: 13.5, color: 'var(--tx2)', margin: '0 0 18px', lineHeight: 1.45 }}>
            {t('v2.setup.lead')}
          </div>

          <div className="stack">
            <Field label={t('login.fullName')}>
              <input
                className="input"
                autoComplete="name"
                maxLength={80}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </Field>

            <Field label={t('login.email')}>
              <EmailInput
                className="input"
                autoComplete="username"
                value={email}
                onChange={setEmail}
              />
            </Field>

            <Field label={t('v2.health.accPassword')}>
              <input
                className="input"
                type="password"
                dir="ltr"
                autoComplete="new-password"
                minLength={MIN_PASSWORD}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </Field>

            <Field label={t('login.confirmPassword')}>
              <input
                className="input"
                type="password"
                dir="ltr"
                autoComplete="new-password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
              />
            </Field>
          </div>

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
            {t(busy ? 'v2.setup.creating' : 'v2.setup.button')}
          </button>
        </form>
      </div>
    </div>
  );
}
