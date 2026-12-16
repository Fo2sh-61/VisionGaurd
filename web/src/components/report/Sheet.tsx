import type { ReactNode } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { hhmm, sourcesText } from '@/app/reportView';
import { formatCount, formatLongDate, formatShortDate } from '@/services/format';
import type { DailyReport, ReportBase, WeeklyReport } from '@/services/wire';

/** "figures as of HH:MM", or "so far, as at HH:MM" before the report is final. */
export function asOfText(t: ReturnType<typeof useT>, report: ReportBase): string {
  const at = hhmm(report.generatedAt) ?? '';
  return t(report.final ? 'v2.report.asOf' : 'v2.report.soFar', { at });
}

/** One A4 sheet: the header, the footer and "Page n of N" every sheet carries
 *  (spec 038, notes/insights.md 2.1). The page count is the reader's: it knows
 *  how many sheets a long table needed. */
export function Sheet({ report, page, pages, continued, children }: {
  report: DailyReport | WeeklyReport;
  page: number;
  pages: number;
  continued?: boolean;
  children: ReactNode;
}) {
  const t = useT();
  const { language } = useLanguage();
  const daily = report.kind === 'daily';
  const name = report.nurseryName.trim() || t('v2.report.noName');
  const when = daily
    ? formatLongDate(report.dateFrom, language)
    : `${formatShortDate(report.dateFrom, language)} – ${formatShortDate(report.dateTo, language)}`;
  const nd = report.days.length;
  const extra = daily
    ? t('v2.report.hours', { from: report.hoursFrom, to: report.hoursTo })
    : [
      nd === 1 ? t('v2.report.nurseryDaysOne') : t('v2.report.nurseryDays', { n: formatCount(nd, language) }),
      report.comparedWith
        ? t('v2.report.comparedWith', {
          a: formatShortDate(report.comparedWith[0], language),
          b: formatShortDate(report.comparedWith[1], language),
        })
        : null,
    ].filter(Boolean).join(' · ');
  const sources = sourcesText(t, language, report.sources);
  const asOf = asOfText(t, report);
  return (
    <article className="rp__sheet" aria-label={t('v2.report.pageOf', {
      n: formatCount(page, language), m: formatCount(pages, language),
    })}>
      <header className="rp__head">
        <div className="rp__logo" aria-hidden="true">{report.initials}</div>
        <div className="rp__headtext">
          <div className="rp__title">
            {t(daily ? 'v2.report.dailyTitle' : 'v2.report.weeklyTitle')}
            {continued && <small> · {t('v2.report.continued')}</small>}
          </div>
          <div className="rp__sub">{[name, when, extra].filter(Boolean).join(' · ')}</div>
        </div>
        <div className="rp__headref">
          <b>{t('v2.report.ref', { ref: report.ref })}</b>
          <span>{t('v2.report.pageOf', { n: formatCount(page, language), m: formatCount(pages, language) })}</span>
          {!report.final && <span className="rp__sofar">{asOf}</span>}
        </div>
      </header>
      <div className="rp__body">{children}</div>
      <footer className="rp__foot">
        <span>
          {sources
            ? t('v2.report.footerBuilt', { sources, asOf })
            : t('v2.report.footerNone', { asOf })}
        </span>
        <span>{t('v2.report.footerConf')}</span>
      </footer>
    </article>
  );
}
