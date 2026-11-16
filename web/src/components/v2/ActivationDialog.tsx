/** Paste a licence key (spec 029, P14-FR-820/821).
 *
 *  Opened from the Plan page, a locked page and the account menu. The key is
 *  long and travels by email or WhatsApp, so the field takes it whole —
 *  spaces, dashes and line breaks included; the engine tidies it. Nothing is
 *  decided here: the dialog shows exactly what the engine answered, in words.
 *  Administrators only; the server refuses anyone else. */

import { useEffect, useRef, useState } from 'react';
import { activateLicence } from '@/services/api';
import { formatDayMonthYear } from '@/services/format';
import type { LicenceActivation } from '@/services/wire';
import { useLanguage } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';

interface Props {
  open: boolean;
  onClose: () => void;
}

export function ActivationDialog({ open, onClose }: Props) {
  const { t, language } = useLanguage();
  const { licence, activated } = useLicence();
  const [key, setKey] = useState('');
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<LicenceActivation | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  // Callers pass `onClose` inline, so it is a new function on every render of
  // theirs — and the licence poll re-renders them every 30 s. Read it through
  // a ref, so only OPENING the dialog resets it: never a pasted key, never
  // the success view.
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  useEffect(() => {
    if (!open) return;
    setKey('');
    setAnswer(null);
    setFailed(null);
    setBusy(false);
    const id = window.setTimeout(() => field.current?.focus(), 0);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') closeRef.current();
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.clearTimeout(id);
      window.removeEventListener('keydown', onKey);
    };
  }, [open]);

  if (!open) return null;

  const serial = licence?.serial ?? null;
  const date = (iso?: string | null) => (iso ? formatDayMonthYear(iso, language) : '');
  const ready = key.trim().length >= 20 && !busy;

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

  const done = answer && (answer.outcome === 'activated' || answer.outcome === 'unchanged');
  const error = answer && !done ? refusal(answer) : null;

  function refusal(a: LicenceActivation): string {
    switch (a.outcome) {
      case 'damaged':
        return t('v2.licence.actDamaged');
      case 'other_box':
        return t('v2.licence.actOther', { b: a.otherSerial ?? '?', s: serial ?? '?' });
      case 'past_date':
        return t('v2.licence.actPast', { d: date(a.validUntil) });
      case 'does_not_fit':
        return a.kind === 'renew' && licence?.plan !== 'pro'
          ? t('v2.licence.actRenewOnFree')
          : t('v2.licence.actEarlier', { d: date(a.validUntil) });
      case 'no_serial':
        return t('v2.licence.actNoSerial');
      default:
        return '';
    }
  }

  return (
    <>
      <div className="lic-backdrop" onClick={onClose} />
      <div className="lic-dialog" role="dialog" aria-modal="true" aria-labelledby="lic-dialog-title">
        {done ? (
          <div className="lic-dialog__ok">
            <span className="lic-dialog__tick" aria-hidden="true">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
            </span>
            <div id="lic-dialog-title" className="lic-dialog__okTitle">
              {answer.outcome === 'unchanged'
                ? t('v2.licence.actUnchanged')
                : answer.kind === 'renew'
                  ? t('v2.licence.actOkRenew', { d: date(answer.validUntil) })
                  : t('v2.licence.actOkPro', { d: date(answer.validUntil) })}
            </div>
            {answer.outcome === 'activated' && (
              <div className="lic-dialog__okSub">{t('v2.licence.actOkSub')}</div>
            )}
            <button type="button" className="lic-btn lic-btn--dark" onClick={onClose}>
              {t('v2.licence.actDone')}
            </button>
          </div>
        ) : (
          <>
            <div className="lic-dialog__head">
              <div>
                <div id="lic-dialog-title" className="lic-dialog__title">{t('v2.licence.actTitle')}</div>
                <div className="lic-dialog__lead">
                  {serial
                    ? <>{t('v2.licence.actLead')} <bdi dir="ltr">{serial}</bdi></>
                    : t('v2.licence.actNoSerial')}
                </div>
              </div>
              <button type="button" className="lic-dialog__x" aria-label={t('v2.licence.actCancel')} onClick={onClose}>✕</button>
            </div>
            <textarea
              ref={field}
              className={`lic-dialog__key${error || failed ? ' lic-dialog__key--bad' : ''}`}
              dir="ltr"
              rows={4}
              spellCheck={false}
              autoComplete="off"
              aria-label={t('v2.licence.actField')}
              placeholder={t('v2.licence.actPlaceholder')}
              value={key}
              onChange={(e) => {
                setKey(e.target.value);
                setAnswer(null);
                setFailed(null);
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) submit();
              }}
            />
            {busy && <div className="lic-dialog__checking">{t('v2.licence.actChecking')}</div>}
            {(error || failed) && (
              <div className="lic-dialog__error" role="alert">
                ● {error ?? t('v2.licence.actFailed', { reason: failed ?? '' })}
              </div>
            )}
            <div className="lic-dialog__buttons">
              <button type="button" className="lic-btn" onClick={onClose}>{t('v2.licence.actCancel')}</button>
              <button type="button" className="lic-btn lic-btn--dark" disabled={!ready} onClick={submit}>
                {t('v2.licence.actActivate')}
              </button>
            </div>
          </>
        )}
      </div>
    </>
  );
}
