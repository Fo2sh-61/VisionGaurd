import { useState } from 'react';
import { useLanguage } from '@/app/LanguageContext';
import { useLicence } from '@/app/LicenceContext';
import { Badge, Card, Empty } from '@/components/ui';
import { ActivationDialog } from '@/components/v2/ActivationDialog';
import { RequestKey } from '@/components/v2/LockedFeature';
import { PageHead } from '@/components/v2/PageHead';
import { formatCount, formatDayMonthYear } from '@/services/format';

/** The plan, in one place (spec 029, P14-FR-840..842). Administrators only; the
 *  route guards it and the engine refuses activation to anyone else.
 *
 *  Every value is from `GET /licence`. No price, no card form, no office
 *  hours: a key is pasted in, or asked for by email, WhatsApp or phone. When
 *  the engine has not answered, the page says so and shows no plan at all. */
export function Plan() {
  const { language, t } = useLanguage();
  const { licence } = useLicence();
  const [entering, setEntering] = useState(false);

  if (!licence) {
    return (
      <>
        <PageHead title={t('v2.licence.planTitle')} lead={t('v2.licence.planLead')} />
        <Empty>{t('v2.licence.planUnavailable')}</Empty>
      </>
    );
  }

  const n = (value: number) => formatCount(value, language);
  const date = (iso?: string | null) => (iso ? formatDayMonthYear(iso, language) : null);
  const isPro = licence.plan === 'pro' && licence.state !== 'expired';
  const days = licence.daysLeft;

  const statusText = (() => {
    if (licence.plan === 'free') return t('v2.licence.stFree');
    switch (licence.state) {
      case 'expiring':
        if (days === null || days === undefined) return t('v2.licence.stActive');
        return days === 0 ? t('v2.licence.stExpiringLast')
          : days === 1 ? t('v2.licence.stExpiringOne') : t('v2.licence.stExpiring', { n: n(days) });
      case 'grace':
        if (days === null || days === undefined) return t('v2.licence.stGrace', { n: '?' });
        return days === 0 ? t('v2.licence.stGraceLast')
          : days === 1 ? t('v2.licence.stGraceOne') : t('v2.licence.stGrace', { n: n(days) });
      case 'expired':
        return t('v2.licence.stExpired');
      default:
        return t('v2.licence.stActive');
    }
  })();
  const statusTone = licence.state === 'expired' ? 'bad' : licence.state === 'expiring' || licence.state === 'grace' ? 'warn' : 'good';

  const allowed = licence.placesAllowed ?? null;
  const share = allowed && allowed > 0 ? Math.min(1, licence.placesInUse / allowed) : 0;
  const featureName = (key: string) => (key === 'vehicles' ? t('v2.licence.featVehicles')
    : key === 'stations' ? t('v2.licence.featStations') : key);
  const featureStatus = (s: string) => (s === 'included' ? t('v2.licence.featIncluded')
    : s === 'paused' ? t('v2.licence.featPaused') : t('v2.licence.featNotIn'));

  const mark = <span className="plan__mark">{t('v2.licence.planCurrent')}</span>;
  const serial = licence.serial ?? null;

  return (
    <div className="plan">
      <PageHead title={t('v2.licence.planTitle')} lead={t('v2.licence.planLead')} />

      <div className="plan__cards">
        <Card className={isPro ? 'plan__card' : 'plan__card plan__card--on'}>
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
        </Card>

        <Card className={isPro ? 'plan__card plan__card--pro plan__card--on' : 'plan__card plan__card--pro'}>
          <div className="plan__name">{t('v2.licence.pro')}{isPro && mark}</div>
          <div className="plan__line">{t('v2.licence.planProFeatures')}</div>
          <div>
            {/* What Pro adds over Free: the engine marks which features Free
                keeps; only features this console has pages for are named. */}
            {licence.features.filter((f) => !f.free && (f.feature === 'vehicles' || f.feature === 'stations')).map((f) => (
              <div key={f.feature} className="plan__feat">
                <span>{featureName(f.feature)}</span>
                <Badge tone={f.status === 'included' ? 'good' : f.status === 'paused' ? 'warn' : 'neutral'}>
                  {featureStatus(f.status)}
                </Badge>
              </div>
            ))}
          </div>
          {isPro && (
            <div className="plan__line">{t('v2.licence.planProPlaces', { used: n(licence.placesInUse) })}</div>
          )}
        </Card>
      </div>

      <Card>
        <dl className="plan__facts">
          <dt>{t('v2.licence.planStatus')}</dt>
          <dd><Badge tone={statusTone}>{statusText}</Badge></dd>
          <dt>{t('v2.licence.planSerial')}</dt>
          <dd>
            {serial
              ? <span className="plan__ltr plan__serial">{serial}</span>
              : t('v2.licence.planSerialNone')}
          </dd>
          {licence.plan === 'pro' && date(licence.validUntil) && (
            <>
              <dt>{t('v2.licence.planEnds')}</dt>
              <dd>{date(licence.validUntil)}</dd>
            </>
          )}
          {licence.plan === 'pro' && licence.state !== 'active' && date(licence.graceUntil) && (
            <>
              <dt>{t('v2.licence.planGraceUntil')}</dt>
              <dd>{date(licence.graceUntil)}</dd>
            </>
          )}
        </dl>
        {licence.problem && <div className="plan__line" style={{ marginTop: 10, color: 'var(--rd)' }}>{licence.problem}</div>}
      </Card>

      <div className="plan__actions">
        <button type="button" className="lic-btn lic-btn--dark" onClick={() => setEntering(true)}>
          {t('v2.licence.planEnter')}
        </button>
      </div>
      <div>
        <div className="lk__h">{t('v2.licence.planRequest')}</div>
        <RequestKey />
      </div>

      <ActivationDialog open={entering} onClose={() => setEntering(false)} />
    </div>
  );
}
