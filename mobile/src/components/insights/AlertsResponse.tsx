import { useNavigate } from 'react-router-dom';
import { useLanguage, useT } from '@/app/LanguageContext';
import { kindLabel, secondsText } from '@/app/incidentsView';
import { commentText, dayShort, dayTotal, incidentsLink, reasonText } from '@/app/insightsView';
import { formatCount, formatList, formatShortDate } from '@/services/format';
import type { IncidentKind, Insights } from '@/services/wire';
import { NumbersTable, Section } from './parts';

/** D: how many alerts each day, of which kind, and how fast they were
 *  answered. Every kind that has a source is drawn; a kind whose source is off
 *  is named in a line, never drawn as 0. */
export function AlertsResponse({ insights }: { insights: Insights }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const { alerts, period, days } = insights;
  const res = alerts.response;
  const kinds = alerts.kindsPresent;
  const totals = alerts.byDay.map((d) => dayTotal(d.byKind));
  const max = Math.max(0, ...totals);
  // `byKind: {}` is a day nothing proves the watcher ran: no count, never a 0.
  const unrecorded = alerts.byDay.map((d) => Object.keys(d.byKind).length === 0);
  const unrecordedDays = unrecorded.filter(Boolean).length;
  // The unknown-adult source is always off until the owner's model exists; it
  // is not announced here, as on the Incidents page.
  const off = alerts.unavailableKinds.filter((k) => k !== 'unknownAdult');
  const open = () => navigate(incidentsLink({ period, kind: 'all', from: insights.fromDate, to: insights.toDate }));

  const resLine = res.slowestSeconds === null ? null
    : res.slowestDay && res.slowestPlace
      ? t('v2.insights.responseLine', {
        avg: res.averageSeconds === null ? '—' : secondsText(t, language, res.averageSeconds),
        slowest: secondsText(t, language, res.slowestSeconds),
        day: formatShortDate(res.slowestDay, language), place: res.slowestPlace,
      })
      : t('v2.insights.responseLineShort', {
        avg: res.averageSeconds === null ? '—' : secondsText(t, language, res.averageSeconds),
        slowest: secondsText(t, language, res.slowestSeconds),
      });

  return (
    <Section
      title={t('v2.insights.alertsTitle')} block={alerts} days={days.length}
      take={commentText(t, language, alerts.comment)}
      reasonLine={reasonText(t, alerts.reason, alerts.reasonParams, language)}
      note={off.length > 0 ? (
        <p className="ins__foot">
          {t('v2.insights.alertsOffKinds', {
            kinds: formatList(off.map((k) => kindLabel(t, k)), language),
          })}
        </p>
      ) : undefined}
    >
      {(numbers) => (
        <div className="ins__alerts">
          <div className="ins__alertschart">
            {max === 0 ? (
              <p className="ins__foot">
                {t('v2.insights.alertsNone')}
                {unrecordedDays > 0 && ` · ${t('v2.insights.alertsUnrecordedN', { n: formatCount(unrecordedDays, language) })}`}
              </p>
            ) : numbers ? (
              <NumbersTable
                head={[t('v2.insights.alertsTitle'), ...kinds.map((k) => kindLabel(t, k))]}
                rows={alerts.byDay.map((d) => [
                  dayShort(d.date, language),
                  ...kinds.map((k) => (unrecorded[alerts.byDay.indexOf(d)]
                    ? t('v2.insights.noData') : formatCount(d.byKind[k] ?? 0, language))),
                ])}
              />
            ) : (
              <>
                <div className="ins__cols" dir="ltr">
                  {alerts.byDay.map((d, i) => (
                    <button key={d.date} type="button" className="ins__col" onClick={open}
                      title={unrecorded[i]
                        ? t('v2.insights.alertsTipNone', { day: dayShort(d.date, language) })
                        : t('v2.insights.alertsTip', { day: dayShort(d.date, language), n: formatCount(totals[i], language) })}>
                      <span className="ins__colstack"
                        style={{ height: unrecorded[i] ? '100%' : `${(totals[i] / max) * 100}%` }}>
                        {unrecorded[i] && <span className="ins__seg ins__seg--none" />}
                        {kinds.map((k) => {
                          const n = d.byKind[k] ?? 0;
                          return n > 0
                            ? <span key={k} className={`ins__seg ins__k--${k}`} style={{ flexGrow: n }} />
                            : null;
                        })}
                      </span>
                      <span className="ins__collabel">{dayShort(d.date, language)}</span>
                    </button>
                  ))}
                </div>
                <div className="ins__legend">
                  {unrecordedDays > 0 && (
                    <span><i className="ins__swatch ins__seg--none" />{t('v2.insights.alertsUnrecorded')}</span>
                  )}
                  {kinds.map((k: IncidentKind) => (
                    <span key={k}><i className={`ins__swatch ins__k--${k}`} />{kindLabel(t, k)}</span>
                  ))}
                </div>
              </>
            )}
          </div>

          <button type="button" className="ins__resp"
            onClick={() => navigate(incidentsLink({ period, kind: 'all', sort: 'slowest', from: insights.fromDate, to: insights.toDate }))}>
            <span className="ins__resptitle">{t('v2.insights.responseTitle')}</span>
            <span className="ins__respbig">
              {res.averageSeconds === null
                ? t('v2.insights.responseNone')
                : secondsText(t, language, res.averageSeconds)}
            </span>
            {resLine && <span className="ins__respline">{resLine}</span>}
            {res.averageSeconds === null && commentText(t, language, alerts.responseComment) && (
              <span className="ins__respline">{commentText(t, language, alerts.responseComment)}</span>
            )}
            <span className="ins__open">{t('v2.insights.responseOpen')} →</span>
          </button>
        </div>
      )}
    </Section>
  );
}
