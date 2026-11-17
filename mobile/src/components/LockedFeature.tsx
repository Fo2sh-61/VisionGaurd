import { useState, type ReactNode } from 'react';
import { Navigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { LOCKED_FEATURES, requestKeyLinks } from '@/app/licenceWords';
import { useSiteName } from '@/app/SiteContext';
import { formatDayMonthYear } from '@/services/format';
import { ActivationSheet } from './ActivationSheet';

/** Where a feature the plan does not run is explained, on the phone (spec 030,
 *  P14-FR-906; the console's spec 029 `FeatureGate`, drawn for a phone).
 *
 *  `FeatureGate` wraps a route:
 *    - included, or unknown (the engine did not answer): the page, untouched.
 *    - paused: a notice above the page, which still renders - its history stays
 *      readable and its setup is kept (the console's behaviour, not the
 *      design's full replacing page).
 *    - not in the plan: an administrator reads what the feature does, in text
 *      only; IT is sent home.
 *  The server decides what any account may do; this only decides what is drawn. */

/** "Request a key": three links, filled in by the shared `requestKeyLinks`.
 *  Nothing is sent from the phone; the phone's own mail, WhatsApp and dialler
 *  open with the serial, plan and site name already in. */
export function RequestKey({ feature }: { feature?: string }) {
  const { t } = useLanguage();
  const { licence } = useLicence();
  const siteName = useSiteName();
  const links = requestKeyLinks(licence, siteName, t, feature);

  return (
    <div className="plan__request">
      <span className="plan__requestlead">{t('v2.licence.planRequestLead')}</span>
      <div className="plan__requestbtns">
        <a className="lic-btn" href={links.mail}>{t('v2.licence.planEmail')}</a>
        <a className="lic-btn" href={links.whatsapp} target="_blank" rel="noreferrer">{t('v2.licence.planWhatsapp')}</a>
        <a className="lic-btn" href={links.tel}>{t('v2.licence.planCall')}</a>
      </div>
      <span className="plan__phone"><span className="ltr">{links.phoneShown}</span></span>
    </div>
  );
}

export function FeatureGate({ feature, children }: { feature: string; children: ReactNode }) {
  const { language, t } = useLanguage();
  const { role } = useAccount();
  const { licence, status } = useLicence();
  const [entering, setEntering] = useState(false);
  const state = status(feature);
  const isAdmin = role === 'admin';
  const info = LOCKED_FEATURES[feature];
  // One sheet at the same place in every branch, so it stays open with its
  // "Pro is on until ..." when the key swaps the locked page for the feature.
  const sheet = isAdmin ? <ActivationSheet open={entering} onClose={() => setEntering(false)} /> : null;
  const frame = (body: ReactNode) => <>{body}{sheet}</>;

  if (state === 'included' || state === 'unknown' || !licence || !info) {
    return frame(children);
  }

  if (state === 'paused') {
    const d = licence.validUntil ? formatDayMonthYear(licence.validUntil, language) : '';
    const g = licence.graceUntil ? formatDayMonthYear(licence.graceUntil, language) : '';
    return frame(
      <>
        <div className="lk-notice" role="status">
          <span>
            {d && g ? t('v2.licence.lkPausedLead', { d, g }) : t('v2.licence.lkPausedLeadNoDate')}
            {isAdmin && ` ${t('v2.licence.lkPausedAdmin')}`}
            {!isAdmin && ` ${t('v2.licence.bnItTail')}`}
          </span>
          {isAdmin && (
            <button type="button" className="lic-btn lic-btn--dark" onClick={() => setEntering(true)}>
              {t('v2.licence.planEnter')}
            </button>
          )}
        </div>
        {children}
      </>,
    );
  }

  // Not in the plan: IT never sees buying, and has nothing to read here.
  if (!isAdmin) return <Navigate to="/" replace />;

  return frame(
    <div className="lk">
      <span className="lk__tag">{t('v2.licence.lkNotIn')}</span>
      <div>
        <div className="lk__h">{t('v2.licence.lkWhatT')}</div>
        <div className="lk__does">{t(info.does)}</div>
      </div>
      <div>
        <div className="lk__h">{t('v2.licence.lkGetT')}</div>
        <ul className="lk__list">
          {info.gets.map((key) => <li key={key}>{t(key)}</li>)}
        </ul>
      </div>
      <button type="button" className="lic-btn lic-btn--dark" style={{ minHeight: 46 }} onClick={() => setEntering(true)}>
        {t('v2.licence.planEnter')}
      </button>
      <RequestKey feature={feature} />
    </div>,
  );
}
