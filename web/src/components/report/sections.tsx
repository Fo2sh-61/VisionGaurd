import type { ReactNode } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { kindLabel, secondsText } from '@/app/incidentsView';
import { dayShort, minutesFromSeconds, reasonText, supTone } from '@/app/insightsView';
import { relationLabel } from '@/app/pickupView';
import {
  hhmm, hoursText, measureView, minText, pickupWhy, reportComment, reportLines,
  staffChipKey, timelineBars, dayTicks, valueText,
} from '@/app/reportView';
import { LineChart } from '@/components/insights/parts';
import { formatCount, formatShortDate } from '@/services/format';
import type {
  DailyReport, PickupException, ReportBase, ReportEvent, RoomInsight, StaffRow, StaffWeekRow,
  WeeklyReport,
} from '@/services/wire';
import type { Relation } from '@/services/wire';
import {
  BarLabels, ColumnChart, MiniBars, Off, RChip, RTable, Sec, Tile, numText, type ChipTone,
} from './parts';

/* The sections of both reports. Each one is a pure drawing of what the engine
   sent: a source that is off says why, a figure without data says "No data",
   and nothing here is a sample. Children's names appear in these Manager-only
   reports (owner decision, 16 Dec 2026), never in a room figure. */

const dash = '—';

/** "Thu" from "Thu 10": the weekday alone, for a narrow bar label. */
const weekdayOf = (short: string): string => short.split(/\s+/)[0];

/* ---------- 1 Quality of service ---------- */

export function QosSection({ report, n }: { report: ReportBase; n: number }) {
  const t = useT();
  const { language } = useLanguage();
  const daily = report.kind === 'daily';
  return (
    <Sec n={n} title={t('v2.report.s.qos')}
      lead={t(daily ? 'v2.report.s.qosDayLead' : 'v2.report.s.qosWeekLead')}>
      <div className="rp__qos">
        {report.measures.map((m) => {
          const v = measureView(t, language, report, m);
          const why = m.state !== 'live' ? reasonText(t, m.reason, null, language) : null;
          return (
            <div key={m.key} className="rp__qm">
              <span className="rp__qlabel">{v.label}</span>
              <b className="rp__qnum">{v.number}</b>
              {v.sub && <span className="rp__qsub">{v.sub}</span>}
              {why && <span className="rp__qsub">{why}</span>}
              {m.state === 'live' && m.series.some((x) => x !== null) && (
                <>
                  <MiniBars values={m.series} tone={m.key === 'alone' ? 'rd' : 'ac'}
                    mark={daily ? m.series.length - 1 : undefined}
                    labels={m.seriesDays.map((d) => dayShort(d, language))} />
                  <BarLabels labels={m.seriesDays.map((d) => weekdayOf(dayShort(d, language)))} />
                </>
              )}
              {v.chip && <RChip tone={v.chip.tone === 'bad' ? 'bad' : v.chip.tone === 'good' ? 'good' : 'neutral'}>{v.chip.text}</RChip>}
              {v.target && (
                <span className="rp__qtarget">
                  {v.target.text}
                  {v.target.met !== null && (
                    <b className={v.target.met ? 'rp__tone--good' : 'rp__tone--bad'}>
                      {' · '}{t(v.target.met ? 'v2.report.m.met' : 'v2.report.m.missed')}
                    </b>
                  )}
                </span>
              )}
              {!daily && m.before && m.state === 'live' && (
                <span className="rp__qsub">
                  {t('v2.report.m.before', { v: valueText(t, language, m.key, m.before.value) })}
                </span>
              )}
              {m.key === 'alone' && m.state === 'live' && (
                <span className="rp__qnote">{t('v2.report.notChecked')}</span>
              )}
            </div>
          );
        })}
      </div>
    </Sec>
  );
}

/* ---------- 2 Rooms ---------- */

