import { useCallback, useEffect, useState } from 'react';
import { useLanguage } from '@/app/LanguageContext';
import { Logo } from '@/components/Logo';
import { Badge, Card, Empty } from '@/components/ui';
import {
  IdentityMismatch, forgetPairing, hello, loadPairing, parsePairHash, savePairing,
  type Pairing,
} from '@/services/relay';

/** What the page knows about the site named by the link.
 *
 *  `mismatch` and `unreachable` are separate states on purpose: an address
 *  that answers as somebody else is not an outage, and an outage says nothing
 *  about who the site is. */
type Check =
  | { state: 'none' }
  | { state: 'bad-link' }
  | { state: 'checking' }
  | { state: 'paired'; pairing: Pairing }
  | { state: 'mismatch' }
  | { state: 'unreachable' };

/** Where the app lives: `/`, `/app/` or `/console/` (the Vite base). */
const home = () => import.meta.env.BASE_URL;

/** Pair this app with a site (spec 020).
 *
 *  Opened from the link an administrator shares, `...#site=<relay>&fp=<fingerprint>`.
 *  Nothing is saved until the relay has proved, twice, that it is the site the
 *  fingerprint names. Renders outside the signed-in shell: there is no session
 *  yet, and a session is not what this page is about. */
export function Pair() {
  const { t } = useLanguage();
  const [link] = useState(() => (window.location.hash ? parsePairHash(window.location.hash) : null));
  const [saved, setSaved] = useState<Pairing | null>(loadPairing);
  const [check, setCheck] = useState<Check>(() => (
    link ? { state: 'checking' } : window.location.hash.includes('site=') ? { state: 'bad-link' } : { state: 'none' }
  ));
  const [forgotten, setForgotten] = useState(false);

  const verify = useCallback(async () => {
    if (!link) return;
    setCheck({ state: 'checking' });
    try {
      await hello(link);
      savePairing(link);
      setSaved(link);
      setForgotten(false);
      // The fingerprint is not a secret, but there is no reason to keep the
      // link in the address bar, history and bookmarks once it has been used.
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
      setCheck({ state: 'paired', pairing: link });
    } catch (error) {
      setCheck({ state: error instanceof IdentityMismatch ? 'mismatch' : 'unreachable' });
    }
  }, [link]);

  useEffect(() => { void verify(); }, [verify]);

  function forget() {
    forgetPairing();
    setSaved(null);
    setForgotten(true);
    setCheck({ state: 'none' });
  }

  return (
    <div style={{
      minHeight: '100dvh', display: 'flex', flexDirection: 'column', justifyContent: 'center',
      padding: 16, background: 'var(--bg)',
    }}>
      <div style={{ width: '100%', maxWidth: 460, margin: '0 auto' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, justifyContent: 'center', marginBottom: 20 }}>
          <Logo size={36} />
          <div style={{ fontWeight: 800, fontSize: 20, letterSpacing: '-.02em' }}>VisionGuard</div>
        </div>

        <Card>
          {/* Not `PageHeader`: on the phone it hides the title, because the
              shell's back header draws it, and Pair has no shell. */}
          <div style={{ fontWeight: 700, fontSize: 17 }}>{t('v2.remote.pairTitle')}</div>
          <p style={{ fontSize: 13.5, color: 'var(--tx2)', margin: '4px 0 14px' }}>{t('v2.remote.pairLead')}</p>

          {check.state === 'checking' && <Empty>{t('v2.remote.pairChecking')}</Empty>}

          {check.state === 'paired' && (
            <div className="stack">
              <Badge tone="good" glyph="✓">{t('v2.remote.pairDone')}</Badge>
              <div style={{ fontSize: 13.5 }}>{t('v2.remote.pairDoneBody', { relay: check.pairing.relay })}</div>
              <Fingerprint label={t('v2.remote.fingerprint')} value={check.pairing.fp} />
            </div>
          )}

          {check.state === 'mismatch' && (
            <div className="stack" role="alert">
              <Badge tone="bad" glyph="✕">{t('v2.remote.mismatch')}</Badge>
              <div style={{ fontSize: 13.5 }}>{t('v2.remote.mismatchBody')}</div>
            </div>
          )}

          {check.state === 'unreachable' && (
            <div className="stack" role="alert">
              <Badge tone="warn" glyph="!">{t('v2.remote.unreachable')}</Badge>
              <div style={{ fontSize: 13.5 }}>{t('v2.remote.unreachableBody')}</div>
              <div>
                <button type="button" className="chip-btn chip-btn--on" onClick={() => void verify()}>
                  {t('v2.remote.retry')}
                </button>
              </div>
            </div>
          )}

          {check.state === 'bad-link' && (
            <div className="stack" role="alert">
              <Badge tone="warn" glyph="!">{t('v2.remote.badLink')}</Badge>
              <div style={{ fontSize: 13.5 }}>{t('v2.remote.badLinkBody')}</div>
            </div>
          )}

          {check.state === 'none' && !saved && (
            <Empty>{forgotten ? t('v2.remote.forgotten') : t('v2.remote.notPaired')}</Empty>
          )}

          {saved && check.state !== 'paired' && check.state !== 'checking' && (
            <div className="stack" style={{ marginTop: 12 }}>
              <div style={{ fontSize: 13.5 }}>{t('v2.remote.pairedNow', { relay: saved.relay })}</div>
              <Fingerprint label={t('v2.remote.fingerprint')} value={saved.fp} />
            </div>
          )}

          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginTop: 16 }}>
            {saved && check.state !== 'checking' && (
              <button
                type="button"
                className="chip-btn chip-btn--on"
                onClick={() => window.location.replace(home())}
              >
                {t('v2.remote.continue')}
              </button>
            )}
            {saved && (
              <button type="button" className="linkbtn" onClick={forget}>
                {t('v2.remote.forget')}
              </button>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}

function Fingerprint({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div style={{ fontSize: 12, color: 'var(--tx3)' }}>{label}</div>
      <div dir="ltr" style={{ fontFamily: 'ui-monospace, Consolas, monospace', fontSize: 13, wordBreak: 'break-all' }}>
        {value}
      </div>
    </div>
  );
}
