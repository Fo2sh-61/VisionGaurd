import { useNavigate } from 'react-router-dom';
import { useLanguage, useT } from '@/app/LanguageContext';
import {
  cellShade, commentText, dayShort, heatMax, incidentsLink, measureOf, minutesFromSeconds,
  pctText, reasonText, roomLink, supBarHeight, supTone, targetNote, usualChip,
} from '@/app/insightsView';
import { formatCount, formatTime } from '@/services/format';
import type { Insights, LiveWhy } from '@/services/wire';
import { NumbersTable, Ring, Section, toneClass } from './parts';

const WHY_KEY = {
  alone: 'v2.insights.liveAlone',
  unconfirmed: 'v2.insights.liveUnconfirmed',
  ratio: 'v2.insights.liveRatio',
} as const satisfies Record<LiveWhy, string>;

/** Rooms that need a look right now. Always "now", whatever the period. Empty
 *  and live means every room is fine, and the strip is not drawn at all; a
 *  strip that is off says nothing here (the Rooms page says why). */
function LiveStrip({ insights }: { insights: Insights }) {
  const t = useT();
  const navigate = useNavigate();
  const { language } = useLanguage();
  const live = insights.live;
  if (live.state !== 'live' || live.rooms.length === 0) return null;
  return (
    <div className="ins__live">
      <div className="ins__livetitle">
        <span className="ins__dot" aria-hidden="true" />
        {t('v2.insights.liveTitle')}
      </div>
      <div className="ins__livegrid">
        {live.rooms.map((r) => (
          <button key={r.roomId} type="button" className={`ins__tile ins__tile--${r.why}`}
            onClick={() => navigate(roomLink(r.roomId))}>
            <span className="ins__tilename">{r.name}</span>
            <span className="ins__tilewhy">{t(WHY_KEY[r.why])}</span>
            {r.since && (
              <span className="ins__tilesince">
                {t('v2.insights.liveSince', { time: formatTime(r.since, language) })}
              </span>
            )}
          </button>
        ))}
      </div>
    </div>
  );
}