const ROOM_CHIP: Record<RoomInsight['status'], { tone: ChipTone; key: Parameters<ReturnType<typeof useT>>[0] }> = {
  good: { tone: 'good', key: 'v2.report.c.good' },
  alone: { tone: 'bad', key: 'v2.report.c.alone' },
  unconfirmed: { tone: 'warn', key: 'v2.report.c.unconfirmed' },
  overRatio: { tone: 'warn', key: 'v2.report.c.overRatio' },
  notWatched: { tone: 'neutral', key: 'v2.report.c.notWatched' },
  noData: { tone: 'neutral', key: 'v2.report.c.noData' },
};

function pct(language: Parameters<typeof formatCount>[1], fraction: number | null, none: string): string {
  if (fraction === null) return none;
  return `${formatCount(Math.round(Math.min(1, Math.max(0, fraction)) * 1000) / 10, language)}%`;
}

export function RoomsSection({ report, n, rows: only }: {
  report: ReportBase; n: number; rows?: ReportBase['rooms'];
}) {
  const t = useT();
  const { language } = useLanguage();
  const daily = report.kind === 'daily';
  const { targets } = report;
  const none = t('v2.report.noData');
  const good = Math.round(targets.roomGood * 1000) / 10;
  const low = Math.round(targets.roomLow * 1000) / 10;
  const alone = (r: RoomInsight): string => {
    const m = minutesFromSeconds(r.aloneSeconds);
    if (m === null) return none;
    return r.aloneEpisodes === null ? minText(t, language, m)
      : t('v2.report.minutesTimes', { min: formatCount(m, language), n: formatCount(r.aloneEpisodes, language) });
  };
  const head = daily
    ? [t('v2.report.t.room'), t('v2.report.t.places'), t('v2.report.t.target'),
      t('v2.report.t.supervised'), t('v2.report.t.alone'), t('v2.report.t.overRatio'),
      t('v2.report.t.status')]
    : [t('v2.report.t.room'), t('v2.report.t.avgPeak'), t('v2.report.t.target'),
      t('v2.report.t.week'),
      ...report.days.map((d) => dayShort(d, language)),
      t('v2.report.t.alone'), t('v2.report.t.overRatio')];
  const rows = (only ?? report.rooms).map((r) => {
    const chip = ROOM_CHIP[r.status];
    if (daily) {
      return [
        <b key="n">{r.name}</b>,
        formatCount(r.places, language),
        `1:${formatCount(r.targetRatio, language)}`,
        pct(language, r.supervised, none),
        alone(r),
        pct(language, r.belowRatio, none),
        <span key="s">
          <RChip tone={chip.tone}>{t(chip.key)}</RChip>
          {r.cameraStoppedAt && (
            <small className="rp__cell2">{t('v2.report.c.cameraStopped', { at: r.cameraStoppedAt })}</small>
          )}
        </span>,
      ];
    }
    const avg = r.avgChildren === null ? none : formatCount(Math.round(r.avgChildren * 10) / 10, language);
    const peak = r.peakChildren === null ? none : formatCount(r.peakChildren, language);
    return [
      <b key="n">{r.name}</b>,
      `${avg} / ${peak} / ${formatCount(r.places, language)}`,
      `1:${formatCount(r.targetRatio, language)}`,
      pct(language, r.supervised, none),
      ...report.days.map((_, i) => {
        const v = r.dailySupervised[i] ?? null;
        return (
          <span key={i} className={`rp__day rp__day--${supTone(v, targets.roomGood, targets.roomLow)}`}>
            {v === null ? '' : pct(language, v, none)}
          </span>
        );
      }),
      alone(r),
      pct(language, r.belowRatio, none),
    ];
  });
  return (
    <Sec n={n} title={t('v2.report.s.rooms')}
      lead={t(daily ? 'v2.report.s.roomsDayLead' : 'v2.report.s.roomsWeekLead')}>
      {report.roomsState.state !== 'live' || report.rooms.length === 0
        ? <Off block={report.roomsState} />
        : (
          <>
            <RTable head={head} rows={rows} />
            <p className="rp__note">
              {t('v2.report.l.overRatioNote')}
              {!daily && ` ${t('v2.report.l.colours', {
                a: formatCount(good, language), b: formatCount(low, language),
              })}`}
            </p>
            <p className="rp__note">{t('v2.report.aloneNote')}</p>
          </>
        )}
    </Sec>
  );
}

