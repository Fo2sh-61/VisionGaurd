import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertsResponse } from '@/components/insights/AlertsResponse';
import { Occupancy, Ratio } from '@/components/insights/RatioOccupancy';
import { PickupRush, StaffOnTime } from '@/components/insights/StaffPickups';
import { Supervision } from '@/components/insights/Supervision';
import { LoadError } from '@/components/ui';
import { PageHead } from '@/components/v2/PageHead';
import { Segmented } from '@/components/v2/Segmented';
import { useAsync } from '@/app/useAsync';
import { useLanguage, useT } from '@/app/LanguageContext';
import { periodText, reportLink } from '@/app/insightsView';
import { getInsights } from '@/services/api';
import { ApiError } from '@/services/http';
import { NoCamerasYet, useNoCameras } from '@/components/NoCamerasYet';
import type { Insights as InsightsData, InsightsPeriod } from '@/services/wire';

/** The slow figures change over minutes, not seconds. */
const REFRESH_MS = 60_000;

/** Insights: how the nursery is doing over time (spec 038, slice 5). Manager
 *  only; the route and the engine both refuse a Teacher.
 *
 *  The engine works every figure out from the records it keeps (room time,
 *  alerts, the staff register, pickups) and sends numbers, keys and reasons; the
 *  sentences are built in `app/insightsView.ts`. Nothing here is a sample: a
 *  section whose source is off says so with its reason, one without enough
 *  history says "No data yet", and while the engine does not answer no figure
 *  is drawn at all (an old number would look current). */
export function Insights() {
  const noCameras = useNoCameras();
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const [period, setPeriod] = useState<InsightsPeriod>('week');

  // The engine refusing (a 4xx) is an answer with its reason, shown by
  // LoadError; "not answering" is for a silent or failing engine only.
  const refused = useRef(false);
  const { data, error, loading, reload } = useAsync<InsightsData | null>(
    async () => {
      try {
        const r = await getInsights(period);
        refused.current = false;
        return r;
      } catch (e) {
        refused.current = e instanceof ApiError && e.status >= 400 && e.status < 500 && e.status !== 401;
        throw e;
      }
    }, [period], null, REFRESH_MS);
  const failed = error !== null;
  const down = failed && !refused.current;
  const shown = failed ? null : data;
  const cover = periodText(t, language, shown);
  const report = failed ? null : reportLink(shown);

  return (
    <div className="ins">
      <PageHead
        title={t('v2.nursery.insights.title')}
        lead={(
          <>
            {t('v2.nursery.insights.lead')}
            {cover && <span className="ins__cover"> · {cover}</span>}
          </>
        )}
        actions={(
          <>
            <Segmented<InsightsPeriod>
              label={t('v2.insights.periodLabel')}
              value={period}
              onChange={setPeriod}
              options={[
                { value: 'today', label: t('v2.insights.periodToday') },
                { value: 'week', label: t('v2.insights.periodWeek') },
                { value: 'month', label: t('v2.insights.periodMonth') },
              ]}
            />
            {report && (
              <button type="button" className="ins__export" title={t('v2.insights.exportHint')}
                onClick={() => navigate(report)}>
                {t('v2.insights.exportPdf')}
              </button>
            )}
          </>
        )}
      />

      {noCameras && <NoCamerasYet />}
      <LoadError error={error} onRetry={reload} what="v2.insights.loadWhat" />
      {down && <div className="ins__down" role="status">{t('v2.insights.down')}</div>}
      {!failed && loading && shown === null && (
        <div className="ins__down" role="status">{t('v2.insights.loading')}</div>
      )}

      {shown && (
        <>
          <Supervision insights={shown} />
          <div className="ins__pair">
            <Ratio insights={shown} />
            <Occupancy insights={shown} />
          </div>
          <AlertsResponse insights={shown} />
          <div className="ins__pair">
            <StaffOnTime insights={shown} />
            <PickupRush insights={shown} />
          </div>
          <p className="ins__hint">{t('v2.insights.hint')}</p>
        </>
      )}
    </div>
  );
}
