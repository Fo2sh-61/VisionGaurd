import { useEffect, useRef, useState } from 'react';
import { useLanguage } from '@/app/LanguageContext';
import { useRollCall } from '@/app/useRollCall';

/** The header button that starts an emergency roll call (spec 038, slice 4).
 *  Both roles see it. One press only asks; nothing starts until the person
 *  confirms. While a call runs the overlay covers the screen, so the button
 *  is not drawn then. */
export function RollCallStartButton() {
  const { t } = useLanguage();
  const { call, known, busy, actionError, start, clearActionError, startRequests } = useRollCall();
  const [asking, setAsking] = useState(false);
  const yes = useRef<HTMLButtonElement>(null);

  // Ctrl K's "Start roll call" asks for this same confirm; it never starts one.
  // Requests made before this button was drawn are not replayed.
  const seen = useRef(startRequests);
  useEffect(() => {
    if (startRequests === seen.current) return;
    seen.current = startRequests;
    if (known && !call) { clearActionError(); setAsking(true); }
  }, [startRequests, known, call, clearActionError]);

  useEffect(() => {
    if (!asking) return;
    yes.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setAsking(false); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [asking]);

  // A call that appears while the dialog is up closes it, so it cannot come
  // back by itself when that call ends.
  useEffect(() => {
    if (call) { setAsking(false); clearActionError(); }
  }, [call, clearActionError]);

  if (!known || call) return null;

  function close() { setAsking(false); clearActionError(); }

  async function confirm() {
    if (await start()) setAsking(false);
  }

  return (
    <>
      <button
        type="button"
        className="rcbtn"
        title={t('v2.rollcall.buttonTip')}
        onClick={() => { clearActionError(); setAsking(true); }}
      >
        <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="14" cy="4.5" r="1.8" />
          <path d="M9 21l2.5-6 3 2.5V21M11.5 15l-1.2-5.5 4.2-1 2.2 3.5 3 .5M10.3 9.5L7 11.5" />
        </svg>
        <span>{t('v2.rollcall.button')}</span>
      </button>

      {asking && (
        <>
          <div className="rcask__back" onClick={close} />
          <div className="rcask" role="alertdialog" aria-modal="true" aria-label={t('v2.rollcall.startTitle')}>
            <div className="rcask__title">{t('v2.rollcall.startTitle')}</div>
            <p className="rcask__body">{t('v2.rollcall.startBody')}</p>
            {actionError && (
              <div className="rc__error" role="alert">
                {t('v2.rollcall.startFailed', { reason: actionError })}
              </div>
            )}
            <div className="rcask__row">
              <button ref={yes} type="button" className="rc__btn rc__btn--red" disabled={busy} onClick={() => void confirm()}>
                {busy ? t('v2.rollcall.starting') : t('v2.rollcall.startYes')}
              </button>
              <button type="button" className="rc__btn" onClick={close}>{t('v2.rollcall.cancel')}</button>
            </div>
          </div>
        </>
      )}
    </>
  );
}