/* ---------- 3 The day at a glance (daily) ---------- */

const LEGEND = ['withTeacher', 'alone', 'cantConfirm', 'noOneSeen', 'notWatched'] as const;

export function GlanceSection({ report, n, rows: only }: {
  report: DailyReport; n: number; rows?: DailyReport['timelines'];
}) {
  const t = useT();
  const { language } = useLanguage();
  const ticks = dayTicks(report.timelineFrom, report.timelineTo);
  const roomOf = (id: string) => report.rooms.find((r) => r.id === id);
  return (
    <Sec n={n} title={t('v2.report.s.glance')} lead={t('v2.report.s.glanceLead')}>
      {report.roomsState.state !== 'live' || report.timelines.length === 0
        ? <Off block={report.roomsState} />
        : (
          <>
            <div className="rp__tl">
              {(only ?? report.timelines).map((tl) => {
                const room = roomOf(tl.roomId);
                const bars = timelineBars(tl.segments, report.timelineFrom, report.timelineTo);
                return (
                  <div key={tl.roomId} className="rp__tlrow">
                    <span className="rp__tlname">{tl.name}</span>
                    <span className="rp__tltrack">
                      {bars.map((b, i) => (
                        <i key={i} className={`rp__seg rp__seg--${b.state}`}
                          style={{ insetInlineStart: `${b.left * 100}%`, width: `${b.width * 100}%` }} />
                      ))}
                    </span>
                    <span className="rp__tlnote">
                      {room ? pct(language, room.supervised, '') : ''}
                    </span>
                  </div>
                );
              })}
              <div className="rp__tlrow rp__tlrow--ticks">
                <span className="rp__tlname" />
                <span className="rp__tltrack rp__tltrack--ticks">
                  {ticks.map((k) => (
                    <em key={k.label} style={{ insetInlineStart: `${k.at * 100}%` }}>{k.label}</em>
                  ))}
                </span>
                <span className="rp__tlnote" />
              </div>
            </div>
            <div className="rp__legend">
              {LEGEND.map((s) => (
                <span key={s}><i className={`rp__seg rp__seg--${s} rp__sw`} />{t(`v2.report.l.${s}` as const)}</span>
              ))}
              <span><i className="rp__sw rp__sw--hatch" />{t('v2.report.l.notRecorded')}</span>
            </div>
          </>
        )}
    </Sec>
  );
}

/* ---------- Children ---------- */

