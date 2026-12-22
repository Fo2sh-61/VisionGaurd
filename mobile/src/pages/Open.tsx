import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { startPage } from '@/app/devicePrefs';
import { useAuth } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { Logo } from '@/components/Logo';
import { Badge, Card, Empty } from '@/components/ui';
import { ApiError } from '@/services/http';
import { parseOpenHash, type OpenRequest } from '@/services/format';
import { claimWebsiteSignIn } from '@/services/websiteSignIn';
import { IdentityMismatch, hello, savePairing } from '@/services/relay';
import { servedFromWebsite } from '@/services/websiteAccount';

/** Where this page is.
 *
 *  `refused` carries the site's own words, shown exactly as sent. `mismatch`
 *  and `offline` stay apart on purpose, as on the pairing page: an address
 *  answering as somebody else is not an outage. */
type Step =
  | { state: 'opening' }
  | { state: 'bad-link' }
  | { state: 'not-mine' }
  | { state: 'refused'; words: string }
  | { state: 'mismatch' }
  | { state: 'offline' }
  | { state: 'failed'; message: string };

/** What the address carried, kept here once it has been taken out of the
 *  address bar. Held in memory only, and only for this page's life: React may
 *  build the page twice in development, and the second time the address is
 *  already clean. */
let taken: OpenRequest | null | undefined;

/** Read the link and the token (or ticket), then remove them from the address
 *  bar and the history entry at once, before anything is sent (spec 033, 035).
 *  They are short lived, but there is no reason for them to stay in a
 *  bookmark, a screenshot of the address or a shared screen. Never logged. */
function takeRequest(): OpenRequest | null {
  const { hash, pathname, search } = window.location;
  if (hash.startsWith('#/open')) {
    taken = parseOpenHash(hash);
    window.history.replaceState(null, '', pathname + search);
  }
  return taken ?? null;
}

/** Open a site from the website (spec 033).
 *
 *  Address: `.../console/#/open?link=<site link>&token=<access token>` (a
 *  spec-033 `&ticket=<t>` still works). Pairs with the
 *  site exactly as the pairing page does (fingerprint checked twice, nothing
 *  saved on a mismatch), then sends the token through the sealed relay and
 *  signs in the way the sign-in page does. Never a blank page: it says it is
 *  opening, or says why it could not. */
export function Open() {
  const { t } = useLanguage();
  const { signInWithWebsite } = useAuth();
  const navigate = useNavigate();
  const [request] = useState(takeRequest);
  const [step, setStep] = useState<Step>(request ? { state: 'opening' } : { state: 'bad-link' });
  // The credential is sent once; React must not run this twice.
  const started = useRef(false);

  const run = useCallback(async (open: OpenRequest) => {
    setStep({ state: 'opening' });
    try {
      if ('box' in open) {
        // Only the sign-in this tab started: a link somebody sent would
        // otherwise sign this screen in as them.
        if (!claimWebsiteSignIn(open.box)) { setStep({ state: 'not-mine' }); return; }
      } else {
        await hello(open.pairing);
        savePairing(open.pairing);
      }
      const credential = 'token' in open ? { token: open.token } : { ticket: open.ticket };
      const refused = await signInWithWebsite(credential);
      if (refused !== null) {
        setStep({ state: 'refused', words: refused });
        return;
      }
      taken = undefined;
      navigate(startPage(), { replace: true });
    } catch (error) {
      if (error instanceof IdentityMismatch) setStep({ state: 'mismatch' });
      else if (error instanceof ApiError && error.identityMismatch) setStep({ state: 'mismatch' });
      else if (error instanceof ApiError && error.offline) setStep({ state: 'offline' });
      else if (error instanceof ApiError || error instanceof Error) {
        // Refused by the site's own rules (for example too many tries): its
        // words, not ours.
        setStep(error.message ? { state: 'failed', message: error.message } : { state: 'offline' });
      } else setStep({ state: 'offline' });
    }
  }, [navigate, signInWithWebsite]);

  useEffect(() => {
    if (!request || started.current) return;
    started.current = true;
    void run(request);
  }, [request, run]);

  const fromHere = request !== null && 'box' in request;
  const toSignIn = (
    <button type="button" className="linkbtn" style={{ alignSelf: 'flex-start' }} onClick={() => navigate('/login', { replace: true })}>
      {t('forgot.back')}
    </button>
  );
  const again = fromHere ? toSignIn : (
    <div style={{ fontSize: 13.5 }}>{t('v2.open.back')}</div>
  );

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
          <div style={{ fontWeight: 700, fontSize: 17, marginBottom: 10 }}>{t('v2.open.title')}</div>

          {step.state === 'opening' && (
            <div role="status" aria-live="polite">
              <Empty>{t('v2.open.opening')}</Empty>
              <div style={{ fontSize: 13, color: 'var(--tx2)', textAlign: 'center' }}>{t('v2.open.openingBody')}</div>
            </div>
          )}

          {step.state === 'refused' && (
            <div className="stack" role="alert">
              <Badge tone="bad" glyph="✕">{t('v2.open.refusedTitle')}</Badge>
              <div style={{ fontSize: 14, fontWeight: 600 }}>{step.words}</div>
              {again}
            </div>
          )}

          {step.state === 'bad-link' && (
            <div className="stack" role="alert">
              <Badge tone="warn" glyph="!">{t('v2.open.badLinkTitle')}</Badge>
              <div style={{ fontSize: 13.5 }}>{t('v2.open.badLinkBody')}</div>
            </div>
          )}

          {step.state === 'not-mine' && (
            <div className="stack" role="alert">
              <div style={{ fontSize: 14, fontWeight: 600 }}>{t('login.provider.expired')}</div>
              {toSignIn}
            </div>
          )}

          {step.state === 'mismatch' && (
            <div className="stack" role="alert">
              <Badge tone="bad" glyph="✕">{t('v2.remote.mismatch')}</Badge>
              <div style={{ fontSize: 13.5 }}>{t('v2.remote.mismatchBody')}</div>
            </div>
          )}

          {step.state === 'offline' && (
            <div className="stack" role="alert">
              <Badge tone="warn" glyph="!">{t('v2.open.offlineTitle')}</Badge>
              <div style={{ fontSize: 13.5 }}>{t(fromHere ? 'forgot.offline' : 'v2.open.offlineBody')}</div>
              {fromHere && toSignIn}
              {/* Spec 036: the installed app starts over, which asks the website
                  for the site's current address. */}
              {servedFromWebsite() && (
                <button type="button" className="btn btn--block" onClick={() => window.location.replace(import.meta.env.BASE_URL)}>
                  {t('v2.phone.reenterTryAgain')}
                </button>
              )}
            </div>
          )}

          {step.state === 'failed' && (
            <div className="stack" role="alert">
              <Badge tone="warn" glyph="!">{t('v2.open.refusedTitle')}</Badge>
              <div style={{ fontSize: 14, fontWeight: 600 }}>{step.message}</div>
              {again}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
