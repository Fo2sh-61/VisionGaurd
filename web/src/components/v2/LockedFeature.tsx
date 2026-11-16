import { useState, type ReactNode } from 'react';
import { Navigate } from 'react-router-dom';
import { useAccount } from '@/app/AuthContext';
import { useLanguage } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { useSiteName } from '@/app/SiteContext';
import { formatDayMonthYear } from '@/services/format';
import type { MessageKey } from '@/i18n/keys';
import { ActivationDialog } from './ActivationDialog';
import { PageHead } from './PageHead';

/** Where a feature the plan does not run is explained (spec 029, P14-FR-810..812).
 *
 *  `FeatureGate` wraps a route:
 *    - included, or unknown (the engine did not answer): the page, untouched.
 *    - paused: a notice above the page, which still renders - its history stays
 *      readable and its setup is kept.
 *    - not in the plan: an administrator reads what the feature does, in text
 *      only (there is no clip to show); IT is sent home.
 *  The server decides what any account may do; this only decides what is drawn. */

/** Sales contacts (owner, 16 Nov 2026). No office hours: nobody confirmed them. */
const SALES_EMAIL = 'sales@vision-guard.org';
const SALES_PHONE_DIGITS = '201002535081';
const SALES_PHONE_SHOWN = '+20 100 253 5081';

const FEATURES: Record<string, {
  name: MessageKey; does: MessageKey; gets: MessageKey[];
}> = {
  vehicles: {
    name: 'v2.licence.featVehicles', does: 'v2.licence.lkVehiclesDoes',
    gets: ['v2.licence.lkVehiclesGet1', 'v2.licence.lkVehiclesGet2', 'v2.licence.lkVehiclesGet3', 'v2.licence.lkVehiclesGet4'],
  },
  stations: {
    name: 'v2.licence.featStations', does: 'v2.licence.lkStationsDoes',
    gets: ['v2.licence.lkStationsGet1', 'v2.licence.lkStationsGet2', 'v2.licence.lkStationsGet3', 'v2.licence.lkStationsGet4'],
  },
};

/** "Request a key": an email to sales with the serial, plan and site name
 *  filled in, and the two other ways to reach them. Nothing is sent from here. */
export function RequestKey({ feature }: { feature?: string }) {
  const { t } = useLanguage();
  const { licence } = useLicence();
  const siteName = useSiteName();
  const serial = licence?.serial ?? null;
  // An ended Pro licence is not "Pro" any more — say so in the email too.
  const plan = !licence ? ''
    : licence.plan !== 'pro' ? t('v2.licence.free')
      : licence.state === 'expired' ? t('v2.licence.proEnded') : t('v2.licence.pro');
  const featureName = feature && FEATURES[feature] ? t(FEATURES[feature].name) : null;

  const serialPart = serial ? ` · S/N ${serial}` : '';
  const subject = `${t('v2.licence.mailSubject')}${serialPart}`;
  const lines = [
    featureName ? t('v2.licence.mailBodyFeature', { f: featureName }) : t('v2.licence.mailBody'),
    plan ? t('v2.licence.mailPlan', { plan }) : '',
  ].filter(Boolean);
  const body = `${lines.join('\n')}\n\n${siteName}${serialPart}`.trim();
  const mail = `mailto:${SALES_EMAIL}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  const wa = `https://wa.me/${SALES_PHONE_DIGITS}?text=${encodeURIComponent(`${subject}\n${lines.join('\n')}`)}`;

  return (
    <div className="plan__request">
      <span>{t('v2.licence.planRequestLead')}</span>
      <a href={mail}>{t('v2.licence.planEmail')}</a>
      <a href={wa} target="_blank" rel="noreferrer">{t('v2.licence.planWhatsapp')}</a>
      <a href={`tel:+${SALES_PHONE_DIGITS}`}>
        {t('v2.licence.planCall')} <span className="plan__ltr">{SALES_PHONE_SHOWN}</span>
      </a>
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
  const info = FEATURES[feature];
  // One dialog for every branch below, so it stays on screen when a key is
  // accepted: the feature then turns 'included' and the page swaps under it,
  // and the admin still reads "Pro is on until …".
  const dialog = isAdmin
    ? <ActivationDialog open={entering} onClose={() => setEntering(false)} />
    : null;

  // Always [body, dialog] at the same two places in the tree: when a key is
  // accepted the body swaps (locked page -> the feature) but the dialog keeps
  // its place, so React keeps it and its success view, instead of building a
  // fresh, empty one.
  const frame = (body: ReactNode) => <>{body}{dialog}</>;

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
            <>
              <button type="button" className="lic-btn lic-btn--dark" onClick={() => setEntering(true)}>
                {t('v2.licence.planEnter')}
              </button>
            </>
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
      <PageHead title={t(info.name)} />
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
      <div className="plan__actions">
        <button type="button" className="lic-btn lic-btn--dark" onClick={() => setEntering(true)}>
          {t('v2.licence.planEnter')}
        </button>
      </div>
      <RequestKey feature={feature} />
    </div>,
  );
}