export function ChildrenSection({ report, n }: { report: ReportBase; n: number }) {
  const t = useT();
  const { language } = useLanguage();
  const c = report.children;
  const daily = report.kind === 'daily';
  const none = t('v2.report.noData');
  return (
    <Sec n={n} title={t('v2.report.s.children')}
      lead={t(daily ? 'v2.report.s.childrenDayLead' : 'v2.report.s.childrenWeekLead')}>
      {c.state !== 'live' ? <Off block={c} /> : (
        <>
          <div className="rp__tiles">
            {daily ? (
              <>
                <Tile value={numText(language, c.came, none)}
                  label={`${t('v2.report.k.came')}${c.enrolled !== null ? ` · ${t('v2.report.k.ofEnrolled', { n: formatCount(c.enrolled, language) })}` : ''}`} />
                <Tile value={numText(language, c.absent, none)} label={t('v2.report.k.absent')} />
                <Tile value={c.avgArrival ?? none}
                  label={`${t('v2.report.k.avgArrival')}${c.firstArrival ? ` · ${t('v2.report.k.firstArrival', { t: c.firstArrival })}` : ''}`} />
              </>
            ) : (
              <>
                <Tile value={pct(language, c.attendance, none)} label={t('v2.report.k.attendance')} />
                <Tile value={numText(language, c.absentDays, none)} label={t('v2.report.k.absentDays')} />
                <Tile value={c.avgArrival ?? none} label={t('v2.report.k.avgArrival')} />
                <Tile value={numText(language, c.peakAtOnce, none)} label={t('v2.report.k.peak')} />
                {c.joined !== null && c.joined > 0 && (
                  <Tile value={formatCount(c.joined, language)} label={t('v2.report.k.joined')} />
                )}
              </>
            )}
          </div>
          {daily && c.byRoom.length > 0 && (
            <>
              <h4 className="rp__h4">{t('v2.report.s.byRoom')}</h4>
              <RTable
                head={[t('v2.report.t.room'), t('v2.report.t.enrolled'), t('v2.report.t.came'),
                  t('v2.report.t.absent'), t('v2.report.t.firstIn')]}
                rows={c.byRoom.map((r) => [
                  <b key="n">{r.roomName ?? t('v2.report.t.noGroup')}</b>,
                  formatCount(r.enrolled, language), formatCount(r.came, language),
                  formatCount(r.absent, language), r.firstIn ?? dash,
                ])}
              />
            </>
          )}
          {daily && c.arrivalSlots.length > 0 && (
            <>
              <h4 className="rp__h4">{t('v2.report.s.arrivals')}</h4>
              <ColumnChart values={c.arrivals} labels={c.arrivalSlots} />
            </>
          )}
          {daily && c.absentList.length > 0 && (
            <>
              <h4 className="rp__h4">{t('v2.report.s.absentToday')}</h4>
              <p className="rp__names">
                {c.absentList.map((a) => (
                  <span key={a.personId}>{a.name}{a.roomName ? ` (${a.roomName})` : ''}</span>
                ))}
              </p>
            </>
          )}
          {daily && <p className="rp__note">{t('v2.report.k.absentNote')}</p>}
          {!daily && (
            <>
              <h4 className="rp__h4">{t('v2.report.s.cameDay')}</h4>
              <ColumnChart values={c.cameByDay} labels={report.days.map((d) => dayShort(d, language))} />
              {c.occupancy.state === 'live' && c.occupancy.building.some((x) => x !== null) && (
                <>
                  <h4 className="rp__h4">
                    {t('v2.report.s.occupancy')}<small>{t('v2.report.s.occupancyLead')}</small>
                  </h4>
                  <div className="rp__line">
                    <LineChart values={c.occupancy.building} label={t('v2.report.s.occupancy')} />
                    <BarLabels labels={[c.occupancy.slots[0] ?? '', c.occupancy.slots[c.occupancy.slots.length - 1] ?? '']} />
                  </div>
                </>
              )}
              {c.mostAbsent.length > 0 && (
                <>
                  <h4 className="rp__h4">{t('v2.report.s.mostAbsent')}</h4>
                  <RTable
                    head={[t('v2.report.t.child'), t('v2.report.t.room'), t('v2.report.t.daysAbsent')]}
                    rows={[
                      ...c.mostAbsent.map((a) => [
                        <b key="n">{a.name}</b>, a.roomName ?? dash,
                        `${formatCount(a.daysAbsent, language)} / ${formatCount(a.ofDays, language)}`,
                      ]),
                      ...(c.more > 0 ? [[t('v2.report.t.moreOthers', { n: formatCount(c.more, language) }), '', '']] : []),
                    ]}
                  />
                </>
              )}
              <p className="rp__note">{t('v2.report.k.absentNote')}</p>
            </>
          )}
        </>
      )}
    </Sec>
  );
}

/* ---------- Pickups ---------- */

export const needsCheck = (e: PickupException): boolean =>
  e.result === 'notAuthorised' || (e.result === 'notSure' && !e.checkedBy);

