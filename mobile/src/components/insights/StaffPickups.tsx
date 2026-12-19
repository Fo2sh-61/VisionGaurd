import { useNavigate } from 'react-router-dom';
import { useLanguage, useT } from '@/app/LanguageContext';
import {
  commentText, dayShort, measureOf, pctText, attendanceLink, pickupLink, reasonText, targetNote, usualChip,
} from '@/app/insightsView';
import { formatCount, formatList } from '@/services/format';
import type { Insights } from '@/services/wire';
import { NumbersTable, Section } from './parts';

/** E, left: staff on time, one bar a day. Bars start at 0 %: a cut-off axis
 *  would make 90 % look like nothing. */
export function StaffOnTime({ insights }: { insights: Insights }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const { staff, days, period } = insights;
  const chip = usualChip(t, language, staff.vsBefore, period);
  const staffMeasure = measureOf(insights, 'staffOnTime');
  const target = targetNote(t, language, staffMeasure, 'staff');
  const missed = staffMeasure?.target?.met === false ? staffMeasure.target.value : null;
  const late = staff.lateStaff.map((p) => {
    const parts: string[] = [];
    if (p.late > 0) parts.push(t('v2.insights.staffLateItem', { n: formatCount(p.late, language) }));
    if (p.absent > 0) parts.push(t('v2.insights.staffAbsentItem', { n: formatCount(p.absent, language) }));
    return `${p.name} ${parts.join(', ')}`;
  });

  return (
    <Section
      title={t('v2.insights.staffTitle')} block={staff} days={days.length}
      take={commentText(t, language, staff.comment)}
      reasonLine={reasonText(t, staff.reason, staff.reasonParams, language)}
    >
      {(numbers) => (
        <>
          {numbers ? (
            <NumbersTable
              head={[t('v2.insights.periodLabel'), t('v2.insights.staffTitle')]}
              rows={days.map((d, i) => [dayShort(d, language), pctText(t, language, staff.onTime[i]?.value ?? null)])}
            />
          ) : (
            <div className="ins__cols ins__cols--staff" dir="ltr">
              {days.map((d, i) => {
                const v = staff.onTime[i]?.value ?? null;
                return (
                  <button key={d} type="button" className="ins__col" onClick={() => navigate(attendanceLink(d))}
                    title={t('v2.insights.staffTip', { day: dayShort(d, language), pct: pctText(t, language, v) })}>
                    <span className="ins__colstack ins__colstack--plain"
                      style={{ height: v === null ? '100%' : `${Math.max(4, v * 100)}%` }}>
                      <span className={`ins__seg ${v === null ? 'ins__seg--none' : 'ins__seg--ac'}`} />
                    </span>
                    <span className="ins__collabel">{dayShort(d, language)}</span>
                  </button>
                );
              })}
            </div>
          )}
          <div className="ins__chips">
            <span className="ins__small">{pctText(t, language, staff.overall.value, missed)}</span>
            <span className={`ins__chip ins__chip--${chip.tone}`}>{chip.text}</span>
            {target && (
              <span className={`ins__target ${target.met === false ? 'ins__target--bad' : ''}`}>{target.text}</span>
            )}
          </div>
          {late.length > 0 && (
            <p className="ins__latestaff">
              {t('v2.insights.staffLate', { list: formatList(late, language) })}
            </p>
          )}
        </>
      )}
    </Section>
  );
}

/** E, right: pickups in ten-minute buckets, summed over the period's recorded
 *  days. A bucket after closing is drawn red. Late pickups can only be counted
 *  when the pickup window runs past closing; otherwise the card says so. */
export function PickupRush({ insights }: { insights: Insights }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const { pickups: p, days, period } = insights;
  const max = Math.max(1, ...p.counts.map((c) => c ?? 0));
  const target = targetNote(t, language, measureOf(insights, 'pickups'), 'late');
  const late = p.late.value;
  const wrong = p.wrongAdult.value;
  const last = p.bucketStarts.length - 1;
  const mid = Math.floor(last / 2);

  return (
    <Section
      title={t('v2.insights.rushTitle')} block={p} days={days.length}
      take={commentText(t, language, p.comment)}
      reasonLine={reasonText(t, p.reason, p.reasonParams, language)}
    >
      {(numbers) => (
        <>
          {numbers ? (
            <NumbersTable
              head={[t('v2.insights.periodLabel'), t('v2.insights.rushTitle')]}
              rows={p.bucketStarts.map((s, i) => [s, p.counts[i] === null ? '·' : formatCount(p.counts[i] as number, language)])}
            />
          ) : (
            <>
              <div className="ins__rush" dir="ltr">
                {p.bucketStarts.map((s, i) => {
                  const c = p.counts[i] ?? null;
                  const after = s >= p.closing;
                  const tip = t('v2.insights.rushTip', { time: s, n: c === null ? '—' : formatCount(c, language) });
                  return (
                    <span key={s} className="ins__rushcol" title={tip} role="img" aria-label={tip}>
                      <span
                        className={`ins__rushbar ${c === null ? 'ins__seg--none' : after ? 'ins__rushbar--late' : ''}`}
                        style={{ height: c === null ? '100%' : `${Math.max(c > 0 ? 4 : 0, (c / max) * 100)}%` }} />
                    </span>
                  );
                })}
              </div>
              {last >= 0 && (
                <div className="ins__xlabels" dir="ltr">
                  <span>{p.bucketStarts[0]}</span>
                  <span>{p.bucketStarts[mid]}</span>
                  <span>{p.bucketStarts[last]}</span>
                </div>
              )}
            </>
          )}
          <div className="ins__pickuplines">
            {p.total.value !== null && (
              <span>{t('v2.insights.rushTotal', { n: formatCount(p.total.value, language) })}</span>
            )}
            {late === null ? (
              <span className="ins__foot">{reasonText(t, p.lateReason, {
                windowEnd: p.windowEnd ?? '', closing: p.closing, ...(p.reasonParams ?? {}),
              }, language) ?? t('v2.insights.noData')}</span>
            ) : (
              <button type="button" className="ins__latelink" title={t('v2.insights.pickupLogHint')}
                onClick={() => navigate(pickupLink(period === 'today' ? insights.toDate : undefined))}>
                {late > 0
                  ? t('v2.insights.rushLate', { n: formatCount(late, language) })
                  : t('v2.insights.rushLateNone')}
              </button>
            )}
            {target && period !== 'month' && (
              <span className={`ins__target ${target.met === false ? 'ins__target--bad' : ''}`}>{target.text}</span>
            )}
            {wrong !== null && wrong > 0 && (
              <span className="ins__latelink ins__latelink--bad">
                {t('v2.insights.rushWrong', { n: formatCount(wrong, language) })}
              </span>
            )}
          </div>
        </>
      )}
    </Section>
  );
}
