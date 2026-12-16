import type { ReactNode } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { chunkRows } from '@/app/reportView';
import { formatCount } from '@/services/format';
import type { DailyReport, WeeklyReport } from '@/services/wire';
import { Tile } from './parts';
import {
  ChildrenSection, DangerSection, EventsSection, FollowUps, GlanceSection, PickupsSection,
  QosSection, RoomsSection, StaffHistorySection, StaffSection, SummaryBand,
} from './sections';
import { AnswerAndDanger, DayByDay, HeatSection, WellAttention } from './weekly';

/** The sheets of a report, as content. The reader wraps each in a `Sheet` and
 *  numbers them "Page n of N": a long table (staff, events, pickup exceptions)
 *  continues on extra sheets, so N grows with the data and nothing is cut. */
export interface PageDef {
  key: string;
  continued?: boolean;
  node: ReactNode;
}

// Rooms are the one list that grows with the nursery, not the day. A few fit
// beside the other sections; more continue on sheets of their own.
const ROOMS_BESIDE = 3;
const ROOMS_FIRST = 6;
const ROOMS_NEXT = 20;
const TIMELINES_PER_SHEET = 16;
const HEAT_PER_SHEET = 18;

const PICKUPS_FIRST = 6;
const PICKUPS_NEXT = 22;
const STAFF_FIRST = 12;
const STAFF_NEXT = 26;
const EVENTS_FIRST = 9;
const EVENTS_NEXT = 22;

function DailyTiles({ report }: { report: DailyReport }) {
  const t = useT();
  const { language } = useLanguage();
  const none = t('v2.report.noData');
  const c = report.children;
  const s = report.staff;
  const e = report.events;
  const of = (a: number | null, b: number | null) =>
    a === null || b === null ? none : `${formatCount(a, language)}/${formatCount(b, language)}`;
  return (
    <div className="rp__minis">
      <Tile value={c.state === 'live' ? of(c.came, c.enrolled) : none} label={t('v2.report.k.childrenCame')} />
      <Tile value={s.state === 'live' ? of(s.came, s.expected) : none} label={t('v2.report.k.staffCame')} />
      <Tile value={e.state === 'live' ? formatCount(e.total, language) : none}
        label={e.state === 'live' && e.open > 0
          ? t('v2.report.e.summary', { total: formatCount(e.total, language), open: formatCount(e.open, language) })
          : t('v2.report.s.events')} />
      <Tile value={report.sources.length === 0 ? none : formatCount(report.followUps.length, language)}
        label={t('v2.report.s.followDay')}
        tone={report.followUps.length > 0 ? 'bad' : undefined} />
    </div>
  );
}

export function dailyPages(report: DailyReport): PageDef[] {
  const pages: PageDef[] = [];
  const roomsApart = report.rooms.length > ROOMS_BESIDE;
  const roomRows = chunkRows(report.rooms, ROOMS_FIRST, ROOMS_NEXT);
  pages.push({
    key: 'd1',
    node: (
      <>
        <SummaryBand report={report}><DailyTiles report={report} /></SummaryBand>
        <QosSection report={report} n={1} />
        {!roomsApart && <RoomsSection report={report} n={2} />}
        {roomsApart && <RoomsSection report={report} n={2} rows={roomRows[0]} />}
        {!roomsApart && <GlanceSection report={report} n={3} />}
      </>
    ),
  });
  if (roomsApart) {
    roomRows.slice(1).forEach((rows, i) => pages.push({
      key: `d1r${i}`, continued: true, node: <RoomsSection report={report} n={2} rows={rows} />,
    }));
    chunkRows(report.timelines, TIMELINES_PER_SHEET, TIMELINES_PER_SHEET).forEach((rows, i) => pages.push({
      key: `d1g${i}`, continued: true, node: <GlanceSection report={report} n={3} rows={rows} />,
    }));
  }

  const pick = chunkRows(report.pickups.exceptions, PICKUPS_FIRST, PICKUPS_NEXT);
  pages.push({
    key: 'd2',
    node: (
      <>
        <ChildrenSection report={report} n={4} />
        <PickupsSection report={report} n={5} rows={pick[0]} first />
      </>
    ),
  });
  pick.slice(1).forEach((rows, i) => pages.push({
    key: `d2c${i}`, continued: true,
    node: <PickupsSection report={report} n={5} rows={rows} first={false} />,
  }));

  const staff = chunkRows(report.staff.rows, STAFF_FIRST, STAFF_NEXT);
  staff.forEach((rows, i) => pages.push({
    key: `d3${i}`, continued: i > 0,
    node: (
      <>
        <StaffSection report={report} n={6} rows={rows} first={i === 0} />
        {i === staff.length - 1 && <DangerSection report={report} n={7} />}
      </>
    ),
  }));

  const events = chunkRows(report.events.items, EVENTS_FIRST, EVENTS_NEXT);
  events.forEach((rows, i) => pages.push({
    key: `d4${i}`, continued: i > 0,
    node: (
      <>
        <EventsSection report={report} n={8} rows={rows} first={i === 0} />
        {i === events.length - 1 && events.length === 1 && <FollowUps report={report} n={9} />}
      </>
    ),
  }));
  if (events.length > 1) {
    pages.push({ key: 'd5', continued: true, node: <FollowUps report={report} n={9} /> });
  }
  return pages;
}