function PickupRowsTable({ rows }: { rows: PickupException[] }) {
  const t = useT();
  const { language } = useLanguage();
  const resultChip = (e: PickupException) => (
    <RChip tone={e.result === 'authorised' ? 'good' : e.result === 'notAuthorised' ? 'bad' : 'warn'}>
      {t(e.result === 'authorised' ? 'v2.report.c.authorised'
        : e.result === 'notAuthorised' ? 'v2.report.c.notAuthorised' : 'v2.report.c.notSure')}
    </RChip>
  );
  return (
    <RTable
      head={[t('v2.report.t.time'), t('v2.report.t.child'), t('v2.report.t.adult'),
        t('v2.report.t.what'), t('v2.report.t.outcome')]}
      rows={rows.map((e) => {
        const why = pickupWhy(t, language, e.reason, e.reasonDate);
        const rel = relationLabel(t, (e.relation ?? undefined) as Relation | undefined);
        return [
          `${formatShortDate(e.day, language)} ${hhmm(e.at) ?? ''}`,
          <span key="c"><b>{e.childName}</b>{e.roomName ? <small className="rp__cell2">{e.roomName}</small> : null}</span>,
          <span key="a">{e.adultName ?? dash}{rel ? <small className="rp__cell2">{rel}</small> : null}</span>,
          <span key="w">{resultChip(e)}{why ? <small className="rp__cell2">{why}</small> : null}</span>,
          <span key="o">
            {e.checkedBy ? t('v2.report.c.checked', { name: e.checkedBy }) : dash}
            {e.late && e.minutesLate !== null
              ? <small className="rp__cell2">{t('v2.report.p.lateBy', { n: formatCount(e.minutesLate, language) })}</small>
              : null}
          </span>,
        ];
      })}
    />
  );
}

/** The pickup section. `rows` is this sheet's share of the exceptions; the
 *  tiles and charts are drawn on the first sheet only (`first`). */
export function PickupsSection({ report, n, rows, first }: {
  report: ReportBase; n: number; rows: PickupException[]; first: boolean;
}) {
  const t = useT();
  const { language } = useLanguage();
  const p = report.pickups;
  const daily = report.kind === 'daily';
  const none = t('v2.report.noData');
  const bad = p.exceptions.filter(needsCheck).length;
  const title = t('v2.report.s.pickups');
  const lead = p.state === 'live' && (p.home ?? 0) >= 1
    ? t(bad === 0 ? 'v2.report.p.allListed' : 'v2.report.p.notAllListed')
    : t('v2.report.s.pickupsLead');
  if (!first) {
    return (
      <Sec n={n} title={`${title} · ${t('v2.report.continued')}`}>
        <PickupRowsTable rows={rows} />
      </Sec>
    );
  }
  const totalRel = p.byRelation.reduce((s, r) => s + r.count, 0);
  return (
    <Sec n={n} title={title} lead={lead}>
      {p.state !== 'live' ? <Off block={p} /> : (
        <>
          <div className="rp__tiles">
            <Tile value={numText(language, p.home, none)}
              label={`${t('v2.report.p.home')}${p.adults !== null ? ` · ${t('v2.report.p.adults', { n: formatCount(p.adults, language) })}` : ''}`} />
            <Tile value={numText(language, p.byFace, none)} label={t('v2.report.p.byFace')} />
            <Tile value={numText(language, p.byStaff, none)} label={t('v2.report.p.byStaff')} />
            <Tile value={p.busiestSlot ?? none}
              label={`${t('v2.report.p.busiest')}${p.busiestCount !== null ? ` · ${t('v2.report.p.busiestN', { n: formatCount(p.busiestCount, language) })}` : ''}`} />
            <Tile value={numText(language, p.wrongAdult.value, none)} label={t('v2.report.p.wrong')}
              tone={(p.wrongAdult.value ?? 0) > 0 ? 'bad' : undefined} />
            <Tile value={p.late.value === null ? none : formatCount(p.late.value, language)}
              label={t('v2.report.p.late')}
              tone={(p.late.value ?? 0) > 0 ? 'bad' : undefined} />
          </div>
          {p.late.value === null && p.lateReason === 'pickupWindowEndsEarly' && (
            <p className="rp__note">{t('v2.report.p.lateOff', { closing: report.hoursTo })}</p>
          )}
          {totalRel > 0 && (
            <>
              <h4 className="rp__h4">{t('v2.report.s.whoPicked')}</h4>
              <div className="rp__stack" role="img" aria-label={t('v2.report.s.whoPicked')}>
                {p.byRelation.map((r, i) => (
                  <i key={i} className={`rp__stackseg rp__stackseg--${i % 6}`} style={{ width: `${(r.count / totalRel) * 100}%` }} />
                ))}
              </div>
              <div className="rp__legend">
                {p.byRelation.map((r, i) => (
                  <span key={i}>
                    <i className={`rp__sw rp__stackseg--${i % 6}`} />
                    {r.relation ? relationLabel(t, r.relation as Relation) || r.relation : t('v2.report.p.relNone')} {formatCount(r.count, language)}
                  </span>
                ))}
              </div>
            </>
          )}
          {p.slotStarts.length > 0 && p.bySlot.some((x) => x > 0) && (
            <>
              <h4 className="rp__h4">{t('v2.report.s.pickBySlot')}</h4>
              <ColumnChart values={p.bySlot} labels={p.slotStarts} />
            </>
          )}
          <h4 className="rp__h4">{t(daily ? 'v2.report.s.exceptions' : 'v2.report.s.exceptions')}</h4>
          {rows.length === 0 ? <p className="rp__note">{t('v2.report.p.noRows')}</p> : <PickupRowsTable rows={rows} />}
          {!daily && p.lateList.length > 0 && (
            <>
              <h4 className="rp__h4">{t('v2.report.s.latePickups')}</h4>
              <PickupRowsTable rows={p.lateList} />
            </>
          )}
          <h4 className="rp__h4">{t('v2.report.s.unknownAdults')}</h4>
          <p className="rp__off">{t('v2.report.s.unknownOff')}</p>
        </>
      )}
    </Sec>
  );
}

