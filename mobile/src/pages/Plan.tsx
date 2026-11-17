import { useState } from 'react';
import { useLanguage } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import {
  featureName, featureStatusText, isProLive, placesShare, planStatus, proFeatures,
} from '@/app/licenceWords';
import { ActivationSheet } from '@/components/ActivationSheet';
import { RequestKey } from '@/components/LockedFeature';
import { Badge, Empty } from '@/components/ui';
import { formatCount, formatDayMonthYear } from '@/services/format';

/** The plan, in one place, on the phone (spec 030, P14-FR-905; the console's
 *  spec 029 Plan page). Administrators only: the route guards it and the
 *  engine refuses activation to anyone else.
 *
 *  Every value is from `GET /licence`; every sentence from the shared
 *  `licenceWords`. No price, no card form, no office hours: a key is pasted
 *  in, or asked for by email, WhatsApp or a call. On a phone the two plans
 *  stack with the current one first; turned sideways they sit side by side.
 *  The facts are rows, not the console's two-column list. */
export function Plan() {
  const { language, t } = useLanguage();
  const { licence } = useLicence();
  const [entering, setEntering] = useState(false);

  if (!licence) {
    return (
      <>
        <p className="plan__lead">{t('v2.licence.planLead')}</p>
        <Empty>{t('v2.licence.planUnavailable')}</Empty>
      </>
    );
  }

  const n = (value: number) => formatCount(value, language);
  const date = (iso?: string | null) => (iso ? formatDayMonthYear(iso, language) : null);
  const isPro = isProLive(licence);
  const status = planStatus(licence, t, language);
  const allowed = licence.placesAllowed ?? null;
  const share = placesShare(licence);
  const mark = <span className="plan__mark">{t('v2.licence.planCurrent')}</span>;
  const serial = licence.serial ?? null;

  return (
    <div className="plan">
      <p className="plan__lead" style={{ margin: 0 }}>{t('v2.licence.planLead')}</p>

      <div className="plan__cards">
        <section className={isPro ? 'plan__card' : 'plan__card plan__card--on'}>
          <div className="plan__name">{t('v2.licence.free')}{!isPro && mark}</div>
          <div className="plan__line">{t('v2.licence.planFreeLine')}</div>
          {!isPro && allowed !== null && (
            <>
              <div className="plan__line">
                {t('v2.licence.planFreePlaces', { used: n(licence.placesInUse), allowed: n(allowed) })}
                {licence.placesOver > 0 && ` · ${t('v2.licence.planPlacesOver', { n: n(licence.placesOver) })}`}
              </div>
              <div className={licence.placesOver > 0 ? 'plan__bar plan__bar--over' : 'plan__bar'}>
                <span style={{ width: `${Math.round(share * 100)}%` }} />
              </div>
            </>
          )}
        </section>

        <section className={isPro ? 'plan__card plan__card--pro plan__card--on' : 'plan__card plan__card--pro'}>
          <div className="plan__name">{t('v2.licence.pro')}{isPro && mark}</div>
          <div className="plan__line">{t('v2.licence.planProFeatures')}</div>
          <div>
            {proFeatures(licence).map((f) => (
              <div key={f.feature} className="plan__feat">
                <span>{featureName(f.feature, t)}</span>
                <Badge tone={f.status === 'included' ? 'good' : f.status === 'paused' ? 'warn' : 'neutral'}>
                  {featureStatusText(f.status, t)}
                </Badge>
              </div>
            ))}
          </div>
          {isPro && (
            <div className="plan__line">{t('v2.licence.planProPlaces', { used: n(licence.placesInUse) })}</div>
          )}
        </section>
      </div>

      <dl className="plan__facts">
        <div className="plan__fact">
          <dt>{t('v2.licence.planStatus')}</dt>
          <dd><Badge tone={status.tone}>{status.text}</Badge></dd>
        </div>
        <div className="plan__fact">
          <dt>{t('v2.licence.planSerial')}</dt>
          <dd>{serial ? <span className="ltr mono">{serial}</span> : t('v2.licence.planSerialNone')}</dd>
        </div>
        {/* Silent until the last days (owner, 17 Nov 2026): no end date
            while the licence is simply active. */}
        {licence.plan === 'pro' && licence.state !== 'active' && date(licence.validUntil) && (
          <div className="plan__fact">
            <dt>{t('v2.licence.planEnds')}</dt>
            <dd>{date(licence.validUntil)}</dd>
          </div>
        )}
        {licence.plan === 'pro' && licence.state !== 'active' && date(licence.graceUntil) && (
          <div className="plan__fact">
            <dt>{t('v2.licence.planGraceUntil')}</dt>
            <dd>{date(licence.graceUntil)}</dd>
          </div>
        )}
      </dl>
      {licence.problem && <div className="plan__problem">{licence.problem}</div>}

      <button type="button" className="lic-btn lic-btn--dark" style={{ minHeight: 46 }} onClick={() => setEntering(true)}>
        {t('v2.licence.planEnter')}
      </button>
      <div>
        <div className="plan__h">{t('v2.licence.planRequest')}</div>
        <RequestKey />
      </div>

      <ActivationSheet open={entering} onClose={() => setEntering(false)} />
    </div>
  );
}
