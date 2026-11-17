import { useEffect, useRef, useState } from 'react';
import { activateLicence } from '@/services/api';
import type { LicenceActivation } from '@/services/wire';
import { useLanguage } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { activationDone, activationOk, activationRefusal, keyReady } from '@/app/licenceWords';
import { Sheet } from './Sheet';

/** Paste a licence key, on a phone (spec 030, P14-FR-907; the console's
 *  spec 029 activation dialog as a bottom sheet).
 *
 *  The key is long and arrives by email or WhatsApp, so the field takes it
 *  whole - spaces, dashes and line breaks included; the engine tidies it.
 *  Nothing is decided here: the sheet shows exactly what the engine answered,
 *  in the shared words (`licenceWords`). Administrators only; the server
 *  refuses anyone else. On success the licence in context changes at once, so
 *  the chip, the Tools tags and the banner follow without a reload. */
export function ActivationSheet({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t, language } = useLanguage();
  const { licence, activated } = useLicence();
  const [key, setKey] = useState('');
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<LicenceActivation | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);

  // Only OPENING the sheet resets it - never the licence poll re-rendering
  // the page underneath (the console's rule).
  useEffect(() => {
    if (!open) return;
    setKey('');
    setAnswer(null);
    setFailed(null);
    setBusy(false);
  }, [open]);

  const serial = licence?.serial ?? null;
  const ready = keyReady(key) && !busy;
  const done = answer && activationDone(answer);
  const error = answer && !done ? activationRefusal(answer, licence, t, language) : null;
  const ok = answer && done ? activationOk(answer, t) : null;

  const submit = () => {
    if (!ready) return;
    setBusy(true);
    setFailed(null);
    activateLicence(key)
      .then((next) => {
        setAnswer(next);
        activated(next);
      })
      .catch((err: Error) => setFailed(err.message))
      .finally(() => setBusy(false));
  };

  return (
    <Sheet open={open} title={t('v2.licence.actTitle')} onClose={onClose}>
      {ok ? (
        <div className="keysheet__ok" role="status">
          <span className="keysheet__tick" aria-hidden="true">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
          </span>
          <div className="keysheet__okTitle">{ok.title}</div>
          {ok.sub && <div className="keysheet__okSub">{ok.sub}</div>}
          <button type="button" className="lic-btn lic-btn--dark" style={{ minWidth: 140, minHeight: 46 }} onClick={onClose}>
            {t('v2.licence.actDone')}
          </button>
        </div>
      ) : (
        <div className="keysheet">
          <div className="keysheet__lead">
            {serial
              ? <>{t('v2.licence.actLead')} <bdi dir="ltr" className="mono">{serial}</bdi></>
              : t('v2.licence.actNoSerial')}
          </div>
          <textarea
            ref={field}
            className={`keysheet__key${error || failed ? ' keysheet__key--bad' : ''}`}
            dir="ltr"
            rows={4}
            spellCheck={false}
            autoComplete="off"
            autoCapitalize="characters"
            aria-label={t('v2.licence.actField')}
            placeholder={t('v2.licence.actPlaceholder')}
            value={key}
            onChange={(e) => {
              setKey(e.target.value);
              setAnswer(null);
              setFailed(null);
            }}
          />
          {busy && (
            <div className="keysheet__checking">
              <span aria-hidden="true" className="vg-orb vg-orb-busy vg-orb-live" style={{ width: 18, height: 18 }} />
              {t('v2.licence.actChecking')}
            </div>
          )}
          {(error || failed) && (
            <div className="keysheet__error" role="alert">
              ● {error ?? t('v2.licence.actFailed', { reason: failed ?? '' })}
            </div>
          )}
          <div className="keysheet__buttons">
            <button type="button" className="lic-btn" onClick={onClose}>{t('v2.licence.actCancel')}</button>
            <button type="button" className="lic-btn lic-btn--dark" disabled={!ready} onClick={submit}>
              {t('v2.licence.actActivate')}
            </button>
          </div>
        </div>
      )}
    </Sheet>
  );
}