/* ---------- Staff ---------- */

const STAFF_TONE: Record<StaffRow['status'], ChipTone> = {
  onTime: 'good', late: 'warn', absent: 'bad', excused: 'neutral', notRecorded: 'neutral',
};

export function StaffSection({ report, n, rows, first }: {
  report: DailyReport; n: number; rows: StaffRow[]; first: boolean;
}) {
  const t = useT();
  const { language } = useLanguage();
  const s = report.staff;
  const none = t('v2.report.noData');
  const title = t('v2.report.s.staff');
  return (
    <Sec n={n} title={first ? title : `${title} · ${t('v2.report.continued')}`}
      lead={first ? t('v2.report.s.staffLead') : undefined}>
      {s.state !== 'live' ? <Off block={s} /> : (
        <>
          <RTable
            head={[t('v2.report.t.name'), t('v2.report.t.team'), t('v2.report.t.in'),
              t('v2.report.t.out'), t('v2.report.t.hours'), t('v2.report.t.status')]}
            rows={rows.map((r) => [
              <b key="n">{r.name}</b>, r.team ?? dash, r.firstIn ?? dash, r.lastOut ?? dash,
              hoursText(language, r.hoursSeconds) ?? dash,
              <RChip key="s" tone={STAFF_TONE[r.status]}>
                {r.status === 'late' && r.lateMinutes !== null
                  ? t('v2.report.c.late', { n: formatCount(r.lateMinutes, language) })
                  : t(staffChipKey[r.status])}
              </RChip>,
            ])}
          />
          {first && (
            <p className="rp__note">
              {t('v2.report.st.footer', {
                came: numText(language, s.came, none), expected: numText(language, s.expected, none),
                onTime: numText(language, s.onTime, none),
              })}
              {s.avgIn && ` · ${t('v2.report.st.avgIn', { t: s.avgIn })}`}
              {s.avgOut && ` · ${t('v2.report.st.avgOut', { t: s.avgOut })}`}
              {s.excused ? ` · ${t('v2.report.st.excusedNote', { n: formatCount(s.excused, language) })}` : ''}
              {s.totalHoursSeconds !== null && ` · ${t('v2.report.st.totalHours', { h: hoursText(language, s.totalHoursSeconds) ?? '' })}`}
            </p>
          )}
          {first && <p className="rp__note">{t('v2.report.l.hoursNote')}</p>}
        </>
      )}
    </Sec>
  );
}

