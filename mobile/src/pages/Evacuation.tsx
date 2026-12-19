import { useNavigate } from 'react-router-dom';
import { useT } from '@/app/LanguageContext';
import { usePageTitle } from '@/app/PageChrome';
import { useRollCall } from '@/app/useRollCall';
import '@/styles/nursery/rollcall.css';

/** Emergency evacuation: the screen the top bar's red button opens (spec 039,
 *  both roles). Before a roll call it is the console's start confirmation,
 *  and nothing starts until the person taps Start. Once a call runs - from
 *  here or from any other screen - the roll call covers the whole app
 *  (`RollCallOverlay`), so this page has nothing more to draw then. */
export function Evacuation() {
  const t = useT();
  const navigate = useNavigate();
  const { call, known, busy, actionError, pollError, start, clearActionError } = useRollCall();
  usePageTitle(t('v2.rollcall.title'));

  if (!known || call) return null;

  async function confirm() {
    clearActionError();
    await start();
  }

  function cancel() {
    clearActionError();
    navigate(-1);
  }

  return (
    <div className="rcstart">
      <div className="rcstart__card">
        <div className="rcstart__icon" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
            <path d="M13 4a1 1 0 1 0 2 0 1 1 0 0 0-2 0M10 21l2-6 3 3v3M8 12l3-4 3 2 3 1M12 15l-2-3" />
          </svg>
        </div>
        <h2 className="rcstart__title">{t('v2.rollcall.startTitle')}</h2>
        <p className="rcstart__body">{t('v2.rollcall.startBody')}</p>
        {pollError && (
          <div className="rc__warn" role="status">{t('v2.rollcall.pollFailed', { reason: pollError })}</div>
        )}
        {actionError && (
          <div className="rc__error" role="alert">
            {t('v2.rollcall.startFailed', { reason: actionError })}
          </div>
        )}
        <div className="rcstart__row">
          <button type="button" className="rc__btn rc__btn--red rc__btn--big" disabled={busy} onClick={() => void confirm()}>
            {busy ? t('v2.rollcall.starting') : t('v2.rollcall.startYes')}
          </button>
          <button type="button" className="rc__btn rc__btn--big" onClick={cancel}>{t('v2.rollcall.cancel')}</button>
        </div>
      </div>
    </div>
  );
}
