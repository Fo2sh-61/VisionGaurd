import { useEffect, useState } from 'react';
import { useAuth } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { startWebsiteSignIn, type Provider, type StartProblem } from '@/services/websiteSignIn';

/** The two marks are each company's own logo, as on the website's sign-in. */
const PROVIDERS: { id: Provider; label: 'login.withGoogle' | 'login.withGithub'; paths: [string, string][] }[] = [
  { id: 'google', label: 'login.withGoogle', paths: [
    ['#4285F4', 'M23.5 12.27c0-.85-.08-1.67-.22-2.45H12v4.64h6.45a5.52 5.52 0 0 1-2.39 3.62v3h3.87c2.26-2.09 3.57-5.16 3.57-8.81z'],
    ['#34A853', 'M12 24c3.24 0 5.96-1.07 7.95-2.92l-3.87-3c-1.08.72-2.45 1.15-4.08 1.15-3.13 0-5.79-2.11-6.74-4.96H1.27v3.1A12 12 0 0 0 12 24z'],
    ['#FBBC05', 'M5.26 14.27a7.2 7.2 0 0 1 0-4.54v-3.1H1.27a12 12 0 0 0 0 10.74l3.99-3.1z'],
    ['#EA4335', 'M12 4.77c1.76 0 3.35.61 4.6 1.8l3.43-3.43A11.97 11.97 0 0 0 1.27 6.63l3.99 3.1C6.21 6.88 8.87 4.77 12 4.77z'],
  ] },
  { id: 'github', label: 'login.withGithub', paths: [
    ['currentColor', 'M12 .3a12 12 0 0 0-3.8 23.38c.6.12.83-.26.83-.57L9 21.07c-3.34.72-4.04-1.61-4.04-1.61-.55-1.39-1.34-1.76-1.34-1.76-1.08-.74.09-.73.09-.73 1.2.09 1.84 1.24 1.84 1.24 1.07 1.83 2.8 1.3 3.49 1 .1-.78.42-1.31.76-1.61-2.67-.3-5.47-1.33-5.47-5.93 0-1.31.47-2.38 1.24-3.22-.14-.3-.54-1.52.1-3.18 0 0 1-.32 3.3 1.23a11.5 11.5 0 0 1 6 0c2.28-1.55 3.29-1.23 3.29-1.23.64 1.66.24 2.88.12 3.18a4.65 4.65 0 0 1 1.23 3.22c0 4.61-2.8 5.63-5.48 5.92.42.36.81 1.1.81 2.22l-.01 3.29c0 .31.2.69.82.57A12 12 0 0 0 12 .3'],
  ] },
];

/** "or", then Continue with Google / GitHub (spec 047), on Sign in and Sign up.
 *  Not drawn on a box that is not linked to the website: there it cannot work. */
export function ProviderButtons() {
  const { websiteSignIn } = useAuth();
  const { t, language } = useLanguage();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<StartProblem | null>(null);

  // Coming back with the browser's Back button can restore this page as it was left.
  useEffect(() => {
    const shown = () => setBusy(false);
    window.addEventListener('pageshow', shown);
    return () => window.removeEventListener('pageshow', shown);
  }, []);

  if (!websiteSignIn) return null;

  async function go(provider: Provider) {
    if (busy) return;
    setBusy(true);
    setProblem(null);
    setProblem(await startWebsiteSignIn(provider, language));
    setBusy(false);
  }

  const line = { flex: 1, height: 1, background: 'var(--line)' };
  return (
    <div style={{ display: 'grid', gap: 10, marginTop: 14 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, color: 'var(--tx3)', fontSize: 13 }}>
        <span style={line} />{t('login.or')}<span style={line} />
      </div>
      {PROVIDERS.map((p) => (
        <button
          key={p.id}
          type="button"
          disabled={busy}
          onClick={() => void go(p.id)}
          style={{
            display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 10,
            width: '100%', minHeight: 46, borderRadius: 12, border: '1px solid var(--line)',
            background: 'var(--card)', color: 'var(--tx)', font: 'inherit', fontSize: 14.5, fontWeight: 600,
            cursor: busy ? 'default' : 'pointer', opacity: busy ? 0.6 : 1,
          }}
        >
          <svg viewBox="0 0 24 24" width="19" height="19" aria-hidden="true" focusable="false">
            {p.paths.map(([fill, d]) => <path key={fill} fill={fill} d={d} />)}
          </svg>
          {t(p.label)}
        </button>
      ))}
      {problem && <div role="alert" style={{ fontSize: 13.5, color: 'var(--tx2)' }}>{t(`login.provider.${problem}`)}</div>}
    </div>
  );
}
