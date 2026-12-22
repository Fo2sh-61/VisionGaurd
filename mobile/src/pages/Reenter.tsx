import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useLanguage } from '@/app/LanguageContext';
import { useInstallWay } from '@/app/install';
import { InstallCard, useInstallOffer } from '@/components/InstallCard';
import { Logo } from '@/components/Logo';
import { Badge, Card, Empty } from '@/components/ui';
import { loadPairing } from '@/services/relay';
import {
  fetchSites, loadWebsiteAccount, openHash, type SiteRow, type WebsiteAccount,
} from '@/services/websiteAccount';

/** Back into the site from the installed app's icon (spec 036, P36-FR-006..008).
 *
 *  Shown by the app served from the website whenever it has no site session:
 *  never paired yet, or the site's 12-hour sign-in ended. It uses the website's
 *  own saved sign-in to fetch a fresh token and the person's site as it is
 *  now (so a new relay address or a removed site is picked up), then hands
 *  both to the existing Open page, exactly as the website's Console page does.
 *  Only when there is no saved website sign-in does it show one Sign in button,
 *  which opens the website's own sign-in dialog here, inside the app. */
type Step =
  | { state: 'opening' }
  | { state: 'signin' }
  | { state: 'again' }
  | { state: 'nosite' }
  | { state: 'unreachable' }
  | { state: 'pick'; rows: SiteRow[] }
  | { state: 'closed'; row: SiteRow };

/** A silent re-entry that comes straight back here (the site took the token
 *  and then refused the session) must not loop: the second time within this
 *  long, it waits for a tap. */
const LOOP_MS = 60_000;
const LAST_KEY = 'vg.reenter.at';

function recentlyTried(): boolean {
  try {
    const at = Number(window.sessionStorage.getItem(LAST_KEY) ?? 0);
    return Date.now() - at < LOOP_MS;
  } catch {
    return false;
  }
}

function noteTry(): void {
  try { window.sessionStorage.setItem(LAST_KEY, String(Date.now())); } catch { /* private window */ }
}

function clock(iso: string | null | undefined, language: string): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const time = d.toLocaleTimeString(language === 'ar' ? 'ar-EG' : 'en-GB', { hour: '2-digit', minute: '2-digit' });
  if (d.toDateString() === new Date().toDateString()) return time;
  return `${d.toLocaleDateString(language === 'ar' ? 'ar-EG' : 'en-GB', { day: 'numeric', month: 'short' })} ${time}`;
}

