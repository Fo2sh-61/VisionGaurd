import { useEffect, useMemo, useRef } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useLanguage, useT } from '@/app/LanguageContext';
import { formatShortDate } from '@/services/format';
import { useAsync } from '@/app/useAsync';
import { markReportSeen } from '@/app/useReportNotice';
import { addDays, dailyLink, siteDate, weeklyLink } from '@/app/reportView';
import { LoadError } from '@/components/ui';
import { dailyPages, weeklyPages, type PageDef } from '@/components/report/pages';
import { Sheet } from '@/components/report/Sheet';
import { getDailyReport, getReportList, getWeeklyReport } from '@/services/api';
import { ApiError } from '@/services/http';
import type { DailyReport, ReportKind, ReportList, WeeklyReport } from '@/services/wire';

/** The report reader (spec 038, slice 5): the Daily and the Weekly report as A4
 *  sheets, one component for both. Manager only; the route and the engine both
 *  refuse a Teacher.
 *
 *  The engine rebuilds the report every time it is asked, and writes an audit
 *  entry first, so opening this page is what "opens" a report. Nothing here is
 *  kept: no copy, no saved version. Print uses the browser's own print window
 *  (`window.print()`), whose "Save as PDF" is the PDF: no library. The page is
 *  at `/report/...` (singular) so the dev proxy for the `/reports` API does not
 *  swallow it. */
export function Report({ kind }: { kind: ReportKind }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const daily = kind === 'daily';
  const arg = (daily ? params.get('date') : params.get('from')) ?? undefined;

  // A refusal (a 4xx: a future date, a week that does not start where asked)
  // is the engine answering with its reason; only a silent or failing engine
  // is "not answering".
  const refused = useRef(false);
  const { data, error, loading, reload } = useAsync<DailyReport | WeeklyReport | null>(
    async () => {
      try {
        const r = await (daily ? getDailyReport(arg) : getWeeklyReport(arg));
        refused.current = false;
        return r;
      } catch (e) {
        refused.current = e instanceof ApiError && e.status >= 400 && e.status < 500 && e.status !== 401;
        throw e;
      }
    }, [kind, arg], null);
  const failed = error !== null;
  const down = failed && !refused.current;
  const report = failed ? null : data;
  const stale = report !== null && report.kind !== kind;
  const shown = stale ? null : report;

  // Which reports exist, for the week picker. Failing to list them costs only
  // that picker.
  const list = useAsync<ReportList | null>(
    () => getReportList(kind, 30), [kind], null);

  // Print rules in report.css apply only while this page is open.
  // `@page` cannot be scoped to a class, so the A4 size and zero margin live in
  // a <style> that exists only while this page does; every other page prints
  // with the browser's own page setup.
  useEffect(() => {
    document.body.classList.add('is-report');
    const style = document.createElement('style');
    style.textContent = '@page { size: A4; margin: 0; }';
    document.head.appendChild(style);
    return () => {
      document.body.classList.remove('is-report');
      style.remove();
    };
  }, []);

  useEffect(() => {
    if (shown && shown.final) markReportSeen(shown.ref);
  }, [shown]);

  const pages: PageDef[] = useMemo(() => {
    if (!shown) return [];
    return shown.kind === 'daily' ? dailyPages(shown as DailyReport) : weeklyPages(shown as WeeklyReport);
  }, [shown]);

  const today = shown ? siteDate(shown.generatedAt) : null;
  const go = (value: string) => navigate(daily ? dailyLink(value) : weeklyLink(value));
  const prev = shown ? addDays(shown.dateFrom, daily ? -1 : -7) : null;
  const next = shown ? addDays(shown.dateFrom, daily ? 1 : 7) : null;
  const nextAllowed = next !== null && today !== null && next <= today;

  return (
    <div className="rp">
      <div className="rp__tools">
        <Link to="/insights" className="linkbtn">{t('v2.report.back')}</Link>
        <h1 className="rp__toolstitle">{t(daily ? 'v2.report.dailyTitle' : 'v2.report.weeklyTitle')}</h1>
        <div className="rp__toolsgroup">
          <button type="button" className="chip-btn chip-btn--off" disabled={!prev}
            onClick={() => prev && go(prev)}>
            {t(daily ? 'v2.report.prevDay' : 'v2.report.prevWeek')}
          </button>
          {daily ? (
            <label className="rp__pick">
              <span>{t('v2.report.day')}</span>
              <input type="date" className="edit-input" value={shown?.dateFrom ?? ''} max={today ?? undefined}
                onChange={(e) => e.target.value && go(e.target.value)} />
            </label>
          ) : (
            <label className="rp__pick">
              <span>{t('v2.report.weekStart')}</span>
              <select className="st-select" value={shown?.dateFrom ?? ''}
                onChange={(e) => e.target.value && go(e.target.value)}>
                {shown && !list.data?.items.some((i) => i.dateFrom === shown.dateFrom) && (
                  <option value={shown.dateFrom}>{shown.dateFrom}</option>
                )}
                {(list.data?.items ?? []).map((i) => (
                  <option key={i.dateFrom} value={i.dateFrom}>{`${formatShortDate(i.dateFrom, language)} – ${formatShortDate(i.dateTo, language)}`}</option>
                ))}
              </select>
            </label>
          )}
          <button type="button" className="chip-btn chip-btn--off" disabled={!nextAllowed}
            onClick={() => next && go(next)}>
            {t(daily ? 'v2.report.nextDay' : 'v2.report.nextWeek')}
          </button>
          <button type="button" className="chip-btn chip-btn--on" disabled={!shown}
            title={t('v2.report.printHint')} onClick={() => window.print()}>
            {t('v2.report.print')}
          </button>
        </div>
      </div>

      <LoadError error={error} onRetry={reload} what="v2.report.loadWhat" />
      {down && <div className="rp__state" role="status">{t('v2.report.down')}</div>}
      {failed && !down && (
        <div className="rp__state" role="status">
          <Link to={daily ? '/report/daily' : '/report/weekly'} className="linkbtn">{t('v2.report.openLatest')}</Link>
        </div>
      )}
      {!failed && (loading || stale) && shown === null && (
        <div className="rp__state" role="status">{t('v2.report.loading')}</div>
      )}

      {shown && (
        <div className="rp__sheets">
          {pages.map((p, i) => (
            <Sheet key={p.key} report={shown} page={i + 1} pages={pages.length} continued={p.continued}>
              {p.node}
            </Sheet>
          ))}
        </div>
      )}
    </div>
  );
}