/** A: supervision, the rooms behind it, and when children were alone. */
export function Supervision({ insights }: { insights: Insights }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const sup = insights.supervision;
  const heat = insights.heat;
  const { targets, days, period } = insights;
  const supMeasure = measureOf(insights, 'supervision');
  const aloneMeasure = measureOf(insights, 'alone');
  const overall = sup.overall.value;
  const chip = usualChip(t, language, sup.vsBefore, period);
  const target = targetNote(t, language, supMeasure, 'supervised');
  const aloneTarget = targetNote(t, language, aloneMeasure, 'alone');
  const max = heatMax(heat.rows);
  const heatTotal = heat.totalAlone.value;

  return (
    <div className="ins__stack">
      <LiveStrip insights={insights} />
      <Section
        title={t('v2.insights.supTitle')} block={sup} days={days.length}
        take={commentText(t, language, sup.comment)}
        reasonLine={reasonText(t, sup.reason, sup.reasonParams, language)}
        note={<p className="ins__foot">{t('v2.rooms.untested')}</p>}
      >
        {(numbers) => (
          <>
            {numbers ? (
              <NumbersTable
                head={[t('v2.insights.roomCol'), ...days.map((d) => dayShort(d, language)),
                  t('v2.insights.supervised')]}
                rows={sup.rooms.map((r) => [
                  r.name,
                  ...days.map((_, i) => pctText(t, language, r.dailySupervised[i] ?? null)),
                  pctText(t, language, r.supervised),
                ])}
              />
            ) : (
              <div className="ins__suprow">
                <div className="ins__ringcol">
                  <Ring fraction={overall} size={150} tone={supTone(overall, targets.roomGood, targets.roomLow)}>
                    <strong className="ins__big">{pctText(t, language, overall, supMeasure?.target?.met === false ? supMeasure.target.value : null)}</strong>
                    <span className="ins__small">{t('v2.insights.supervised')}</span>
                  </Ring>
                  {target && (
                    <span className={`ins__target ${target.met === false ? 'ins__target--bad' : ''}`}>
                      {target.text}
                    </span>
                  )}
                  <span className={`ins__chip ins__chip--${chip.tone}`}>{chip.text}</span>
                </div>
                <div className="ins__rooms">
                  {sup.rooms.map((r) => {
                    const tone = toneClass(r.supervised, targets.roomGood, targets.roomLow);
                    const alone = minutesFromSeconds(r.aloneSeconds);
                    return (
                      <button key={r.id} type="button" className="ins__room"
                        onClick={() => navigate(roomLink(r.id))}>
                        <span className="ins__roomname">{r.name}</span>
                        <Ring fraction={r.supervised} size={24} stroke={5}
                          tone={supTone(r.supervised, targets.roomGood, targets.roomLow)} />
                        <span className={`ins__pct ${tone}`}>
                          {r.supervised === null ? t('v2.insights.roomNoData') : pctText(t, language, r.supervised)}
                        </span>
                        <span className="ins__bars" dir="ltr">
                          {days.map((d, i) => {
                            const v = r.dailySupervised[i] ?? null;
                            return (
                              <span key={d} className={`ins__bar ${v === null ? 'ins__bar--none' : toneClass(v, targets.roomGood, targets.roomLow)}`}
                                style={{ height: `${supBarHeight(v)}%` }}
                                title={t('v2.insights.supDay', { day: dayShort(d, language), pct: pctText(t, language, v) })} />
                            );
                          })}
                        </span>
                        <span className="ins__alone">
                          {alone === null ? '—' : t('v2.insights.minAlone', { m: formatCount(alone, language) })}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </>
        )}
      </Section>

      <div className="ins__card ins__card--inner">
        <Section
          sub title={t('v2.insights.heatTitle')} block={heat} days={days.length}
          take={commentText(t, language, heat.comment)}
          reasonLine={reasonText(t, heat.reason, heat.reasonParams, language)}
          note={(
            <>
              {aloneTarget && (
                <p className={`ins__foot ${aloneTarget.met === false ? 'ins__foot--bad' : ''}`}>{aloneTarget.text}</p>
              )}
              <p className="ins__foot">{t('v2.rooms.untested')}</p>
            </>
          )}
        >
          {(numbers) => (
            <>
              <p className="ins__foot ins__foot--top">
                {heatTotal === null
                  ? t('v2.insights.heatSubNone')
                  : t('v2.insights.heatSub', { m: formatCount(heatTotal, language) })}
              </p>
              {numbers ? (
                <NumbersTable
                  head={[t('v2.insights.heatNumbers'), ...heat.slots]}
                  rows={heat.rows.map((r) => [
                    r.name, ...heat.slots.map((_, i) => {
                      const m = r.minutes[i] ?? null;
                      return m === null ? '·' : formatCount(m, language);
                    }),
                  ])}
                />
              ) : (
                <div className="ins__tablewrap">
                  <div className="ins__heat" dir="ltr"
                    style={{ gridTemplateColumns: `96px repeat(${heat.slots.length}, minmax(22px, 1fr))` }}>
                    <span />
                    {heat.slots.map((s, i) => (
                      <span key={s} className="ins__slot">{i % 2 === 0 ? s : ''}</span>
                    ))}
                    {heat.rows.map((r) => (
                      <HeatRowCells key={r.roomId} name={r.name} roomId={r.roomId} minutes={r.minutes}
                        slots={heat.slots} max={max} period={period}
                        from={insights.fromDate} to={insights.toDate} />
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </Section>
      </div>
    </div>
  );
}

function HeatRowCells({ name, roomId, minutes, slots, max, period, from, to }: {
  name: string; roomId: string; minutes: (number | null)[]; slots: string[]; max: number;
  period: Insights['period']; from: string; to: string;
}) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  return (
    <>
      <span className="ins__heatname">{name}</span>
      {slots.map((s, i) => {
        const m = minutes[i] ?? null;
        const shade = cellShade(m, max);
        const tip = m === null
          ? t('v2.insights.heatTipNone', { room: name, time: s })
          : t('v2.insights.heatTip', { room: name, time: s, m: formatCount(m, language) });
        const style = shade > 0
          ? { background: `color-mix(in srgb, var(--rd) ${shade}%, var(--card))` }
          : undefined;
        if (m !== null && m > 0) {
          return (
            <button key={s} type="button" className="ins__cell" style={style} title={tip} aria-label={tip}
              onClick={() => navigate(incidentsLink({ period, kind: 'alone', room: roomId, from, to }))} />
          );
        }
        return (
          <span key={s} className={`ins__cell ${m === null ? 'ins__cell--none' : 'ins__cell--zero'}`}
            title={tip} role="img" aria-label={tip} />
        );
      })}
    </>
  );
}
