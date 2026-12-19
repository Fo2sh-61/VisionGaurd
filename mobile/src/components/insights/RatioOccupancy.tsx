import { useNavigate } from 'react-router-dom';
import { useLanguage, useT, type Translate } from '@/app/LanguageContext';
import type { Language } from '@/i18n';
import { commentText, reasonText, roomLink } from '@/app/insightsView';
import { formatCount, formatShortDate } from '@/services/format';
import type { Insights } from '@/services/wire';
import { LineChart, NumbersTable, Section } from './parts';

const one = (n: number): number => Math.round(n * 10) / 10;

/** B: the share of the time each room had more children for each adult than
 *  its own target. Needs the once-a-minute counts; before they exist the card
 *  says so. */
export function Ratio({ insights }: { insights: Insights }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const { ratio, supervision, days } = insights;
  const rooms = supervision.rooms;
  return (
    <Section
      title={t('v2.insights.ratioTitle')} block={ratio} days={days.length}
      take={commentText(t, language, ratio.comment)}
      reasonLine={reasonText(t, ratio.reason, ratio.reasonParams, language)}
      note={<p className="ins__foot">{t('v2.insights.ratioNote')}</p>}
    >
      {(numbers) => (numbers ? (
        <NumbersTable
          head={[t('v2.insights.roomCol'), t('v2.insights.ratioTitle')]}
          rows={rooms.map((r) => [
            r.name,
            r.belowRatio === null
              ? t('v2.insights.noData')
              : t('v2.insights.ratioNums', {
                ok: formatCount(one((1 - r.belowRatio) * 100), language),
                bad: formatCount(one(r.belowRatio * 100), language),
              }),
          ])}
        />
      ) : (
        <>
          <div className="ins__list">
            {rooms.map((r) => {
              const bad = r.belowRatio === null ? null : Math.min(1, Math.max(0, r.belowRatio));
              const badPct = bad === null ? null : one(bad * 100);
              return (
                <button key={r.id} type="button" className="ins__ratiorow"
                  onClick={() => navigate(roomLink(r.id))}
                  title={badPct === null ? t('v2.insights.noData')
                    : t('v2.insights.ratioTip', { room: r.name, pct: formatCount(badPct, language) })}>
                  <span className="ins__roomname">{r.name}</span>
                  {bad === null ? (
                    <span className="ins__nodata">{t('v2.insights.noData')}</span>
                  ) : (
                    <span className="ins__stack2" dir="ltr">
                      <span className="ins__ok" style={{ width: `${(1 - bad) * 100}%` }} />
                      <span className="ins__bad" style={{ width: `${bad * 100}%` }} />
                    </span>
                  )}
                  <span className="ins__badlabel">
                    {badPct !== null && badPct > 0 ? `${formatCount(badPct, language)}%` : ''}
                  </span>
                </button>
              );
            })}
          </div>
          <div className="ins__legend">
            <span>{t('v2.insights.ratioOk')}</span>
            <span className="ins__legend--bad">{t('v2.insights.ratioBad')}</span>
          </div>
        </>
      ))}
    </Section>
  );
}

/** C: how full each room is, and children seen in rooms by half hour. It
 *  counts children seen in rooms only, and says so; with no capacity set for a
 *  room there is no bar and no percentage. */
export function Occupancy({ insights }: { insights: Insights }) {
  const t = useT();
  const { language } = useLanguage();
  const navigate = useNavigate();
  const { occupancy: occ, supervision, days } = insights;
  const rooms = supervision.rooms;
  const labelAt = (i: number) => occ.slots[Math.min(occ.slots.length - 1, Math.round((i / 3) * (occ.slots.length - 1)))] ?? '';
  const present = occ.building.some((v) => v !== null);
  const peakLine = occ.peak !== null && occ.peakAt
    ? (occ.peakDay && days.length > 1
      ? t('v2.insights.occPeakDay', {
        n: formatCount(occ.peak, language), at: occ.peakAt, day: formatShortDate(occ.peakDay, language),
      })
      : t('v2.insights.occPeak', { n: formatCount(occ.peak, language), at: occ.peakAt }))
    : null;

  return (
    <Section
      title={t('v2.insights.occTitle')} block={occ} days={days.length}
      take={commentText(t, language, occ.comment)}
      reasonLine={reasonText(t, occ.reason, occ.reasonParams, language)}
      note={(
        <>
          <p className="ins__foot">{t('v2.insights.occScope')}</p>
          {occ.samplesSince && (
            <p className="ins__foot">{t('v2.insights.since', { d: formatShortDate(occ.samplesSince, language) })}</p>
          )}
        </>
      )}
    >
      {(numbers) => (
        <>
          {numbers ? (
            <NumbersTable
              head={[t('v2.insights.roomCol'), t('v2.insights.occTitle')]}
              rows={rooms.map((r) => [
                r.name,
                r.avgChildren === null
                  ? t('v2.insights.occRoomNone')
                  : roomLine(t, language, r.avgChildren, r.peakChildren, r.places),
              ])}
            />
          ) : (
            <div className="ins__list">
              {rooms.map((r) => {
                const avg = r.avgChildren;
                const capacity = r.places > 0;
                return (
                  <button key={r.id} type="button" className="ins__occrow"
                    onClick={() => navigate(roomLink(r.id))}>
                    <span className="ins__occtop">
                      <span className="ins__roomname">{r.name}</span>
                      <span className="ins__occmeta">
                        {avg === null ? t('v2.insights.occRoomNone')
                          : roomLine(t, language, avg, r.peakChildren, r.places)}
                      </span>
                    </span>
                    {avg !== null && capacity && (
                      <span className="ins__occbar" dir="ltr">
                        <span className="ins__occfill" style={{ width: `${Math.min(100, (avg / r.places) * 100)}%` }} />
                        {r.peakChildren !== null && (
                          <span className="ins__octick" style={{ insetInlineStart: `${Math.min(100, (r.peakChildren / r.places) * 100)}%` }} />
                        )}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          )}

          <div className="ins__buildinghead">
            <strong>{t('v2.insights.occBuilding')}</strong>
            {peakLine && <span className="ins__grey"> · {peakLine}</span>}
          </div>
          {!present ? (
            <p className="ins__foot">{t('v2.insights.noData')}</p>
          ) : numbers ? (
            <div className="ins__avgs" dir="ltr">
              {occ.slots.map((s, i) => (occ.building[i] === null || occ.building[i] === undefined ? null : (
                <span key={s}>{t('v2.insights.occAvgLine', { slot: s, n: formatCount(one(occ.building[i] as number), language) })}</span>
              )))}
            </div>
          ) : (
            <>
              <LineChart values={occ.building} label={t('v2.insights.occBuilding')} />
              <div className="ins__xlabels" dir="ltr">
                {[0, 1, 2, 3].map((i) => <span key={i}>{labelAt(i)}</span>)}
              </div>
            </>
          )}
        </>
      )}
    </Section>
  );
}

function roomLine(
  t: Translate, language: Language, avg: number, peak: number | null, places: number,
): string {
  const a = formatCount(one(avg), language);
  const p = peak === null ? '—' : formatCount(peak, language);
  return places > 0
    ? t('v2.insights.occRoom', { avg: a, peak: p, places: formatCount(places, language) })
    : t('v2.insights.occRoomNoPlaces', { avg: a, peak: p });
}