function WeeklySummaryExtra({ report }: { report: WeeklyReport }) {
  const t = useT();
  const { language } = useLanguage();
  const m = report.targetsMet;
  if (m.of < 1) return null;
  const key = m.beforeMet !== null && m.beforeOf !== null
    ? 'v2.report.m.targetsMetBefore' : 'v2.report.m.targetsMet';
  return (
    <div className="rp__bigmet">
      <b>{t(key, {
        met: formatCount(m.met, language), of: formatCount(m.of, language),
        before: m.beforeMet !== null && m.beforeOf !== null
          ? `${formatCount(m.beforeMet, language)}/${formatCount(m.beforeOf, language)}` : '',
      })}</b>
    </div>
  );
}

export function weeklyPages(report: WeeklyReport): PageDef[] {
  const pages: PageDef[] = [];
  const roomsApart = report.rooms.length > ROOMS_BESIDE;
  pages.push({
    key: 'w1',
    node: (
      <>
        <SummaryBand report={report}><WeeklySummaryExtra report={report} /></SummaryBand>
        <QosSection report={report} n={1} />
        <DayByDay report={report} n={2} />
        <WellAttention report={report} />
        <AnswerAndDanger report={report} n={3} />
      </>
    ),
  });
  if (!roomsApart) {
    pages.push({
      key: 'w2',
      node: (
        <>
          <RoomsSection report={report} n={5} />
          <HeatSection report={report} n={6} />
          <ChildrenSection report={report} n={7} />
        </>
      ),
    });
  } else {
    chunkRows(report.rooms, ROOMS_FIRST + 4, ROOMS_NEXT).forEach((rows, i) => pages.push({
      key: `w2r${i}`, continued: i > 0, node: <RoomsSection report={report} n={5} rows={rows} />,
    }));
    chunkRows(report.heat?.rows ?? [], HEAT_PER_SHEET, HEAT_PER_SHEET).forEach((rows, i) => pages.push({
      key: `w2h${i}`, continued: true, node: <HeatSection report={report} n={6} rows={rows} />,
    }));
    pages.push({
      key: 'w2c', continued: true, node: <ChildrenSection report={report} n={7} />,
    });
  }

  const staff = chunkRows(report.staff.weekRows, STAFF_FIRST, STAFF_NEXT);
  const pick = chunkRows(report.pickups.exceptions, PICKUPS_FIRST, PICKUPS_NEXT);
  const together = staff.length === 1;
  staff.forEach((rows, i) => pages.push({
    key: `w3${i}`, continued: i > 0,
    node: (
      <>
        <StaffHistorySection report={report} n={8} rows={rows} first={i === 0} />
        {together && i === 0 && <PickupsSection report={report} n={9} rows={pick[0]} first />}
      </>
    ),
  }));
  pick.forEach((rows, i) => {
    if (together && i === 0) return;
    pages.push({
      key: `w3p${i}`, continued: i > 0 || !together,
      node: <PickupsSection report={report} n={9} rows={rows} first={!together && i === 0} />,
    });
  });

  const events = chunkRows(report.events.items, EVENTS_FIRST, EVENTS_NEXT);
  events.forEach((rows, i) => pages.push({
    key: `w4${i}`, continued: i > 0,
    node: (
      <>
        <EventsSection report={report} n={10} rows={rows} first={i === 0} />
        {i === events.length - 1 && events.length === 1 && <FollowUps report={report} n={11} />}
      </>
    ),
  }));
  if (events.length > 1) {
    pages.push({ key: 'w5', continued: true, node: <FollowUps report={report} n={11} /> });
  }
  return pages;
}
