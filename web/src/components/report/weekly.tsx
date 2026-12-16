import { useLanguage, useT } from '@/app/LanguageContext';
import { secondsText } from '@/app/incidentsView';
import { cellShade, dayShort, heatMax } from '@/app/insightsView';
import { reportComment, reportLines } from '@/app/reportView';
import { formatCount } from '@/services/format';
import type { DayRow, WeeklyReport } from '@/services/wire';
import { BarLabels, MiniBars, Off, RTable, Sec, numText } from './parts';
import { DangerSection } from './sections';

/* The parts only the weekly report has: day by day, what went well, what needs
   attention, answer time and the "alone" heat map. */

const dash = '—';

function pct(language: Parameters<typeof formatCount>[1], f: number | null, none: string): string {
  if (f === null) return none;
  return `${formatCount(Math.round(Math.min(1, Math.max(0, f)) * 1000) / 10, language)}%`;
}

export function DayByDay({ report, n }: { report: WeeklyReport; n: number }) {
  const t = useT();
  const { language } = useLanguage();
  const none = t('v2.report.noData');
  const row = (r: DayRow, label: string) => [
    <b key="d">{label}</b>,
    numText(language, r.childrenCame, none),
    pct(language, r.supervised, none),
    r.aloneMinutes === null ? none
      : r.aloneEpisodes === null ? t('v2.report.minutes', { n: formatCount(r.aloneMinutes, language) })
        : t('v2.report.minutesTimes', {
          min: formatCount(r.aloneMinutes, language), n: formatCount(r.aloneEpisodes, language),
        }),
    numText(language, r.dangerEntries, none),
    pct(language, r.staffOnTime, none),
    numText(language, r.pickups, none),
    numText(language, r.latePickups, none),
  ];
  return (
    <Sec n={n} title={t('v2.report.s.dayByDay')}>
      <RTable
        head={[t('v2.report.t.dayCol'), t('v2.report.t.children'), t('v2.report.t.supervised'),
          t('v2.report.t.alone'), t('v2.report.t.danger'), t('v2.report.t.staffOnTime'),
          t('v2.report.t.pickupsCol'), t('v2.report.t.late')]}
        rows={report.dayRows.map((r) => row(r, r.date ? dayShort(r.date, language) : dash))}
        foot={row(report.weekRow, t('v2.report.t.week'))}
      />
      <p className="rp__note">{t('v2.report.aloneNote')}</p>
    </Sec>
  );
}

export function WellAttention({ report }: { report: WeeklyReport }) {
  const t = useT();
  const { language } = useLanguage();
  const extra = {
    target: Math.round(report.targets.supervised * 1000) / 10,
    limit: report.targets.aloneWeekMinutes,
  };
  const well = reportLines(t, language, report.wentWell, extra);
  const attn = reportLines(t, language, report.needsAttention, extra);
  // Nothing measured is not "all well" and not "nothing needs attention".
  if (report.sources.length === 0 || (well.length === 0 && attn.length === 0)) return null;
  return (
    <div className="rp__two">
      {well.length > 0 && (
        <section className="rp__box rp__box--good" aria-label={t('v2.report.s.wentWell')}>
          <h4 className="rp__h4">✓ {t('v2.report.s.wentWell')}</h4>
          <ul>{well.map((l, i) => <li key={i}>{l}</li>)}</ul>
        </section>
      )}
      {attn.length > 0 && (
        <section className="rp__box rp__box--warn" aria-label={t('v2.report.s.needsAttention')}>
          <h4 className="rp__h4">! {t('v2.report.s.needsAttention')}</h4>
          <ul>{attn.map((l, i) => <li key={i}>{l}</li>)}</ul>
        </section>
      )}
    </div>
  );
}

export function AnswerAndDanger({ report, n }: { report: WeeklyReport; n: number }) {
  const t = useT();
  const { language } = useLanguage();
  const e = report.events;
  const vals = e.byDayAverageSeconds;
  return (
    <div className="rp__two">
      <Sec n={n} title={t('v2.report.s.answerTime')} lead={t('v2.report.s.answerLead')}>
        {e.state !== 'live' ? <Off block={e} />
          : !vals.some((v) => v !== null) ? <p className="rp__note">{t('v2.report.e.none')}</p> : (
            <>
              <MiniBars values={vals} height={60} format={(v) => secondsText(t, language, v)}
                labels={report.days.map((d) => dayShort(d, language))} />
              <BarLabels labels={report.days.map((d, i) => {
                const v = vals[i];
                return `${dayShort(d, language).split(/\s+/)[0]}${v === null || v === undefined ? '' : ` ${secondsText(t, language, v)}`}`;
              })} />
            </>
          )}
      </Sec>
      <DangerSection report={report} n={n + 1} />
    </div>
  );
}

/** Minutes children were alone, per room and half hour. Never measured is
 *  hatched; measured with no minutes is plain. */
export function HeatSection({ report, n, rows }: {
  report: WeeklyReport; n: number; rows?: NonNullable<WeeklyReport['heat']>['rows'];
}) {
  const t = useT();
  const { language } = useLanguage();
  const h = report.heat;
  if (!h) return null;
  const max = heatMax(h.rows);
  const line = reportComment(t, language, h.comment);
  return (
    <Sec n={n} title={t('v2.report.s.heat')} lead={t('v2.report.s.heatLead')}>
      {h.state !== 'live' ? <Off block={h} /> : (
        <>
          <div className="rp__heat" style={{ gridTemplateColumns: `minmax(70px, 1.2fr) repeat(${h.slots.length}, 1fr)` }}>
            <span />
            {h.slots.map((s) => <span key={s} className="rp__heatslot">{s}</span>)}
            {(rows ?? h.rows).map((r) => (
              <HeatRow key={r.roomId} name={r.name} minutes={r.minutes} max={max} language={language} />
            ))}
          </div>
          {line && <p className="rp__note rp__note--top">{line}</p>}
          <p className="rp__note">{t('v2.report.aloneNote')}</p>
        </>
      )}
    </Sec>
  );
}

function HeatRow({ name, minutes, max, language }: {
  name: string; minutes: (number | null)[]; max: number;
  language: Parameters<typeof formatCount>[1];
}) {
  return (
    <>
      <span className="rp__heatname">{name}</span>
      {minutes.map((m, i) => {
        const shade = cellShade(m, max);
        return (
          <span key={i} className={`rp__heatcell${m === null ? ' rp__heatcell--none' : ''}`}
            style={shade > 0 ? { background: `color-mix(in srgb, #b4473a ${shade}%, #ffffff)`, color: shade > 60 ? '#fff' : '#1f2b26' } : undefined}>
            {m !== null && m > 0 ? formatCount(m, language) : ''}
          </span>
        );
      })}
    </>
  );
}