export function StaffHistorySection({ report, n, rows, first }: {
  report: WeeklyReport; n: number; rows: StaffWeekRow[]; first: boolean;
}) {
  const t = useT();
  const { language } = useLanguage();
  const s = report.staff;
  const title = t('v2.report.s.staffHistory');
  return (
    <Sec n={n} title={first ? title : `${title} · ${t('v2.report.continued')}`}
      lead={first ? t('v2.report.s.staffHistoryLead') : undefined}>
      {s.state !== 'live' ? <Off block={s} /> : (
        <>
          <RTable
            head={[t('v2.report.t.name'), t('v2.report.t.team'),
              ...report.days.map((d) => dayShort(d, language)),
              t('v2.report.t.hours'), t('v2.report.t.late')]}
            rows={rows.map((r) => [
              <b key="n">{r.name}</b>, r.team ?? dash,
              ...report.days.map((d, i) => {
                const cell = r.cells.find((c) => c.day === d) ?? r.cells[i];
                if (!cell) return dash;
                return (
                  <span key={d} className={`rp__stc rp__stc--${cell.status}`}>
                    {cell.status === 'onTime' || cell.status === 'late'
                      ? (cell.firstIn ?? '')
                      : cell.status === 'notRecorded' ? '' : t(staffChipKey[cell.status])}
                  </span>
                );
              }),
              hoursText(language, r.hoursSeconds) ?? dash,
              formatCount(r.late, language),
            ])}
          />
          {first && <p className="rp__note">{t('v2.report.l.hoursNote')}</p>}
        </>
      )}
    </Sec>
  );
}

/* ---------- Danger areas ---------- */

export function DangerSection({ report, n }: { report: ReportBase; n: number }) {
  const t = useT();
  const { language } = useLanguage();
  const d = report.danger;
  const daily = report.kind === 'daily';
  return (
    <Sec n={n} title={t('v2.report.s.danger')}
      lead={t(daily ? 'v2.report.s.dangerDayLead' : 'v2.report.s.dangerWeekLead')}>
      {d.state !== 'live' ? <Off block={d} /> : d.areas.length === 0 ? (
        <p className="rp__note">{t('v2.report.noData')}</p>
      ) : (
        <>
          <div className="rp__tiles">
            {d.areas.map((a) => (
              <Tile key={a.zoneId}
                value={a.entries === null ? t('v2.report.noData') : formatCount(a.entries, language)}
                label={`${a.name}${daily && a.times.length ? ` · ${a.times.join(', ')}` : ''}`}
                tone={(a.entries ?? 0) > 0 ? 'bad' : undefined} />
            ))}
          </div>
          <p className="rp__note">{t('v2.report.l.noZoneSplit')}</p>
        </>
      )}
    </Sec>
  );
}

/* ---------- Events ---------- */

const EVENT_TONE = { open: 'bad', acknowledged: 'warn', resolved: 'good' } as const;

export function EventsSection({ report, n, rows, first }: {
  report: ReportBase; n: number; rows: ReportEvent[]; first: boolean;
}) {
  const t = useT();
  const { language } = useLanguage();
  const e = report.events;
  const daily = report.kind === 'daily';
  const title = t('v2.report.s.events');
  return (
    <Sec n={n} title={first ? title : `${title} · ${t('v2.report.continued')}`}
      lead={first ? t(daily ? 'v2.report.s.eventsDayLead' : 'v2.report.s.eventsWeekLead') : undefined}>
      {e.state !== 'live' ? <Off block={e} /> : (
        <>
          {first && (
            <p className="rp__note rp__note--top">
              {t('v2.report.e.summary', {
                total: formatCount(e.total, language), open: formatCount(e.open, language),
              })}
              {e.averageSeconds !== null && ` · ${t('v2.report.e.avg', { t: secondsText(t, language, e.averageSeconds) })}`}
              {e.slowestSeconds !== null && ` · ${t('v2.report.e.slowest', { t: secondsText(t, language, e.slowestSeconds) })}`}
            </p>
          )}
          {e.total === 0 && <p className="rp__note">{t('v2.report.e.none')}</p>}
          {e.items.length > 0 && (
            <RTable
              head={[t('v2.report.t.time'), t('v2.report.t.where'), t('v2.report.t.what'),
                t('v2.report.t.answeredBy'), t('v2.report.t.in2')]}
              rows={rows.map((x) => [
                `${daily ? '' : `${formatShortDate(x.day, language)} `}${hhmm(x.at) ?? ''}`.trim(),
                x.placeName,
                <span key="w">
                  {kindLabel(t, x.kind)}{' '}
                  <RChip tone={EVENT_TONE[x.status]}>
                    {t(x.status === 'open' ? 'v2.report.c.open'
                      : x.status === 'acknowledged' ? 'v2.report.c.acknowledged' : 'v2.report.c.resolved')}
                  </RChip>
                  {x.note && (
                    <small className="rp__cell2">{t('v2.report.t.note')}: {x.note}</small>
                  )}
                </span>,
                x.acknowledgedBy ?? dash,
                x.seconds === null ? dash : secondsText(t, language, x.seconds),
              ])}
            />
          )}
        </>
      )}
    </Sec>
  );
}