export function Reenter() {
  const { t, language } = useLanguage();
  const navigate = useNavigate();
  const [step, setStep] = useState<Step>({ state: 'opening' });
  // Reached from the website's "Download for Android" button too: installing is one tap away.
  // Opened by that button (or never offered here before): the card opens by itself.
  const offer = useInstallOffer();
  const installWay = useInstallWay();
  const [installing, setInstalling] = useState(false);
  const account = useRef<WebsiteAccount | null>(null);
  const busy = useRef(false);
  // The person pressed Sign in: what follows is not a silent retry.
  const asked = useRef(false);
  // They came through Sign up: having no site yet is the next step, not a fault.
  const signingUp = useRef(false);

  const enter = useCallback(async (row: SiteRow) => {
    const A = account.current;
    if (!A) return;
    if (row.state !== 'online' || !row.relay_url || !row.fingerprint) {
      setStep({ state: 'closed', row });
      return;
    }
    const token = await A.freshToken();
    if (!token) { setStep({ state: 'signin' }); return; }
    noteTry();
    // The existing Open page pairs, checks the site's identity and signs in.
    navigate({ pathname: '/open', hash: openHash(row, token) }, { replace: true });
  }, [navigate]);

  const go = useCallback(async (silent: boolean) => {
    const A = account.current;
    if (!A || busy.current) return;
    if (!A.person()) { setStep({ state: 'signin' }); return; }
    if (silent && recentlyTried()) { setStep({ state: 'again' }); return; }
    busy.current = true;
    setStep({ state: 'opening' });
    try {
      if (!A.claims().allowed) { setStep({ state: 'nosite' }); return; }
      const rows = await fetchSites(A);
      if (!rows.length) { setStep({ state: 'nosite' }); return; }
      // The owner opens every site: the one this app last opened, else the only one, else a choice.
      const fp = loadPairing()?.fp;
      const row = rows.length === 1 ? rows[0] : rows.find((r) => r.fingerprint === fp);
      if (!row) { setStep({ state: 'pick', rows }); return; }
      await enter(row);
    } catch (error) {
      const status = (error as { status?: number }).status;
      setStep(status === 401 || status === 403 ? { state: 'signin' } : { state: 'unreachable' });
    } finally {
      busy.current = false;
    }
  }, [enter]);

  useEffect(() => {
    let live = true;
    loadWebsiteAccount()
      .then(async (A) => {
        if (!live) return;
        account.current = A;
        await A.init();
        // Fires now with the saved sign-in, and again after the dialog signs in.
        A.onChange(() => { if (live) void go(!asked.current); });
      })
      .catch(() => { if (live) setStep({ state: 'unreachable' }); });
    return () => { live = false; };
  }, [go]);

  const siteName = (row: SiteRow) => row.name || row.site_id;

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
          {step.state === 'opening' && (
            <div role="status" aria-live="polite"><Empty>{t('v2.phone.reenterOpening')}</Empty></div>
          )}

          {(step.state === 'signin' || step.state === 'again') && (
            <div className="stack">
              <div style={{ fontWeight: 700, fontSize: 18 }}>{t('v2.phone.reenterTitle')}</div>
              <div style={{ fontSize: 14, color: 'var(--tx2)', lineHeight: 1.5 }}>{t('v2.phone.reenterBody')}</div>
              <button
                type="button"
                className="btn btn--block"
                onClick={() => {
                  if (step.state === 'again' && account.current?.person()) void go(false);
                  else { asked.current = true; signingUp.current = false; void account.current?.openDialog('in'); }
                }}
              >
                {t('v2.phone.reenterButton')}
              </button>
              <button
                type="button"
                className="linkbtn"
                onClick={() => { asked.current = true; signingUp.current = true; void account.current?.openDialog('up'); }}
              >
                {t('signup.link')}
              </button>
              <div style={{ fontSize: 12.5, color: 'var(--tx3)', textAlign: 'center' }}>{t('v2.phone.reenterWays')}</div>
            </div>
          )}

          {step.state === 'nosite' && (
            signingUp.current
              ? <div role="status" style={{ fontSize: 15, lineHeight: 1.5 }}>{t('signup.done')}</div>
              : (
                <div className="stack" role="alert">
                  <Badge tone="bad" glyph="✕">{t('v2.phone.reenterNoSite')}</Badge>
                </div>
              )
          )}

          {step.state === 'closed' && (
            <div className="stack" role="alert">
              <Badge tone="warn" glyph="!">
                {step.row.state === 'offline'
                  ? (step.row.since
                    ? t('v2.phone.reenterOffline', { site: siteName(step.row), time: clock(step.row.since, language) })
                    : t('v2.phone.reenterOfflineNoTime', { site: siteName(step.row) }))
                  : step.row.state === 'online'
                    ? t('v2.phone.reenterNoRelay', { site: siteName(step.row) })
                    : t('v2.phone.reenterNever', { site: siteName(step.row) })}
              </Badge>
              <button type="button" className="btn btn--block" onClick={() => void go(false)}>
                {t('v2.phone.reenterTryAgain')}
              </button>
            </div>
          )}

          {step.state === 'unreachable' && (
            <div className="stack" role="alert">
              <Badge tone="warn" glyph="!">{t('v2.phone.reenterUnreachable')}</Badge>
              <button type="button" className="btn btn--block" onClick={() => window.location.reload()}>
                {t('v2.phone.reenterTryAgain')}
              </button>
            </div>
          )}

          {step.state === 'pick' && (
            <div className="stack">
              <div style={{ fontWeight: 700, fontSize: 17 }}>{t('v2.phone.reenterPick')}</div>
              {step.rows.map((row) => (
                <button key={row.site_id} type="button" className="btn btn--block" onClick={() => void enter(row)}>
                  {siteName(row)}
                </button>
              ))}
            </div>
          )}
        </Card>

        {installWay && step.state !== 'opening' && (
          <button type="button" className="btn btn--block" style={{ marginTop: 14, background: 'var(--card)', color: 'var(--tx)', border: '1px solid var(--line)' }} onClick={() => setInstalling(true)}>
            {t('v2.phone.installRow')}
          </button>
        )}
      </div>
      {installWay && (installing || offer.open) && (
        <InstallCard way={installWay} onClose={() => { setInstalling(false); offer.close(); }} />
      )}
    </div>
  );
}