/* ---------- Follow-ups and the signature strip ---------- */

export function FollowUps({ report, n }: { report: ReportBase; n: number }) {
  const t = useT();
  const { language } = useLanguage();
  const daily = report.kind === 'daily';
  const extra: Record<string, string | number> = {
    target: Math.round(report.targets.supervised * 1000) / 10,
    limit: report.targets.aloneWeekMinutes,
  };
  const items = report.followUps
    .map((f) => ({
      action: reportComment(t, language, f.action, extra),
      why: reportComment(t, language, f.why, extra),
    }))
    .filter((f): f is { action: string; why: string | null } => f.action !== null);
  // At least three blank lines, so people can write their own.
  const blanks = Math.max(0, 3 - items.length);
  return (
    <Sec n={n} title={t(daily ? 'v2.report.s.followDay' : 'v2.report.s.followWeek')}
      lead={t('v2.report.s.followLead')}>
      {items.length === 0 && (
        <p className="rp__note">
          {t(report.sources.length === 0 ? 'v2.report.f.noData' : 'v2.report.f.none')}
        </p>
      )}
      <table className="rp__table rp__table--follow">
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col">{t('v2.report.t.action')}</th>
            <th scope="col">{t('v2.report.t.owner')}</th>
            <th scope="col">{t('v2.report.t.by')}</th>
          </tr>
        </thead>
        <tbody>
          {items.map((f, i) => (
            <tr key={i}>
              <td>{formatCount(i + 1, language)}</td>
              <td><b>{f.action}</b>{f.why && <small className="rp__cell2">{f.why}</small>}</td>
              <td className="rp__blank" />
              <td className="rp__blank" />
            </tr>
          ))}
          {Array.from({ length: blanks }, (_, i) => (
            <tr key={`b${i}`}>
              <td>{formatCount(items.length + i + 1, language)}</td>
              <td className="rp__blank" /><td className="rp__blank" /><td className="rp__blank" />
            </tr>
          ))}
        </tbody>
      </table>
      <div className="rp__sign">
        <div><span>{t('v2.report.f.prepared')}</span><b>{t('v2.report.f.preparedBy')}</b></div>
        <div><span>{t('v2.report.f.reviewed')}</span><i /></div>
        <div><span>{t('v2.report.f.date')}</span><i /></div>
      </div>
    </Sec>
  );
}

/* ---------- Summary ---------- */

export function SummaryBand({ report, children }: { report: ReportBase; children?: ReactNode }) {
  const t = useT();
  const { language } = useLanguage();
  const extra = {
    target: Math.round(report.targets.supervised * 1000) / 10,
    limit: report.targets.aloneWeekMinutes,
  };
  const lines = reportLines(t, language, report.summary, extra);
  return (
    <section className="rp__summary" aria-label={t(report.kind === 'daily' ? 'v2.report.s.summaryDay' : 'v2.report.s.summaryWeek')}>
      <div className="rp__summarytext">
        <span className="rp__label">
          {t(report.kind === 'daily' ? 'v2.report.s.summaryDay' : 'v2.report.s.summaryWeek')}
        </span>
        {lines.length === 0
          ? <p>{t('v2.report.noDataYet')}</p>
          : lines.map((l, i) => <p key={i}>{l}</p>)}
        {!report.final && <p className="rp__sofarnote">{t('v2.report.soFarNote')}</p>}
      </div>
      {children}
    </section>
  );
}
